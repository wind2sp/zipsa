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
DANGER = "#B3261E"
DANGER_SOFT = "#F8E9E7"
WARN = "#8A5A00"
WARN_SOFT = "#F6EEDC"

FONT = '"Segoe UI Variable Text", "Segoe UI", "Malgun Gothic", "Yu Gothic UI", "Microsoft YaHei UI", sans-serif'

QSS = f"""
* {{ font-family: {FONT}; font-size: 13px; color: {INK}; }}
QMainWindow, QDialog, #page {{ background: {PAPER}; }}
QLabel#title {{ font-size: 20px; font-weight: 600; }}
QLabel#h2 {{ font-size: 15px; font-weight: 600; }}
QLabel#muted {{ color: {MUTED}; }}
QLabel#wordmark {{ font-size: 17px; font-weight: 700; color: {ACCENT}; }}
QFrame#line {{ background: {LINE}; max-height: 1px; min-height: 1px; border: none; }}
QFrame#topbar {{ background: {PAPER}; border-bottom: 1px solid {LINE}; }}
QFrame#bottombar {{ background: {PAPER}; border-top: 1px solid {LINE}; }}

QPushButton {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 6px; padding: 7px 14px; }}
QPushButton:hover {{ border-color: {MUTED}; }}
QPushButton:disabled {{ color: #A9ADA9; }}
QPushButton#primary {{ background: {ACCENT}; border-color: {ACCENT}; color: white; font-weight: 600; }}
QPushButton#primary:hover {{ background: {ACCENT_HOVER}; }}
QPushButton#primary:disabled {{ background: #9DB5A8; border-color: #9DB5A8; }}
QPushButton#flat {{ background: transparent; border: none; padding: 6px 10px; color: {INK2}; }}
QPushButton#flat:hover {{ color: {ACCENT}; }}
QPushButton#link {{ background: transparent; border: none; padding: 0; color: {ACCENT}; text-decoration: underline; }}

QLineEdit, QComboBox, QSpinBox {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 6px; padding: 6px 8px; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: {SURFACE}; selection-background-color: {ACCENT_SOFT}; selection-color: {INK}; }}

QTreeWidget, QListWidget, QPlainTextEdit {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 6px; }}
QTreeWidget::item {{ padding: 3px 0; }}
QTreeWidget::item:selected, QListWidget::item:selected {{ background: {ACCENT_SOFT}; color: {INK}; }}
QHeaderView::section {{ background: {PAPER}; border: none; border-bottom: 1px solid {LINE}; padding: 6px 8px; color: {MUTED}; }}

QProgressBar {{ background: #ECEAE3; border: none; border-radius: 3px; height: 6px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {ACCENT}; border-radius: 3px; }}

QRadioButton#preset {{ padding: 8px 10px; border: 1px solid {LINE}; border-radius: 6px; background: {SURFACE}; }}
QRadioButton#preset:checked {{ border-color: {ACCENT}; background: {ACCENT_SOFT}; }}
QCheckBox, QRadioButton {{ spacing: 8px; }}

QFrame#drop {{ background: {SURFACE}; border: 1px solid {LINE}; border-radius: 10px; }}
QFrame#drop[hover="true"] {{ border: 2px solid {ACCENT}; background: {ACCENT_SOFT}; }}
QFrame#safety_ok {{ background: {ACCENT_SOFT}; border-left: 3px solid {ACCENT}; }}
QFrame#safety_warn {{ background: {WARN_SOFT}; border-left: 3px solid {WARN}; }}
QFrame#safety_danger {{ background: {DANGER_SOFT}; border-left: 3px solid {DANGER}; }}
QMenu {{ background: {SURFACE}; border: 1px solid {LINE}; padding: 4px; }}
QMenu::item {{ padding: 6px 22px; }}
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
