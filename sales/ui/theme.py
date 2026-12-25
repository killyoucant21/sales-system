from PySide6.QtCore import Qt
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QPushButton, QLabel, QMessageBox

# ============================================================
#  هوية «سيراميكا فينيسيا» — Garnet (عنابي زي شعار الـ V، خاص بالشركة)
# ============================================================
PRIMARY = "#7A1026"        # عنابي — اللون الأساسي للأزرار والأكسنت
PRIMARY_L = "#5C0A1C"
NAVY = "#3A0A18"           # سايدبار عنابي غامق
NAVY_2 = "#5C1226"
GOLD = "#D4A017"           # ذهبي للأكسنت والتمييز
GREEN = "#059669"
RED = "#DC2626"
AMBER = "#D97706"
BG = "#F7F5FB"             # خلفية فاتحة مائلة للّافندر (دافية مش رمادي بارد)
BORDER = "#E6E2F0"
MUTED = "#6B6684"

def _check_svg():
    """صورة علامة الصح لمربعات التعليم (بتتكتب مرة واحدة في فولدر مؤقت)"""
    import os, tempfile
    p = os.path.join(tempfile.gettempdir(), "venezia_check.svg")
    try:
        if not os.path.exists(p):
            with open(p, "w", encoding="utf-8") as f:
                f.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5" fill="none" stroke="white" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/></svg>')
    except OSError: pass
    return p.replace("\\", "/")


CHECK_SVG = _check_svg()

QSS = f"""
QCheckBox {{ spacing: 8px; }}
QCheckBox::indicator {{ width: 18px; height: 18px; border: 2px solid #94A3B8; border-radius: 5px; background: white; }}
QCheckBox::indicator:hover {{ border-color: {PRIMARY}; }}
QCheckBox::indicator:checked {{ background: {PRIMARY}; border-color: {PRIMARY}; image: url({CHECK_SVG}); }}
QCheckBox::indicator:disabled {{ background: #F1F5F9; border-color: #CBD5E1; }}
QTableView::indicator {{ width: 18px; height: 18px; border: 2px solid #94A3B8; border-radius: 5px; background: white; }}
QTableView::indicator:checked {{ background: {PRIMARY}; border-color: {PRIMARY}; image: url({CHECK_SVG}); }}
* {{ font-family: 'Segoe UI', 'IBM Plex Sans Arabic', 'Tahoma', 'DejaVu Sans'; font-size: 10.5pt; }}
QWidget {{ background: {BG}; color: #0F172A; }}
QDialog, QMainWindow {{ background: {BG}; }}
QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QSpinBox, QTextEdit, QPlainTextEdit {{
    background: white; border: 1px solid #CBD5E1; border-radius: 9px; padding: 6px 10px; min-height: 24px; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QTextEdit:focus, QDoubleSpinBox:focus {{ border: 1px solid {PRIMARY}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QPushButton {{ background: white; border: 1px solid {BORDER}; border-radius: 10px; padding: 8px 16px; color: #334155; font-weight: 600; }}
QPushButton:hover {{ background: #F1F5F9; }}
QPushButton:disabled {{ color: #94A3B8; background: #F8FAFC; }}
QPushButton#primary {{ background: {PRIMARY}; color: white; border: none; }}
QPushButton#primary:hover {{ background: {PRIMARY_L}; }}
QPushButton#green {{ background: {GREEN}; color: white; border: none; }}
QPushButton#green:hover {{ background: #047857; }}
QPushButton#excel {{ background: #F0FDF4; color: #166534; border: 1px solid #BBF7D0; }}
QPushButton#excel:hover {{ background: #DCFCE7; }}
QPushButton#danger {{ background: #FEF2F2; color: {RED}; border: 1px solid #FECACA; }}
QPushButton#link {{ background: transparent; border: none; color: {PRIMARY}; padding: 2px 6px; }}
QPushButton#seg {{ background: transparent; border: none; border-radius: 8px; padding: 6px 14px; color: #475569; font-weight: 500; }}
QPushButton#seg:checked {{ background: white; color: #0F172A; font-weight: 700; }}
QFrame#segbox {{ background: #F1F5F9; border-radius: 10px; }}
QTableView, QTableWidget {{ background: white; alternate-background-color: #FAFBFC; gridline-color: #CBD5E1;
    border: 1px solid {BORDER}; border-radius: 14px; selection-background-color: #FCE7EC; selection-color: #0F172A; }}
QTableView::item, QTableWidget::item {{ border-right: 1px solid #E2E8F0; padding: 2px 6px; }}
QHeaderView::section {{ background: #EEF2F7; color: #334155; padding: 9px 8px; border: none; border-right: 1px solid {BORDER}; border-bottom: 1px solid {BORDER}; font-weight: 700; }}
QGroupBox {{ background: white; border: 1px solid {BORDER}; border-radius: 14px; margin-top: 16px; padding: 14px; font-weight: bold; }}
QGroupBox::title {{ subcontrol-origin: margin; subcontrol-position: top right; margin-right: 16px; padding: 0 6px; color: #0F172A; background: {BG}; }}
QGroupBox QLabel, QGroupBox QCheckBox, QGroupBox QRadioButton {{ background: transparent; }}
QLabel#title {{ font-size: 19pt; font-weight: bold; color: #0F172A; background: transparent; }}
QLabel#h2 {{ font-size: 13pt; font-weight: bold; color: #0F172A; background: transparent; }}
QLabel#hint {{ color: {MUTED}; background: transparent; }}
QLabel#crumb {{ color: {MUTED}; background: transparent; font-size: 9.5pt; }}
QFrame#card {{ background: white; border: 1px solid {BORDER}; border-radius: 16px; }}
QFrame#card QLabel, QFrame#card QCheckBox {{ background: transparent; }}
QFrame#card QTableWidget, QFrame#card QTableView {{ background: white; border: none; }}
QFrame#note {{ background: #ECFDF5; border: 1px solid #A7F3D0; border-radius: 14px; }}
QFrame#note QLabel {{ background: transparent; color: #065F46; }}
QFrame#warnnote {{ background: #FFFBEB; border: 1px solid #FCD34D; border-radius: 14px; }}
QFrame#warnnote QLabel {{ background: transparent; color: #92400E; }}
QFrame#banner {{ background: {NAVY}; border-radius: 16px; }}
QFrame#kpi {{ background: white; border: 1px solid {BORDER}; border-radius: 14px; }}
QLabel#sidehead {{ color: #64748B; font-size: 8.5pt; font-weight: bold; padding: 10px 16px 2px 0; background: transparent; }}
QFrame#side {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #4A0E22, stop:1 #26060F); }}
QFrame#side QLabel {{ background: transparent; color: #D8CEEE; }}
QFrame#side QPushButton {{ background: transparent; color: #CFC4E8; border: none; text-align: right; padding: 7px 10px; border-radius: 10px; font-size: 10pt; font-weight: 600; }}
QFrame#side QPushButton:hover {{ background: rgba(255,255,255,0.08); }}
QFrame#side QPushButton:checked {{ background: {NAVY_2}; color: white; }}
QFrame#side QPushButton#navhead {{ background: rgba(255,255,255,0.06); color: #EDE7FA; border: 1px solid rgba(255,255,255,0.10); border-radius: 12px;
    padding: 9px 12px; margin-top: 6px; font-size: 10.5pt; font-weight: bold; }}
QFrame#side QPushButton#navhead:hover {{ background: rgba(255,255,255,0.12); }}
QFrame#side QPushButton#navhead:checked {{ background: {PRIMARY}; border-color: {GOLD}; color: white; }}
QFrame#side QFrame#navbody {{ background: transparent; border-right: 2px solid rgba(255,255,255,0.14); margin-right: 14px; }}
QFrame#side QPushButton#navsub {{ font-size: 9.5pt; font-weight: 600; padding: 6px 10px; }}
QFrame#side QPushButton#navsub:checked {{ background: rgba(255,255,255,0.12); color: #E9D5FF; }}
QFrame#sidecard {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #5C1226, stop:1 #3A0A18); border-radius: 14px; }}
QFrame#sidecard QLabel {{ background: transparent; }}
QLineEdit#scan {{ border: 2px dashed #99F6E4; background: #F0FDFA; border-radius: 12px; }}
QTabWidget::pane {{ border: 1px solid {BORDER}; background: white; border-radius: 8px; top: -1px; }}
QTabBar {{ qproperty-drawBase: 0; }}
QTabBar::tab {{ background: #F1F5F9; color: #475569; padding: 9px 20px; margin-right: 6px; margin-bottom: 2px;
    border: 1px solid {BORDER}; border-bottom: none; border-top-left-radius: 10px; border-top-right-radius: 10px;
    font-size: 10pt; font-weight: 600; min-width: 92px; }}
QTabBar::tab:selected {{ background: white; color: {PRIMARY}; border-color: {BORDER}; }}
QTabBar::tab:hover:!selected {{ background: #E2E8F0; color: #0F172A; }}
QScrollArea {{ border: none; }}
QProgressBar {{ background: #F1F5F9; border: none; border-radius: 4px; max-height: 8px; }}
QProgressBar::chunk {{ background: {PRIMARY}; border-radius: 4px; }}
"""


# ستايل inline لكل نوع زرار — بنحطّه مباشرة على الزرار عشان يظهر لونه
# في كل مكان حتى لو الـ QSS العام مش واصل للعنصر (مشكلة جهاز المستخدم)
_BTN_BASE = "border-radius:10px; padding:8px 16px; font-weight:600;"
# الستايل الافتراضي لأي زرار من غير لون — أبيض بحافة رمادية وحواف دائرية (زي الويب)
# بيتطبّق على كل البرنامج تلقائيًا من مكان واحد، فمفيش زرار رمادي «عادي» تاني
_BTN_DEFAULT = (f"QPushButton{{background:white;color:#0F172A;border:1px solid #CBD5E1;{_BTN_BASE}}}"
                f"QPushButton:hover{{background:#F1F5F9;border-color:{PRIMARY};color:{PRIMARY};}}"
                f"QPushButton:disabled{{background:#F8FAFC;color:#CBD5E1;border-color:#E2E8F0;}}")
BTN_STYLES = {
    "primary": f"QPushButton{{background:{PRIMARY};color:white;border:none;{_BTN_BASE}}}"
               f"QPushButton:hover{{background:{PRIMARY_L};}}"
               f"QPushButton:disabled{{background:#C9B8BE;color:#F3EDEF;}}",
    "blue":    f"QPushButton{{background:#2563EB;color:white;border:none;{_BTN_BASE}}}"
               f"QPushButton:hover{{background:#1D4ED8;}}"
               f"QPushButton:disabled{{background:#BFDBFE;color:#EFF6FF;}}",
    "green":   f"QPushButton{{background:{GREEN};color:white;border:none;{_BTN_BASE}}}"
               f"QPushButton:hover{{background:#047857;}}"
               f"QPushButton:disabled{{background:#A7D8C6;color:#EAFBF4;}}",
    "excel":   f"QPushButton{{background:#F0FDF4;color:#166534;border:1px solid #BBF7D0;{_BTN_BASE}}}"
               f"QPushButton:hover{{background:#DCFCE7;}}",
    "danger":  f"QPushButton{{background:#FEF2F2;color:{RED};border:1px solid #FECACA;{_BTN_BASE}}}"
               f"QPushButton:hover{{background:#FEE2E2;}}",
    "gold":    f"QPushButton{{background:{GOLD};color:#3A2A00;border:none;{_BTN_BASE}}}"
               f"QPushButton:hover{{background:#B8860B;}}",
    "link":    f"QPushButton{{background:transparent;border:none;color:{PRIMARY};padding:2px 6px;font-weight:600;}}"
               f"QPushButton:hover{{color:{PRIMARY_L};text-decoration:underline;}}",
}


def btn(text, kind="", slot=None):
    b = QPushButton(text)
    if kind:
        b.setObjectName(kind)
    # أي زرار له لون معروف ياخده، وأي زرار من غير لون ياخد الستايل الافتراضي الأنيق
    b.setStyleSheet(BTN_STYLES.get(kind, _BTN_DEFAULT))   # inline — يظهر في كل مكان حتى لو QSS مش واصل
    if slot: b.clicked.connect(slot)
    return b


def style_button(b, kind=""):
    """يطبّق شكل الأزرار الموحّد على أي زرار اتعمل QPushButton عادي (مش عن طريق btn)."""
    if kind: b.setObjectName(kind)
    b.setStyleSheet(BTN_STYLES.get(kind, _BTN_DEFAULT))
    return b


def title(text):
    l = QLabel(text); l.setObjectName("title")
    l.setStyleSheet("font-size:19pt;font-weight:bold;color:#0F172A;background:transparent;")
    return l


def hint(text):
    l = QLabel(text); l.setObjectName("hint"); l.setWordWrap(True)
    l.setStyleSheet(f"color:{MUTED};background:transparent;")   # لون inline — يظهر في كل مكان
    return l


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


def card(object_name="card"):
    """إطار أبيض بحواف دائرية (زي كروت تصميم الويب). بيرجّع (الإطار, الـ layout الرأسي جواه)"""
    from PySide6.QtWidgets import QFrame, QVBoxLayout
    f = QFrame(); f.setObjectName(object_name); l = QVBoxLayout(f); l.setContentsMargins(20, 18, 20, 18); l.setSpacing(12)
    return f, l


def h2(text):
    l = QLabel(text); l.setObjectName("h2")
    l.setStyleSheet("font-size:13pt;font-weight:bold;color:#0F172A;background:transparent;")
    return l


# حالات الضرائب: ✓ مقبولة (أخضر) — ✈ جاري المراجعة (أزرق) — ✗ مرفوضة (أحمر) — ⏳ لم تُرسل (رمادي) / في طابور الإرسال (برتقالي)
PILL = {"Valid": ("✓ مقبولة وصالحة", "#D1FAE5", "#047857"), "Submitted": ("✈ جاري المراجعة", "#DBEAFE", "#1D4ED8"),
        "في الانتظار": ("⏳ في طابور الإرسال", "#FEF3C7", "#B45309"), "جاري الإرسال": ("⏳ جاري الإرسال", "#FEF3C7", "#B45309"),
        "Invalid": ("✗ غير صالحة", "#FEE2E2", "#B91C1C"), "Rejected": ("✗ مرفوضة", "#FEE2E2", "#B91C1C"), "Error": ("✗ خطأ", "#FEE2E2", "#B91C1C"),
        "": ("⏳ لم تُرسل بعد", "#F1F5F9", "#475569"),
        "مسودة": ("مسودة", "#F1F5F9", "#475569"), "نهائية": ("نهائية", "#CCFBF1", "#115E59"), "ملغاة": ("ملغاة", "#FEE2E2", "#B91C1C")}


def pill(status):
    """شارة ملونة لحالة الفاتورة / الضرائب"""
    text, bg, fg = PILL.get(status or "", (status, "#F1F5F9", "#475569"))
    mark = "" if text[:1] in "✓✈✗⏳" else "● "
    l = QLabel(f"{mark}{text}"); l.setAlignment(Qt.AlignCenter)
    l.setStyleSheet(f"background:{bg};color:{fg};border-radius:11px;padding:3px 12px;font-size:9pt;font-weight:bold;")
    from PySide6.QtWidgets import QWidget, QHBoxLayout
    w = QWidget(); w.setStyleSheet("background:transparent"); h = QHBoxLayout(w); h.setContentsMargins(6, 3, 6, 3); h.addWidget(l); h.addStretch()
    return w


def round_pixmap(path, size):
    from PySide6.QtGui import QPixmap, QPainter, QPainterPath
    src = QPixmap(path)
    out = QPixmap(size, size); out.fill(Qt.transparent)
    if src.isNull(): return out
    src = src.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    p = QPainter(out); p.setRenderHint(QPainter.Antialiasing); path = QPainterPath(); path.addEllipse(0, 0, size, size)
    p.setClipPath(path); p.drawPixmap(0, 0, src); p.end()
    return out
