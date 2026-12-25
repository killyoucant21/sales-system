"""عناصر مشتركة لشاشات الدورة المستندية: شريط العنوان الكحلي، كروت الأرقام، الجداول، الفلاتر، وطباعة المستندات."""
import datetime as dt, html
from PySide6.QtCore import Qt, QDate, QPoint
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (QWidget, QFrame, QHBoxLayout, QVBoxLayout, QLabel, QTableWidget, QTableWidgetItem,
                               QAbstractItemView, QDateEdit, QCheckBox, QComboBox, QLineEdit, QHeaderView, QPushButton, QMenu,
                               QDialog, QListWidget, QListWidgetItem, QDialogButtonBox)
from .. import services as sv
from . import theme

STATUS_STYLE = {
    "بانتظار إذن التسليم والفاتورة": ("#E0F2FE", "#0369A1"), "مرتجع للمبيعات للتعديل": ("#FEE2E2", "#B91C1C"), "تمت المراجعة ✓": ("#D1FAE5", "#047857"), "عليها ملاحظة ⚠": ("#FEE2E2", "#B91C1C"), "مستنية مراجعة": ("#FEF3C7", "#B45309"),
    "مسودة": ("#F1F5F9", "#475569"), "بانتظار الاعتماد": ("#FEF3C7", "#B45309"), "معتمد": ("#D1FAE5", "#047857"),
    "مرفوض": ("#FEE2E2", "#B91C1C"), "مصروف جزئي": ("#DBEAFE", "#1D4ED8"), "مصروف بالكامل": ("#E0E7FF", "#3730A3"),
    "ملغى": ("#FEE2E2", "#B91C1C"), "بانتظار الخروج": ("#FEF3C7", "#B45309"), "خرجت": ("#D1FAE5", "#047857"),
    "معتمد للفوترة": ("#CCFBF1", "#115E59"), "بانتظار المراجعة": ("#FEF3C7", "#B45309"), "تمت الفوترة": ("#E0E7FF", "#3730A3"),
}


def banner(title, subtitle="", buttons=(), color=None):
    f = QFrame(); f.setObjectName("banner")
    # نحط الخلفية مباشرة (مش بالاعتماد على الإعداد العام) — عشان على بعض الأجهزة الإعداد العام مابيوصلش
    # فالعنوان والهنت (أبيض/فاتح) بيبقوا على خلفية بيضا فمايبانوش
    f.setStyleSheet(f"QFrame#banner{{background:{color or theme.NAVY}}}")
    h = QHBoxLayout(f); h.setContentsMargins(24, 16, 24, 16)
    v = QVBoxLayout(); v.setSpacing(2)
    t = QLabel(title); t.setStyleSheet("color:white;font-size:16pt;font-weight:bold;background:transparent"); v.addWidget(t)
    if subtitle:
        s = QLabel(subtitle); s.setStyleSheet("color:#CBD5E1;background:transparent"); s.setWordWrap(True); v.addWidget(s)
    h.addLayout(v, 1)
    for b in buttons:
        if b is not None: b.setMinimumHeight(42); h.addWidget(b)
    return f


class Kpis(QWidget):
    """صف كروت أرقام: set([(العنوان, القيمة, اللون), ...])"""
    def __init__(self, n):
        super().__init__(); self.setStyleSheet("background:transparent")
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(12); self.cards = []
        for _ in range(n):
            f = QFrame(); f.setObjectName("kpi"); v = QVBoxLayout(f); v.setContentsMargins(16, 12, 16, 12); v.setSpacing(2)
            val = QLabel("0"); val.setStyleSheet("font-size:17pt;font-weight:bold;background:transparent")
            lbl = QLabel(""); lbl.setStyleSheet(f"color:{theme.MUTED};background:transparent"); lbl.setWordWrap(True)
            v.addWidget(val); v.addWidget(lbl); h.addWidget(f, 1); self.cards.append((f, val, lbl))

    def set(self, items):
        for (f, val, lbl), (t, v, color) in zip(self.cards, items):
            val.setText(v if isinstance(v, str) else (f"{v:,.2f}" if isinstance(v, float) and v % 1 else f"{v:,.0f}"))
            val.setStyleSheet(f"font-size:17pt;font-weight:bold;background:transparent;color:{color}")
            lbl.setText(t)
            f.setStyleSheet(f"QFrame#kpi{{background:white;border:1px solid {theme.BORDER};border-right:5px solid {color};border-radius:14px}}")


def table(headers, widths=(), multi=True):
    t = QTableWidget(0, len(headers)); t.setHorizontalHeaderLabels(headers)
    t.setAlternatingRowColors(True); t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.verticalHeader().setVisible(False)
    t.setShowGrid(True)                       # فواصل/مربعات بين الخلايا (كود/اسم/قسم)
    t.verticalHeader().setDefaultSectionSize(36)
    t.setSelectionMode(QAbstractItemView.ExtendedSelection if multi else QAbstractItemView.SingleSelection)
    t.horizontalHeader().setStretchLastSection(True)
    for i, w in enumerate(widths): t.setColumnWidth(i, w)
    t._orig_headers = {i: h for i, h in enumerate(headers)}     # الأسماء الأصلية (من غير علامات)
    t._all_checked = False
    # فلتر زي الإكسل: كليك على عنوان العمود يفتح قايمة تشيك بوكس بحث
    # والعمود 0 (اللي عليه التشيك بوكس) كليك على رأسه = تحديد/إلغاء الكل
    hh = t.horizontalHeader()
    hh.setToolTip("اضغط رأس العمود للتصفية (زي الإكسل) — ورأس أول عمود لتحديد الكل")
    hh.sectionClicked.connect(lambda col, tt=t: _header_click(tt, col))
    _decorate_headers(t)
    return t


def _decorate_headers(t):
    """علامة تصفية ▾ ظاهرة على كل عمود، و🔽 على المفلتر، و☑/☐ على عمود التحديد (0)."""
    orig = getattr(t, "_orig_headers", {}); f = getattr(t, "_colfilters", {})
    act = getattr(t, "_act_col", -1)
    for col in range(t.columnCount()):
        hi = t.horizontalHeaderItem(col)
        if not hi: continue
        base = orig.get(col, hi.text())
        if col == act or base == "":
            hi.setText(base)                       # عمود الإجراءات: من غير علامة
        elif col == 0:
            hi.setText(("☑ " if getattr(t, "_all_checked", False) else "☐ ") + base)
        elif col in f:
            hi.setText("🔽 " + base)               # مفلتر
        else:
            hi.setText(base + " ▾")                # قابل للتصفية


def _header_click(t, col):
    if col == 0:                                   # رأس عمود التحديد = تحديد/إلغاء الكل
        t._all_checked = not getattr(t, "_all_checked", False)
        check_all(t, t._all_checked); _decorate_headers(t); return
    _header_filter_menu(t, col)


class _FilterDialog(QDialog):
    """فلتر عمود زي الإكسل: بحث + تحديد الكل + تشيك بوكس لكل قيمة + فرز تصاعدي/تنازلي"""
    def __init__(self, parent, colname, values, allowed):
        super().__init__(parent)
        self.setWindowTitle("تصفية: " + colname); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(300); self.setMinimumHeight(420)
        v = QVBoxLayout(self)
        # فرز
        hs = QHBoxLayout()
        b_asc = QPushButton("⬆ فرز تصاعدي"); b_desc = QPushButton("⬇ فرز تنازلي")
        b_asc.clicked.connect(lambda: self._sort(False)); b_desc.clicked.connect(lambda: self._sort(True))
        hs.addWidget(b_asc); hs.addWidget(b_desc); v.addLayout(hs)
        # بحث
        self.search = QLineEdit(); self.search.setPlaceholderText("🔍 بحث…"); self.search.textChanged.connect(self._filter_list); v.addWidget(self.search)
        # تحديد الكل
        self.all = QCheckBox("(تحديد الكل)"); self.all.setTristate(True); self.all.clicked.connect(self._toggle_all); v.addWidget(self.all)
        # القايمة
        self.lst = QListWidget(); v.addWidget(self.lst, 1)
        self._sorted_vals = sorted(values, key=lambda x: (x == "", x))
        allow = set(allowed) if allowed is not None else None
        for val in self._sorted_vals:
            it = QListWidgetItem(val if val != "" else "(فارغ)")
            it.setData(Qt.UserRole, val)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if (allow is None or val in allow) else Qt.Unchecked)
            self.lst.addItem(it)
        self.lst.itemChanged.connect(self._sync_all); self._sync_all()
        # أزرار
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("موافق"); bb.button(QDialogButtonBox.Cancel).setText("إلغاء الأمر")
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)

    def _sort(self, desc):
        self._sorted_vals.sort(key=lambda x: (x == "", x), reverse=desc)
        checks = {self.lst.item(i).data(Qt.UserRole): self.lst.item(i).checkState() for i in range(self.lst.count())}
        self.lst.clear()
        for val in self._sorted_vals:
            it = QListWidgetItem(val if val != "" else "(فارغ)"); it.setData(Qt.UserRole, val)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable); it.setCheckState(checks.get(val, Qt.Checked)); self.lst.addItem(it)

    def _filter_list(self, txt):
        txt = txt.strip()
        for i in range(self.lst.count()):
            it = self.lst.item(i); it.setHidden(bool(txt) and txt not in it.text())

    def _toggle_all(self):
        state = Qt.Checked if self.all.checkState() != Qt.Unchecked else Qt.Unchecked
        self.all.setCheckState(state)
        self.lst.blockSignals(True)                     # مهم: من غير ده كل تغيير بيعيد الحساب للكل = تعليق على آلاف الأصناف
        for i in range(self.lst.count()):
            if not self.lst.item(i).isHidden(): self.lst.item(i).setCheckState(state)
        self.lst.blockSignals(False)

    def _sync_all(self, *_):
        n = self.lst.count(); c = sum(1 for i in range(n) if self.lst.item(i).checkState() == Qt.Checked)
        self.all.blockSignals(True)
        self.all.setCheckState(Qt.Checked if c == n else (Qt.Unchecked if c == 0 else Qt.PartiallyChecked))
        self.all.blockSignals(False)

    def result(self):
        """بيرجّع set القيم المسموحة، أو None لو الكل متحدد (مفيش فلتر)"""
        chosen = {self.lst.item(i).data(Qt.UserRole) for i in range(self.lst.count()) if self.lst.item(i).checkState() == Qt.Checked}
        return None if len(chosen) == self.lst.count() else chosen


def _header_filter_menu(t, col):
    """فلتر عمود زي الإكسل (بحث + تشيك بوكس متعدد)"""
    if col == getattr(t, "_act_col", -1): return          # عمود الإجراءات مالوش فلتر
    seen = set(); vals = []
    for r in range(t.rowCount()):
        it = t.item(r, col); v = it.text() if it else ""
        if v not in seen: seen.add(v); vals.append(v)
    if len(vals) <= 1: return
    colname = getattr(t, "_orig_headers", {}).get(col) or (t.horizontalHeaderItem(col).text() if t.horizontalHeaderItem(col) else "")
    cur = getattr(t, "_colfilters", {}).get(col)
    dlg = _FilterDialog(t, colname, vals, cur)
    if dlg.exec():
        _set_col_filter(t, col, dlg.result())


def _set_col_filter(t, col, allowed):
    f = getattr(t, "_colfilters", None)
    if f is None: f = t._colfilters = {}
    if allowed is None: f.pop(col, None)
    else: f[col] = allowed
    _apply_col_filters(t)


def _apply_col_filters(t):
    f = getattr(t, "_colfilters", {})
    for r in range(t.rowCount()):
        show = True
        for col, allowed in f.items():
            it = t.item(r, col)
            if (it.text() if it else "") not in allowed: show = False; break
        t.setRowHidden(r, not show)
    _decorate_headers(t)       # يحدّث علامات 🔽 / ▾ / ☑


def cell(text, align=Qt.AlignCenter, bold=False, color=None, bg=None):
    it = QTableWidgetItem("" if text is None else str(text)); it.setTextAlignment(align)
    if bold: f = it.font(); f.setBold(True); it.setFont(f)
    if color: it.setForeground(QBrush(QColor(color)))
    if bg: it.setBackground(QBrush(QColor(bg)))
    return it


# الاسم اللي بيظهر للمستخدم (القيمة المتخزنة في القاعدة بتفضل زي ما هي)
STATUS_LABEL = {"تمت الفوترة": "مكتملة ✓"}


def status_label(status):
    return STATUS_LABEL.get(status, status)


def status_cell(status):
    bg, fg = STATUS_STYLE.get(status, ("#F1F5F9", "#475569"))
    return cell("● " + str(status_label(status)), bold=True, color=fg, bg=bg)


def fill(t, rows, cols, id_key="id"):
    """cols: [(key أو دالة, نوع)] — النوع: "" نص / "m" فلوس / "n" رقم / "d" تاريخ / "t" وقت / "s" حالة / "r" نص يمين"""
    t.setSortingEnabled(False); t._colfilters = {}; t.setRowCount(0); t.setRowCount(len(rows))   # الصفر الأول بيمسح أزرار الإجراءات القديمة + تصفير الفلاتر
    for r, row in enumerate(rows):
        for c, (key, kind) in enumerate(cols):
            v = key(row) if callable(key) else row.get(key)
            if kind == "s": it = status_cell(v or "")
            elif kind == "m": it = cell(f"{v or 0:,.2f}")
            elif kind == "n": it = cell(f"{v or 0:,.2f}".rstrip("0").rstrip(".") if v else "0")
            elif kind == "d": it = cell(f"{v:%Y-%m-%d}" if v else "")
            elif kind == "t": it = cell(f"{v:%Y-%m-%d  %H:%M}" if v else "")
            elif kind == "r": it = cell(v, Qt.AlignVCenter | Qt.AlignRight)
            elif kind == "b": it = cell(v, bold=True, color=theme.PRIMARY_L)
            else: it = cell(v)
            t.setItem(r, c, it)
        if t.item(r, 0) is not None:
            it0 = t.item(r, 0)
            it0.setData(Qt.UserRole, row.get(id_key))
            it0.setFlags(it0.flags() | Qt.ItemIsUserCheckable)     # تشيك بوكs قبل الكود لتعليم الصفوف
            it0.setCheckState(Qt.Unchecked)
    t._all_checked = False
    _decorate_headers(t)


def selected_ids(t):
    rows = {i.row() for i in t.selectedIndexes()}
    rows |= {r for r in range(t.rowCount()) if t.item(r, 0) and t.item(r, 0).checkState() == Qt.Checked}  # + الصفوف المعلَّمة
    if not rows and t.currentRow() >= 0: rows = {t.currentRow()}
    return sorted({t.item(r, 0).data(Qt.UserRole) for r in rows if t.item(r, 0)})


def checked_ids(t):
    """أرقام الصفوف المعلَّمة بالتشيك بوكس بس"""
    return sorted({t.item(r, 0).data(Qt.UserRole) for r in range(t.rowCount())
                   if t.item(r, 0) and t.item(r, 0).checkState() == Qt.Checked})


def check_all(t, state=True):
    cs = Qt.Checked if state else Qt.Unchecked
    for r in range(t.rowCount()):
        if t.item(r, 0) and not t.isRowHidden(r): t.item(r, 0).setCheckState(cs)


def current_id(t):
    r = t.currentRow()
    return t.item(r, 0).data(Qt.UserRole) if r >= 0 and t.item(r, 0) else None


def select_id(t, rid):
    """بيختار الصف اللي عليه الرقم ده (عشان أزرار الإجراءات تشتغل على نفس الصف)"""
    for r in range(t.rowCount()):
        if t.item(r, 0) and t.item(r, 0).data(Qt.UserRole) == rid:
            t.clearSelection(); t.setCurrentCell(r, 0); t.selectRow(r); return True
    return False


def on_row(t, rid, fn):
    return lambda: (select_id(t, rid), fn())


def all_ids(t):
    return [t.item(r, 0).data(Qt.UserRole) for r in range(t.rowCount()) if t.item(r, 0)]


class DateRange(QWidget):
    """من / إلى + «كل التواريخ»"""
    def __init__(self, days_back=0, all_dates=False, on_change=None):
        super().__init__(); self.setStyleSheet("background:transparent")
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6)
        today = QDate.currentDate()
        self.d1 = QDateEdit(today.addDays(-days_back)); self.d2 = QDateEdit(today)
        date_qss = ("QDateEdit{background:white;border:1px solid #CBD5E1;border-radius:8px;padding:5px 10px;color:#0F172A;min-width:118px;}"
                    "QDateEdit:focus{border:1px solid #0D9488;}"
                    "QDateEdit::drop-down{subcontrol-position:left center;border:none;width:24px;}"
                    "QDateEdit:disabled{background:#F1F5F9;color:#94A3B8;}")
        for d in (self.d1, self.d2):
            d.setCalendarPopup(True); d.setDisplayFormat("dd / MM / yyyy"); d.setStyleSheet(date_qss)
        self.all = QCheckBox("كل التواريخ"); self.all.setChecked(all_dates)
        lab_qss = "color:#334155;font-weight:600;background:transparent;padding:0 2px;"
        l1 = QLabel("من"); l1.setStyleSheet(lab_qss); l2 = QLabel("إلى"); l2.setStyleSheet(lab_qss)
        h.addWidget(l1); h.addWidget(self.d1); h.addWidget(l2); h.addWidget(self.d2); h.addWidget(self.all)
        # أزرار التنقل السريع بين الأيام
        for txt, tip, fn in (("◀ السابق", "اللي قبله بنفس المدة", lambda: self.shift(-1)), ("أول أمس", "", lambda: self.day(-2)),
                             ("أمس", "", lambda: self.day(-1)), ("التالي ▶", "اللي بعده بنفس المدة", lambda: self.shift(1))):
            b = QPushButton(txt); b.setCursor(Qt.PointingHandCursor); b.setToolTip(tip or txt); b.clicked.connect(fn)
            b.setStyleSheet("QPushButton{background:white;border:1px solid #CBD5E1;border-radius:6px;padding:4px 9px;color:#334155}"
                            "QPushButton:hover{background:#F1F5F9;border-color:#0D9488}")
            h.addWidget(b)
        self.all.toggled.connect(self._sync); self._sync()
        if on_change:
            self.d1.dateChanged.connect(on_change); self.d2.dateChanged.connect(on_change); self.all.toggled.connect(on_change)

    def _sync(self, *_):
        for d in (self.d1, self.d2): d.setEnabled(not self.all.isChecked())

    def today(self):
        self.day(0)

    def day(self, offset):
        d = QDate.currentDate().addDays(offset)
        self.all.setChecked(False); self.d1.blockSignals(True); self.d1.setDate(d); self.d1.blockSignals(False); self.d2.setDate(d)
        if self.d1.date() != d: self.d1.setDate(d)

    def shift(self, direction):
        """يحرّك الفترة لقدّام أو لورا بنفس طولها (يوم واحد لو الفترة يوم)"""
        if self.all.isChecked(): self.all.setChecked(False); return
        n = max(1, self.d1.date().daysTo(self.d2.date()) + 1) * direction
        a, b = self.d1.date().addDays(n), self.d2.date().addDays(n)
        self.d1.blockSignals(True); self.d1.setDate(a); self.d1.blockSignals(False); self.d2.setDate(b)

    def range(self):
        if self.all.isChecked(): return None, None
        return self.d1.date().toPython(), self.d2.date().toPython()

    def text(self):
        a, b = self.range()
        return "كل التواريخ" if a is None else (f"يوم {a}" if a == b else f"من {a} إلى {b}")


ACTION_STYLE = {"view": ("eye", "#0284C7", "معاينة"), "edit": ("edit", "#D97706", "تعديل"), "print": ("print", "#475569", "طباعة"),
                "delete": ("trash", "#DC2626", "حذف"), "box": ("box", "#0F766E", "طباعة بيان التعبئة (Packing List)")}


def action_buttons(actions):
    """actions: [(نوع أو (أيقونة, لون, تلميح), دالة)] — أيقونات صغيرة ملوّنة جوه خانة الجدول"""
    from .icons import icon
    w = QWidget(); w.setStyleSheet("background:transparent")
    h = QHBoxLayout(w); h.setContentsMargins(4, 2, 4, 2); h.setSpacing(4); h.addStretch()
    for kind, fn in actions:
        if fn is None: continue
        ic, col, tip = ACTION_STYLE[kind] if isinstance(kind, str) else kind
        b = QPushButton(); b.setIcon(icon(ic, col, 17)); b.setToolTip(tip); b.setFixedSize(32, 26); b.setCursor(Qt.PointingHandCursor)
        b.setStyleSheet(f"QPushButton{{background:white;border:1px solid {col};border-radius:7px}} QPushButton:hover{{background:#F1F5F9}}")
        b.clicked.connect(lambda _=False, f=fn: f()); h.addWidget(b)
    h.addStretch(); return w


def add_actions(t, rows, make, id_key="id"):
    """بيحط عمود الإجراءات (آخر عمود) لكل صف؛ make(row) بترجع قايمة action_buttons"""
    col = t.columnCount() - 1
    hh = t.horizontalHeader()
    if getattr(t, "_act_col", None) != col:            # الجدول اتغيّر عدد أعمدته (صفحات النقدي/التصدير)
        old = getattr(t, "_act_col", None)
        if old is not None and old - 1 < t.columnCount(): hh.setSectionResizeMode(old - 1, QHeaderView.Interactive)
        hh.setStretchLastSection(False); t.setColumnWidth(col, 124)
        if col > 0: hh.setSectionResizeMode(col - 1, QHeaderView.Stretch)
        t._act_col = col; _decorate_headers(t)         # عمود الإجراءات من غير علامة تصفية
    if rows: t.setColumnWidth(col, max(124, 38 * len([a for a in make(rows[0]) if a[1] is not None]) + 16))
    t._open_fns = {}
    for r, row in enumerate(rows):
        acts = make(row)
        t.setCellWidget(r, col, action_buttons(acts))
        ofn = None                                   # دبل-كليك يفتح التعديل (أو المعاينة لو مفيش تعديل)
        for kind, fn in acts:
            if fn is None: continue
            k = kind if isinstance(kind, str) else None
            if k == "edit": ofn = fn; break
            if k == "view" and ofn is None: ofn = fn
        if ofn: t._open_fns[r] = ofn
    if not getattr(t, "_dbl_wired", False):
        t._dbl_wired = True
        t.cellDoubleClicked.connect(lambda r, c, tt=t: (tt._open_fns.get(r) or (lambda: None))())


def combo(items, first="الكل"):
    c = QComboBox()
    if first is not None: c.addItem(first, "")
    for x in items: c.addItem(STATUS_LABEL.get(x, x), x)
    return c


def search_box(placeholder, on_change=None):
    q = QLineEdit(); q.setPlaceholderText(placeholder); q.setClearButtonEnabled(True); q.setMinimumHeight(38)
    if on_change: q.textChanged.connect(on_change)
    return q


def page_layout(w):
    v = QVBoxLayout(w); v.setSpacing(12)
    return v


# ---------------------------------------------------------------- طباعة المستندات (تصريح / إذن مخزن / إذن تسليم)
def document_html(title, number, meta, head, rows, totals=(), signatures=(), note=""):
    e = html.escape
    company = e(sv.get_setting("company_name_ar")); tax = e(sv.get_setting("tax_id"))
    mt = "".join(f"<tr><td style='color:#555;width:28%'>{e(a)}</td><td><b>{e(str(b or ''))}</b></td></tr>" for a, b in meta)
    th = "".join(f"<th>{e(h)}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td align='center'>{e('' if v is None else str(v))}</td>" for v in r) + "</tr>" for r in rows)
    tt_ = "".join(f"<tr><td>{e(a)}</td><td align='left'><b>{e(str(b))}</b></td></tr>" for a, b in totals)
    sg = "".join(f"<td align='center' style='padding-top:36px'>{e(s)}<br>.........................</td>" for s in signatures)
    return f"""<html dir="rtl"><body style="font-family:'Segoe UI',Tahoma;font-size:10pt">
<table width="100%"><tr><td><b style="font-size:15pt">{company}</b><br><span style="color:#555">رقم التسجيل الضريبي: {tax}</span></td>
<td align="left"><b style="font-size:17pt;color:#0F766E">{e(title)}</b><br><b style="font-size:13pt">{e(number)}</b><br>
<span style="color:#555">طُبع {dt.datetime.now():%Y-%m-%d %H:%M}</span></td></tr></table><hr>
<table width="100%" cellpadding="3">{mt}</table><br>
<table width="100%" cellspacing="0" cellpadding="5" border="1" style="border-collapse:collapse;border-color:#999">
<thead><tr style="background:#0B1B2B;color:white">{th}</tr></thead><tbody>{tr}</tbody></table><br>
<table width="45%" cellpadding="4" border="0">{tt_}</table>
{f"<p style='color:#555'>{e(note)}</p>" if note else ""}
<br><table width="100%"><tr>{sg}</tr></table></body></html>"""


# ====================================================================== مربعات التعليم (تشيك بوكس) جوه الجدول
class CheckBar(QWidget):
    """«☐ تحديد الكل» + عدد المعلَّم — للجداول اللي أول عمود فيها تشيك بوكس"""
    def __init__(self, t, label="المعلَّم"):
        super().__init__(); self.t = t; self.label = label; self.setStyleSheet("background:transparent")
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(10)
        self.all = QCheckBox("تحديد الكل"); self.all.setStyleSheet("font-weight:bold"); h.addWidget(self.all)
        self.n = QLabel(""); self.n.setStyleSheet(f"color:{theme.PRIMARY};font-weight:bold"); h.addWidget(self.n); h.addStretch()
        self.all.clicked.connect(lambda on: set_all_checked(self.t, on))
        t.itemChanged.connect(lambda *_: self.update())

    def update(self):
        k = len(checked_rows(self.t))
        tot = sum(1 for r in range(self.t.rowCount()) if _has_check(self.t.item(r, 0)))
        self.n.setText(f"{self.label}: {k} من {tot}" if tot else "")
        self.all.blockSignals(True); self.all.setChecked(bool(tot) and k == tot); self.all.blockSignals(False)


def make_checkable(item, checked=False):
    item.setFlags(item.flags() | Qt.ItemIsUserCheckable); item.setCheckState(Qt.Checked if checked else Qt.Unchecked); return item


def _has_check(it):
    return it is not None and it.data(Qt.CheckStateRole) is not None


def checked_rows(t):
    return [r for r in range(t.rowCount()) if _has_check(t.item(r, 0)) and t.item(r, 0).checkState() == Qt.Checked]


def set_all_checked(t, on):
    t.blockSignals(True)
    for r in range(t.rowCount()):
        it = t.item(r, 0)
        if _has_check(it): it.setCheckState(Qt.Checked if on else Qt.Unchecked)
    t.blockSignals(False); t.itemChanged.emit(t.item(0, 0)) if t.rowCount() else None
