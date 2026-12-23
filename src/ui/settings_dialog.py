import logging
import threading

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QCheckBox, QDialog, QHBoxLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout,
)

from src.config import SUPPORTED_LANGUAGES, config
from src.core import startup
from src.core.hotkey import HotkeyError, format_hotkey, parse_hotkey
from src.core.offline import DownloadCancelled, OfflineEngine, OfflineUnavailable
from src.core.offline_models import MODELS
from src.ui.theme import set_property
from src.version import VERSION

log = logging.getLogger(__name__)

_MODIFIER_KEYS = (Qt.Key.Key_Control, Qt.Key.Key_Alt, Qt.Key.Key_Shift, Qt.Key.Key_Meta, Qt.Key.Key_AltGr)
_QT_KEYS = {
    Qt.Key.Key_Space: "space", Qt.Key.Key_Insert: "insert", Qt.Key.Key_Delete: "delete",
    Qt.Key.Key_Home: "home", Qt.Key.Key_End: "end", Qt.Key.Key_PageUp: "page up",
    Qt.Key.Key_PageDown: "page down", Qt.Key.Key_Up: "up", Qt.Key.Key_Down: "down",
    Qt.Key.Key_Left: "left", Qt.Key.Key_Right: "right",
}


class HotkeyButton(QPushButton):
    """Clique e pressione a combinação desejada."""
    captured = pyqtSignal(str)
    rejected = pyqtSignal(str)

    def __init__(self, name: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Key")
        self.setCheckable(True)
        self.setAccessibleName(name)
        self.setAutoDefault(False)
        self.toggled.connect(self._refresh)
        self.value = ""

    def set_value(self, value: str):
        self.value = value
        self.setChecked(False)
        self._refresh()

    def _refresh(self, *_):
        self.setText("Pressione as teclas…" if self.isChecked() else format_hotkey(self.value))

    def focusOutEvent(self, event):
        self.setChecked(False)
        super().focusOutEvent(event)

    def keyPressEvent(self, event):
        if not self.isChecked():
            return super().keyPressEvent(event)
        key = event.key()
        if key in _MODIFIER_KEYS:
            return
        if key == Qt.Key.Key_Escape:
            return self.setChecked(False)
        mods, names = event.modifiers(), []
        for flag, name in ((Qt.KeyboardModifier.ControlModifier, "ctrl"), (Qt.KeyboardModifier.AltModifier, "alt"),
                           (Qt.KeyboardModifier.ShiftModifier, "shift"), (Qt.KeyboardModifier.MetaModifier, "win")):
            if mods & flag:
                names.append(name)
        vk = event.nativeVirtualKey()
        if key in _QT_KEYS:
            names.append(_QT_KEYS[key])
        elif 0x70 <= vk <= 0x87:
            names.append(f"f{vk - 0x6F}")
        elif 0x30 <= vk <= 0x39 or 0x41 <= vk <= 0x5A:
            names.append(chr(vk).lower())  # pela tecla física: Shift+1 é "1", não "!"
        else:
            names.append("?")
        combo = "+".join(names)
        try:
            parse_hotkey(combo)
        except HotkeyError as e:
            self.rejected.emit(str(e))
            return
        self.set_value(combo)
        self.captured.emit(combo)


class SettingsDialog(QDialog):
    _progress = pyqtSignal(int)
    _finished = pyqtSignal(str)  # mensagem de erro, ou vazio

    def __init__(self, apply_hotkeys, offline: OfflineEngine, parent=None):
        """apply_hotkeys(barra, captura) registra os atalhos ou lança HotkeyError."""
        super().__init__(parent)
        self._apply_hotkeys = apply_hotkeys
        self._offline = offline
        self._cancel = None
        self._error = ""
        self.setWindowTitle("Configurações do InputTranslator")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setFixedWidth(460)
        self._build()
        self._progress.connect(lambda pct: self.offline_hint.setText(f"Baixando… {pct}%"))
        self._finished.connect(self._on_download_finished)

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(8)

        layout.addWidget(self._label("Atalhos", "Section"))
        self.hotkey = HotkeyButton("Atalho para escrever e enviar", self)
        self.capture_hotkey = HotkeyButton("Atalho para traduzir uma área da tela", self)
        for button in (self.hotkey, self.capture_hotkey):
            button.setFixedWidth(180)
            button.captured.connect(lambda _: self._hotkey_message())
            button.rejected.connect(self._hotkey_message)
            row = QHBoxLayout()
            row.addWidget(QLabel(button.accessibleName().removeprefix("Atalho para ").capitalize(), self))
            row.addStretch()
            row.addWidget(button)
            layout.addLayout(row)
        self.hotkey_hint = self._label("", "Hint")
        layout.addWidget(self.hotkey_hint)
        layout.addSpacing(14)

        layout.addWidget(self._label("Envio", "Section"))
        self.auto_send = QCheckBox("Enviar a mensagem logo após colar", self)
        layout.addWidget(self.auto_send)
        self.delay = QSpinBox(self)
        self.delay.setRange(30, 1000)
        self.delay.setSingleStep(10)
        self.delay.setSuffix(" ms")
        self.delay.setFixedWidth(90)
        self.delay.setAccessibleName("Espera antes de colar")
        row = QHBoxLayout()
        row.addWidget(QLabel("Espera antes de colar", self))
        row.addStretch()
        row.addWidget(self.delay)
        layout.addLayout(row)
        layout.addWidget(self._label("Aumente se o texto não aparecer em programas mais lentos.", "Hint"))
        layout.addSpacing(14)

        layout.addWidget(self._label("Tradução sem internet", "Section"))
        self.offline_hint = self._label("", "Hint")
        layout.addWidget(self.offline_hint)
        self.offline_btn = QPushButton(self)
        self.offline_btn.setAutoDefault(False)
        self.offline_btn.clicked.connect(self._toggle_download)
        layout.addWidget(self.offline_btn, alignment=Qt.AlignmentFlag.AlignLeft)
        layout.addSpacing(14)

        layout.addWidget(self._label("Sistema", "Section"))
        self.startup = QCheckBox("Abrir junto com o Windows", self)
        layout.addWidget(self.startup)
        self.updates = QCheckBox("Avisar quando houver uma versão nova", self)
        layout.addWidget(self.updates)
        layout.addWidget(self._label(f"Versão instalada: {VERSION}", "Hint"))
        layout.addSpacing(18)

        cancel = QPushButton("Cancelar", self)
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        save = QPushButton("Salvar", self)
        save.setObjectName("Primary")
        save.setDefault(True)
        save.clicked.connect(self._save)
        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(cancel)
        buttons.addWidget(save)
        layout.addLayout(buttons)

    def _label(self, text, name):
        label = QLabel(text, self)
        label.setObjectName(name)
        label.setWordWrap(True)
        return label

    def showEvent(self, event):
        super().showEvent(event)
        self.hotkey.set_value(config.get("hotkey"))
        self.capture_hotkey.set_value(config.get("capture_hotkey"))
        self._hotkey_message()
        self.auto_send.setChecked(config.get("auto_send"))
        self.delay.setValue(config.get("paste_delay_ms"))
        self.startup.setChecked(startup.is_enabled())
        self.updates.setChecked(config.get("check_updates"))
        if not self._cancel:
            self._refresh_offline()

    def _hotkey_message(self, error: str = ""):
        self._set_hint(self.hotkey_hint, error or "Clique em um atalho e pressione a nova combinação.", bool(error))

    @staticmethod
    def _set_hint(label, text: str, error: bool = False):
        label.setText(text)
        set_property(label, "error", error)

    # ---- pacote offline ---------------------------------------------------
    def _pair(self):
        source, target = config.get("source_lang"), config.get("target_lang")
        if source == "auto":
            source = "pt" if target != "pt" else "en"
        return source, target

    def _missing(self):
        """Pares que faltam nos dois sentidos, para o botão de inverter também funcionar."""
        a, b = self._pair()
        return set(self._offline.missing(a, b)) | set(self._offline.missing(b, a))

    def _refresh_offline(self):
        a, b = (SUPPORTED_LANGUAGES[c] for c in self._pair())
        pair = self._pair()
        if not (self._offline.is_supported(*pair) and self._offline.is_supported(*pair[::-1])):
            self.offline_btn.hide()
            self._set_hint(self.offline_hint, f"Ainda não há pacote para {a} e {b}.")
            return
        missing = self._missing()
        self.offline_btn.setVisible(bool(missing))
        self.offline_btn.setText(f"Baixar pacote ({sum(MODELS[p][2] for p in missing) // 1_000_000} MB)")
        self._set_hint(
            self.offline_hint,
            f"{a} e {b}: usado quando os serviços online falham." if missing
            else f"{a} e {b}: instalado. Entra em ação quando os serviços online falham.")

    def _toggle_download(self):
        if self._cancel:
            self._cancel.set()
            return
        self._cancel = threading.Event()
        self.offline_btn.setText("Cancelar download")
        self._set_hint(self.offline_hint, "Baixando…")
        threading.Thread(target=self._download, args=(self._pair(), self._cancel), daemon=True,
                         name="download").start()

    def _download(self, pair, cancel):
        error = ""
        try:
            a, b = pair
            self._offline.install(a, b, lambda p: self._progress.emit(p // 2), cancel.is_set)
            self._offline.install(b, a, lambda p: self._progress.emit(50 + p // 2), cancel.is_set)
        except DownloadCancelled:
            pass
        except OfflineUnavailable as e:
            error = str(e)
        except Exception:
            log.exception("Falha ao baixar o pacote offline")
            error = "O download falhou. Verifique a internet e tente de novo."
        self._finished.emit(error)

    def _on_download_finished(self, error: str):
        self._cancel = None
        self._refresh_offline()
        if error:
            self._set_hint(self.offline_hint, error, error=True)

    # ---- salvar -----------------------------------------------------------
    def _save(self):
        try:
            self._apply_hotkeys(self.hotkey.value, self.capture_hotkey.value)
        except HotkeyError as e:
            self._hotkey_message(str(e))
            return
        if self.startup.isChecked() != startup.is_enabled():
            startup.set_enabled(self.startup.isChecked())
        config.update({
            "hotkey": self.hotkey.value,
            "capture_hotkey": self.capture_hotkey.value,
            "auto_send": self.auto_send.isChecked(),
            "paste_delay_ms": self.delay.value(),
            "start_with_windows": startup.is_enabled(),
            "check_updates": self.updates.isChecked(),
        })
        self.accept()
