"""Atalho global via RegisterHotKey.

Substitui o hook de teclado da lib `keyboard`: o Windows remove hooks lentos sem
avisar (o atalho "morria" até reiniciar) e um hook travado atrasa todo o teclado.
"""
import ctypes
import itertools
import logging
from ctypes import wintypes

from PyQt6.QtCore import QAbstractNativeEventFilter, QCoreApplication, QObject, pyqtSignal

from src.core.injector import TextInjector

log = logging.getLogger(__name__)

_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
_user32.RegisterHotKey.restype = wintypes.BOOL
_user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]

WM_HOTKEY = 0x0312
MOD_NOREPEAT = 0x4000
MODIFIERS = {"alt": 0x1, "ctrl": 0x2, "shift": 0x4, "win": 0x8}
_ALIASES = {"control": "ctrl", "windows": "win", "espaço": "space"}
_NAMED_KEYS = {
    "space": 0x20, "tab": 0x09, "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23,
    "page up": 0x21, "page down": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    **{f"f{i}": 0x6F + i for i in range(1, 25)},
}


class HotkeyError(ValueError):
    """Mensagem pronta para mostrar ao usuário."""


def parse_hotkey(text: str) -> tuple[int, int]:
    """'ctrl+alt+t' -> (modificadores, tecla virtual)."""
    mods, key = 0, None
    for part in text.lower().split("+"):
        part = part.strip()
        part = _ALIASES.get(part, part)
        if part in MODIFIERS:
            mods |= MODIFIERS[part]
        elif key is not None:
            raise HotkeyError("Use só uma tecla além de Ctrl, Alt, Shift ou Win.")
        elif part in _NAMED_KEYS:
            key = _NAMED_KEYS[part]
        elif len(part) == 1 and part.isascii() and part.isalnum():
            key = ord(part.upper())
        else:
            raise HotkeyError("Essa combinação não pode ser usada como atalho.")
    if key is None:
        raise HotkeyError("Falta uma tecla: por exemplo, Alt+T.")
    is_function_key = 0x70 <= key <= 0x87
    if not is_function_key and not mods & ~MODIFIERS["shift"]:
        raise HotkeyError("Inclua Ctrl, Alt ou Win no atalho.")
    return mods, key


def format_hotkey(text: str) -> str:
    return "+".join(p.strip().capitalize() for p in text.split("+"))


class _Filter(QAbstractNativeEventFilter):
    def __init__(self, callback):
        super().__init__()
        self._callback = callback

    def nativeEventFilter(self, _event_type, message):
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == WM_HOTKEY and self._callback(msg.wParam):
            return True, 0
        return False, 0


class HotkeyListener(QObject):
    triggered = pyqtSignal(object)  # HWND da janela em primeiro plano
    _ids = itertools.count(1)  # únicos entre todos os atalhos do app

    def __init__(self):
        super().__init__()
        self.current = None
        self._id = 0
        self._filter = _Filter(self._on_hotkey)
        QCoreApplication.instance().installNativeEventFilter(self._filter)

    def _on_hotkey(self, hotkey_id: int) -> bool:
        if hotkey_id != self._id:
            return False
        self.triggered.emit(TextInjector.get_paste_target())
        return True

    def register(self, text: str):
        """Troca o atalho. Se o novo falhar, o anterior continua valendo."""
        mods, key = parse_hotkey(text)
        if self.current and parse_hotkey(self.current) == (mods, key):
            return
        new_id = next(self._ids)
        if not _user32.RegisterHotKey(None, new_id, mods | MOD_NOREPEAT, key):
            log.warning("RegisterHotKey falhou para %s (erro %s)", text, ctypes.get_last_error())
            raise HotkeyError(f"{format_hotkey(text)} já está em uso por outro programa.")
        self.unregister()
        self._id, self.current = new_id, text
        log.info("Atalho registrado: %s", text)

    def unregister(self):
        if self.current:
            _user32.UnregisterHotKey(None, self._id)
            self.current = None
