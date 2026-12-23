"""Registro de erros. O conteúdo das mensagens traduzidas nunca é gravado."""
import faulthandler
import logging
import sys
import threading
from logging.handlers import RotatingFileHandler

from PyQt6.QtCore import QtMsgType, qInstallMessageHandler

from src.config import APP_DIR

LOG_DIR = APP_DIR / "logs"
LOG_FILE = LOG_DIR / "app.log"
CRASH_FILE = LOG_DIR / "crash.log"

_crash_stream = None  # o faulthandler exige que o arquivo continue aberto


def setup_logging():
    global _crash_stream
    handlers = []
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        handlers.append(RotatingFileHandler(LOG_FILE, maxBytes=512_000, backupCount=3, encoding="utf-8"))
        _crash_stream = open(CRASH_FILE, "a", encoding="utf-8")
        faulthandler.enable(_crash_stream)
    except OSError:
        pass  # sem disco ou permissão: o app funciona sem log
    if sys.stderr:
        handlers.append(logging.StreamHandler())
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(threadName)s] %(name)s: %(message)s",
        handlers=handlers or [logging.NullHandler()],
    )
    # Em INFO/DEBUG estas bibliotecas podem registrar URLs com o texto do usuário.
    for name in ("urllib3", "requests", "niquests", "httpx", "translators"):
        logging.getLogger(name).setLevel(logging.ERROR)

    # Sem excepthook, o PyQt6 aborta o processo em qualquer exceção dentro de um slot.
    sys.excepthook = lambda t, v, tb: logging.critical("Exceção não tratada", exc_info=(t, v, tb))
    threading.excepthook = lambda a: logging.critical(
        "Exceção não tratada em thread", exc_info=(a.exc_type, a.exc_value, a.exc_traceback)
    )
    qInstallMessageHandler(_qt_message)


def _qt_message(kind, _context, message):
    level = {
        QtMsgType.QtDebugMsg: logging.DEBUG,
        QtMsgType.QtInfoMsg: logging.INFO,
        QtMsgType.QtWarningMsg: logging.WARNING,
    }.get(kind, logging.CRITICAL)
    logging.getLogger("qt").log(level, message)
