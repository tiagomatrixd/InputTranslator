"""Seleção de uma área da tela e painel com o texto lido e traduzido."""
import logging
import threading

from PyQt6.QtCore import QObject, QRect, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from src.config import SUPPORTED_LANGUAGES, config
from src.core import ocr
from src.core.injector import TextInjector
from src.core.translator import Translation, TranslationRunner, TranslatorService
from src.ui import theme
from src.ui.overlay import AutoHeightEdit

log = logging.getLogger(__name__)
MIN_SIDE = 8


class _ScreenCover(QWidget):
    """Cobre um monitor com a imagem congelada dele, onde a pessoa arrasta a seleção."""
    selected = pyqtSignal(QImage, QRect)  # recorte e posição na tela
    cancelled = pyqtSignal()

    def __init__(self, screen):
        super().__init__()
        self._pixmap: QPixmap = screen.grabWindow(0)
        self._origin = None
        self._area = QRect()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.setGeometry(screen.geometry())

    def paintEvent(self, _event):
        p = QPainter(self)
        p.drawPixmap(self.rect(), self._pixmap)
        p.fillRect(self.rect(), QColor(20, 28, 32, 130))
        if self._area.isEmpty():
            p.setPen(QColor(theme.TEXT))
            font = p.font()
            font.setPixelSize(20)
            p.setFont(font)
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter,
                       "Arraste sobre o texto que quer traduzir\nEsc cancela")
        else:
            p.drawPixmap(self._area, self._pixmap, self._pixel_rect())
            p.setPen(QPen(QColor(theme.BUBBLE), 2))
            p.drawRect(self._area)

    def _pixel_rect(self) -> QRect:
        ratio = self._pixmap.width() / max(self.width(), 1)  # escala do monitor (125%, 150%…)
        a = self._area
        return QRect(round(a.x() * ratio), round(a.y() * ratio),
                     round(a.width() * ratio), round(a.height() * ratio))

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._origin = event.position().toPoint()
        else:
            self.cancelled.emit()

    def mouseMoveEvent(self, event):
        if self._origin is not None:
            self._area = QRect(self._origin, event.position().toPoint()).normalized() & self.rect()
            self.update()

    def mouseReleaseEvent(self, event):
        if self._origin is None or event.button() != Qt.MouseButton.LeftButton:
            return
        self._origin = None
        if min(self._area.width(), self._area.height()) < MIN_SIDE:
            self._area = QRect()  # clique sem arrastar: deixa tentar de novo
            self.update()
            return
        self.selected.emit(self._pixmap.copy(self._pixel_rect()).toImage(),
                           self._area.translated(self.pos()))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.cancelled.emit()


class ScreenSelector(QObject):
    selected = pyqtSignal(QImage, QRect)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._covers = []

    @property
    def active(self) -> bool:
        return bool(self._covers)

    def start(self):
        if self.active:
            return
        # Fotografa todos os monitores antes de cobrir o primeiro.
        self._covers = [_ScreenCover(s) for s in QGuiApplication.screens()]
        for cover in self._covers:
            cover.selected.connect(self._on_selected)
            cover.cancelled.connect(self.close)
            cover.show()
            cover.raise_()
        self._covers[0].activateWindow()
        self._covers[0].setFocus()

    def close(self):
        covers, self._covers = self._covers, []
        for cover in covers:
            cover.close()

    def _on_selected(self, image, area):
        self.close()
        self.selected.emit(image, area)


class ReadingPanel(QWidget):
    """Tradução em destaque, com o texto original abaixo para conferência."""
    capture_requested = pyqtSignal()
    _read = pyqtSignal(int, str, str)  # pedido, texto, erro

    def __init__(self, service: TranslatorService):
        super().__init__()
        self._request = 0
        self._text = ""
        self.runner = TranslationRunner(service, self)
        self.runner.succeeded.connect(self._on_translated)
        self.runner.failed.connect(lambda: self._fail("Não foi possível traduzir agora.", retry=True))
        self._read.connect(self._on_read)

        self.setObjectName("Overlay")
        self.setWindowTitle("Tradução da tela")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Tool)
        self.setFixedWidth(480)
        self._drag_from = None
        self._build()

    def _build(self):
        self.language = QComboBox(self)
        for code, label in SUPPORTED_LANGUAGES.items():
            if code != "auto":
                self.language.addItem(label, code)
        self.language.setCurrentIndex(max(self.language.findData(config.get("reading_lang")), 0))
        self.language.setAccessibleName("Traduzir para")
        self.language.setToolTip("Traduzir para")
        self.language.currentIndexChanged.connect(self._on_language)
        close = QPushButton(theme.ICON_CLOSE, self)
        close.setObjectName("Icon")
        close.setStyleSheet(theme.ICON_QSS)
        close.setFixedSize(32, 32)
        close.setToolTip("Fechar (Esc)")
        close.setAccessibleName("Fechar")
        close.clicked.connect(self.dismiss)
        header = QHBoxLayout()
        header.addWidget(self.language)
        header.addStretch()
        header.addWidget(close)

        self.bubble = AutoHeightEdit("Bubble", 42, 300, 18, self)
        self.bubble.setReadOnly(True)
        self.bubble.setAccessibleName("Tradução")
        self.original = AutoHeightEdit("Original", 24, 130, 4, self)
        self.original.setReadOnly(True)
        self.original.setAccessibleName("Texto lido da tela")
        for field in (self.bubble, self.original):
            field.setFocusPolicy(Qt.FocusPolicy.ClickFocus)

        self.status = QLabel(self)
        self.status.setObjectName("Status")
        self.status.setWordWrap(True)
        self.retry = QPushButton("Tentar de novo", self)
        self.retry.clicked.connect(self._translate)
        again = QPushButton("Nova captura", self)
        again.clicked.connect(self.capture_requested.emit)
        self.copy = QPushButton("Copiar", self)
        self.copy.setObjectName("Primary")
        self.copy.clicked.connect(self._copy)
        footer = QHBoxLayout()
        footer.setSpacing(8)
        footer.addWidget(self.status, 1)
        for button in (self.retry, again, self.copy):
            footer.addWidget(button)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 14)
        layout.setSpacing(10)
        layout.addLayout(header)
        layout.addWidget(self.bubble)
        layout.addWidget(self.original)
        layout.addLayout(footer)

    def read(self, image: QImage, area: QRect):
        self._request += 1
        self.runner.cancel()
        self._text = ""
        self.bubble.hide()
        self.original.hide()
        self._working("Lendo o texto…")
        self._place(area)
        self.show()
        self.raise_()
        self.activateWindow()
        threading.Thread(target=self._work, args=(self._request, image), daemon=True, name="ocr").start()

    def _work(self, request, image):
        text = error = ""
        try:
            text = ocr.read_text(image).strip()
            error = "" if text else "Nenhum texto encontrado nessa área."
        except ocr.OcrUnavailable as e:
            error = str(e)
        except Exception:
            log.exception("Falha na leitura da imagem")
            error = "Não foi possível ler essa área."
        self._read.emit(request, text, error)

    def _on_read(self, request, text, error):
        if request != self._request or not self.isVisible():
            return
        if error:
            self._fail(error)
            return
        self._text = text
        self.original.setPlainText(text)
        self.original.show()
        self._translate()

    def _translate(self):
        self._working("Traduzindo…")
        self.runner.request(self._text, "auto", self.language.currentData())

    def _on_translated(self, result: Translation):
        self.bubble.setPlainText(result.text)
        self.bubble.show()
        self.copy.setEnabled(True)
        language = SUPPORTED_LANGUAGES.get(result.detected, "")
        if result.guessed:
            language = f"Sem internet, supondo {language}"
        elif language:
            language += " detectado"
        self._set_status(language)
        self._fit()

    def _on_language(self):
        config.set("reading_lang", self.language.currentData())
        if self._text:
            self._translate()

    def _working(self, text):
        self.retry.hide()
        self.copy.setEnabled(False)
        self._set_status(text)
        self._fit()

    def _fail(self, text, retry=False):
        self.bubble.hide()
        self.retry.setVisible(retry)
        self._set_status(text, error=True)
        self._fit()

    def _set_status(self, text, error=False):
        self.status.setText(text)
        theme.set_property(self.status, "error", error)

    def _copy(self):
        TextInjector.set_clipboard_text(self.bubble.toPlainText())
        self._set_status("Copiado")

    def _place(self, area: QRect):
        """Logo abaixo da seleção; se não couber, acima."""
        screen = QGuiApplication.screenAt(area.center()) or QGuiApplication.primaryScreen()
        self._bounds = screen.availableGeometry()
        self._area = area
        self._fit()

    def _fit(self):
        self.layout().activate()
        self.resize(self.width(), self.sizeHint().height())
        if self._drag_from is None and getattr(self, "_area", None) is not None:
            b, a = self._bounds, self._area
            y = a.bottom() + 10
            if y + self.height() > b.bottom():
                y = a.top() - 10 - self.height()
            y = min(max(y, b.top()), max(b.bottom() - self.height(), b.top()))
            x = min(max(a.left(), b.left()), b.right() - self.width())
            self.move(x, y)

    def dismiss(self):
        self._request += 1
        self.runner.cancel()
        self.hide()

    def showEvent(self, event):
        super().showEvent(event)
        theme.round_corners(self)

    def closeEvent(self, event):
        event.ignore()
        self.dismiss()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.dismiss()
        else:
            super().keyPressEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_from = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self._drag_from is not None:
            self.move(event.globalPosition().toPoint() - self._drag_from)
            self._area = None  # a pessoa escolheu o lugar: não reposicionar mais

    def mouseReleaseEvent(self, _event):
        self._drag_from = None


class ScreenTranslator(QObject):
    """Une seleção, leitura e tradução."""

    def __init__(self, service: TranslatorService, parent=None):
        super().__init__(parent)
        self.selector = ScreenSelector(self)
        self.panel = ReadingPanel(service)
        self.selector.selected.connect(self.panel.read)
        self.panel.capture_requested.connect(self.start)

    def start(self):
        self.panel.dismiss()
        # Tempo para as janelas do app sumirem antes da foto.
        QTimer.singleShot(180, self.selector.start)
