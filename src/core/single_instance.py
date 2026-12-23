"""Garante uma única instância e recupera de uma instância travada.

Uma segunda abertura pede à primeira que mostre a barra. Se ela não responder
(processo congelado), é encerrada e a nova assume.
"""
import logging
import time

import win32api
import win32con
import win32event
import win32process
from PyQt6.QtCore import QLockFile, QObject, pyqtSignal
from PyQt6.QtNetwork import QLocalServer, QLocalSocket

from src.config import LOCAL_DIR

log = logging.getLogger(__name__)


class SingleInstance(QObject):
    activated = pyqtSignal()

    def __init__(self, name: str = "InputTranslator", folder=LOCAL_DIR, timeout_ms: int = 6000):
        super().__init__()
        folder.mkdir(parents=True, exist_ok=True)
        self._name = f"{name}-{win32api.GetUserName()}"
        self._timeout = timeout_ms
        self._lock = QLockFile(str(folder / f"{name}.lock"))
        self._lock.setStaleLockTime(0)
        self._server = None

    def acquire(self) -> bool:
        """True se esta instância deve continuar; False se outra já atendeu."""
        if not self._lock.tryLock(0):
            if self._lock.error() != QLockFile.LockError.LockFailedError:
                log.warning("Sem trava de instância única: %s", self._lock.error())
            elif self._ping():
                return False
            else:
                self._terminate_hung()
                if not self._lock.tryLock(3000):
                    log.error("A instância anterior não liberou a trava")
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._on_connection)
        if not self._server.listen(self._name):
            log.warning("Canal entre instâncias indisponível: %s", self._server.errorString())
        return True

    def release(self):
        if self._server:
            self._server.close()
        self._lock.unlock()

    def _ping(self) -> bool:
        # Insiste até o fim do prazo: a outra instância pode ainda estar abrindo.
        deadline = time.monotonic() + self._timeout / 1000
        while (left := int((deadline - time.monotonic()) * 1000)) > 0:
            socket = QLocalSocket()
            socket.connectToServer(self._name)
            # A resposta vem do event loop: um processo congelado aceita, mas não responde.
            if socket.waitForConnected(left) and socket.waitForReadyRead(left):
                return True
            time.sleep(0.1)
        return False

    def _on_connection(self):
        socket = self._server.nextPendingConnection()
        socket.disconnected.connect(socket.deleteLater)
        socket.write(b"ok")
        socket.flush()
        self.activated.emit()

    def _terminate_hung(self):
        # Só o dono real do arquivo de trava; o QLockFile já descarta PIDs reaproveitados.
        ok, pid, _host, app = self._lock.getLockInfo()
        if not ok or pid == win32api.GetCurrentProcessId():
            return
        log.warning("Instância anterior travada (PID %s, %s); encerrando", pid, app)
        try:
            handle = win32api.OpenProcess(win32con.PROCESS_TERMINATE | win32con.SYNCHRONIZE, False, pid)
            win32process.TerminateProcess(handle, 1)
            win32event.WaitForSingleObject(handle, 3000)
            handle.Close()
        except win32api.error as e:
            log.error("Não foi possível encerrar o PID %s: %s", pid, e)
