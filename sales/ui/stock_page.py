"""أرصدة المخزون: الرصيد = رصيد افتتاحي + وارد ± تسويات − مبيعات + مرتجعات"""
from ..table_reader import FILE_FILTER
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLineEdit, QComboBox, QCheckBox, QTableWidget, QTableWidgetItem,
                               QAbstractItemView, QDialog, QFormLayout, QDoubleSpinBox, QDateEdit, QLabel, QFileDialog, QHeaderView)
from sqlalchemy import select
from .. import db, services as sv
from ..models import Warehouse, Item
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
