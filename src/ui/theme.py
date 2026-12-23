"""Identidade visual: grafite-petróleo discreto e um único elemento forte, o balão
amarelo com a mensagem que será enviada."""
import ctypes

BASE = "#1f2a30"
FIELD = "#283640"
LINE = "#3d4f5a"
TEXT = "#f1f5f4"
MUTED = "#a9bac2"
BUBBLE = "#f4c84a"
BUBBLE_INK = "#2a2106"
DANGER = "#ff9d8a"

# Códigos comuns ao Segoe Fluent Icons (Windows 11) e ao MDL2 (Windows 10).
ICON_SWAP, ICON_SETTINGS, ICON_CLOSE, ICON_CAPTURE = "\ue8ab", "\ue713", "\ue8bb", "\ue7a8"
ICON_QSS = 'font-family: "Segoe Fluent Icons", "Segoe MDL2 Assets"; font-size: 14px;'


def set_property(widget, name: str, value):
    """Muda uma propriedade usada no QSS e reaplica o estilo."""
    if widget.property(name) != value:
        widget.setProperty(name, value)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


def round_corners(widget):
    """Cantos e sombra nativos do Windows 11; no 10, a chamada é ignorada."""
    preference = ctypes.c_int(2)
    try:
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(int(widget.winId())), 33, ctypes.byref(preference), 4)
    except OSError:
        pass


STYLESHEET = f"""
QWidget {{ font-family: "Segoe UI Variable Text", "Segoe UI"; font-size: 13px; color: {TEXT}; }}
QWidget#Overlay, QDialog, QMessageBox {{ background: {BASE}; }}
QWidget#Overlay {{ border: 1px solid {LINE}; }}
QLabel {{ background: transparent; }}
QLabel#Heading {{ font-size: 20px; font-weight: 600; }}
QLabel#Section {{ font-size: 14px; font-weight: 600; }}
QLabel#Hint, QLabel#Status {{ color: {MUTED}; font-size: 12px; }}
QLabel#Status[error="true"], QLabel#Hint[error="true"] {{ color: {DANGER}; }}

QComboBox {{
    background: transparent; border: 1px solid transparent; border-radius: 6px;
    padding: 5px 8px; font-size: 14px; font-weight: 600;
}}
QComboBox:hover {{ background: {FIELD}; }}
QComboBox:focus {{ border-color: {BUBBLE}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox::down-arrow {{ image: url(@ASSETS@/chevron.svg); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{
    background: {FIELD}; border: 1px solid {LINE}; padding: 4px; outline: none;
    selection-background-color: {LINE}; selection-color: {TEXT};
}}

QTextEdit#Input {{
    background: transparent; border: none; font-size: 18px;
    selection-background-color: {BUBBLE}; selection-color: {BUBBLE_INK};
}}
QTextEdit#Bubble {{
    background: {BUBBLE}; color: {BUBBLE_INK}; border: none;
    border-radius: 14px; border-bottom-right-radius: 3px;
    padding: 8px 12px; font-size: 17px;
    selection-background-color: {BUBBLE_INK}; selection-color: {BUBBLE};
}}
QTextEdit#Original {{ background: transparent; border: none; color: {MUTED}; font-size: 13px; }}
QTextEdit#Bubble[stale="true"] {{ background: #b49b52; }}

QPushButton {{
    background: {FIELD}; border: 1px solid {LINE}; border-radius: 6px; padding: 7px 14px;
}}
QPushButton:hover {{ background: {LINE}; }}
QPushButton:focus {{ border-color: {BUBBLE}; }}
QPushButton:disabled {{ color: #71838c; border-color: {FIELD}; }}
QPushButton#Primary {{ background: {TEXT}; color: {BASE}; border-color: {TEXT}; font-weight: 600; }}
QPushButton#Primary:hover {{ background: #ffffff; }}
QPushButton#Primary:focus {{
    border: 2px solid {BUBBLE}; background: {FIELD}; color: {TEXT}; padding: 6px 13px;
}}
QPushButton#Primary:disabled {{ background: {FIELD}; color: #71838c; border-color: {FIELD}; }}
QPushButton#Icon {{ background: transparent; border-color: transparent; padding: 0; color: {MUTED}; }}
QPushButton#Icon:hover {{ background: {FIELD}; color: {TEXT}; }}
QPushButton#Icon:focus {{ border-color: {BUBBLE}; }}
QPushButton#Key {{ font-size: 15px; font-weight: 600; padding: 9px 14px; }}
QPushButton#Key:checked {{ background: {BUBBLE}; color: {BUBBLE_INK}; border-color: {BUBBLE}; }}

QCheckBox {{
    spacing: 8px; background: transparent; border: 1px solid transparent; border-radius: 4px; padding: 3px;
}}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px; border: 1px solid {MUTED}; }}
QCheckBox::indicator:checked {{ background: {MUTED}; border: 1px solid {MUTED}; image: url(@ASSETS@/check.svg); }}
QCheckBox:focus {{ border-color: {BUBBLE}; }}
QSpinBox {{ background: {FIELD}; border: 1px solid {LINE}; border-radius: 6px; padding: 6px 8px; }}
QSpinBox:focus {{ border-color: {BUBBLE}; }}
QSpinBox::up-button, QSpinBox::down-button {{ width: 0; border: none; }}

QMenu {{ background: {FIELD}; border: 1px solid {LINE}; padding: 5px; }}
QMenu::item {{ padding: 7px 26px 7px 26px; border-radius: 4px; }}
QMenu::item:selected {{ background: {LINE}; }}
QMenu::separator {{ height: 1px; background: {LINE}; margin: 5px 8px; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 4px; min-height: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: none; border: none; height: 0;
}}
QToolTip {{ background: {FIELD}; color: {TEXT}; border: 1px solid {LINE}; padding: 4px; }}
"""


def stylesheet(assets_dir: str) -> str:
    return STYLESHEET.replace("@ASSETS@", assets_dir.replace("\\", "/"))
