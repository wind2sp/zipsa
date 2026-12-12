"""화면 모양: 종이색 바탕, 먹색 글자, 강조색 하나(집사 녹색), 가는 선. 그라데이션·그림자·글로우 없음."""
from __future__ import annotations

PAPER = "#FAF8F2"
SURFACE = "#FFFFFF"
INK = "#1F2421"
INK2 = "#4A4F4B"
MUTED = "#6C716D"
LINE = "#E2E0D8"
ACCENT = "#2F6B4F"
ACCENT_HOVER = "#3A7D5E"
ACCENT_SOFT = "#E7EFE9"
HOVER = "#EFECE4"          # 마우스를 올렸을 때 바탕(글자색은 그대로)
PRESSED = "#E6E2D8"
LINE_SUBTLE = "#ECE9E1"
FOOTER = "#F3F1EA"         # 대화상자 아래 버튼 띠
DANGER = "#B3261E"
DANGER_SOFT = "#F8E9E7"
WARN = "#8A5A00"
WARN_SOFT = "#F6EEDC"

FONT = '"Pretendard", "Segoe UI Variable Text", "Segoe UI", "Malgun Gothic", "Yu Gothic UI", "Microsoft YaHei UI", sans-serif'

QSS = f"""
* {{ font-family: {FONT}; font-size: 13px; color: {INK}; }}
QMainWindow, QDialog, #page {{ background: {PAPER}; }}
QLabel#title {{ font-size: 20px; font-weight: 600; }}
QLabel#h2 {{ font-size: 15px; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#wordmark {{ font-size: 15px; font-weight: 700; color: {INK}; }}
QLabel#wordmark_en {{ font-size: 12px; color: {MUTED}; }}
QLabel#section {{ font-size: 11px; font-weight: 600; color: {MUTED}; }}
QLabel#hero {{ font-size: 22px; font-weight: 600; }}
QLabel#feat_t {{ font-size: 13px; font-weight: 600; }}
QLabel#feat_d {{ font-size: 12px; color: {MUTED}; }}
QFrame#vline {{ background: {LINE}; min-width: 1px; max-width: 1px; border: none; }}
QFrame#brand {{ border-radius: 6px; }}
QFrame#brand:hover {{ background: {HOVER}; }}
QFrame#line {{ background: {LINE}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#topbar {{ background: {PAPER}; border-bottom: 1px solid {LINE}; }}
QFrame#bottombar {{ background: {PAPER}; border-top: 1px solid {LINE}; }}

QPushButton {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 6px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {MUTED}; }}
QPushButton:disabled {{ color: #A9ADA9; }}
QPushButton#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: white; font-weight: 600; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: #9DB5A8; border-color: #9DB5A8; }}
QPushButton#flat {{ background: transparent; border: none; border-radius: 6px; padding: 6px 10px; color: {INK2}; }}
QPushButton#flat:hover {{ background: {HOVER}; color: {INK}; }}
QPushButton#flat:pressed {{ background: {PRESSED}; }}
QPushButton:pressed {{ background: {PRESSED}; }}
QPushButton#link {{ background: transparent; border: none; padding: 0; color: {ACCENT}; text-decoration: underline; }}

QLineEdit, QComboBox, QSpinBox {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 6px; padding: 6px 8px; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; selection-background-color: {ACCENT_SOFT}; selection-color: {INK}; }}

QTreeWidget, QListWidget, QPlainTextEdit {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 6px; }}
QTreeWidget#files {{ border: none; border-top: 1px solid {LINE}; border-radius: 0; outline: 0; }}
QTreeWidget::item {{ padding: 4px 0; border: none; }}
QTreeWidget#files::item {{ padding: 5px 12px 5px 0; }}
QTreeWidget::item:hover, QListWidget::item:hover {{ background: {HOVER}; }}
QTreeWidget::item:selected, QListWidget::item:selected {{ background: {ACCENT_SOFT}; color: {INK}; }}
QListWidget#recent {{ border: none; border-top: 1px solid {LINE_SUBTLE}; background: transparent; outline: 0; }}
QListWidget#recent::item {{ border-bottom: 1px solid {LINE_SUBTLE}; }}
QHeaderView::section {{ background: {SURFACE}; border: none; border-bottom: 1px solid {LINE}; padding: 6px 10px;
                       color: {MUTED}; font-size: 12px; }}
QScrollBar:vertical {{ background: transparent; width: 9px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #D3D0C6; border-radius: 3px; min-height: 28px; }}
QScrollBar::handle:vertical:hover {{ background: #B9B6AC; }}
QScrollBar:horizontal {{ background: transparent; height: 9px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #D3D0C6; border-radius: 3px; min-width: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QSplitter::handle {{ background: {LINE}; }}
QSplitter::handle:horizontal {{ width: 1px; }}

QProgressBar {{ background: #ECEAE3; border: none; border-radius: 3px; height: 6px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}

QRadioButton#preset {{ padding: 8px 10px; border: 1px solid transparent; border-radius: 6px; background: transparent; }}
QRadioButton#preset:hover {{ background: {HOVER}; }}
QRadioButton#preset:checked {{ background: {ACCENT_SOFT}; border-color: {ACCENT_SOFT}; }}
QRadioButton::indicator {{ width: 14px; height: 14px; border-radius: 8px; border: 1px solid #A9ADA6; background: {SURFACE}; }}
QRadioButton::indicator:hover {{ border-color: {ACCENT}; }}
QRadioButton::indicator:checked {{ border: 4px solid {ACCENT}; background: {SURFACE}; width: 8px; height: 8px; }}
QCheckBox, QRadioButton {{ spacing: 8px; }}

QFrame#drop {{ background: {SURFACE}; border: 1px dashed #CFCBBF; border-radius: 8px; }}
QFrame#drop:hover {{ background: #FCFBF7; border-color: #B9B6AC; }}
QFrame#drop[hover="true"] {{ border: 2px solid {ACCENT}; background: {ACCENT_SOFT}; }}
QFrame#footer {{ background: {FOOTER}; border-top: 1px solid {LINE}; }}
QFrame#safety_ok {{ background: {ACCENT_SOFT}; border-left: 3px solid {ACCENT}; }}
QFrame#safety_warn {{ background: {WARN_SOFT}; border-left: 3px solid {WARN}; }}
QFrame#safety_danger {{ background: {DANGER_SOFT}; border-left: 3px solid {DANGER}; }}
QMenu {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 8px; padding: 4px; }}
QMenu::item {{ padding: 6px 22px; border-radius: 5px; }}
QMenu::separator {{ height: 1px; background: {LINE_SUBTLE}; margin: 4px 8px; }}
QMenu::item:selected {{ background: {ACCENT_SOFT}; color: {INK}; }}
QToolTip {{ background: {INK}; color: white; border: none; padding: 5px 8px; }}
"""


def apply(qapp):
    """스타일시트 + 팔레트(체크 상자·선택 색도 집사 녹색 하나로)."""
    from PySide6.QtGui import QColor, QPalette
    pal = qapp.palette()
    for role in (QPalette.Highlight, QPalette.Accent):
        pal.setColor(role, QColor(ACCENT))
    pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.Window, QColor(PAPER))
    pal.setColor(QPalette.Base, QColor(SURFACE))
    pal.setColor(QPalette.Text, QColor(INK))
    pal.setColor(QPalette.WindowText, QColor(INK))
    pal.setColor(QPalette.ButtonText, QColor(INK))
    qapp.setPalette(pal)
    qapp.setStyleSheet(QSS)
    _install_titlebar_filter(qapp)


def _install_titlebar_filter(qapp):
    """Windows 11: 창 제목 표시줄을 종이색·먹색 글자로 (창 내용과 이어져 보이게). 다른 OS·Windows 10은 그대로."""
    import sys
    if sys.platform != "win32":
        return
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QWidget

    def rgb(hexs):
        r, g, b = int(hexs[1:3], 16), int(hexs[3:5], 16), int(hexs[5:7], 16)
        return r | (g << 8) | (b << 16)                  # COLORREF

    class _F(QObject):
        def eventFilter(self, obj, ev):
            if ev.type() != QEvent.Show or not isinstance(obj, QWidget):
                return False
            if obj.isWindow() and not obj.property("_zipsa_tb"):
                obj.setProperty("_zipsa_tb", True)
                try:
                    import ctypes
                    hwnd = ctypes.c_void_p(int(obj.winId()))
                    dwm = ctypes.windll.dwmapi
                    for attr, val in ((35, rgb(PAPER)), (36, rgb(INK)), (34, rgb(LINE))):  # 캡션·글자·테두리 색
                        v = ctypes.c_uint(val)
                        dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), ctypes.sizeof(v))
                except Exception:
                    pass
            return False
    qapp._zipsa_tb_filter = _F(qapp)
    qapp.installEventFilter(qapp._zipsa_tb_filter)
