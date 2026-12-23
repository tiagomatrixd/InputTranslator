import logging
import os
import sys
from pathlib import Path

from PyQt6.QtCore import QTimer, QUrl
from PyQt6.QtGui import QAction, QDesktopServices, QIcon
from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from src.config import config
from src.core import startup, updater
from src.core.diagnostics import LOG_DIR, setup_logging
from src.core.hotkey import HotkeyError, HotkeyListener, format_hotkey, parse_hotkey
from src.core.single_instance import SingleInstance
from src.core.translator import TranslatorService
from src.ui.capture import ScreenTranslator
from src.ui.overlay import TranslatorOverlay
from src.ui.settings_dialog import SettingsDialog
from src.ui.theme import stylesheet
from src.ui.update_dialog import UpdateDialog
from src.version import VERSION

log = logging.getLogger(__name__)
UPDATE_FIRST_CHECK_MS = 15_000
UPDATE_INTERVAL_MS = 24 * 60 * 60 * 1000


def resource(relative: str) -> str:
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
    return str(base / relative)


class InputTranslatorApp:
    def __init__(self, app: QApplication, instance: SingleInstance):
        self.app = app
        self.instance = instance
        app.setWindowIcon(QIcon(resource("assets/icon.png")))
        app.setStyleSheet(stylesheet(resource("assets")))

        self.service = TranslatorService()
        self.overlay = TranslatorOverlay(self.service)
        self.overlay.open_settings_requested.connect(lambda: self.show_settings(from_overlay=True))
        self.overlay.paste_failed.connect(lambda: self._notify(
            "Tradução copiada", "Não deu para colar na janela anterior. Use Ctrl+V onde quiser."))
        self.screen = ScreenTranslator(self.service)
        self.overlay.capture_requested.connect(self.capture)
        self.settings = None
        self._return_to_overlay = False

        self.hotkey = HotkeyListener()
        self.hotkey.triggered.connect(self.toggle)
        self.capture_hotkey = HotkeyListener()
        self.capture_hotkey.triggered.connect(lambda _: self.capture())
        instance.activated.connect(lambda: self.overlay.isVisible() or self.overlay.show_overlay())

        self._build_tray()
        try:
            self.hotkey.register(config.get("hotkey"))
            self._notify("InputTranslator está aberto", f"Pressione {self._label(self.hotkey)} para traduzir.")
        except HotkeyError as e:
            self._notify("O atalho não funcionou", f"{e} Escolha outro em Configurações.",
                         QSystemTrayIcon.MessageIcon.Warning)
        try:
            self.capture_hotkey.register(config.get("capture_hotkey"))
        except HotkeyError as e:
            log.warning("Atalho de captura indisponível: %s", e)
        self._refresh_labels()
        self._setup_updates()

    @staticmethod
    def _label(listener: HotkeyListener) -> str:
        return format_hotkey(listener.current) if listener.current else ""

    def capture(self):
        self.overlay.hide_overlay()
        if self.settings:
            self.settings.hide()
        self.screen.start()

    def _build_tray(self):
        self.menu = QMenu()  # o setContextMenu não assume a posse: guarde a referência
        self.open_action = QAction(self.menu)
        self.open_action.triggered.connect(lambda: self.overlay.show_overlay())
        self.capture_action = QAction(self.menu)
        self.capture_action.triggered.connect(lambda: self.capture())
        settings = QAction("Configurações", self.menu)
        settings.triggered.connect(lambda: self.show_settings())
        self.startup_action = QAction("Abrir junto com o Windows", self.menu, checkable=True)
        self.startup_action.triggered.connect(self._toggle_startup)
        self.update_action = QAction("Procurar atualizações", self.menu)
        self.update_action.triggered.connect(lambda: self._check_updates_now())
        logs = QAction("Ver registros de erro", self.menu)
        logs.triggered.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(LOG_DIR))))
        quit_action = QAction("Sair", self.menu)
        quit_action.triggered.connect(self.quit)
        self.menu.addActions([self.open_action, self.capture_action, settings, self.startup_action])
        self.menu.addSeparator()
        self.menu.addActions([self.update_action, logs, quit_action])
        self.menu.aboutToShow.connect(lambda: self.startup_action.setChecked(startup.is_enabled()))

        self.tray = QSystemTrayIcon(self.app.windowIcon(), self.app)
        self.tray.setContextMenu(self.menu)
        self.tray.activated.connect(self._on_tray)
        self.tray.messageClicked.connect(lambda: self._message_action and self._message_action())
        self._message_action = None
        self.tray.show()

    def _refresh_labels(self):
        label = self._label(self.hotkey)
        for action, text, key in ((self.open_action, "Escrever e enviar", label),
                                  (self.capture_action, "Traduzir uma área da tela", self._label(self.capture_hotkey))):
            action.setText(f"{text}\t{key}" if key else text)
        self.tray.setToolTip(f"InputTranslator ({label})" if label else "InputTranslator")

    def _notify(self, title, text, icon=QSystemTrayIcon.MessageIcon.Information, on_click=None):
        self._message_action = on_click
        self.tray.showMessage(title, text, icon, 4000)

    # ---- atualizações -----------------------------------------------------
    def _setup_updates(self):
        updater.clean()  # instalador da atualização anterior
        self.release = None
        self._asked_for_update = False
        self.updater = updater.Updater(self.app)
        self.update_dialog = UpdateDialog(self.updater)
        self.updater.found.connect(self._on_update_found)
        self.updater.up_to_date.connect(lambda: self._on_no_update(
            "Você já tem a versão mais recente", f"InputTranslator {VERSION}"))
        self.updater.check_failed.connect(lambda: self._on_no_update(
            "Não foi possível procurar atualizações", "Verifique a internet e tente de novo mais tarde."))
        self._update_timer = QTimer(self.app, interval=UPDATE_INTERVAL_MS)
        self._update_timer.timeout.connect(self._check_updates)
        self._update_timer.start()
        QTimer.singleShot(UPDATE_FIRST_CHECK_MS, self._check_updates)

    def _check_updates(self):
        if config.get("check_updates"):
            self.updater.check()

    def _check_updates_now(self):
        if self.release:
            self.update_dialog.offer(self.release)
        else:
            self._asked_for_update = True
            self.updater.check()

    def _on_update_found(self, release):
        self.release = release
        self.update_action.setText(f"Atualizar para a versão {release.version}")
        if self._asked_for_update:
            self._asked_for_update = False
            self.update_dialog.offer(release)
        else:
            self._notify(f"Versão {release.version} disponível", "Clique aqui para atualizar.",
                         on_click=lambda: self.update_dialog.offer(release))

    def _on_no_update(self, title, text):
        if self._asked_for_update:  # a verificação automática não incomoda
            self._asked_for_update = False
            self._notify(title, text)

    def _toggle_startup(self, checked: bool):
        startup.set_enabled(checked)
        config.set("start_with_windows", startup.is_enabled())

    def _on_tray(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle(0)

    def toggle(self, hwnd: int):
        if self.overlay.isVisible():
            self.overlay.hide_overlay()
        elif self.settings and self.settings.isVisible():
            self.settings.raise_()
            self.settings.activateWindow()
        else:
            self.overlay.show_overlay(hwnd)

    def show_settings(self, from_overlay: bool = False):
        self._return_to_overlay = from_overlay
        self.overlay.hide_overlay()
        if not self.settings:
            self.settings = SettingsDialog(self._apply_hotkeys, self.service.offline)
            self.settings.finished.connect(self._on_settings_closed)
        self.settings.show()
        self.settings.raise_()
        self.settings.activateWindow()

    def _apply_hotkeys(self, bar: str, capture: str):
        """Aplica os dois atalhos ou nenhum."""
        if parse_hotkey(bar) == parse_hotkey(capture):
            raise HotkeyError("Os dois atalhos precisam ser diferentes.")
        listeners = (self.hotkey, self.capture_hotkey)
        previous = [x.current for x in listeners]
        # Solta os dois antes, para permitir trocar um pelo outro.
        for x in listeners:
            x.unregister()
        try:
            for x, text in zip(listeners, (bar, capture)):
                x.register(text)
        except HotkeyError:
            for x in listeners:
                x.unregister()
            for x, text in zip(listeners, previous):
                if text:
                    x.register(text)
            raise
        self._refresh_labels()

    def _on_settings_closed(self):
        self.overlay.auto_send.setChecked(config.get("auto_send"))
        if self._return_to_overlay:
            self._return_to_overlay = False
            self.overlay.present()  # mantém o texto que estava sendo escrito

    def quit(self):
        log.info("Encerrando")
        self.hotkey.unregister()
        self.capture_hotkey.unregister()
        self.tray.hide()
        self.instance.release()
        logging.shutdown()
        # Não espera requisições de rede pendentes: o processo sai na hora.
        os._exit(0)


def main():
    setup_logging()
    log.info("InputTranslator %s iniciando (PID %s)", VERSION, os.getpid())
    app = QApplication(sys.argv)
    app.setApplicationName("InputTranslator")
    app.setQuitOnLastWindowClosed(False)
    instance = SingleInstance()
    if not instance.acquire():
        log.info("Já havia uma instância aberta; ela foi chamada")
        return 0
    controller = InputTranslatorApp(app, instance)
    app.aboutToQuit.connect(controller.hotkey.unregister)
    code = app.exec()
    logging.shutdown()
    os._exit(code)


if __name__ == "__main__":
    sys.exit(main())
