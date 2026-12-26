"""مخزون قطع الغيار (SP): دليل + وارد + منصرف + أرصدة + حركة الصنف."""
import datetime as dt
from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QDialog, QFormLayout, QComboBox, QLineEdit,
                               QDoubleSpinBox, QDateEdit, QLabel)
from .. import services as sv, spare_parts as sp
from . import theme, cycle_widgets as cw, table_tools as tt

BROWN, GREEN, RED = "#B45309", theme.GREEN, theme.RED


class PartDialog(QDialog):
    def __init__(self, user, part=None, parent=None):
        super().__init__(parent); self.user = user; self.part = part
        self.setWindowTitle("صنف قطع غيار"); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(460)
        v = QVBoxLayout(self); v.addWidget(theme.h2("بيانات صنف قطع الغيار"))
        f = QFormLayout()
        self.code = QLineEdit(part["code"] if part else ""); f.addRow("الكود", self.code)
        self.name = QLineEdit(part["name"] if part else ""); f.addRow("الاسم", self.name)
        self.unit = QComboBox(); self.unit.setEditable(True); self.unit.addItems(["قطعة", "متر", "كيلو", "لتر", "علبة", "طقم"])
        if part: self.unit.setCurrentText(part["unit"])
        f.addRow("الوحدة", self.unit)
        self.category = QLineEdit(part["category"] if part else ""); f.addRow("التصنيف", self.category)
        self.location = QLineEdit(part["location"] if part else ""); f.addRow("مكان التخزين", self.location)
        self.cost = QDoubleSpinBox(); self.cost.setRange(0, 1e9); self.cost.setDecimals(2); self.cost.setGroupSeparatorShown(True)
        if part: self.cost.setValue(part["cost"])
        f.addRow("تكلفة الوحدة", self.cost)
        self.minst = QDoubleSpinBox(); self.minst.setRange(0, 1e9); self.minst.setDecimals(2)
        if part: self.minst.setValue(part["min_stock"])
        f.addRow("حد الطلب", self.minst)
        self.opening = QDoubleSpinBox(); self.opening.setRange(0, 1e9); self.opening.setDecimals(2)
        self.opening.setEnabled(part is None)
        f.addRow("رصيد افتتاحي", self.opening)
        self.notes = QLineEdit(part["notes"] if part else ""); f.addRow("ملاحظات", self.notes)
        v.addLayout(f)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{RED}"); v.addWidget(self.err)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("حفظ", "primary", self.save)); h.addWidget(theme.btn("إلغاء", "", self.reject)); v.addLayout(h)

    def save(self):
        try:
            sp.add_part(self.code.text(), self.name.text(), self.unit.currentText(), self.category.text(),
                        self.location.text(), self.minst.value(), self.cost.value(), self.opening.value(),
                        self.notes.text(), part_id=(self.part["id"] if self.part else None))
        except ValueError as e:
            self.err.setText(str(e)); return
        self.accept()


class MoveDialog(QDialog):
    def __init__(self, user, direction, parts, parent=None):
        super().__init__(parent); self.user = user; self.direction = direction
        title = "وارد قطع غيار" if direction == "وارد" else "صرف قطع غيار"
        self.setWindowTitle(title); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(460)
        v = QVBoxLayout(self); v.addWidget(theme.h2(title))
        f = QFormLayout()
        self.part = QComboBox(); self.part.setEditable(True)
        for p in parts: self.part.addItem(f"{p['code']} — {p['name']} (رصيد {p['balance']:,.2f})", p["id"])
        self.part.setCurrentIndex(-1); f.addRow("الصنف", self.part)
        self.qty = QDoubleSpinBox(); self.qty.setRange(0, 1e9); self.qty.setDecimals(2); self.qty.setGroupSeparatorShown(True); f.addRow("الكمية", self.qty)
        self.date = QDateEdit(QDate.currentDate()); self.date.setCalendarPopup(True); self.date.setDisplayFormat("yyyy-MM-dd"); f.addRow("التاريخ", self.date)
        if direction == "وارد":
            self.cost = QDoubleSpinBox(); self.cost.setRange(0, 1e9); self.cost.setDecimals(2); f.addRow("تكلفة الوحدة", self.cost)
            self.party = QLineEdit(); f.addRow("المورد", self.party)
        else:
            self.party = QLineEdit(); f.addRow("الجهة/المستلم", self.party)
        self.ref = QLineEdit(); f.addRow("مرجع", self.ref)
        self.reason = QLineEdit(); f.addRow("البيان / السبب", self.reason)
        v.addLayout(f)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{RED}"); v.addWidget(self.err)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("حفظ", "primary", self.save)); h.addWidget(theme.btn("إلغاء", "", self.reject)); v.addLayout(h)

    def save(self):
        try:
            sp.add_move(self.part.currentData(), self.direction, self.qty.value(),
                        cost=getattr(self, "cost", None).value() if self.direction == "وارد" else 0,
                        supplier=self.party.text() if self.direction == "وارد" else "",
                        recipient=self.party.text() if self.direction == "منصرف" else "",
                        ref=self.ref.text(), reason=self.reason.text(), user_name=self.user.username,
                        date=self.date.date().toPython())
        except ValueError as e:
            self.err.setText(str(e)); return
        self.accept()


class SparePartsPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user; self.can = sv.has_perm(user, "warehouse_issue") or getattr(user, "is_admin", False)
        v = cw.page_layout(self)
        v.addWidget(cw.banner("مخزون قطع الغيار", "دليل قطع الغيار بالأرصدة + وارد ومنصرف + حركة الصنف.",
                              [theme.btn("تحديث", "", self.reload)], BROWN))
        self.k = cw.Kpis(3); v.addWidget(self.k)
        b = QHBoxLayout(); self.q = cw.search_box("بحث بالكود / الاسم / التصنيف…", self.reload); b.addWidget(self.q, 1)
        if self.can:
            b.addWidget(theme.btn("+ صنف جديد", "primary", self.new_part))
            b.addWidget(theme.btn("⬇ وارد", "green", lambda: self.move("وارد")))
            b.addWidget(theme.btn("⬆ منصرف", "gold", lambda: self.move("منصرف")))
        b.addWidget(theme.btn("📜 حركة الصنف", "", self.show_moves))
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "قطع الغيار"))); v.addLayout(b)
        self.t = cw.table(["الكود", "الاسم", "الوحدة", "التصنيف", "المكان", "الرصيد", "حد الطلب", "التكلفة"],
                          (120, 260, 70, 110, 110, 90, 90, 90), multi=False)
        v.addWidget(self.t, 1)

    def refresh(self): pass

    def showEvent(self, e):
        super().showEvent(e)
        if not getattr(self, "_loaded", False): self._loaded = True; self.reload()

    def reload(self, *_):
        rows = sp.parts_list(self.q.text() if hasattr(self, "q") else "")
        self._rows = rows
        data = [dict(code=r["code"], name=r["name"], unit=r["unit"], cat=r["category"], loc=r["location"],
                     bal=r["balance"], minst=r["min_stock"], cost=r["cost"], _i=r["id"]) for r in rows]
        cw.fill(self.t, data, [("code", ""), ("name", "r"), ("unit", ""), ("cat", ""), ("loc", ""),
                               ("bal", "m"), ("minst", "m"), ("cost", "m")], id_key="_i")
        low = sum(1 for r in rows if r["min_stock"] > 0 and r["balance"] < r["min_stock"])
        val = sum(r["balance"] * r["cost"] for r in rows)
        self.k.set([("عدد الأصناف", f"{len(rows):,}", BROWN), ("تحت حد الطلب", f"{low}", RED),
                    ("قيمة المخزون بالتكلفة", f"{val:,.0f}", GREEN)])

    def new_part(self):
        if PartDialog(self.user, parent=self).exec(): self.reload()

    def move(self, direction):
        parts = sp.parts_list()
        if not parts: theme.warn(self, "سجّل أصناف قطع غيار الأول."); return
        if MoveDialog(self.user, direction, parts, parent=self).exec(): self.reload()

    def show_moves(self):
        pid = cw.current_id(self.t)
        MovesDialog(pid, parent=self).exec()


class MovesDialog(QDialog):
    def __init__(self, part_id=None, parent=None):
        super().__init__(parent); self.setWindowTitle("حركة قطع الغيار"); self.setLayoutDirection(Qt.RightToLeft); self.resize(900, 560)
        v = QVBoxLayout(self); v.addWidget(theme.h2("حركة قطع الغيار" + (" — الصنف المحدد" if part_id else " — الكل")))
        self.t = cw.table(["رقم", "التاريخ", "الكود", "الصنف", "الاتجاه", "الكمية", "الوحدة", "الجهة", "السبب", "بواسطة"],
                          (90, 100, 110, 200, 70, 80, 60, 150, 160, 100), multi=False)
        v.addWidget(self.t, 1)
        v.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "حركة قطع الغيار")))
        rows = sp.moves_list(part_id)
        data = [dict(num=r["number"], date=r["date"], code=r["code"], name=r["name"], dirn=r["direction"],
                     qty=r["qty"], unit=r["unit"], party=r["party"], reason=r["reason"], by=r["by"], _i=i)
                for i, r in enumerate(rows)]
        cw.fill(self.t, data, [("num", ""), ("date", ""), ("code", ""), ("name", "r"), ("dirn", ""),
                               ("qty", "m"), ("unit", ""), ("party", "r"), ("reason", "r"), ("by", "")], id_key="_i")
