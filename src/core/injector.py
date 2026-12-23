import logging
import os

import win32api
import win32con
import win32gui
import win32process
from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import QApplication

log = logging.getLogger(__name__)

# Barra de tarefas, bandeja e área de trabalho nunca são destino de uma mensagem.
_SHELL_CLASSES = {
    "Shell_TrayWnd", "Shell_SecondaryTrayWnd", "NotifyIconOverflowWindow",
    "TopLevelWindowForOverflowXamlIsland", "XamlExplorerHostIslandWindow", "Progman", "WorkerW",
}


class TextInjector:
    @staticmethod
    def get_foreground_window() -> int:
        try:
            return win32gui.GetForegroundWindow() or 0
        except win32gui.error:
            return 0

    @classmethod
    def get_paste_target(cls) -> int:
        """Janela em primeiro plano, se puder receber a mensagem; senão, 0."""
        hwnd = cls.get_foreground_window()
        try:
            if not hwnd or win32gui.GetClassName(hwnd) in _SHELL_CLASSES:
                return 0
            return 0 if win32process.GetWindowThreadProcessId(hwnd)[1] == os.getpid() else hwnd
        except win32gui.error:
            return 0

    @staticmethod
    def set_clipboard_text(text: str):
        QApplication.clipboard().setText(text)

    @staticmethod
    def focus(hwnd: int) -> bool:
        """Devolve o foco à janela de destino. Chame com a barra ainda visível:
        o Windows só permite trocar o foco a quem está em primeiro plano."""
        try:
            if not hwnd or not win32gui.IsWindow(hwnd):
                return False
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            win32gui.SetForegroundWindow(hwnd)
            return True
        except win32gui.error as e:
            log.warning("Não foi possível devolver o foco: %s", e)
            return False

    @classmethod
    def paste_into(cls, hwnd: int, auto_send: bool, delay_ms: int, on_done):
        """Cola (e envia) após `delay_ms`, sem bloquear a interface.

        As teclas só são simuladas se o destino estiver mesmo em primeiro plano;
        assim a mensagem nunca cai em outra janela. Chama on_done(sucesso).
        """
        def ready() -> bool:
            if cls.get_foreground_window() == hwnd:
                return True
            log.warning("A janela de destino perdeu o foco; colagem cancelada")
            on_done(False)
            return False

        def paste():
            if not ready():
                return
            try:
                for vk in (win32con.VK_MENU, win32con.VK_SHIFT, win32con.VK_LWIN, win32con.VK_RWIN):
                    if win32api.GetAsyncKeyState(vk) & 0x8000:
                        cls._key(vk, up=True)
                cls._key(win32con.VK_CONTROL)
                cls._key(ord("V"))
                cls._key(ord("V"), up=True)
                cls._key(win32con.VK_CONTROL, up=True)
            except win32api.error:
                log.exception("Falha ao colar")
                on_done(False)
                return
            if auto_send:
                QTimer.singleShot(90, send)
            else:
                on_done(True)

        def send():
            if ready():
                cls._key(win32con.VK_RETURN)
                cls._key(win32con.VK_RETURN, up=True)
                on_done(True)

        QTimer.singleShot(max(delay_ms, 60), paste)

    @staticmethod
    def _key(vk: int, up: bool = False):
        win32api.keybd_event(vk, win32api.MapVirtualKey(vk, 0), win32con.KEYEVENTF_KEYUP if up else 0, 0)
