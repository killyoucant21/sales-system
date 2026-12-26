"""عناصر مشتركة لشاشات الدورة المستندية: شريط العنوان الكحلي، كروت الأرقام، الجداول، الفلاتر، وطباعة المستندات."""
import datetime as dt, html
from PySide6.QtCore import Qt, QDate, QPoint, QRect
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


class _FilterHeader(QHeaderView):
    """هيدر الجدول: تشيك بوكس «تحديد الكل» في أول عمود (منفصل)، وباقي العنوان كليك = فلتر زي الإكسل."""
    def __init__(self, table):
        super().__init__(Qt.Horizontal, table)
        self._t = table
        self.setSectionsClickable(True); self.setHighlightSections(True)
        self.setDefaultAlignment(Qt.AlignCenter)

    def _cb_rect(self, section_rect):
        sz = 16; y = section_rect.center().y() - sz // 2
        x = (section_rect.right() - sz - 6) if self.isRightToLeft() else (section_rect.left() + 6)
        return QRect(int(x), int(y), sz, sz)

    def paintSection(self, painter, rect, logicalIndex):
        super().paintSection(painter, rect, logicalIndex)
        if logicalIndex == 0:
            from PySide6.QtWidgets import QStyleOptionButton, QStyle
            opt = QStyleOptionButton(); opt.rect = self._cb_rect(rect)
            opt.state = QStyle.State_Enabled | (QStyle.State_On if getattr(self._t, "_all_checked", False) else QStyle.State_Off)
            self.style().drawPrimitive(QStyle.PE_IndicatorCheckBox, opt, painter)

    def mousePressEvent(self, e):
        pos = e.position().toPoint() if hasattr(e, "position") else e.pos()
        if self.logicalIndexAt(pos) == 0:
            srect = QRect(self.sectionViewportPosition(0), 0, self.sectionSize(0), self.height())
            if self._cb_rect(srect).contains(pos):                 # ضغط على مربع التحديد = تحديد/إلغاء الكل
                self._t._all_checked = not getattr(self._t, "_all_checked", False)
                check_all(self._t, self._t._all_checked); self.viewport().update(); return
        super().mousePressEvent(e)


def table(headers, widths=(), multi=True):
    t = QTableWidget(0, len(headers))
    t.setHorizontalHeader(_FilterHeader(t)); t.setHorizontalHeaderLabels(headers)
    t.setAlternatingRowColors(True); t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.verticalHeader().setVisible(False)
    t.setShowGrid(True)                       # فواصل/مربعات بين الخلايا (كود/اسم/قسم)
    t.verticalHeader().setDefaultSectionSize(36)
    t.setSelectionMode(QAbstractItemView.ExtendedSelection if multi else QAbstractItemView.SingleSelection)
    # ---- أعمدة متناسقة في كل الجداول: كلها قابلة للتوسيع/التصغير يدوياً (Interactive)،
    #      مفيش عمود صغير أوي (حد أدنى)، وتوسيع عمود بيوزّع على اللي بعده، وآخر عمود بيملا عرض الجدول.
    _hh0 = t.horizontalHeader()
    _hh0.setSectionResizeMode(QHeaderView.Interactive)      # كل عمود يتسحب بالماوس
    _hh0.setMinimumSectionSize(72)                          # مفيش عمود يتقفل صغير
    _hh0.setCascadingSectionResizes(True)
    _hh0.setDefaultSectionSize(120)
    _hh0.setStretchLastSection(True)                        # الجدول يملا عرضه من غير فراغ
    for i, w in enumerate(widths):
        if w: t.setColumnWidth(i, w)
    for i in range(len(widths), len(headers)):              # عمود مالوش عرض محدّد ياخد عرض معقول
        if t.columnWidth(i) < 100: t.setColumnWidth(i, 120)
    t._orig_headers = {i: h for i, h in enumerate(headers)}     # الأسماء الأصلية (من غير علامات)
    t._all_checked = False
    # فلتر زي الإكسل: كليك على عنوان العمود يفتح قايمة تشيك بوكس بحث (كل الأعمدة بما فيها الأول)
    # ومربع التحديد في أول عمود منفصل (بيتعامل معاه الهيدر نفسه)
    hh = t.horizontalHeader()
    hh.setToolTip("اضغط رأس العمود للتصفية (زي الإكسل) — ومربع أول عمود لتحديد الكل")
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
            hi.setText("   " + (("🔽 " + base) if col in f else (base + " ▾")))   # مسافة لمربع التحديد + فلتر
        elif col in f:
            hi.setText("🔽 " + base)               # مفلتر
        else:
            hi.setText(base + " ▾")                # قابل للتصفية


def _header_click(t, col):
    _header_filter_menu(t, col)                    # كل الأعمدة (بما فيها الأول) = فلتر؛ التحديد في مربع الهيدر


class TablePicker(QDialog):
    """نافذة بحث واختيار عامة (F2): بتعرض كل سجلات الصفحة + بحث في كل الحقول + تشيك بوكس + تحديد الكل + Enter.
    rows: [(id, نص_العرض, متحدد؟)]. بعد الموافقة: self.chosen = set الأرقام المختارة."""
    CAP = 1500
    def __init__(self, parent, title, rows):
        super().__init__(parent); self.setWindowTitle(title); self.setLayoutDirection(Qt.RightToLeft)
        self.resize(680, 580); self._rows = [(i, d or "") for i, d, _c in rows]
        self.chosen = {i for i, _d, c in rows if c}
        v = QVBoxLayout(self)
        self.q = QLineEdit(); self.q.setPlaceholderText("🔍 ابحث بأي حاجة…"); self.q.textChanged.connect(self._rebuild); v.addWidget(self.q)
        self.all = QCheckBox("(تحديد الكل)"); self.all.setTristate(True); self.all.clicked.connect(self._toggle_all); v.addWidget(self.all)
        self.note = QLabel(""); self.note.setStyleSheet("color:#B45309;font-size:9pt;background:transparent"); v.addWidget(self.note)
        self.lst = QListWidget(); self.lst.itemChanged.connect(self._on_item); v.addWidget(self.lst, 1)
        v.addWidget(theme.hint("علّم اللي عايزه بالمربعات (أو تحديد الكل) ودوس «موافق» أو Enter — هيتحدّدوا في الصفحة."))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("موافق"); bb.button(QDialogButtonBox.Cancel).setText("إلغاء")
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)
        self.q.returnPressed.connect(self.accept); self._rebuild(); self.q.setFocus()

    def _visible(self):
        txt = self.q.text().strip()
        return [(i, d) for i, d in self._rows if not txt or txt in d]

    def _rebuild(self, *_):
        vis = self._visible(); shown = vis[:self.CAP]
        self.lst.blockSignals(True); self.lst.clear()
        for i, d in shown:
            it = QListWidgetItem(d); it.setData(Qt.UserRole, i); it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if i in self.chosen else Qt.Unchecked); self.lst.addItem(it)
        self.lst.blockSignals(False)
        more = len(vis) - len(shown)
        self.note.setText(f"بيعرض {len(shown):,} من {len(self._rows):,} — اكتب للبحث ({more:,} مخفية)" if more > 0 else "")
        self._sync_all()

    def _on_item(self, it):
        i = it.data(Qt.UserRole)
        if it.checkState() == Qt.Checked: self.chosen.add(i)
        else: self.chosen.discard(i)
        self._sync_all()

    def _toggle_all(self):
        state = self.all.checkState() != Qt.Unchecked
        for i, _d in self._visible():
            if state: self.chosen.add(i)
            else: self.chosen.discard(i)
        self._rebuild()

    def _sync_all(self, *_):
        vis = self._visible(); n = len(vis); c = sum(1 for i, _d in vis if i in self.chosen)
        self.all.blockSignals(True)
        self.all.setCheckState(Qt.Checked if (n and c == n) else (Qt.Unchecked if c == 0 else Qt.PartiallyChecked))
        self.all.blockSignals(False)


def open_table_picker(t):
    """F2 على جدول cw.table: نافذة اختيار بكل الصفوف؛ المختار بيتعلّم في الجدول."""
    act = getattr(t, "_act_col", -1); rows = []
    for r in range(t.rowCount()):
        it0 = t.item(r, 0)
        if not it0: continue
        parts = [t.item(r, c).text() for c in range(t.columnCount()) if c != act and t.item(r, c) and t.item(r, c).text()]
        rows.append((it0.data(Qt.UserRole), " | ".join(parts), it0.checkState() == Qt.Checked))
    if not rows: return
    dlg = TablePicker(t.window(), "بحث واختيار", rows)
    if dlg.exec():
        for r in range(t.rowCount()):
            it0 = t.item(r, 0)
            if it0: it0.setCheckState(Qt.Checked if it0.data(Qt.UserRole) in dlg.chosen else Qt.Unchecked)
        t._all_checked = False; _decorate_headers(t)


class PickFromList(QDialog):
    """نافذة اختيار من قائمة (بحث + دبل كليك/Enter) — بترجّع picked = data. للعميل/الوكيل وغيره."""
    def __init__(self, parent, title, items, placeholder="ابحث بالاسم…"):
        super().__init__(parent); self.setWindowTitle(title); self.setLayoutDirection(Qt.RightToLeft)
        self.resize(560, 520); self.picked = None; self._items = [(t, d) for t, d in items if t]
        v = QVBoxLayout(self)
        self.q = QLineEdit(); self.q.setPlaceholderText("🔍 " + placeholder); v.addWidget(self.q)
        self.lst = QListWidget(); v.addWidget(self.lst, 1)
        self.q.textChanged.connect(self._rebuild); self.q.returnPressed.connect(self._pick)
        self.lst.itemDoubleClicked.connect(lambda *_: self._pick())
        v.addWidget(theme.hint("اكتب للبحث، ودوس مرتين على الاسم أو Enter لاختياره."))
        self._rebuild(); self.q.setFocus()

    def _rebuild(self, *_):
        txt = self.q.text().strip(); self.lst.clear()
        for t, d in self._items:
            if not txt or txt in t:
                it = QListWidgetItem(t); it.setData(Qt.UserRole, d); self.lst.addItem(it)
            if self.lst.count() >= 1500: break

    def _pick(self):
        it = self.lst.currentItem() or (self.lst.item(0) if self.lst.count() else None)
        if it is not None: self.picked = it.data(Qt.UserRole); self.accept()


class _FilterDialog(QDialog):
    """فلتر عمود زي الإكسل: بحث + تحديد الكل + تشيك بوكس لكل قيمة + فرز.
    بيرسم بحد أقصى CAP صف (عشان مايقفلش على أعمدة فيها آلاف القيم زي الكود/الاسم) —
    والبحث بيدوّر في كل القيم، وحالة التعليم محفوظة في dict فيفضل الفلتر صح."""
    CAP = 1200
    def __init__(self, parent, colname, values, allowed):
        super().__init__(parent)
        self.setWindowTitle("تصفية: " + colname); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(320); self.setMinimumHeight(440)
        self._all = sorted(set(values), key=lambda x: (x == "", x)); self._desc = False
        allow = set(allowed) if allowed is not None else None
        self._checked = {v: (allow is None or v in allow) for v in self._all}
        v = QVBoxLayout(self)
        hs = QHBoxLayout()
        b_asc = QPushButton("⬆ فرز تصاعدي"); b_desc = QPushButton("⬇ فرز تنازلي")
        theme.style_button(b_asc); theme.style_button(b_desc)
        b_asc.clicked.connect(lambda: self._sort(False)); b_desc.clicked.connect(lambda: self._sort(True))
        hs.addWidget(b_asc); hs.addWidget(b_desc); v.addLayout(hs)
        self.search = QLineEdit(); self.search.setPlaceholderText("🔍 بحث…"); self.search.textChanged.connect(self._rebuild); v.addWidget(self.search)
        self.all = QCheckBox("(تحديد الكل)"); self.all.setTristate(True); self.all.clicked.connect(self._toggle_all); v.addWidget(self.all)
        self.note = QLabel(""); self.note.setStyleSheet("color:#B45309;font-size:9pt;background:transparent"); self.note.setWordWrap(True); v.addWidget(self.note)
        self.lst = QListWidget(); v.addWidget(self.lst, 1)
        self.lst.itemChanged.connect(self._on_item)
        self._rebuild()
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.button(QDialogButtonBox.Ok).setText("موافق"); bb.button(QDialogButtonBox.Cancel).setText("إلغاء الأمر")
        # زرار يمسح كل فلاتر الجدول مرة واحدة (مش العمود ده بس)
        b_clear = bb.addButton("🧹 إلغاء كل التصفية", QDialogButtonBox.ResetRole)
        theme.style_button(b_clear); b_clear.clicked.connect(self._clear_all)
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); v.addWidget(bb)

    def _clear_all(self):
        t = self.parent()
        if t is not None: clear_all_filters(t)
        self.reject()

    def _visible_values(self):
        txt = self.search.text().strip()
        vals = [v for v in self._all if (not txt or txt in (v if v != "" else "(فارغ)"))]
        vals.sort(key=lambda x: (x == "", x), reverse=self._desc)
        return vals

    def _rebuild(self, *_):
        vals = self._visible_values(); shown = vals[:self.CAP]
        self.lst.blockSignals(True); self.lst.clear()
        for val in shown:
            it = QListWidgetItem(val if val != "" else "(فارغ)"); it.setData(Qt.UserRole, val)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if self._checked.get(val) else Qt.Unchecked); self.lst.addItem(it)
        self.lst.blockSignals(False)
        more = len(vals) - len(shown)
        if more > 0: self.note.setText(f"بيعرض {len(shown):,} من {len(self._all):,} — اكتب في البحث للوصول للباقي ({more:,} مخفية)")
        elif len(self._all) > self.CAP: self.note.setText(f"نتيجة البحث: {len(vals):,} من {len(self._all):,}")
        else: self.note.setText("")
        self._sync_all()

    def _on_item(self, it):
        self._checked[it.data(Qt.UserRole)] = (it.checkState() == Qt.Checked); self._sync_all()

    def _sort(self, desc): self._desc = desc; self._rebuild()

    def _toggle_all(self):
        state = self.all.checkState() != Qt.Unchecked        # بيأثر على القيم الظاهرة (المطابقة للبحث) بس
        for val in self._visible_values(): self._checked[val] = state
        self._rebuild()

    def _sync_all(self, *_):
        vis = self._visible_values(); n = len(vis); c = sum(1 for v in vis if self._checked.get(v))
        self.all.blockSignals(True)
        self.all.setCheckState(Qt.Checked if (n and c == n) else (Qt.Unchecked if c == 0 else Qt.PartiallyChecked))
        self.all.blockSignals(False)

    def result(self):
        """set القيم المسموحة، أو None لو الكل متحدد (مفيش فلتر)"""
        chosen = {v for v in self._all if self._checked.get(v)}
        return None if len(chosen) == len(self._all) else chosen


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


def clear_all_filters(t):
    """يمسح كل فلاتر الأعمدة في جدول cw.table ويرجّع كل الصفوف تظهر."""
    if getattr(t, "_colfilters", None): t._colfilters.clear()
    _apply_col_filters(t)


def has_filters(t):
    return bool(getattr(t, "_colfilters", None))


def clear_filters_btn(t, *also_reset, text="🧹 إلغاء التصفية"):
    """زرار جاهز «إلغاء التصفية» لأي صفحة: يمسح فلاتر أعمدة الجدول + أي دوال تصفير إضافية
    (قوايم/بحث) تتبعتله. استخدمه في التولبار جنب باقي الأزرار."""
    def _do():
        clear_all_filters(t)
        for fn in also_reset:
            try: fn()
            except Exception: pass
    b = QPushButton(text); theme.style_button(b); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(_do)
    return b


def view_tools(page, table, title, *extra_reset, export=True):
    """صف أزرار موحّد لشاشات العرض (للقراءة فقط): بحث F2 + تحديد الكل + إلغاء التصفية + تصدير إكسل.
    يرجّع QHBoxLayout جاهز تحطه في التولبار. مفيش استيراد — عرض وتصدير بس."""
    from . import table_tools as tt
    from PySide6.QtGui import QShortcut, QKeySequence
    bar = QHBoxLayout()
    def pick(): open_table_picker(table)
    def toggle_all():
        table._all_checked = not getattr(table, "_all_checked", False)
        check_all(table, table._all_checked); _decorate_headers(table)
    bar.addWidget(theme.btn("🔍 بحث (F2)", "blue", pick))
    bar.addWidget(theme.btn("☑ تحديد الكل", "", toggle_all))
    bar.addWidget(clear_filters_btn(table, *extra_reset))
    bar.addStretch()
    if export:
        bar.addWidget(theme.btn("⬇ تصدير Excel", "excel", lambda: tt.export_view(page, table, title)))
    try: QShortcut(QKeySequence("F2"), page, activated=pick)
    except Exception: pass
    return bar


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


class BarChart(QWidget):
    """رسم بياني أعمدة بسيط (من غير مكتبات) — set_data(labels, values, title)."""
    COLORS = ["#0F766E", "#2563EB", "#D4A017", "#7A1026", "#059669", "#B45309", "#6D28D9", "#DB2777"]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.labels = []; self.values = []; self.title = ""
        self.setMinimumHeight(300); self.setStyleSheet("background:white;border:1px solid #E2E8F0;border-radius:12px")

    def set_data(self, labels, values, title=""):
        n = min(len(labels), len(values))
        self.labels = [str(x) for x in labels[:n]]; self.values = [float(v or 0) for v in values[:n]]; self.title = title
        self.update()

    def paintEvent(self, e):
        from PySide6.QtGui import QPainter, QColor, QFont, QPen
        from PySide6.QtCore import QRectF, QPointF
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        p.fillRect(0, 0, W, H, QColor("white"))
        f = QFont("Arial"); f.setPointSize(11); f.setBold(True); p.setFont(f); p.setPen(QColor("#0F172A"))
        if self.title: p.drawText(QRectF(8, 6, W - 16, 24), Qt.AlignCenter, self.title)
        if not self.values:
            p.setPen(QColor("#94A3B8")); f.setBold(False); p.setFont(f)
            p.drawText(self.rect(), Qt.AlignCenter, "مفيش بيانات للرسم — اعرض تقرير فيه أرقام"); p.end(); return
        top, bottom, left, right = 38, 46, 56, 18
        plot = QRectF(left, top, max(1, W - left - right), max(1, H - top - bottom))
        vmax = max(self.values + [1]); vmin = min(self.values + [0]); vmin = min(vmin, 0)
        span = (vmax - vmin) or 1
        # محاور + خطوط شبكة
        p.setPen(QPen(QColor("#E2E8F0"), 1)); f.setBold(False); f.setPointSize(8); p.setFont(f)
        for i in range(5):
            y = plot.top() + plot.height() * i / 4; val = vmax - span * i / 4
            p.setPen(QPen(QColor("#EEF2F6"), 1)); p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(QColor("#94A3B8")); p.drawText(QRectF(0, y - 8, left - 4, 16), Qt.AlignRight | Qt.AlignVCenter, f"{val:,.0f}")
        n = len(self.values); gap = plot.width() / n; bw = min(gap * 0.6, 70)
        zero_y = plot.bottom() - (0 - vmin) / span * plot.height()
        for i, v in enumerate(self.values):
            cx = plot.left() + gap * (i + 0.5)
            vy = plot.bottom() - (v - vmin) / span * plot.height()
            r = QRectF(cx - bw / 2, min(vy, zero_y), bw, abs(zero_y - vy) or 1)
            p.fillRect(r, QColor(self.COLORS[i % len(self.COLORS)]))
            p.setPen(QColor("#0F172A")); f.setBold(True); f.setPointSize(8); p.setFont(f)
            p.drawText(QRectF(cx - gap / 2, vy - 18 if v >= 0 else vy + 2, gap, 16), Qt.AlignCenter, f"{v:,.0f}")
            lbl = self.labels[i] if i < len(self.labels) else ""
            if len(lbl) > 12: lbl = lbl[:11] + "…"
            f.setBold(False); p.setFont(f); p.setPen(QColor("#475569"))
            p.drawText(QRectF(cx - gap / 2, plot.bottom() + 4, gap, 40), Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap, lbl)
        p.end()


def all_ids(t):
    return [t.item(r, 0).data(Qt.UserRole) for r in range(t.rowCount()) if t.item(r, 0)]


class DateRange(QWidget):
    """من / إلى + «كل التواريخ»"""
    def __init__(self, days_back=0, all_dates=False, on_change=None):
        super().__init__(); self.setStyleSheet("background:transparent")
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6)
        today = QDate.currentDate()
        self.d1 = QDateEdit(today.addDays(-days_back)); self.d2 = QDateEdit(today)
        date_qss = ("QDateEdit{background:white;border:1px solid #CBD5E1;border-radius:8px;padding:5px 8px;color:#0F172A;min-width:122px;}"
                    "QDateEdit:focus{border:1px solid #0D9488;}"
                    "QDateEdit::drop-down{subcontrol-position:left center;width:22px;}"   # السهم الأصلي يفضل ظاهر عشان يفتح التقويم
                    "QDateEdit:disabled{background:#F1F5F9;color:#94A3B8;}")
        cal_qss = ("QCalendarWidget QWidget{background:white;color:#0F172A;}"
                   "QCalendarWidget QAbstractItemView{background:white;color:#0F172A;selection-background-color:#0D9488;selection-color:white;}"
                   "QCalendarWidget QToolButton{color:#0F172A;background:transparent;}"
                   "QCalendarWidget QToolButton:hover{background:#E2E8F0;border-radius:4px;}")
        for d in (self.d1, self.d2):
            d.setCalendarPopup(True); d.setDisplayFormat("dd / MM / yyyy"); d.setStyleSheet(date_qss)
            calw = d.calendarWidget()                     # تنسيق التقويم المنبثق عشان يبان ويتقرا
            if calw: calw.setStyleSheet(cal_qss)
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


_COMBO_POPUP_QSS = (
    "QComboBox QAbstractItemView{background:white;color:#0F172A;border:1px solid #CBD5E1;"
    "selection-background-color:#7A1026;selection-color:white;outline:0;}"
    # شريط تمرير واضح جنب القايمة المنسدلة — عشان الأصناف الكتير (بدل البكرة بس)
    "QComboBox QAbstractItemView QScrollBar:vertical{width:14px;background:#F1F5F9;margin:0;}"
    "QComboBox QAbstractItemView QScrollBar::handle:vertical{background:#94A3B8;border-radius:6px;min-height:28px;}"
    "QComboBox QAbstractItemView QScrollBar::handle:vertical:hover{background:#7A1026;}"
    "QComboBox QAbstractItemView QScrollBar::add-line:vertical,QComboBox QAbstractItemView QScrollBar::sub-line:vertical{height:0;}")


def combo(items, first="الكل"):
    c = QComboBox()
    if first is not None: c.addItem(first, "")
    for x in items: c.addItem(STATUS_LABEL.get(x, x), x)
    # ضبط القايمة المنسدلة: شريط تمرير ظاهر + حد أقصى للعناصر الظاهرة (عشان القوايم الطويلة)
    c.setMaxVisibleItems(16)
    c.setStyleSheet((c.styleSheet() or "") + _COMBO_POPUP_QSS)   # inline عشان يبان على جهازه
    c.view().setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    c.view().setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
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
