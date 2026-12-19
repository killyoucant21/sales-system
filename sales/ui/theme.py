from PySide6.QtGui import QFont
from PySide6.QtWidgets import QPushButton, QLabel, QMessageBox

PRIMARY = "#312e81"
PRIMARY_L = "#4f46e5"
GREEN = "#166534"
RED = "#b91c1c"
BG = "#f3f4f8"

QSS = f"""
* {{ font-family: 'Segoe UI', 'Tahoma', 'DejaVu Sans'; font-size: 10.5pt; }}
QWidget {{ background: {BG}; color: #111827; }}
QDialog, QMainWindow {{ background: {BG}; }}
QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QSpinBox, QTextEdit, QPlainTextEdit {{
    background: white; border: 1px solid #cbd0dc; border-radius: 6px; padding: 5px 8px; min-height: 22px; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QTextEdit:focus {{ border: 1px solid {PRIMARY_L}; }}
QPushButton {{ background: white; border: 1px solid #cbd0dc; border-radius: 6px; padding: 6px 14px; }}
QPushButton:hover {{ background: #e8eaf6; }}
QPushButton#primary {{ background: {PRIMARY}; color: white; border: none; font-weight: bold; }}
QPushButton#primary:hover {{ background: {PRIMARY_L}; }}
QPushButton#green {{ background: {GREEN}; color: white; border: none; font-weight: bold; }}
QPushButton#excel {{ background: #f0fdf4; color: #166534; border: 1px solid #86efac; font-weight: bold; }}
QPushButton#excel:hover {{ background: #dcfce7; }}
QPushButton#danger {{ background: {RED}; color: white; border: none; }}
QTableView, QTableWidget {{ background: white; alternate-background-color: #f7f8fc; gridline-color: #e5e7eb;
    border: 1px solid #d9dce6; selection-background-color: #c7d2fe; selection-color: black; }}
QHeaderView::section {{ background: {PRIMARY}; color: white; padding: 6px; border: none; border-right: 1px solid #4338ca; font-weight: bold; }}
QGroupBox {{ background: white; border: 1px solid #d9dce6; border-radius: 8px; margin-top: 14px; padding: 10px; font-weight: bold; }}
QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top right; margin-right: 14px; padding: 0 6px; color: {PRIMARY}; background: {BG}; }}
QGroupBox QLabel {{ background: transparent; }}
QLabel#title {{ font-size: 16pt; font-weight: bold; color: {PRIMARY}; background: transparent; }}
QLabel#hint {{ color: #6b7280; background: transparent; }}
QFrame#side {{ background: {PRIMARY}; }}
QFrame#side QPushButton {{ background: transparent; color: #e0e7ff; border: none; text-align: right; padding: 11px 16px; border-radius: 0; font-size: 11pt; }}
QFrame#side QPushButton:hover {{ background: #3f3b9e; }}
QFrame#side QPushButton:checked {{ background: {PRIMARY_L}; color: white; font-weight: bold; }}
QFrame#side QLabel {{ background: transparent; color: #c7d2fe; }}
QFrame#card {{ background: white; border: 1px solid #d9dce6; border-radius: 10px; }}
QFrame#card QLabel {{ background: transparent; }}
QTabWidget::pane {{ border: 1px solid #d9dce6; background: white; }}
"""


def btn(text, kind="", slot=None):
    b = QPushButton(text)
    if kind: b.setObjectName(kind)
    if slot: b.clicked.connect(slot)
    return b


def title(text):
    l = QLabel(text); l.setObjectName("title"); return l


def hint(text):
    l = QLabel(text); l.setObjectName("hint"); l.setWordWrap(True); return l


def info(parent, text, ttl="تنبيه"):
    QMessageBox.information(parent, ttl, text)


def warn(parent, text, ttl="تنبيه"):
    QMessageBox.warning(parent, ttl, text)


def ask(parent, text, ttl="تأكيد") -> bool:
    m = QMessageBox(QMessageBox.Question, ttl, text, QMessageBox.Yes | QMessageBox.No, parent)
    m.button(QMessageBox.Yes).setText("نعم"); m.button(QMessageBox.No).setText("لا")
    return m.exec() == QMessageBox.Yes


def money(x) -> str:
    return f"{float(x or 0):,.2f}"
