import logging

from PyQt6.QtCore import QPoint, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QCursor, QGuiApplication, QKeyEvent
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QHBoxLayout, QLabel, QPushButton, QTextEdit, QVBoxLayout, QWidget,
)

from src.config import SUPPORTED_LANGUAGES, config
from src.core.injector import TextInjector
from src.core.translator import Translation, TranslationRunner, TranslatorService
from src.ui import theme

log = logging.getLogger(__name__)

DEBOUNCE_MS = 300


class AutoHeightEdit(QTextEdit):
    """Campo que cresce com o texto até um limite e depois rola."""

    def __init__(self, name: str, min_height: int, max_height: int, padding: int, parent=None):
        super().__init__(parent)
        self.setObjectName(name)
        self.setAcceptRichText(False)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._limits = min_height, max_height, padding
        self.document().documentLayout().documentSizeChanged.connect(self._fit)
        self.setFixedHeight(min_height)

    def _fit(self, *_):
        low, high, padding = self._limits
        wanted = int(self.document().size().height()) + padding
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAsNeeded if wanted > high else Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        height = min(max(wanted, low), high)
        if height != self.height():
            self.setFixedHeight(height)


class MessageInput(AutoHeightEdit):
    send_requested = pyqtSignal()

    def keyPressEvent(self, event: QKeyEvent):
        newline = Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not event.modifiers() & newline:
            event.accept()
            if not event.isAutoRepeat():
                self.send_requested.emit()
            return
        super().keyPressEvent(event)


class TranslatorOverlay(QWidget):
    open_settings_requested = pyqtSignal()
    paste_failed = pyqtSignal()
    capture_requested = pyqtSignal()

    def __init__(self, service: TranslatorService):
        super().__init__()
        self.target_hwnd = 0
        self._drag_from = None
        self._result = None       # Translation do pedido atual
        self._result_key = None   # (texto, origem, destino) a que o resultado pertence
        self._pending_key = None
        self._send_when_ready = False

        self.runner = TranslationRunner(service, self)
        self.runner.succeeded.connect(self._on_translated)
        self.runner.failed.connect(self._on_failed)
        self._debounce = QTimer(self, singleShot=True, interval=DEBOUNCE_MS)
        self._debounce.timeout.connect(self._translate)

        # Se a pessoa trocar de conversa com a barra aberta, o destino acompanha.
        self._tracker = QTimer(self, interval=150)
        self._tracker.timeout.connect(self._track_target)

        self.setObjectName("Overlay")
        self.setWindowTitle("InputTranslator")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setFixedWidth(config.get("window_width"))
        self._build()

    # ---- construção -------------------------------------------------------
    def _build(self):
        self.source_combo = self._combo("Idioma em que você escreve", True, config.get("source_lang"))
        self.target_combo = self._combo("Idioma da mensagem enviada", False, config.get("target_lang"))
        self.swap_btn = self._icon_button(theme.ICON_SWAP, "Inverter idiomas", self._swap_languages)
        capture_btn = self._icon_button(
            theme.ICON_CAPTURE, "Traduzir uma área da tela", self.capture_requested.emit)
        settings_btn = self._icon_button(
            theme.ICON_SETTINGS, "Configurações", self.open_settings_requested.emit)
        close_btn = self._icon_button(theme.ICON_CLOSE, "Fechar (Esc)", self.hide_overlay)

        header = QHBoxLayout()
        header.setSpacing(4)
        for w in (self.source_combo, self.swap_btn, self.target_combo):
            header.addWidget(w)
        header.addStretch()
        header.addWidget(capture_btn)
        header.addWidget(settings_btn)
        header.addWidget(close_btn)

        self.input = MessageInput("Input", 44, 190, 10, self)
        self.input.setPlaceholderText("Escreva sua mensagem")
        self.input.setAccessibleName("Mensagem a traduzir")
        self.input.setTabChangesFocus(True)
        self.input.textChanged.connect(self._on_text_changed)
        self.input.send_requested.connect(self.send)

        self.bubble = AutoHeightEdit("Bubble", 42, 210, 18, self)
        self.bubble.setReadOnly(True)
        self.bubble.setAccessibleName("Tradução")
        self.bubble.setFocusPolicy(Qt.FocusPolicy.ClickFocus)  # no teclado, use Copiar
        self.bubble.hide()

        self.status = QLabel(self)
        self.status.setObjectName("Status")
        self.retry_btn = QPushButton("Tentar de novo", self)
        self.retry_btn.setObjectName("Primary")
        self.retry_btn.clicked.connect(self._translate)
        self.auto_send = QCheckBox("Enviar após colar", self)
        self.auto_send.setChecked(config.get("auto_send"))
        self.auto_send.toggled.connect(self._on_auto_send)
        self.copy_btn = QPushButton("Copiar", self)
        self.copy_btn.clicked.connect(self._copy)
        self.send_btn = QPushButton(self)
        self.send_btn.setObjectName("Primary")
        self.send_btn.clicked.connect(self.send)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        footer.addWidget(self.status, 1)
        for w in (self.retry_btn, self.auto_send, self.copy_btn, self.send_btn):
            footer.addWidget(w)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 14)
        layout.setSpacing(10)
        layout.addLayout(header)
        layout.addWidget(self.input)
        layout.addWidget(self.bubble)
        layout.addLayout(footer)
        self._on_auto_send(self.auto_send.isChecked())
        self._reset_result()

    def _combo(self, name: str, with_auto: bool, value: str) -> QComboBox:
        combo = QComboBox(self)
        for code, label in SUPPORTED_LANGUAGES.items():
            if with_auto or code != "auto":
                combo.addItem(label, code)
        combo.setCurrentIndex(max(combo.findData(value), 0))
        combo.setAccessibleName(name)
        combo.setToolTip(name)
        combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        combo.currentIndexChanged.connect(self._on_language_changed)
        return combo

    def _icon_button(self, glyph: str, name: str, slot) -> QPushButton:
        button = QPushButton(glyph, self)
        button.setObjectName("Icon")
        # A família definida no QSS global venceria um setFont comum.
        button.setStyleSheet(theme.ICON_QSS)
        button.setFixedSize(32, 32)
        button.setToolTip(name)
        button.setAccessibleName(name)
        button.clicked.connect(lambda: slot())
        return button

    # ---- tradução ---------------------------------------------------------
    def _key(self):
        return (self.input.toPlainText().strip(),
                self.source_combo.currentData(), self.target_combo.currentData())

    def _on_language_changed(self):
        config.update({"source_lang": self.source_combo.currentData(),
                       "target_lang": self.target_combo.currentData()})
        self._on_text_changed()

    def _swap_languages(self):
        _, source, target = self._key()
        if source == "auto":
            detected = self._result.detected if self._result else None
            source = detected if detected in SUPPORTED_LANGUAGES and detected not in ("auto", target) \
                else ("pt" if target != "pt" else "en")
        # Troca os dois de uma vez, para gerar um único pedido.
        for combo, value in ((self.source_combo, target), (self.target_combo, source)):
            combo.blockSignals(True)
            combo.setCurrentIndex(combo.findData(value))
            combo.blockSignals(False)
        self._on_language_changed()

    def _cancel_queued_send(self):
        self._send_when_ready = False
        if self.isVisible():
            self._tracker.start()

    def _on_text_changed(self):
        self._cancel_queued_send()
        self.runner.cancel()
        self._pending_key = None
        self._show_retry(False)
        if not self._key()[0]:
            self._debounce.stop()
            self._reset_result()
            return
        self.send_btn.setEnabled(True)
        self.copy_btn.setEnabled(False)
        self._mark_stale(True)
        self._set_status("")
        self._fit_window()
        self._debounce.start()

    def _translate(self):
        self._debounce.stop()
        key = self._key()
        if not key[0] or key == self._pending_key:
            return
        self._pending_key = key
        self._show_retry(False)
        self._set_status("Traduzindo…")
        self.runner.request(*key)

    def _on_translated(self, result: Translation):
        self._result, self._result_key = result, self._pending_key
        self._pending_key = None
        self.bubble.setPlainText(result.text)
        self._mark_stale(False)
        self.bubble.show()
        self.copy_btn.setEnabled(True)
        note = {"Offline": "Traduzido sem internet", "": ""}.get(result.engine, f"Traduzido por {result.engine}")
        if self.source_combo.currentData() == "auto" and result.engine not in ("", "Offline"):
            language = SUPPORTED_LANGUAGES.get(result.detected)
            if language:
                note = f"{language} detectado"
        if result.guessed:
            # Origem suposta: exige um segundo Enter, depois de a pessoa conferir.
            self._cancel_queued_send()
            note = f"Sem internet, supondo {SUPPORTED_LANGUAGES.get(result.detected, result.detected)}. Confira."
        self._set_status(note)
        self._fit_window()
        if self._send_when_ready:
            self._deliver()

    def _on_failed(self):
        self._pending_key = None
        self._cancel_queued_send()
        self._set_status("Não foi possível traduzir. Nada foi enviado.", error=True)
        self.bubble.hide()
        self._show_retry(True)
        self._fit_window()

    def _reset_result(self):
        self._result = self._result_key = None
        self.bubble.hide()
        self.bubble.clear()
        self.copy_btn.setEnabled(False)
        self.send_btn.setEnabled(False)
        self._show_retry(False)
        self._set_status("")
        self._fit_window()

    def _show_retry(self, visible: bool):
        """No erro, tentar de novo é a única ação: enviar sem ver a tradução seria arriscado."""
        self.retry_btn.setVisible(visible)
        self.copy_btn.setVisible(not visible)
        self.send_btn.setVisible(not visible)
        self.auto_send.setVisible(not visible)

    def _mark_stale(self, stale: bool):
        theme.set_property(self.bubble, "stale", stale)

    def _set_status(self, text: str, error: bool = False):
        self.status.setText(text)
        theme.set_property(self.status, "error", error)

    # ---- ações ------------------------------------------------------------
    def _on_auto_send(self, checked: bool):
        config.set("auto_send", checked)
        self.send_btn.setText("Enviar" if checked else "Colar")

    def _copy(self):
        if self._result:
            TextInjector.set_clipboard_text(self._result.text)
            self._set_status("Copiado")

    def send(self):
        """Envia a tradução do texto atual; se ainda não chegou, espera por ela."""
        key = self._key()
        if not key[0]:
            return
        if self._result and self._result_key == key:
            self._deliver()
        else:
            self._send_when_ready = True
            self._tracker.stop()  # o destino é a janela do momento do Enter
            self._translate()
            self._set_status("Traduzindo… envia em seguida" if self.auto_send.isChecked()
                             else "Traduzindo… cola em seguida")

    def _deliver(self):
        self._send_when_ready = False
        text, hwnd = self._result.text, self.target_hwnd
        TextInjector.set_clipboard_text(text)
        focused = TextInjector.focus(hwnd)
        self.hide_overlay()
        if focused:
            TextInjector.paste_into(
                hwnd, self.auto_send.isChecked(), config.get("paste_delay_ms"),
                lambda ok: None if ok else self.paste_failed.emit())
        else:
            self.paste_failed.emit()

    # ---- janela -----------------------------------------------------------
    def show_overlay(self, hwnd: int = 0):
        self.target_hwnd = hwnd
        self.input.clear()
        self._reset_result()
        self.auto_send.setChecked(config.get("auto_send"))
        self.present()

    def present(self):
        """Mostra a barra preservando o texto, no monitor onde está o cursor."""
        screen = QGuiApplication.screenAt(QCursor.pos()) or QGuiApplication.primaryScreen()
        area = screen.availableGeometry()
        self.move(area.x() + (area.width() - self.width()) // 2, area.y() + area.height() // 4)
        self.show()
        self._tracker.start()
        self._fit_window()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()
        if self._key()[0] and self._result_key != self._key():
            self._debounce.start()  # a tradução foi cancelada ao esconder a barra

    def _track_target(self):
        self.target_hwnd = TextInjector.get_paste_target() or self.target_hwnd

    def hide_overlay(self):
        self._tracker.stop()
        self._debounce.stop()
        self._send_when_ready = False
        self.runner.cancel()
        self._pending_key = None
        self.hide()

    def _fit_window(self):
        self.layout().activate()
        self.resize(self.width(), self.sizeHint().height())

    def showEvent(self, event):
        super().showEvent(event)
        theme.round_corners(self)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        area = self.screen().availableGeometry()
        if self.isVisible() and self.geometry().bottom() > area.bottom():
            self.move(self.x(), max(area.top(), area.bottom() - self.height()))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.hide_overlay()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        event.ignore()  # Alt+F4 só esconde; sair é pela bandeja
        self.hide_overlay()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_from: QPoint | None = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self._drag_from is not None:
            self.move(event.globalPosition().toPoint() - self._drag_from)

    def mouseReleaseEvent(self, _event):
        self._drag_from = None
