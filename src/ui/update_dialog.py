import logging

import pywintypes
from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from src.core import updater
from src.core.updater import Release, Updater
from src.ui.theme import set_property
from src.version import VERSION

log = logging.getLogger(__name__)


class UpdateDialog(QDialog):
    def __init__(self, service: Updater, parent=None):
        super().__init__(parent)
        self._updater = service
        self._release = None
        self.setWindowTitle("Atualização do InputTranslator")
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint)
        self.setFixedWidth(420)

        self.heading = QLabel(self)
        self.heading.setObjectName("Section")
        self.message = QLabel(self)
        self.message.setObjectName("Hint")
        self.message.setWordWrap(True)
        self.news = QPushButton("Ver novidades", self)
        self.news.setAutoDefault(False)
        self.news.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(self._release.page)))
        self.later = QPushButton("Depois", self)
        self.later.setAutoDefault(False)
        self.later.clicked.connect(self.reject)
        self.action = QPushButton(self)
        self.action.setObjectName("Primary")
        self.action.setDefault(True)
        self.action.clicked.connect(self._start)

        buttons = QHBoxLayout()
        buttons.addWidget(self.news)
        buttons.addStretch()
        buttons.addWidget(self.later)
        buttons.addWidget(self.action)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(8)
        layout.addWidget(self.heading)
        layout.addWidget(self.message)
        layout.addSpacing(14)
        layout.addLayout(buttons)

        service.progress.connect(lambda pct: self._say(f"Baixando… {pct}%"))
        service.ready.connect(self._install)
        service.download_failed.connect(self._failed)
        service.cancelled.connect(self._offer)

    def offer(self, release: Release):
        self._release = release
        if not self._updater.downloading:
            self._offer()
        self.show()
        self.raise_()
        self.activateWindow()

    def _offer(self):
        self.heading.setText(f"Versão {self._release.version} disponível")
        size = self._release.size // 1_000_000
        self._say(f"Você usa a {VERSION}. O app baixa {size} MB, fecha e abre de novo já atualizado. "
                  "O Windows vai pedir sua permissão." if updater.can_install()
                  else f"Você usa a {VERSION}, executada pelo código-fonte.")
        self.action.setText("Atualizar agora" if updater.can_install() else "Abrir página")
        self.action.setEnabled(True)
        self.later.setText("Depois")

    def _say(self, text: str, error: bool = False):
        self.message.setText(text)
        set_property(self.message, "error", error)

    def _start(self):
        if not updater.can_install():
            QDesktopServices.openUrl(QUrl(self._release.page))
            self.accept()
            return
        self.action.setEnabled(False)
        self.later.setText("Cancelar")
        self._say("Baixando…")
        self._updater.download(self._release)

    def _install(self, path):
        # A pessoa pode ter cancelado no último instante.
        if not self.isVisible():
            return
        self._say("Abrindo o instalador…")
        try:
            updater.install(path, self._release.sha256)
        except updater.UpdateError as e:
            self._failed(str(e))
            return
        except (OSError, pywintypes.error):
            log.exception("Não foi possível abrir o instalador")
            self._failed("Não foi possível abrir o instalador.")
            return
        # Se a permissão for negada, o app continua aberto e dá para tentar de novo.
        self.action.setText("Tentar de novo")
        self.action.setEnabled(True)
        self.later.setText("Fechar")

    def _failed(self, text: str):
        self._offer()
        self._say(text, error=True)
        self.action.setText("Tentar de novo")

    def reject(self):
        self._updater.cancel()
        super().reject()
