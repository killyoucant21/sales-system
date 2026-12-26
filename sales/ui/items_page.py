from PySide6.QtCore import Qt, QAbstractTableModel, QModelIndex, QSortFilterProxyModel, QTimer
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableView, QLineEdit, QDialog, QFormLayout, QDoubleSpinBox,
                               QCheckBox, QFileDialog, QHeaderView, QLabel, QComboBox, QAbstractItemView, QInputDialog)
from sqlalchemy import select
from .. import db, services as sv
from ..models import Item
from . import theme, table_tools as tt

# ألوان الشارات: (خلفية فاتحة، لون الخط) — للنوع والفرز، زي شكل الويب
_KIND_BADGE = {"ديكور": ("#EDE9FE", "#6D28D9"), "أرضيات": ("#DBEAFE", "#1D4ED8"), "حوائط": ("#FFEDD5", "#C2410C")}
_SORT_BADGE = {"أول": ("#DBEAFE", "#1D4ED8"), "ثاني": ("#FFEDD5", "#C2410C"), "تجاري": ("#DCFCE7", "#166534"),
               "تالت": ("#FEF9C3", "#A16207"), "ثالث": ("#FEF9C3", "#A16207"), "رابع": ("#FEE2E2", "#B91C1C")}


def _badge_color(key, val):
    table = _KIND_BADGE if key == "kind" else _SORT_BADGE
    if val in table: return table[val]
    for k, pair in table.items():            # مطابقة جزئية (مثلاً «فرز تجاري»)
        if k in val: return pair
    return None


COLS = [("code", "الكود"), ("name", "الاسم"), ("size", "المقاس"), ("kind", "النوع"), ("sorting", "الفرز"),
        ("color", "اللون"), ("meters_per_box", "م²/كرتونة"), ("price", "سعر المتر"), ("pricing_spec", "مواصفات التسعير"),
        ("gs1", "GS1"), ("active", "الحالة")]
# أعمدة دليل أصناف التصدير: نفس الترتيب بس بسعر الدولار بدل الجنيه (عشان باقي الأكواد اللي بتعتمد على مكان الأعمدة تفضل سليمة)
EXPORT_COLS = [c if c[0] != "price" else ("price_usd", "سعر التصدير ($)") for c in COLS]


def ask_password(parent, user, title="تأكيد بكلمة المرور", pw_key="import_pw_hash"):
    """بيطلب كلمة مرور قبل عملية حساسة (تعديل/حذف). بيقبل الباسورد المخصّص (pw_key) لو متحدد، وإلا باسورد المستخدم.
    pw_key: 'import_pw_hash' لباسورد الاستيراد، 'item_edit_pw_hash' لباسورد تعديل الصنف."""
    from .. import security
    from ..models import User, Setting
    pw, ok = QInputDialog.getText(parent, title, "اكتب كلمة المرور للمتابعة:", QLineEdit.Password)
    if not ok:
        return False
    with db.session() as s:
        st = s.get(Setting, pw_key); u = s.get(User, user.id)
        if st and st.value:
            good = security.check_password(pw, st.value)
        else:
            good = bool(u and security.check_password(pw, u.pw_hash))
    if not good:
        theme.warn(parent, "كلمة المرور غلط.")
        return False
    return True


def gs1_missing(g):
    """GS1 ناقص = فاضي أو رقم قصير مش حقيقي (أقل من 8 أرقام) — زي ما المستخدم بيكتب «1» مؤقتًا"""
    g = (g or "").strip()
    return not (g.isdigit() and len(g) >= 8)


def load_items(active_only=False, cols=None):
    cols = cols or COLS
    with db.session() as s:
        q = select(Item.id, *[getattr(Item, c) for c, _ in cols], Item.extra).order_by(Item.code)
        if active_only: q = q.where(Item.active == True)  # noqa
        return [tuple(r) for r in s.execute(q)]


class ItemsModel(QAbstractTableModel):
    def __init__(self, rows, cols=None, cf_entity="item"):
        super().__init__(); self.rows = rows
        self.cols = cols or COLS
        self.checked = set()                          # أرقام الأصناف المعلَّمة بالتشيك بوكس
        self._all_checked = False; self._filtered = set()
        self.editable_cols = set()                    # أعمدة يتعدّل سعرها مباشرة (مثلاً سعر الدولار في دليل التصدير)
        self.can_edit = False
        self.stock = None                             # لو dict {item_id: كرتونة} → يظهر عمود «الرصيد» الأخير (دليل المبيعات بس)
        self.cf_entity = cf_entity
        from .. import custom_fields as cf
        self.cf_defs = cf.get_defs(cf_entity)

    def rowCount(self, p=QModelIndex()): return 0 if p.isValid() else len(self.rows)
    def columnCount(self, p=QModelIndex()): return len(self.cols) + len(self.cf_defs) + (1 if self.stock is not None else 0)

    def _stock_col(self):
        return len(self.cols) + len(self.cf_defs) if self.stock is not None else -1

    def headerData(self, i, o, role=Qt.DisplayRole):
        if o == Qt.Horizontal and role == Qt.DisplayRole:
            if i == self._stock_col(): return "الرصيد (كرتونة)"
            base = self.cols[i][1] if i < len(self.cols) else self.cf_defs[i - len(self.cols)]
            if i == 0: return "   " + (("🔽 " + base) if i in self._filtered else (base + " ▾"))  # مسافة لمربع التحديد + فلتر
            if i in self._filtered: return "🔽 " + base                       # مفلتر
            return base + " ▾"                                                # قابل للتصفية

    def flags(self, idx):
        fl = super().flags(idx)
        if idx.column() == 0: fl |= Qt.ItemIsUserCheckable       # تشيك بوكس على عمود الكود
        if self.can_edit and idx.column() in self.editable_cols: fl |= Qt.ItemIsEditable   # تعديل السعر مباشرة
        return fl

    def checked_ids(self):
        return sorted(self.checked)

    def setData(self, idx, value, role=Qt.EditRole):
        if role == Qt.CheckStateRole and idx.column() == 0:
            rid = self.rows[idx.row()][0]
            if Qt.CheckState(value) == Qt.Checked: self.checked.add(rid)
            else: self.checked.discard(rid)
            self.dataChanged.emit(idx, idx, [Qt.CheckStateRole]); return True
        if role == Qt.EditRole and self.can_edit and idx.column() in self.editable_cols:
            col = idx.column(); key = self.cols[col][0]
            try: val = round(float(str(value).replace(",", "").replace("$", "").strip()), 2)
            except Exception: return False
            rid = self.rows[idx.row()][0]
            from .. import services as _sv
            if not _sv.set_item_field(rid, key, val): return False
            r = list(self.rows[idx.row()]); r[col + 1] = val; self.rows[idx.row()] = tuple(r)
            self.dataChanged.emit(idx, idx, [Qt.DisplayRole]); return True
        return False

    def data(self, idx, role=Qt.DisplayRole):
        r = self.rows[idx.row()]; col = idx.column()
        if role == Qt.CheckStateRole and col == 0:
            return Qt.Checked if r[0] in self.checked else Qt.Unchecked
        if col == self._stock_col():
            b = self.stock.get(r[0], 0)
            if role == Qt.DisplayRole: return f"{b:,.0f}"
            if role == Qt.TextAlignmentRole: return int(Qt.AlignVCenter | Qt.AlignCenter)
            if role == Qt.ForegroundRole:
                from PySide6.QtGui import QColor; return QColor(theme.RED if not b else "#166534")
            if role == Qt.FontRole:
                from PySide6.QtGui import QFont; f = QFont(); f.setBold(True); return f
            return None
        if col >= len(self.cols):
            if role == Qt.DisplayRole:
                extra = r[len(COLS) + 1] if len(r) > len(COLS) + 1 else ""
                try:
                    import json
                    d = json.loads(extra) if extra else {}
                except Exception:
                    d = {}
                lbl = self.cf_defs[col - len(self.cols)]
                # الحقول الإضافية مخزّنة namespaced لكل شاشة (entity:label) مع fallback للقديم المسطّح
                return str(d.get(f"{self.cf_entity}:{lbl}", d.get(lbl, ""))) if isinstance(d, dict) else ""
            return None
        v = r[col + 1]; key = self.cols[col][0]
        if role == Qt.DisplayRole:
            if key == "active": return "نشط" if v else "معطل"
            if key == "price": return f"{v:,.2f}"
            if key == "price_usd": return f"$ {v:,.2f}" if v else "—"
            if key == "meters_per_box": return f"{v:g}"
            return "" if v is None else str(v)
        if role == Qt.TextAlignmentRole and key in ("price", "price_usd", "meters_per_box", "code", "gs1"): return int(Qt.AlignVCenter | Qt.AlignCenter)
        if role == Qt.ForegroundRole and key == "active" and not v:
            from PySide6.QtGui import QColor; return QColor(theme.RED)
        # شارات ملوّنة للنوع والفرز (زي شكل الويب)
        if key in ("kind", "sorting") and v:
            pair = _badge_color(key, str(v))
            if pair:
                from PySide6.QtGui import QColor, QBrush, QFont
                if role == Qt.BackgroundRole: return QBrush(QColor(pair[0]))
                if role == Qt.ForegroundRole: return QColor(pair[1])
                if role == Qt.FontRole: f = QFont(); f.setBold(True); return f
            if role == Qt.TextAlignmentRole: return int(Qt.AlignVCenter | Qt.AlignCenter)


class ColFilterProxy(QSortFilterProxyModel):
    """بروكسي بيدعم فلتر إكسل متعدد القيم لكل عمود + بحث نصي (setFilterFixedString زي ما هو)"""
    def __init__(self):
        super().__init__(); self.col_allow = {}
    def set_col(self, col, allowed):
        if allowed is None: self.col_allow.pop(col, None)
        else: self.col_allow[col] = allowed
        self.invalidateFilter()
        m = self.sourceModel()                         # علامة 🔽 على رأس العمود المفلتر
        if m is not None:
            if allowed is None: m._filtered.discard(col)
            else: m._filtered.add(col)
            m.headerDataChanged.emit(Qt.Horizontal, col, col)
    def clear_cols(self):
        """يمسح كل فلاتر الأعمدة (مش البحث النصي)."""
        cols = list(self.col_allow.keys()); self.col_allow.clear(); self.invalidateFilter()
        m = self.sourceModel()
        if m is not None:
            for c in cols:
                m._filtered.discard(c); m.headerDataChanged.emit(Qt.Horizontal, c, c)
    def filterAcceptsRow(self, row, parent):
        if not super().filterAcceptsRow(row, parent): return False      # يحترم البحث النصي
        if self.col_allow:
            m = self.sourceModel()
            for col, allow in self.col_allow.items():
                d = m.data(m.index(row, col, parent), Qt.DisplayRole)
                if ("" if d is None else str(d)) not in allow: return False
        return True


class _ViewHeader(QHeaderView):
    """هيدر دليل الأصناف: تشيك بوكس «تحديد الكل» منفصل في أول عمود + كليك العنوان = فلتر زي الإكسل."""
    def __init__(self, view, proxy):
        super().__init__(Qt.Horizontal, view); self._proxy = proxy
        self.setSectionsClickable(True); self.setHighlightSections(True); self.setDefaultAlignment(Qt.AlignCenter)

    def _cb_rect(self, sr):
        from PySide6.QtCore import QRect
        sz = 16; y = sr.center().y() - sz // 2
        x = (sr.right() - sz - 6) if self.isRightToLeft() else (sr.left() + 6)
        return QRect(int(x), int(y), sz, sz)

    def paintSection(self, painter, rect, logicalIndex):
        super().paintSection(painter, rect, logicalIndex)
        if logicalIndex == 0:
            from PySide6.QtWidgets import QStyleOptionButton, QStyle
            m = self._proxy.sourceModel()
            opt = QStyleOptionButton(); opt.rect = self._cb_rect(rect)
            opt.state = QStyle.State_Enabled | (QStyle.State_On if getattr(m, "_all_checked", False) else QStyle.State_Off)
            self.style().drawPrimitive(QStyle.PE_IndicatorCheckBox, opt, painter)

    def mousePressEvent(self, e):
        from PySide6.QtCore import QRect
        pos = e.position().toPoint() if hasattr(e, "position") else e.pos()
        if self.logicalIndexAt(pos) == 0:
            sr = QRect(self.sectionViewportPosition(0), 0, self.sectionSize(0), self.height())
            if self._cb_rect(sr).contains(pos):
                _view_toggle_all(self._proxy); self.viewport().update(); return
        super().mousePressEvent(e)


def open_items_picker(page):
    """F2 على دليل الأصناف: نافذة اختيار بكل الأصناف الظاهرة؛ المختار بيتعلّم في الموديل."""
    from .cycle_widgets import TablePicker
    m = page.model; proxy = page.proxy
    rows = []
    for r in range(proxy.rowCount()):
        src = proxy.mapToSource(proxy.index(r, 0)).row(); row = m.rows[src]
        disp = " | ".join(str(x) for x in (row[1], row[2], row[3], row[4], row[5]) if x)   # كود/اسم/مقاس/نوع/فرز
        rows.append((row[0], disp, row[0] in m.checked))
    if not rows: return
    dlg = TablePicker(page.window(), "بحث واختيار أصناف", rows)
    if dlg.exec():
        m.checked = set(dlg.chosen); m._all_checked = False
        m.layoutChanged.emit(); m.headerDataChanged.emit(Qt.Horizontal, 0, 0)


def _view_toggle_all(proxy):
    m = proxy.sourceModel(); m._all_checked = not getattr(m, "_all_checked", False)
    if m._all_checked:
        m.checked = {m.rows[proxy.mapToSource(proxy.index(r, 0)).row()][0] for r in range(proxy.rowCount())}
    else:
        m.checked = set()
    m.layoutChanged.emit(); m.headerDataChanged.emit(Qt.Horizontal, 0, 0)


def make_table(model, proxy_cls=ColFilterProxy):
    proxy = proxy_cls(); proxy.setSourceModel(model); proxy.setFilterCaseSensitivity(Qt.CaseInsensitive); proxy.setFilterKeyColumn(-1)
    t = QTableView(); t.setModel(proxy); t.setAlternatingRowColors(True); t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection); t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSortingEnabled(False); t.verticalHeader().setVisible(False); t.verticalHeader().setDefaultSectionSize(26)
    t.setHorizontalHeader(_ViewHeader(t, proxy))
    hh = t.horizontalHeader(); hh.setStretchLastSection(True)
    hh.setToolTip("اضغط رأس العمود للتصفية (زي الإكسل) — ومربع أول عمود لتحديد الكل")
    hh.sectionClicked.connect(lambda col: _view_filter(t, proxy, col))   # كل الأعمدة = فلتر؛ التحديد في المربع
    return t, proxy


def _view_filter(t, proxy, col):
    """يفتح ديالوج فلتر إكسل لعمود في جدول الموديل/فيو"""
    m = proxy.sourceModel()
    seen = set(); vals = []
    for r in range(m.rowCount()):
        d = m.data(m.index(r, col), Qt.DisplayRole); v = "" if d is None else str(d)
        if v not in seen: seen.add(v); vals.append(v)
    if len(vals) <= 1: return
    from .cycle_widgets import _FilterDialog
    colname = str(m.headerData(col, Qt.Horizontal, Qt.DisplayRole) or "").replace("🔽 ", "").replace(" ▾", "").strip()
    cur = getattr(proxy, "col_allow", {}).get(col)
    dlg = _FilterDialog(t, colname, vals, cur)
    if dlg.exec():
        proxy.set_col(col, dlg.result())


class ItemDialog(QDialog):
    def __init__(self, parent=None, item_id=None, gs1_only=False):
        super().__init__(parent); self.item_id = item_id; self.gs1_only = gs1_only
        self.setWindowTitle("تعديل باركود GS1" if gs1_only else "صنف"); self.setMinimumWidth(480)
        from PySide6.QtWidgets import QScrollArea, QWidget as _QW, QVBoxLayout as _QV
        _inner = _QW(); f = QFormLayout(_inner)          # سكرول للحوار لو طويل (مايتقصّش)
        _sc = QScrollArea(); _sc.setWidgetResizable(True); _sc.setWidget(_inner); _sc.setFrameShape(QScrollArea.NoFrame)
        _out = _QV(self); _out.setContentsMargins(0, 0, 0, 0); _out.addWidget(_sc)
        self.resize(520, 660); self.setMaximumHeight(780)
        self.w = {}
        for key, label in (("code", "الكود"), ("gs1", "باركود GS1"), ("name", "الاسم"), ("size", "المقاس"), ("category", "الفئة العامة"),
                           ("kind", "النوع (أرضيات/حوائط/ديكور)"), ("sorting", "الفرز (أول/ثاني/تجاري/رابع)"),
                           ("pricing_spec", "مواصفات التسعير"), ("color", "اللون")):
            self.w[key] = QLineEdit(); f.addRow(label, self.w[key])
        for key, label in (("tiles_per_box", "عدد البلاطات في الكرتونة"), ("meters_per_box", "المتر المربع في الكرتونة"), ("price", "سعر المتر (ج.م)"),
                           ("price_usd", "سعر التصدير للمتر ($)"), ("min_stock", "حد الطلب (م²) — تنبيه لو الرصيد قل عنه")):
            sp = QDoubleSpinBox(); sp.setRange(0, 10_000_000); sp.setDecimals(3 if key not in ("price", "price_usd", "min_stock") else 2); self.w[key] = sp; f.addRow(label, sp)
        self.active = QCheckBox("نشط"); self.active.setChecked(True); f.addRow("", self.active)
        from . import cf_widgets as _cfw
        self._cf = _cfw.inputs("item"); _cfw.add_to_form(f, self._cf)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED}"); f.addRow(self.err)
        f.addRow(theme.btn("حفظ", "primary", self.save), theme.btn("إلغاء", "", self.reject))
        if item_id:
            with db.session() as s:
                it = s.get(Item, item_id)
                for k, w in self.w.items():
                    v = getattr(it, k); w.setValue(v) if isinstance(w, QDoubleSpinBox) else w.setText(v or "")
                self.active.setChecked(it.active)
                _cfw.load(self._cf, it)
        if gs1_only:                      # صفحة GS1: الـ GS1 بس اللي يتعدّل، باقي الحقول مقفولة
            for k, w in self.w.items():
                if k != "gs1": w.setEnabled(False)
            self.active.setEnabled(False)
            for _l, _w in (self._cf or {}).items():
                try: _w.setEnabled(False)
                except Exception: pass
            self.w["gs1"].setFocus()

    def save(self):
        code = self.w["code"].text().strip()
        if not code: self.err.setText("الكود مطلوب"); return
        gs1 = self.w["gs1"].text().strip()
        if gs1 and not gs1.isdigit(): self.err.setText("باركود GS1 لازم أرقام بس"); return
        # بنسمح برقم قصير مؤقت (زي «1») — بيظهر في قايمة «من غير GS1» لحد ما يتكتب الكامل
        with db.session() as s:
            dup = s.scalar(select(Item).where(Item.code == code))
            if dup and dup.id != self.item_id: self.err.setText("الكود ده موجود"); return
            it = s.get(Item, self.item_id) if self.item_id else Item(code=code)
            if not self.item_id: s.add(it)
            for k, w in self.w.items():
                setattr(it, k, w.value() if isinstance(w, QDoubleSpinBox) else w.text().strip())
            it.sorting = sv.canon_sorting(it.sorting)
            it.active = self.active.isChecked()
            from . import cf_widgets as _cfw
            _cfw.save(it, self._cf); s.commit()
        self.accept()


class ItemsPage(QWidget):
    TITLE = "دليل أصناف المبيعات"; SUB = "كل أصناف الشركة بالكود والباركود والمقاس والفرز والسعر بالجنيه وسعر التصدير بالدولار"
    GS1_MODE = False   # أزرار GS1 (استيراد/تعديل/نسخ) تظهر بس في صفحة GS1 المستقلة؛ والأسعار بقت في «تعديل أسعار الأصناف»
    COLS = COLS                 # أعمدة الجدول (دليل التصدير بيغيّرها لسعر الدولار)
    CF_ENTITY = "item"          # كيان الحقول الإضافية (منفصل لكل شاشة)
    EDIT_PRICE_COL = None       # لو محدّد: index عمود السعر اللي يتعدّل مباشرة
    SORT_FILTER = None          # لو محدّد: set بالفرزات المسموحة (دليل التصدير = أول/ثاني)
    SHOW_STOCK = True           # عمود «الرصيد (كرتونة)» من مخزن الإنتاج التام (دليل المبيعات بس)

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self)
        from . import cycle_widgets as cw
        self.count = QLabel(""); self.count.setStyleSheet("color:#CCFBF1;font-weight:bold;background:transparent")
        v.addWidget(cw.banner(self.TITLE, self.SUB, [self.count, theme.btn("↻ تحديث", "", lambda: self.reload())])); v.addSpacing(4)
        from .cycle_widgets import Kpis
        self.kpis = Kpis(6); v.addWidget(self.kpis)
        bar = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث: كود / اسم / باركود / مقاس / لون ..."); bar.addWidget(self.q, 1)
        self.only = QCheckBox("النشط بس"); self.only.setChecked(True); bar.addWidget(self.only)
        self.no_gs1 = QCheckBox("من غير GS1 بس"); bar.addWidget(self.no_gs1)
        self.b_clear_filters = theme.btn("🧹 إلغاء التصفية", "", self._clear_item_filters); bar.addWidget(self.b_clear_filters)
        self.can_edit = sv.can(user, "items")
        if self.can_edit:
            bar.addWidget(theme.btn("＋ إضافة صنف جديد", "", self.new))
            bar.addWidget(theme.btn("✎ تعديل الصنف", "", self.edit))
            bar.addWidget(theme.btn("🗑 حذف أصناف", "danger", self.delete_items))
        v.addLayout(bar)
        self.model = ItemsModel([], self.COLS, self.CF_ENTITY); self.table, self.proxy = make_table(self.model); v.addWidget(self.table)
        if self.EDIT_PRICE_COL is not None:       # تعديل السعر (الدولار) مباشرة في دليل التصدير
            self.model.editable_cols = {self.EDIT_PRICE_COL}; self.model.can_edit = self.can_edit
            self.table.setEditTriggers(QAbstractItemView.DoubleClicked | QAbstractItemView.SelectedClicked | QAbstractItemView.EditKeyPressed)
        self.proxy.setDynamicSortFilter(False)      # أسرع وقت التعليم بالتشيك بوكس على آلاف الأصناف
        tt.bar_buttons(bar, self, self.table, "الأصناف", self.imp, self.can_edit, print_slot=self.print_checked)
        if self.can_edit:
            bar.addWidget(theme.btn("نموذج الاستيراد", "", self.template))
            if self.GS1_MODE:
                bar.addWidget(theme.btn("⬆ استيراد باركود GS1", "", self.imp_gs1))
        if self.GS1_MODE:
            bar2 = QHBoxLayout(); bar2.addWidget(theme.btn("نسخ GS1", "", self.copy_gs1))
            if self.can_edit: bar2.addWidget(theme.btn("تعديل / إضافة GS1", "", self.edit_gs1))
            bar2.addStretch(); v.insertLayout(v.indexOf(self.table), bar2)
        hd = self.table.horizontalHeader(); hd.setSectionResizeMode(QHeaderView.Interactive)
        for i, w in enumerate((150, 130, 160, 80, 70, 70, 110, 90, 90, 70)): self.table.setColumnWidth(i, w)
        # تأخير بسيط للبحث: مايفلترش إلا لما تبطّل كتابة (عشان مايهنجش على آلاف الأصناف)
        self._search_timer = QTimer(self); self._search_timer.setSingleShot(True); self._search_timer.setInterval(280)
        self._search_timer.timeout.connect(lambda: self.proxy.setFilterFixedString(self.q.text()))
        self.q.textChanged.connect(lambda *_: self._search_timer.start())
        self.only.toggled.connect(self.reload); self.no_gs1.toggled.connect(self.reload)
        self.table.setSelectionMode(QAbstractItemView.ExtendedSelection)
        if self.EDIT_PRICE_COL is None:           # في دليل التصدير الدبل-كليك بيعدّل خانة السعر مش بيفتح الديالوج
            self.table.doubleClicked.connect(lambda *_: self.edit())
        self._loaded = False; self._loading = False
        self.reload()

    def refresh(self, *_):
        """بينده من التنقّل — بيحمّل مرة واحدة بس (عشان مايعيدش تحميل آلاف الأصناف كل مرة = هنج)."""
        if not self._loaded: self.reload()

    def _clear_item_filters(self):
        """يمسح فلاتر أعمدة دليل الأصناف + البحث النصي ويرجّع كل الأصناف."""
        self.proxy.clear_cols(); self.q.clear(); self.proxy.setFilterFixedString("")

    def reload(self, *_):
        if self._loading: return                          # منع إعادة الدخول (كليك مرتين بسرعة)
        self._loading = True
        try:
            rows = load_items(self.only.isChecked(), self.COLS)
            if self.SHOW_STOCK:          # رصيد مخزن الإنتاج التام (كرتونة) لكل صنف
                try:
                    from .. import warehouses as _wh
                    fin = _wh.wh_by_kind("finished")
                    self.model.stock = {b["item_id"]: b["boxes"] for b in _wh.balances(fin["id"])} if fin else {}
                except Exception:
                    self.model.stock = {}
            if self.no_gs1.isChecked(): rows = [r for r in rows if gs1_missing(r[10])]   # r[10] = GS1 (فاضي أو قصير = ناقص)
            if self.SORT_FILTER:          # دليل التصدير: أول/ثاني بس
                from ..services import canon_sorting
                rows = [r for r in rows if canon_sorting(r[5]) in self.SORT_FILTER]   # r[5] = الفرز
            self.model.beginResetModel(); self.model.rows = rows; self.model.endResetModel()
            self.count.setText(f"{len(self.model.rows):,} صنف")
            from .. import cycle as cy
            st = cy.item_stats()
            self.kpis.set([("إجمالي الأصناف", st["total"], "#0F172A"), ("أصناف نشطة", st["active"], theme.GREEN), ("أصناف موقوفة", st["disabled"], theme.RED),
                           ("أرضيات", st["floors"], "#1D4ED8"), ("حوائط", st["walls"], "#7C3AED"), ("ديكور", st["decor"], theme.AMBER)])
            self._loaded = True
        finally:
            self._loading = False

    def _sel(self):
        i = self.table.currentIndex()
        return self.model.rows[self.proxy.mapToSource(i).row()][0] if i.isValid() else None

    def _sel_rows(self):
        rs = sorted({self.proxy.mapToSource(i).row() for i in self.table.selectionModel().selectedRows()})
        return [self.model.rows[r] for r in rs]

    def bulk_price(self):
        if not self.can_edit:
            return
        from .bulk_dialogs import ask_bulk
        r = ask_bulk(self, "⚡ تحديث أسعار جماعي",
                     [("field", "السعر", "select", ["سعر محلي", "سعر تصدير ($)"]),
                      ("mode", "نوع التغيير", "select", ["نسبة %", "إضافة/خصم مبلغ", "سعر ثابت جديد"]),
                      ("amount", "القيمة", "num", None),
                      ("category", "الفئة (سيبها فاضية = كل الأصناف)", "text", None)],
                     "نسبة % = 10 يرفع كل الأسعار 10%. إضافة = -5 يخصم 5 جنيه. سعر ثابت = يحط نفس السعر للكل.")
        if not r:
            return
        field = "price_usd" if r["field"] == "سعر تصدير ($)" else "price"
        mode = {"نسبة %": "percent", "إضافة/خصم مبلغ": "add", "سعر ثابت جديد": "set"}.get(r["mode"], "percent")
        try:
            n = sv.bulk_update_prices(field, mode, float(r["amount"] or 0), category=r["category"])
        except Exception as e:
            theme.warn(self, str(e)[:200], "خطأ"); return
        theme.info(self, f"تم تحديث أسعار {n} صنف", "تم"); self.reload()

    def copy_gs1(self):
        rows = self._sel_rows()
        if not rows: theme.info(self, "اختار صنف أو أكتر الأول"); return
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText("\n".join((r[10] or "") for r in rows))
        theme.info(self, f"اتنسخ {len(rows)} كود GS1 — الصقه في أي مكان (Ctrl+V)", "نسخ")

    def edit_gs1(self):
        rows = self._sel_rows() or [r for r in self.model.rows if gs1_missing(r[10])][:300]
        if not rows: theme.info(self, "كل الأصناف ليها GS1 ✓ — اختار صنف لو عايز تعدّل كوده"); return
        from .gs1_dialog import Gs1Dialog
        d = Gs1Dialog([(r[1], f"{r[2]} {r[3]} {r[5]}".strip(), r[10]) for r in rows], self, "تعديل / إضافة GS1")
        if d.exec() and d.result:
            n = sv.set_items_gs1(d.result); self.reload(); theme.info(self, f"اتحفظ GS1 لـ {n} صنف", "تم")

    def new(self):
        if ItemDialog(self).exec(): self.reload()

    def edit(self):
        if not self.can_edit: return
        ids = self.model.checked_ids()
        iid = ids[0] if ids else self._sel()                 # الصنف المعلَّم بالتشيك بوكس الأول، وإلا الصف المختار
        if iid is None: theme.info(self, "علّم الصنف بالمربع جنب الكود (أو اختر سطر) وبعدين «تعديل»"); return
        if len(ids) > 1: theme.info(self, "التعديل لصنف واحد — هيتفتح أول صنف معلّم.")
        if not getattr(self, "_edit_pw_ok", False):
            if not ask_password(self, self.user, "تعديل صنف — باسورد تعديل الصنف", pw_key="item_edit_pw_hash"): return
            self._edit_pw_ok = True                         # نسأل مرة واحدة في الجلسة
        if ItemDialog(self, iid, gs1_only=self.GS1_MODE).exec(): self.reload()

    def delete_items(self):
        if not self.can_edit: return
        ids = self.model.checked_ids() or [r[0] for r in self._sel_rows()]
        if not ids:
            theme.info(self, "علّم الأصناف اللي عايز تحذفها بالمربع جنب الكود الأول."); return
        if not theme.ask(self, f"متأكد تحذف {len(ids)} صنف؟\nالأصناف اللي عليها فواتير أو حركات مش هتتحذف — هتتعمل «معطل» بدل الحذف."):
            return
        if not ask_password(self, self.user, "حذف أصناف — باسورد تعديل الصنف", pw_key="item_edit_pw_hash"):
            return
        deleted, skipped = sv.delete_items(ids)
        self.reload()
        msg = f"اتحذف {deleted} صنف."
        if skipped: msg += f"\n{skipped} صنف عليهم حركات — اتعملوا «معطل» بدل الحذف (عشان الفواتير القديمة متبوظش)."
        theme.info(self, msg, "تم")

    def print_checked(self):
        """طباعة الأصناف المعلَّمة بس (عشان الطباعة الكاملة لآلاف الأصناف بتعلّق)"""
        ids = set(self.model.checked_ids())
        if ids:
            rows = [r for r in self.model.rows if r[0] in ids]
        else:
            vis = self.proxy.rowCount()
            if vis > 400:
                theme.info(self, "علّم الأصناف اللي عايز تطبعها بالمربع جنب الكود الأول،\nأو فلتر القايمة لأصناف أقل — طباعة آلاف الأصناف مرة واحدة بتاخد وقت طويل."); return
            src_rows = [self.proxy.mapToSource(self.proxy.index(r, 0)).row() for r in range(vis)]
            rows = [self.model.rows[r] for r in src_rows]
        if not rows:
            theme.info(self, "مفيش أصناف للطباعة"); return
        head = ["الكود", "الاسم", "المقاس", "النوع", "الفرز", "اللون", "م²/كرتونة", "سعر المتر", "مواصفات التسعير", "GS1", "الحالة"]
        out = [[r[1], r[2], r[3] or "", r[4] or "", r[5] or "", r[6] or "", f"{(r[7] or 0):g}",
                f"{(r[8] or 0):,.2f}", r[9] or "", r[10] or "", "نشط" if r[11] else "معطل"] for r in rows]
        tt.print_html(self, "دليل أصناف المبيعات", tt.table_html("دليل أصناف المبيعات", head, out, f"{len(out)} صنف"), landscape=False)

    def imp(self):
        from . import import_dialog as imp
        if imp.run(self, self.user, "دليل أصناف المبيعات", sv.import_items): self.reload()

    def imp_gs1(self):
        """استيراد ملف GS1 الرسمي (من مصلحة GS1) — بيربط الباركود بالصنف عن طريق Sku Number، وما بيعملش أصناف جديدة"""
        from . import import_dialog as impd
        if impd.run(self, self.user, "باركود GS1", sv.import_gs1): self.reload()

    def template(self):
        from . import import_dialog as imp
        head = ["كود الصنف", "اسم الصنف", "باركود GS1", "المقاس", "الفئة العامة", "النوع", "الفرز", "مواصفات التسعير", "اللون",
                "البلاطات", "المتر", "السعر", "السعر بالدولار", "حد الطلب (م2)", "الحالة"]
        ex = [["1010101", "بورسلين ماربل وايت 60×60", "6221234567890", "60×60", "بورسلين", "أرضيات", "أول", "عادي", "أبيض", 4, 1.44, 285, 6.5, 500, "نشط"]]
        imp.save_template(self, "دليل الأصناف", head, ex, notes=(
            "كود الصنف إجباري — لو الكود موجود الصنف بيتحدّث، ولو جديد بيتضاف.",
            "الصنف الجديد لازم يبقى ليه اسم.",
            "السعر بالجنيه للمتر، و«السعر بالدولار» ده سعر التصدير للمتر.",
            "لو سبت خانة السعر فاضية، السعر القديم بيفضل زي ما هو (مش بيتمسح).",
            "المتر = السعة المترية للكرتونة (م2).",
            "«حد الطلب (م2)»: لو رصيد الصنف قل عنه بيظهر تنبيه في الجرس (فاضي = من غير تنبيه).",
            "الحالة: نشط أو معطل."), choices={"الحالة": ["نشط", "معطل"], "الفرز": ["أول", "ثاني", "تجاري", "رابع"]})

class ItemPicker(QDialog):
    """نافذة بحث عن صنف (تتفتح من الفاتورة). تعدد اختيار: علّم كذا صنف بالتشيك بوكس + Enter → بترجّع picked_ids.
    وبترجّع picked (أول واحد) للتوافق مع الكود القديم. المحلي بيعرض كل الفرزات؛ التصدير أول وتاني بس + زرار لإظهار التجاري/الرابع."""
    def __init__(self, parent=None, text="", export=False):
        super().__init__(parent); self.setWindowTitle("اختار صنف (تقدر تعلّم كذا صنف)"); self.resize(960, 600)
        self.picked = None; self.picked_ids = []; self.export = export
        v = QVBoxLayout(self)
        self.q = QLineEdit(text); self.q.setPlaceholderText("اكتب جزء من الكود أو الاسم أو اللون أو المقاس..."); v.addWidget(self.q)
        self.model = ItemsModel(load_items(True)); self.table, self.proxy = make_table(self.model); v.addWidget(self.table)
        for i, w in enumerate((150, 130, 120, 80, 70, 70, 100, 80, 80, 60)): self.table.setColumnWidth(i, w)
        self.proxy.setDynamicSortFilter(False)      # مايعيدش الفلترة/الترتيب وقت التعليم بالتشيك بوكس (أسرع بكتير على آلاف الأصناف)
        # تأخير بسيط للبحث: مايفلترش إلا لما تبطّل كتابة (عشان مايهنجش)
        self._ptimer = QTimer(self); self._ptimer.setSingleShot(True); self._ptimer.setInterval(260)
        self._ptimer.timeout.connect(lambda: self.proxy.setFilterFixedString(self.q.text()))
        self.q.textChanged.connect(lambda *_: self._ptimer.start()); self.proxy.setFilterFixedString(text)
        self.table.doubleClicked.connect(lambda *_: self.pick())
        self.q.returnPressed.connect(self.pick)
        # التصدير: أول وتاني بس افتراضيًا + زرار لإظهار التجاري/الرابع. المحلي: كل الفرزات
        bar = QHBoxLayout()
        self.show_all = QCheckBox("إظهار الفرز التجاري والرابع")
        self.show_all.setChecked(not export)                       # المحلي = كل الفرزات، التصدير = أول/تاني بس
        self.show_all.toggled.connect(self._apply_sort_filter)
        if export: bar.addWidget(self.show_all)                    # الزرار يبان في التصدير بس
        bar.addWidget(theme.hint("علّم الأصناف بالمربعات ودوس «إضافة المحدّدة» أو Enter — أو دوس مرتين على صنف واحد."))
        bar.addStretch()
        bar.addWidget(theme.btn("✓ إضافة المحدّدة (Enter)", "primary", self.pick))
        bar.addWidget(theme.btn("إلغاء", "", self.reject)); v.addLayout(bar)
        self._apply_sort_filter(); self.q.setFocus()

    def _sort_col(self):
        return next((i for i, (k, _) in enumerate(COLS) if k == "sorting"), 4)

    def _apply_sort_filter(self, *_):
        col = self._sort_col()
        if self.show_all.isChecked():
            self.proxy.set_col(col, None)
        else:                                       # أول وتاني بس
            from .. import services as sv
            vals = {str(r[col + 1]) for r in self.model.rows if r[col + 1]}
            allowed = {v for v in vals if sv.canon_sorting(v) in ("أول", "ثاني")}
            self.proxy.set_col(col, allowed)

    def pick(self):
        ids = list(self.model.checked_ids())          # المعلَّم بالتشيك بوكس الأول
        if not ids:
            i = self.table.currentIndex()
            if not i.isValid() and self.proxy.rowCount(): i = self.proxy.index(0, 0)
            if i.isValid(): ids = [self.model.rows[self.proxy.mapToSource(i).row()][0]]
        if ids:
            self.picked_ids = ids; self.picked = ids[0]; self.accept()


class ItemsGs1Page(ItemsPage):
    """دليل أصناف المبيعات (GS1): نفس الدليل بس مفتوح على الأصناف اللي ناقصها باركود GS1 + أزرار إدارة GS1"""
    TITLE = "دليل أصناف المبيعات (GS1)"; SUB = "الأصناف اللي ناقصها باركود GS1 — لازم يتكتب قبل إرسال الفواتير للضرائب"
    GS1_MODE = True
    SHOW_STOCK = False

    def __init__(self, user):
        super().__init__(user); self.no_gs1.setChecked(True)


class ExportItemsPage(ItemsPage):
    """دليل أصناف التصدير — نفس أصناف الشركة بس بالتركيز على سعر التصدير بالدولار للمتر.
    نفس كل وظائف دليل المبيعات (نشط/تصفية/إضافة/تعديل/حذف/استيراد/تصدير/طباعة/نموذج)."""
    TITLE = "دليل أصناف التصدير"
    SUB = "أصناف التصدير (الفرز الأول والثاني) بسعر المتر بالدولار ($) — دوس على خانة السعر لتعديله مباشرة، أو استورد قايمة بالدولار"
    GS1_MODE = False
    CF_ENTITY = "item_export"
    COLS = EXPORT_COLS                                  # سعر الدولار بدل الجنيه
    SHOW_STOCK = False                                  # التصدير بياخد من مخزن CPS مش الإنتاج التام
    EDIT_PRICE_COL = 7                                  # عمود «سعر التصدير ($)» يتعدّل مباشرة
    SORT_FILTER = {"أول", "ثاني"}                        # التصدير = أول وثاني بس
