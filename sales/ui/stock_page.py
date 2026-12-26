"""أرصدة المخزون: الرصيد = رصيد افتتاحي + وارد ± تسويات − مبيعات + مرتجعات"""
from ..table_reader import FILE_FILTER
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QComboBox, QCheckBox, QTableWidget, QTableWidgetItem,
                               QAbstractItemView, QDialog, QFormLayout, QDoubleSpinBox, QDateEdit, QLabel, QFileDialog, QHeaderView)
from sqlalchemy import select
from .. import db, services as sv
from ..models import Warehouse, Item, StockMove
from . import theme, table_tools as tt
from .items_page import ItemPicker

KINDS = ["وارد", "رصيد افتتاحي", "تسوية"]


def warehouses_combo(all_label="كل المخازن"):
    c = QComboBox()
    if all_label: c.addItem(all_label, None)
    with db.session() as s:
        for w in s.scalars(select(Warehouse).where(Warehouse.active == True).order_by(Warehouse.id)): c.addItem(w.name, w.id)  # noqa
    return c


class StockMoveDialog(QDialog):
    def __init__(self, user, parent=None):
        super().__init__(parent); self.user = user; self.item_id = None; self.setWindowTitle("إضافة رصيد / وارد / تسوية"); self.setMinimumWidth(480)
        f = QFormLayout(self)
        h = QHBoxLayout(); self.item = QLineEdit(); self.item.setReadOnly(True); self.item.setPlaceholderText("دوس «اختيار صنف»")
        h.addWidget(self.item, 1); h.addWidget(theme.btn("اختيار صنف", "", self.pick)); f.addRow("الصنف", h)
        self.wh = warehouses_combo(None)
        if self.wh.count() > 1: f.addRow("المخزن", self.wh)
        self.kind = QComboBox(); self.kind.addItems(KINDS); f.addRow("نوع الحركة", self.kind)
        self.qty = QDoubleSpinBox(); self.qty.setRange(-1e9, 1e9); self.qty.setDecimals(2); self.qty.setSuffix(" م2"); f.addRow("الكمية", self.qty)
        self.boxes = QDoubleSpinBox(); self.boxes.setRange(-1e9, 1e9); self.boxes.setDecimals(0); f.addRow("الكراتين", self.boxes)
        self.date = QDateEdit(QDate.currentDate()); self.date.setCalendarPopup(True); self.date.setDisplayFormat("yyyy-MM-dd"); f.addRow("التاريخ", self.date)
        self.notes = QLineEdit(); self.notes.setPlaceholderText("مثلاً: إذن استلام رقم ..."); f.addRow("ملاحظات", self.notes)
        f.addRow(theme.hint("التسوية بالسالب بتنقص الرصيد (مثلاً كسر أو جرد)."))
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED}"); f.addRow(self.err)
        f.addRow(theme.btn("حفظ", "primary", self.save), theme.btn("إلغاء", "", self.reject))
        self.boxes.valueChanged.connect(self.from_boxes)

    def pick(self):
        d = ItemPicker(self)
        if d.exec() and d.picked:
            self.item_id = d.picked
            with db.session() as s: it = s.get(Item, self.item_id); self.item.setText(f"{it.code} — {it.name} {it.size}"); self.mpb = it.meters_per_box

    def from_boxes(self, b):
        if getattr(self, "mpb", 0) and not self.qty.value(): self.qty.setValue(round(b * self.mpb, 2))

    def save(self):
        try:
            sv.add_stock_move(self.item_id, self.wh.currentData(), self.qty.value(), self.boxes.value(), self.kind.currentText(),
                              self.date.date().toPython(), self.notes.text().strip(), self.user.username)
        except ValueError as e: self.err.setText(str(e)); return
        self.accept()


class MovesDialog(QDialog):
    def __init__(self, code, name, parent=None):
        super().__init__(parent); self.setWindowTitle(f"حركة الصنف {code}"); self.resize(1000, 600)
        v = QVBoxLayout(self); v.addWidget(theme.title(f"حركة الصنف {code} — {name}"))
        self.t = QTableWidget(0, 8); self.t.setHorizontalHeaderLabels(["التاريخ", "المخزن", "الحركة", "المرجع", "وارد م2", "منصرف م2", "الرصيد", "المستخدم"])
        self.t.verticalHeader().setVisible(False); self.t.setEditTriggers(QAbstractItemView.NoEditTriggers); self.t.horizontalHeader().setStretchLastSection(True)
        bal = 0.0; rows = sv.stock_moves(code); self.t.setRowCount(len(rows))
        for r, m in enumerate(rows):
            bal += m[5] or 0
            for c, val in enumerate((f"{m[0]:%Y-%m-%d}", m[3], m[4], m[7], f"{m[5]:,.2f}" if m[5] > 0 else "", f"{-m[5]:,.2f}" if m[5] < 0 else "", f"{bal:,.2f}", m[8])):
                self.t.setItem(r, c, QTableWidgetItem(val))
        v.addWidget(self.t)
        h = QHBoxLayout(); tt.bar_buttons(h, self, self.t, f"حركة الصنف {code}"); h.addStretch(); h.addWidget(theme.btn("إغلاق", "", self.accept)); v.addLayout(h)


class StockPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user; self.can_edit = sv.can(user, "warehouses")
        v = QVBoxLayout(self)
        from . import cycle_widgets as cw
        self.sum = QLabel(""); self.sum.setStyleSheet("color:#FEF3C7;font-weight:bold;background:transparent")
        v.addWidget(cw.banner("أرصدة المخزون", "رصيد كل صنف بالكراتين والأمتار — بيتخصم أول ما المخزن يصرف إذن التسليم", [self.sum], "#92400E"))
        bar = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث: كود / اسم / باركود"); bar.addWidget(self.q, 1)
        self.wh = warehouses_combo(); bar.addWidget(self.wh)
        self.nz = QCheckBox("اللي ليه رصيد بس"); self.nz.setChecked(True); bar.addWidget(self.nz)
        v.addLayout(bar)
        bar2 = QHBoxLayout()
        if self.can_edit:
            bar2.addWidget(theme.btn("+ إضافة رصيد / وارد / تسوية", "primary", self.add))
            bar2.addWidget(theme.btn("نموذج ملف الأرصدة", "", self.template))
        bar2.addWidget(theme.btn("حركة الصنف", "", self.moves))
        self.t = QTableWidget(0, 7); self.t.setHorizontalHeaderLabels(["كود الصنف", "الصنف", "المقاس", "الفرز", "المخزن", "الرصيد م2", "الكراتين"])
        tt.bar_buttons(bar2, self, self.t, "أرصدة المخزون", self.imp, self.can_edit)
        bar2.addStretch(); v.addLayout(bar2)
        self.t.setAlternatingRowColors(True); self.t.setSelectionBehavior(QAbstractItemView.SelectRows); self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        if sv.single_warehouse(): self.wh.hide(); self.t.setColumnHidden(4, True)
        self.t.verticalHeader().setVisible(False); self.t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for i, w in enumerate((150, 300, 90, 80, 150, 110)): self.t.setColumnWidth(i, w)
        v.addWidget(self.t)
        v.addWidget(theme.hint("الفاتورة النهائية بتخصم من المخزن لوحدها، والمرتجع المعتمد بيرجّع، والإلغاء بيعكس الحركة. الرصيد الأحمر = سالب."))
        self.q.textChanged.connect(self.reload); self.wh.currentIndexChanged.connect(self.reload); self.nz.toggled.connect(self.reload)
        self.t.doubleClicked.connect(lambda *_: self.moves()); self.reload()

    def reload(self, *_):
        rows = sv.stock_balances(self.wh.currentData(), self.q.text().strip(), self.nz.isChecked())
        self.t.setRowCount(len(rows)); tq = 0.0
        for r, row in enumerate(rows):
            vals = (row[1], row[2], row[3], row[4], row[5], f"{row[6]:,.2f}", f"{row[7]:,.0f}")
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val or ""); self.t.setItem(r, c, it)
                if c >= 5:
                    it.setTextAlignment(Qt.AlignCenter)
                    if row[6] < 0: it.setForeground(QBrush(QColor(theme.RED)))
            tq += row[6]
        self.sum.setText(f"{len(rows):,} صنف/مخزن — إجمالي {tq:,.2f} م2")

    def add(self):
        if StockMoveDialog(self.user, self).exec(): self.reload()

    def moves(self):
        r = self.t.currentRow()
        if r < 0: theme.info(self, "اختار صنف الأول"); return
        MovesDialog(self.t.item(r, 0).text(), self.t.item(r, 1).text(), self).exec()

    def template(self):
        p, _ = QFileDialog.getSaveFileName(self, "نموذج ملف الأرصدة", "نموذج_أرصدة_المخزون.xlsx", "Excel (*.xlsx)")
        if not p: return
        tt.write_xlsx(p, "الأرصدة", sv.STOCK_IMPORT_COLS, [["كود الصنف", "المخزن الرئيسي", 500, 0, "", "رصيد أول المدة"]])
        theme.info(self, "اتحفظ النموذج:\n" + p, "تم")

    def imp(self):
        p, _ = QFileDialog.getOpenFileName(self, "ملف الأرصدة", "", FILE_FILTER)
        if not p: return
        kind = "رصيد افتتاحي" if theme.ask(self, "الملف ده رصيد افتتاحي (أول المدة)؟\n«لا» = هيتسجّل كوارد.") else "وارد"
        try: r = sv.import_stock(p, kind, self.user.username)
        except Exception as e: theme.warn(self, f"الملف مش مفهوم: {e}"); return
        msg = f"اتسجّل {r['added']:,} سطر كـ «{kind}»."
        if r["errors"]: msg += f"\n\nمشاكل ({len(r['errors'])}):\n" + "\n".join(r["errors"][:15])
        theme.info(self, msg, "استيراد الأرصدة"); self.reload()


# ===================================================================== تحويل بين المخازن
class WarehouseTransferPage(QWidget):
    """تحويل رصيد صنف من مخزن لمخزن (حركتين مربوطتين: صادر من المصدر + وارد للهدف)."""
    def __init__(self, user):
        super().__init__(); self.user = user; self.item_id = None
        v = QVBoxLayout(self); v.addWidget(theme.h2("تحويل بين المخازن"))
        v.addWidget(theme.hint("حوّل كمية صنف من مخزن لمخزن تاني. البرنامج بيتأكد إن الرصيد في المخزن المصدر يكفي."))
        f = QFormLayout()
        self.from_wh = warehouses_combo(all_label=None); f.addRow("من مخزن", self.from_wh)
        self.to_wh = warehouses_combo(all_label=None); f.addRow("إلى مخزن", self.to_wh)
        rowi = QHBoxLayout(); self.item = QLineEdit(); self.item.setReadOnly(True); self.item.setPlaceholderText("اختار الصنف…")
        rowi.addWidget(self.item, 1); rowi.addWidget(theme.btn("🔍 اختيار صنف", "", self.pick)); f.addRow("الصنف", rowi)
        self.qty = QDoubleSpinBox(); self.qty.setRange(0, 1e9); self.qty.setDecimals(2); self.qty.setGroupSeparatorShown(True); f.addRow("الكمية (م²)", self.qty)
        self.boxes = QDoubleSpinBox(); self.boxes.setRange(0, 1e9); self.boxes.setDecimals(2); f.addRow("الكراتين", self.boxes)
        self.date = QDateEdit(QDate.currentDate()); self.date.setCalendarPopup(True); self.date.setDisplayFormat("yyyy-MM-dd"); f.addRow("التاريخ", self.date)
        self.notes = QLineEdit(); f.addRow("ملاحظات", self.notes)
        v.addLayout(f)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED}"); v.addWidget(self.err)
        b = QHBoxLayout(); b.addWidget(theme.btn("↔ تنفيذ التحويل", "primary", self.do_transfer)); b.addStretch()
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "تحويلات المخازن"))); v.addLayout(b)
        self.t = QTableWidget(0, 7); self.t.setHorizontalHeaderLabels(["التاريخ", "الصنف", "من/إلى", "الاتجاه", "م²", "كراتين", "بواسطة"])
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers); self.t.setLayoutDirection(Qt.RightToLeft)
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); v.addWidget(self.t, 1)

    def refresh(self): pass

    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "_loaded", False): self._loaded = True; self.reload()

    def pick(self):
        d = ItemPicker(self)
        if d.exec() and d.picked:
            self.item_id = d.picked
            with db.session() as s:
                it = s.get(Item, self.item_id); self.item.setText(f"{it.code} — {it.name} {it.size or ''}"); self._code = it.code

    def do_transfer(self):
        self.err.setText("")
        if not self.item_id: self.err.setText("اختار الصنف الأول"); return
        try:
            sv.transfer_stock(self._code, self.from_wh.currentData(), self.to_wh.currentData(),
                              self.qty.value(), self.boxes.value(), self.user.username,
                              self.date.date().toPython(), self.notes.text().strip())
        except ValueError as e:
            self.err.setText(str(e)); return
        theme.info(self, "تم التحويل بنجاح.", "تحويل بين المخازن")
        self.qty.setValue(0); self.boxes.setValue(0); self.notes.clear(); self.reload()

    def reload(self, *_):
        from sqlalchemy import select as _sel
        with db.session() as s:
            rows = list(s.scalars(_sel(StockMove).where(StockMove.kind.in_(["تحويل صادر", "تحويل وارد"]))
                                  .order_by(StockMove.id.desc()).limit(300)))
            data = []
            for m in rows:
                it = s.get(Item, m.item_id); wh = s.get(Warehouse, m.warehouse_id)
                data.append((str(m.date), f"{it.code if it else ''} — {it.name if it else ''}", wh.name if wh else "",
                             m.kind, f"{abs(m.qty):,.2f}", f"{abs(m.boxes):,.2f}", m.created_by or ""))
        self.t.setRowCount(len(data))
        for r, row in enumerate(data):
            for c, val in enumerate(row):
                self.t.setItem(r, c, QTableWidgetItem(str(val)))


# ===================================================================== جرد المخزن
class StocktakePage(QWidget):
    """جرد المخزن: حمّل أصناف المخزن برصيدها الدفتري، اكتب الفعلي، ورحّل → بيعمل تسوية بالفرق."""
    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.addWidget(theme.h2("جرد المخزن"))
        v.addWidget(theme.hint("اختار المخزن وحمّل الأصناف، اكتب الكمية الفعلية جنب كل صنف، وبعدين «ترحيل الجرد» — هيعمل تسوية بفرق (الفعلي − الدفتري)."))
        b = QHBoxLayout(); b.addWidget(QLabel("المخزن")); self.wh = warehouses_combo(all_label=None); b.addWidget(self.wh)
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث بالكود/الاسم…"); self.q.setMaximumWidth(260); b.addWidget(self.q)
        b.addWidget(theme.btn("تحميل الأصناف", "primary", self.load)); b.addStretch()
        b.addWidget(theme.btn("✓ ترحيل الجرد", "green", self.post))
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "جرد المخزن"))); v.addLayout(b)
        self.t = QTableWidget(0, 6); self.t.setHorizontalHeaderLabels(["الكود", "الاسم", "المقاس", "الفرز", "الرصيد الدفتري (م²)", "الفعلي (م²)"])
        self.t.setLayoutDirection(Qt.RightToLeft); self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        v.addWidget(self.t, 1); self.lbl = theme.hint(""); v.addWidget(self.lbl)

    def refresh(self): pass

    def load(self, *_):
        wid = self.wh.currentData()
        if not wid: theme.warn(self, "اختار المخزن"); return
        rows = sv.stocktake_rows(wid, self.q.text().strip())
        self._rows = rows; self.t.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, key in enumerate(["code", "name", "size", "sorting"]):
                it = QTableWidgetItem(str(row.get(key) or "")); it.setFlags(it.flags() & ~Qt.ItemIsEditable); self.t.setItem(r, c, it)
            sysit = QTableWidgetItem(f"{row['system_qty']:,.2f}"); sysit.setFlags(sysit.flags() & ~Qt.ItemIsEditable); self.t.setItem(r, 4, sysit)
            cnt = QTableWidgetItem(f"{row['system_qty']:,.2f}"); self.t.setItem(r, 5, cnt)      # الفعلي = الدفتري افتراضيًا
        self.lbl.setText(f"عدد الأصناف: {len(rows)} — عدّل عمود «الفعلي» لما يختلف عن الدفتري.")

    def post(self):
        wid = self.wh.currentData()
        if not wid or not getattr(self, "_rows", None): theme.warn(self, "حمّل الأصناف الأول"); return
        counts = {}
        for r, row in enumerate(self._rows):
            cell = self.t.item(r, 5)
            try: counted = float((cell.text() if cell else "0").replace(",", ""))
            except Exception: counted = row["system_qty"]
            counts[row["item_id"]] = counted
        if not theme.ask(self, "هيتم ترحيل الجرد وعمل تسويات بالفرق. متأكد؟"): return
        try: res = sv.post_stocktake(wid, counts, self.user.username, __import__("datetime").date.today())
        except ValueError as e: theme.warn(self, str(e)); return
        theme.info(self, f"تم ترحيل الجرد.\nاتسوّى {res['adjusted']} صنف — صافي الفرق {res['total_diff']:,.2f} م².", "جرد المخزن")
        self.load()
