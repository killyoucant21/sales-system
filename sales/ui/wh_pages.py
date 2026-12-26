"""واجهة المخازن الموحّدة — إطار واحد للستة مخازن (إنتاج تام / قطع غيار / كرتون / مهمات تعبئة / مواد خام / زيوت).
كل مخزن = تبويبات بنفس ترتيب المرجع: لوحة المخزن · إذون الإضافة · إذون الصرف · إخطار حركة الصنف لليوم ·
كارتة الصنف (Bin Card) · أرصدة وجرد المخزن · سجل الرقابة والتدقيق. مخزن الإنتاج التام بياخد لوحة المبيعات زيادة."""
import datetime as dt
from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox, QDialog,
                               QFormLayout, QDateEdit, QTabWidget, QDoubleSpinBox, QFrame, QGridLayout)
from sqlalchemy import select
from . import cycle_widgets as cw, theme, table_tools as tt
from .. import db, services as sv, warehouses as wh
from ..models import Item

GREEN = "#059669"; RED = "#DC2626"; BLUE = "#1D4ED8"; AMBER = "#B45309"; TEAL = "#0F766E"; PURPLE = "#6D28D9"


def _items_list(limit=4000):
    with db.session() as s:
        rows = s.execute(select(Item.id, Item.code, Item.name, Item.size).order_by(Item.code).limit(limit)).all()
    return [(f"{r[1]} — {r[2]}" + (f" ({r[3]})" if r[3] else ""), dict(id=r[0], code=r[1], name=r[2], size=r[3] or "")) for r in rows]


def _pick_item(parent):
    d = cw.PickFromList(parent, "اختر الصنف", _items_list(), "ابحث بالكود أو الاسم…")
    return d.picked if d.exec() else None


# ───────────────────────────────── نافذة إذن (إضافة / صرف)
class MoveDialog(QDialog):
    def __init__(self, user, wspec, direction, parent=None):
        super().__init__(parent); self.user = user; self.w = wspec; self.direction = direction; self.item = None
        self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(540)
        add = direction == "in"
        self.setWindowTitle(("استلام إذن إضافة" if add else "إذن صرف") + f" — {wspec['name']}")
        v = QVBoxLayout(self)
        head = QFrame(); head.setStyleSheet(f"background:{GREEN if add else RED};border-radius:10px")
        hv = QVBoxLayout(head)
        ht = QLabel(("➕ استلام إذن إضافة جديد (وارد)" if add else "➖ إذن صرف جديد (منصرف)"))
        ht.setStyleSheet("color:white;font-size:14pt;font-weight:bold;background:transparent"); hv.addWidget(ht)
        hs = QLabel(wspec["name"] + f"  ·  الوحدة: {wspec['unit']}"); hs.setStyleSheet("color:#F8FAFC;background:transparent"); hv.addWidget(hs)
        v.addWidget(head)
        f = QFormLayout()
        row = QHBoxLayout(); self.item_lbl = QLineEdit(); self.item_lbl.setReadOnly(True); self.item_lbl.setPlaceholderText("لم يتم اختيار صنف")
        b = theme.btn("🔍 اختيار الصنف (F2)", "", self.choose); row.addWidget(self.item_lbl, 1); row.addWidget(b)
        f.addRow("الصنف", self._wrap(row))
        self.boxes = QDoubleSpinBox(); self.boxes.setMaximum(1e12); self.boxes.setDecimals(2)
        f.addRow(f"الكمية ({wspec['unit']})", self.boxes)
        self.qty = QDoubleSpinBox(); self.qty.setMaximum(1e12); self.qty.setDecimals(2)
        f.addRow("المتر المربع م² (اختياري)", self.qty)
        self.date = QDateEdit(QDate.currentDate()); self.date.setCalendarPopup(True); self.date.setDisplayFormat("yyyy-MM-dd")
        f.addRow("التاريخ", self.date)
        # المخازن اللي بتتورّد من موردين: مورد + رقم فاتورة + سعر الوحدة (عند الإضافة)
        self.supplied = add and wspec["kind"] != "finished"
        self.supplier = QLineEdit(); self.ref = QLineEdit(); self.cost = QDoubleSpinBox(); self.cost.setMaximum(1e12); self.cost.setDecimals(2)
        if self.supplied:
            self.supplier.setPlaceholderText("اسم المورد / الجهة الموردة"); f.addRow("المورد", self.supplier)
            self.ref.setPlaceholderText("رقم فاتورة التوريد / إذن الإضافة"); f.addRow("رقم الفاتورة", self.ref)
            f.addRow("سعر الوحدة (لحساب القيمة)", self.cost)
        self.src = QLineEdit(); self.src.setPlaceholderText("خط الإنتاج / الجهة" if add else "جهة الصرف / خط الإنتاج / المعدة")
        f.addRow("الجهة", self.src)
        self.notes = QLineEdit(); self.notes.setPlaceholderText("بيان / ملاحظات"); f.addRow("البيان", self.notes)
        v.addLayout(f)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{RED};font-weight:bold"); v.addWidget(self.err)
        bar = QHBoxLayout(); bar.addStretch()
        bar.addWidget(theme.btn("إلغاء", "", self.reject))
        bar.addWidget(theme.btn("💾 حفظ الإذن", "primary", self.save)); v.addLayout(bar)

    def _wrap(self, lay):
        w = QWidget(); w.setLayout(lay); return w

    def choose(self):
        it = _pick_item(self)
        if it: self.item = it; self.item_lbl.setText(f"{it['code']} — {it['name']}")

    def save(self):
        if not self.item: self.err.setText("اختار الصنف الأول"); return
        boxes = self.boxes.value(); qty = self.qty.value()
        if boxes <= 0 and qty <= 0: self.err.setText("اكتب الكمية"); return
        sign = 1 if self.direction == "in" else -1
        kind = ("وارد إنتاج تام" if self.w["kind"] == "finished" else "وارد") if self.direction == "in" else "منصرف"
        note = self.notes.text().strip()
        if self.src.text().strip(): note = (self.src.text().strip() + (" — " + note if note else ""))
        try:
            sv.add_stock_move(self.item["id"], self.w["id"], sign * qty, sign * boxes, kind=kind,
                              date=self.date.date().toPython(), notes=note, user_name=self.user.username,
                              supplier=self.supplier.text() if self.supplied else "",
                              ref_no=self.ref.text() if self.supplied else "",
                              unit_cost=self.cost.value() if self.supplied else 0.0)
            self.accept()
        except Exception as e:
            self.err.setText(str(e))


# ───────────────────────────────── تبويب قائمة الإذون (إضافة/صرف) + سجل التدقيق
class _MovesTab(QWidget):
    def __init__(self, user, wspec, direction, title, sub, color, can_add=True):
        super().__init__(); self.user = user; self.w = wspec; self.direction = direction; self.can_add = can_add
        v = QVBoxLayout(self)
        btns = []
        if can_add and direction in ("in", "out"):
            btns = [theme.btn("➕ استلام إذن إضافة جديد" if direction == "in" else "➕ إذن صرف جديد",
                              "green" if direction == "in" else "danger", self.new)]
        v.addWidget(cw.banner(title, sub, btns, color))
        self.k = cw.Kpis(3); v.addWidget(self.k)
        bar = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث: كود/اسم الصنف أو البيان"); self.q.textChanged.connect(self.reload); bar.addWidget(self.q, 1)
        self.dr = cw.DateRange(30); bar.addWidget(self.dr)
        self.dr.d1.dateChanged.connect(self.reload); self.dr.d2.dateChanged.connect(self.reload)
        bar.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, title)))
        v.addLayout(bar)
        self.supplied = (direction == "in" and wspec["kind"] != "finished")
        if self.supplied:
            cols = ["رقم الفاتورة", "التاريخ", "المورد", "كود الصنف", "بيان الصنف", wspec["unit"], "سعر الوحدة", "القيمة", "المستخدم"]
            widths = (110, 95, 180, 90, 230, 90, 90, 110, 100)
            self._cols = [("ref_no", "b"), ("date", "d"), ("supplier", "r"), ("code", "b"), ("name", "r"),
                          ("boxes", "m"), ("unit_cost", "m"), ("value", "m"), ("user", "s")]
        else:
            cols = ["المستند", "التاريخ", "نوع الحركة", "كود الصنف", "بيان الصنف", wspec["unit"], "م²", "البيان", "المستخدم"]
            widths = (90, 95, 120, 90, 240, 90, 90, 200, 110)
            self._cols = [("number", "b"), ("date", "d"), ("kind", ""), ("code", "b"), ("name", "r"),
                          ("boxes", "m"), ("qty", "m"), ("notes", "r"), ("user", "s")]
        self.t = cw.table(cols, widths, multi=False); v.addWidget(self.t, 1)
        self.reload()

    def new(self):
        if MoveDialog(self.user, self.w, self.direction, self).exec(): self.reload()

    def reload(self, *_):
        d1 = self.dr.d1.date().toPython(); d2 = self.dr.d2.date().toPython()
        rows = wh.moves(self.w["id"], direction=self.direction, d1=d1, d2=d2, q=self.q.text().strip())
        cw.fill(self.t, rows, self._cols)
        tin = sum(r["boxes"] for r in rows if r["boxes"] > 0); tout = sum(-r["boxes"] for r in rows if r["boxes"] < 0)
        if self.supplied:
            self.k.set([("عدد الإذون", len(rows), theme.PRIMARY),
                        (f"إجمالي الوارد ({self.w['unit']})", float(tin), GREEN),
                        ("إجمالي القيمة", float(sum(r.get("value", 0) for r in rows)), BLUE)])
        else:
            self.k.set([("عدد الإذون", len(rows), theme.PRIMARY),
                        (f"إجمالي الوارد ({self.w['unit']})", float(tin), GREEN),
                        (f"إجمالي المنصرف ({self.w['unit']})", float(tout), RED)])


# ───────────────────────────────── تبويب أرصدة وجرد المخزن
class _BalancesTab(QWidget):
    def __init__(self, user, wspec):
        super().__init__(); self.user = user; self.w = wspec
        v = QVBoxLayout(self)
        v.addWidget(cw.banner("أرصدة وجرد المخزن (كميات)", "رصيد أول المدة (يدوي/Excel) + الرصيد الفعلي لكل صنف + حالة التوفّر + جرد فعلي",
                              [theme.btn("➕ رصيد أول المدة", "green", self.opening),
                               theme.btn("📥 استيراد رصيد أول المدة", "", self.import_opening),
                               theme.btn("⬇ نموذج Excel", "", self.template),
                               theme.btn("📋 تسجيل جرد فعلي", "primary", self.stocktake),
                               theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "أرصدة " + self.w["name"]))], TEAL))
        self.k = cw.Kpis(4); v.addWidget(self.k)
        bar = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث بالكود أو الاسم"); self.q.textChanged.connect(self.reload); bar.addWidget(self.q, 1)
        self.st = QComboBox(); self.st.addItems(["كل الحالات", "متوفر", "منخفض", "نافد"]); self.st.currentTextChanged.connect(self.reload); bar.addWidget(self.st)
        v.addLayout(bar)
        self.t = cw.table(["كود الصنف", "اسم الصنف", "المقاس", "المجموعة", self.w["unit"], "م²", "الحالة"],
                          (100, 260, 110, 150, 100, 100, 90), multi=False); v.addWidget(self.t, 1)
        self.reload()

    def reload(self, *_):
        st = self.st.currentText(); st = "" if st == "كل الحالات" else st
        rows = wh.balances(self.w["id"], q=self.q.text().strip(), status=st)
        cw.fill(self.t, rows, [("code", "b"), ("name", "r"), ("size", ""), ("group", ""),
                               ("boxes", "m"), ("qty", "m"), ("state", "s")])
        self.k.set([("إجمالي الأصناف", len(rows), BLUE),
                    (f"إجمالي الكميات ({self.w['unit']})", float(sum(r["boxes"] for r in rows)), GREEN),
                    ("أصناف منخفضة", sum(1 for r in rows if r["state"] == "منخفض"), AMBER),
                    ("أصناف نافدة", sum(1 for r in rows if r["state"] == "نافد"), RED)])

    def stocktake(self):
        if StocktakeDialog(self.user, self.w, self).exec(): self.reload()

    def opening(self):
        if OpeningDialog(self.user, self.w, self).exec(): self.reload()

    def import_opening(self):
        from . import import_dialog as imp
        if imp.run(self, self.user, "رصيد أول المدة — " + self.w["name"], wh.import_opening(self.w["id"])): self.reload()

    def template(self):
        from . import import_dialog as imp
        imp.save_template(self, "رصيد أول المدة — " + self.w["name"],
                          ["كود الصنف", "الكمية", "م²", "التاريخ"],
                          [["C6060", 8666, 13002.84, f"{dt.date.today().year}-01-01"]],
                          notes=["الكمية = العدد/الكراتين حسب وحدة المخزن. م² اختياري (للإنتاج التام).",
                                 "التاريخ = بداية المدة (مثلاً 1/1). لو فاضي بياخد أول السنة الحالية.",
                                 "كود الصنف لازم يكون موجود في دليل الأصناف."])


class OpeningDialog(QDialog):
    """تسجيل رصيد أول المدة لصنف يدويًا (بتاريخ بداية المدة)."""
    def __init__(self, user, wspec, parent=None):
        super().__init__(parent); self.user = user; self.w = wspec; self.item = None
        self.setLayoutDirection(Qt.RightToLeft); self.setWindowTitle("رصيد أول المدة — " + wspec["name"]); self.setMinimumWidth(500)
        v = QVBoxLayout(self)
        head = QFrame(); head.setStyleSheet(f"background:{GREEN};border-radius:10px"); hv = QVBoxLayout(head)
        ht = QLabel("➕ رصيد أول المدة (اللحظة الأولى للمخزن)"); ht.setStyleSheet("color:white;font-size:13pt;font-weight:bold;background:transparent"); hv.addWidget(ht)
        hs = QLabel(wspec["name"] + f"  ·  الوحدة: {wspec['unit']}"); hs.setStyleSheet("color:#F8FAFC;background:transparent"); hv.addWidget(hs); v.addWidget(head)
        f = QFormLayout()
        row = QHBoxLayout(); self.lbl = QLineEdit(); self.lbl.setReadOnly(True); self.lbl.setPlaceholderText("اختر الصنف")
        row.addWidget(self.lbl, 1); row.addWidget(theme.btn("🔍 اختيار الصنف (F2)", "", self.choose))
        w = QWidget(); w.setLayout(row); f.addRow("الصنف", w)
        self.boxes = QDoubleSpinBox(); self.boxes.setMaximum(1e12); self.boxes.setDecimals(2); f.addRow(f"الكمية ({wspec['unit']})", self.boxes)
        self.qty = QDoubleSpinBox(); self.qty.setMaximum(1e12); self.qty.setDecimals(2); f.addRow("المتر المربع م² (اختياري)", self.qty)
        self.date = QDateEdit(QDate(QDate.currentDate().year(), 1, 1)); self.date.setCalendarPopup(True); self.date.setDisplayFormat("yyyy-MM-dd")
        f.addRow("تاريخ بداية المدة", self.date)
        v.addLayout(f); self.err = QLabel(""); self.err.setStyleSheet(f"color:{RED};font-weight:bold"); v.addWidget(self.err)
        bar = QHBoxLayout(); bar.addStretch(); bar.addWidget(theme.btn("إلغاء", "", self.reject)); bar.addWidget(theme.btn("💾 حفظ الرصيد", "primary", self.save)); v.addLayout(bar)

    def choose(self):
        it = _pick_item(self)
        if it: self.item = it; self.lbl.setText(f"{it['code']} — {it['name']}")

    def save(self):
        if not self.item: self.err.setText("اختار الصنف"); return
        if self.boxes.value() <= 0 and self.qty.value() <= 0: self.err.setText("اكتب الكمية"); return
        try:
            wh.set_opening(self.item["id"], self.w["id"], self.boxes.value(), self.qty.value(),
                           date=self.date.date().toPython(), user_name=self.user.username); self.accept()
        except Exception as e: self.err.setText(str(e))


class StocktakeDialog(QDialog):
    def __init__(self, user, wspec, parent=None):
        super().__init__(parent); self.user = user; self.w = wspec
        self.setLayoutDirection(Qt.RightToLeft); self.setWindowTitle("جرد فعلي — " + wspec["name"]); self.resize(760, 620)
        v = QVBoxLayout(self)
        v.addWidget(theme.h2("اكتب الرصيد الفعلي جنب كل صنف — البرنامج هيعمل تسوية بالفرق"))
        self.rows = sv.stocktake_rows(self.w["id"])
        self.t = cw.table(["كود", "الصنف", "الدفتري", "الفعلي (اكتب)"], (90, 300, 110, 130), multi=False)
        self.t.setRowCount(len(self.rows))
        from PySide6.QtWidgets import QTableWidgetItem
        for i, r in enumerate(self.rows):
            self.t.setItem(i, 0, QTableWidgetItem(str(r["code"])))
            self.t.setItem(i, 1, QTableWidgetItem(r["name"]))
            self.t.setItem(i, 2, QTableWidgetItem(f"{r['system_qty']:,.2f}"))
            sp = QDoubleSpinBox(); sp.setMaximum(1e12); sp.setDecimals(2); sp.setValue(r["system_qty"]); self.t.setCellWidget(i, 3, sp)
        v.addWidget(self.t, 1)
        bar = QHBoxLayout(); bar.addStretch(); bar.addWidget(theme.btn("إلغاء", "", self.reject))
        bar.addWidget(theme.btn("💾 ترحيل الجرد", "primary", self.save)); v.addLayout(bar)

    def save(self):
        counts = {self.rows[i]["item_id"]: self.t.cellWidget(i, 3).value() for i in range(len(self.rows))}
        try:
            r = sv.post_stocktake(self.w["id"], counts, user_name=self.user.username)
            theme.info(self, f"اتسوّى {r['adjusted']} صنف — صافي الفرق {r['total_diff']:,.2f}", "تم الجرد"); self.accept()
        except Exception as e:
            theme.warn(self, str(e))


# ───────────────────────────────── تبويب كارتة الصنف (Bin Card)
class _BinCardTab(QWidget):
    def __init__(self, user, wspec):
        super().__init__(); self.user = user; self.w = wspec; self.item = None
        v = QVBoxLayout(self)
        v.addWidget(cw.banner("كارتة الصنف المخزنية (Bin Card)", "تتبّع الوارد والمنصرف والرصيد التراكمي لأي صنف",
                              [theme.btn("📥 استيراد حركات", "green", self.import_moves),
                               theme.btn("⬇ نموذج", "", self.template),
                               theme.btn("⬇ تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "كارتة " + self.w["name"])),
                               theme.btn("🖨 طباعة", "", lambda: tt.print_view(self, self.t, "كارتة الصنف — " + self.w["name"], self.lbl.text()))], PURPLE))
        bar = QHBoxLayout()
        self.lbl = QLineEdit(); self.lbl.setReadOnly(True); self.lbl.setPlaceholderText("اختر الصنف لعرض كارتته")
        bar.addWidget(self.lbl, 1); bar.addWidget(theme.btn("🔍 اختيار الصنف (F2)", "", self.choose))
        self.dr = cw.DateRange(90); bar.addWidget(self.dr)
        self.dr.d1.dateChanged.connect(self.reload); self.dr.d2.dateChanged.connect(self.reload)
        v.addLayout(bar)
        self.k = cw.Kpis(4); v.addWidget(self.k)
        u = wspec["unit"]
        self._fin = wspec["kind"] == "finished"
        if self._fin:
            cols = ["التاريخ", "نوع الحركة", "رقم الإذن", "الجهة/البيان",
                    f"وارد {u} (+)", f"منصرف {u} (−)", f"رصيد {u}", "وارد م²", "منصرف م²", "رصيد م²", "المستخدم"]
            widths = (95, 125, 80, 190, 95, 95, 100, 90, 90, 100, 95)
            self._cols = [("date", "d"), ("kind", ""), ("number", "b"), ("source", "r"),
                          ("vin", "m"), ("vout", "m"), ("running", "m"),
                          ("qvin", "m"), ("qvout", "m"), ("running_qty", "m"), ("user", "s")]
        else:
            cols = ["التاريخ", "نوع الحركة", "رقم الإذن", "الجهة/البيان", f"وارد {u} (+)", f"منصرف {u} (−)", f"الرصيد التراكمي ({u})", "المستخدم"]
            widths = (100, 130, 90, 240, 110, 110, 140, 110)
            self._cols = [("date", "d"), ("kind", ""), ("number", "b"), ("source", "r"),
                          ("vin", "m"), ("vout", "m"), ("running", "m"), ("user", "s")]
        self.t = cw.table(cols, widths, multi=False); v.addWidget(self.t, 1)

    def choose(self):
        it = _pick_item(self)
        if it: self.item = it; self.lbl.setText(f"{it['code']} — {it['name']}"); self.reload()

    def import_moves(self):
        from . import import_dialog as imp
        if imp.run(self, self.user, "استيراد حركات — " + self.w["name"], wh.import_moves(self.w["id"])): self.reload()

    def template(self):
        from . import import_dialog as imp
        imp.save_template(self, "حركات مخزنية — " + self.w["name"],
                          ["كود الصنف", "نوع الحركة", "الكمية", "م²", "التاريخ", "البيان"],
                          [["C6060", "إضافة", 40, 60.0, f"{dt.date.today().year}-01-05", "وارد إنتاج"],
                           ["C6060", "صرف", 10, 15.0, f"{dt.date.today().year}-01-09", "منصرف للعميل"]],
                          notes=["نوع الحركة: لو فيها «صرف/منصرف/خصم» بتتحسب منصرف (−)، غير كده وارد (+).",
                                 "الكمية = العدد/الكراتين حسب وحدة المخزن. م² اختياري (للإنتاج التام).",
                                 "كود الصنف لازم يكون موجود في دليل الأصناف."])

    def reload(self, *_):
        if not self.item: return
        d1 = self.dr.d1.date().toPython(); d2 = self.dr.d2.date().toPython()
        c = wh.bin_card(self.item["id"], self.w["id"], d1, d2)
        cw.fill(self.t, c["rows"], self._cols)
        u = self.w["unit"]
        self.k.set([(f"الرصيد الافتتاحي ({u})", float(c["opening"]), BLUE), (f"إجمالي الوارد ({u})", float(c["total_in"]), GREEN),
                    (f"إجمالي المنصرف ({u})", float(c["total_out"]), RED), (f"الرصيد الحالي ({u})", float(c["balance"]), TEAL)])


# ───────────────────────────────── تبويب إخطار/استعلام حركة الصنف لليوم
class _ItemMovementTab(QWidget):
    def __init__(self, user, wspec):
        super().__init__(); self.user = user; self.w = wspec; self.item = None
        v = QVBoxLayout(self)
        v.addWidget(cw.banner("إخطار واستعلام حركة الصنف في اليوم", "اختر الصنف وشوف وارده ومنصرفه خلال الفترة", [], AMBER))
        bar = QHBoxLayout()
        self.lbl = QLineEdit(); self.lbl.setReadOnly(True); self.lbl.setPlaceholderText("اختر الصنف")
        bar.addWidget(self.lbl, 1); bar.addWidget(theme.btn("🔍 اختيار الصنف (F2)", "", self.choose))
        self.dr = cw.DateRange(0); bar.addWidget(self.dr)
        self.dr.d1.dateChanged.connect(self.reload); self.dr.d2.dateChanged.connect(self.reload)
        bar.addWidget(theme.btn("استعلام", "primary", self.reload))
        v.addLayout(bar)
        self.t = cw.table(["التاريخ", "نوع الحركة", "رقم الإذن", "الجهة/البيان", "وارد", "منصرف", "المستخدم"],
                          (100, 130, 90, 260, 100, 100, 110), multi=False); v.addWidget(self.t, 1)

    def choose(self):
        it = _pick_item(self)
        if it: self.item = it; self.lbl.setText(f"{it['code']} — {it['name']}"); self.reload()

    def reload(self, *_):
        if not self.item: return
        d1 = self.dr.d1.date().toPython(); d2 = self.dr.d2.date().toPython()
        c = wh.bin_card(self.item["id"], self.w["id"], d1, d2)
        cw.fill(self.t, c["rows"], [("date", "d"), ("kind", ""), ("number", "b"), ("source", "r"),
                                    ("vin", "m"), ("vout", "m"), ("user", "s")])


# ───────────────────────────────── لوحة المخزن (dashboard)
class _DashboardTab(QWidget):
    def __init__(self, user, wspec):
        super().__init__(); self.user = user; self.w = wspec
        v = QVBoxLayout(self)
        v.addWidget(cw.banner(wspec["name"], "لوحة المخزن — نظرة سريعة على الأصناف والكميات وحركة اليوم",
                              [theme.btn("🔄 تحديث", "", self.reload)], BLUE))
        self.k = cw.Kpis(4); v.addWidget(self.k)
        self.k2 = cw.Kpis(2); v.addWidget(self.k2)
        if wspec["kind"] == "finished":
            lab = QLabel("إجمالي مبيعات اليوم المنصرفة من المخزن (محلي / تصدير / دعاية):")
            lab.setStyleSheet("font-weight:bold;color:#0F172A;background:transparent;margin-top:6px"); v.addWidget(lab)
            self.k3 = cw.Kpis(4); v.addWidget(self.k3)
        v.addStretch()
        self.reload()

    def reload(self, *_):
        sm = wh.summary(self.w["id"])
        self.k.set([("إجمالي الأصناف بالمخزن", sm["n_items"], BLUE),
                    (f"إجمالي الكميات ({self.w['unit']})", float(sm["total_boxes"]), GREEN),
                    ("أصناف منخفضة", sm["low"], AMBER), ("أصناف نافدة", sm["out"], RED)])
        self.k2.set([(f"وارد اليوم ({self.w['unit']})", float(sm["today_in"]), GREEN),
                     (f"منصرف اليوم ({self.w['unit']})", float(sm["today_out"]), RED)])
        if self.w["kind"] == "finished":
            d = wh.finished_today_sales()
            self.k3.set([("محلي (كرتونة)", float(d["local"][0]), GREEN), ("تصدير (كرتونة)", float(d["export"][0]), BLUE),
                         ("دعاية (كرتونة)", float(d["promo"][0]), AMBER), ("إجمالي المنصرف (كرتونة)", float(d["total"][0]), theme.PRIMARY)])


# ───────────────────────────────── تبويب تقرير الأقسام (الكميات والقيمة)
class _GroupReportTab(QWidget):
    def __init__(self, user, wspec):
        super().__init__(); self.user = user; self.w = wspec
        v = QVBoxLayout(self)
        v.addWidget(cw.banner("تقرير الأقسام — " + wspec["name"], "أرصدة الأصناف مجمّعة حسب المجموعة/الفئة مع القيمة التقديرية",
                              [theme.btn("🔄 عرض", "primary", self.reload),
                               theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "تقرير أقسام " + self.w["name"]))], TEAL))
        self.k = cw.Kpis(3); v.addWidget(self.k)
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث باسم المجموعة"); self.q.textChanged.connect(self.reload); v.addWidget(self.q)
        self.t = cw.table(["المجموعة / الفئة", "عدد الأصناف", f"إجمالي الرصيد ({wspec['unit']})", "إجمالي م²", "القيمة التقديرية"],
                          (300, 120, 160, 120, 160), multi=False); v.addWidget(self.t, 1)
        self.reload()

    def reload(self, *_):
        rows = wh.group_report(self.w["id"], q=self.q.text().strip())
        cw.fill(self.t, rows, [("group", "b"), ("items", ""), ("total_boxes", "m"), ("total_qty", "m"), ("value", "m")])
        self.k.set([("عدد الأقسام", len(rows), BLUE),
                    (f"إجمالي الرصيد ({self.w['unit']})", float(sum(r['total_boxes'] for r in rows)), GREEN),
                    ("إجمالي القيمة التقديرية", float(sum(r['value'] for r in rows)), theme.PRIMARY)])


# ───────────────────────────────── الهب الموحّد لأي مخزن
class WarehouseHub(QWidget):
    KIND = "finished"
    def __init__(self, user):
        super().__init__(); self.user = user
        self.w = wh.wh_by_kind(self.KIND) or {"id": 0, "name": wh.KIND_LABELS.get(self.KIND, "مخزن"), "kind": self.KIND}
        self.w["unit"] = wh.KIND_UNIT.get(self.KIND, "عدد")
        v = QVBoxLayout(self); v.setContentsMargins(6, 6, 6, 6)
        self.tabs = QTabWidget(); self.tabs.setLayoutDirection(Qt.RightToLeft); v.addWidget(self.tabs)
        add_lbl = "إذون الإضافة (وارد إنتاج)" if self.KIND == "finished" else "إذون الإضافة (وارد)"
        self.tabs.addTab(_DashboardTab(user, self.w), "لوحة المخزن")
        self.tabs.addTab(_MovesTab(user, self.w, "in", add_lbl, "إذون استلام ووارد المخزن", GREEN), add_lbl)
        self.tabs.addTab(_MovesTab(user, self.w, "out", "إذون الصرف (منصرف)", "إذون صرف وخروج المخزن", RED), "إذون الصرف")
        self.tabs.addTab(_ItemMovementTab(user, self.w), "إخطار حركة الصنف لليوم")
        self.tabs.addTab(_BinCardTab(user, self.w), "كارتة الصنف (Bin Card)")
        self.tabs.addTab(_BalancesTab(user, self.w), "أرصدة وجرد المخزن")
        self.tabs.addTab(_MovesTab(user, self.w, None, "سجل الرقابة والتدقيق", "كل حركات الوارد والمنصرف بالتفصيل", AMBER, can_add=False), "سجل الرقابة والتدقيق")
        self.tabs.addTab(_GroupReportTab(user, self.w), "تقرير الأقسام")
        self.extra_tabs()

    def extra_tabs(self):
        """تبويبات خاصة بمخزن معيّن (تتضاف في الكلاس الفرعي)."""
        pass


# ───────────────────────────────── تبويب أذون صرف العهد الشخصية (قطع الغيار)
class _CustodyDialog(QDialog):
    def __init__(self, user, parent=None):
        super().__init__(parent); self.user = user; self.setLayoutDirection(Qt.RightToLeft)
        self.setWindowTitle("إنشاء إذن صرف عهدة"); self.setMinimumWidth(500)
        v = QVBoxLayout(self); f = QFormLayout()
        self.recipient = QLineEdit(); self.recipient.setPlaceholderText("اسم المستلم (طرف العهدة)"); f.addRow("المستلم", self.recipient)
        self.rtype = QComboBox(); self.rtype.addItems(["موظف بالشركة", "مقاول", "عامل", "عمالة خارجية", "خارجي"]); f.addRow("نوع المستلم", self.rtype)
        self.role = QLineEdit(); self.role.setPlaceholderText("الوظيفة (رئيس قسم / عامل / سائق…)"); f.addRow("الوظيفة", self.role)
        self.item = QLineEdit(); self.item.setPlaceholderText("الصنف / المعدة"); f.addRow("الصنف/المعدة", self.item)
        self.count = QDoubleSpinBox(); self.count.setMaximum(1e6); self.count.setDecimals(0); self.count.setValue(1); f.addRow("عدد المعدات", self.count)
        self.serial = QLineEdit(); self.serial.setPlaceholderText("السيريال (اختياري)"); f.addRow("السيريال", self.serial)
        self.notes = QLineEdit(); self.notes.setPlaceholderText("ملاحظات"); f.addRow("ملاحظات", self.notes)
        v.addLayout(f); self.err = QLabel(""); self.err.setStyleSheet(f"color:{RED};font-weight:bold"); v.addWidget(self.err)
        bar = QHBoxLayout(); bar.addStretch(); bar.addWidget(theme.btn("إلغاء", "", self.reject)); bar.addWidget(theme.btn("💾 صرف العهدة", "primary", self.save)); v.addLayout(bar)

    def save(self):
        try:
            wh.custody_add(self.recipient.text(), self.item.text(), count=int(self.count.value()),
                           recipient_type=self.rtype.currentText(), role=self.role.text(), serial=self.serial.text(),
                           notes=self.notes.text(), user_name=self.user.username); self.accept()
        except Exception as e: self.err.setText(str(e))


class _CustodyTab(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self)
        v.addWidget(cw.banner("منظومة أذون صرف العهد الشخصية", "إصدار وتوثيق أذون صرف المعدات والأدوات للموظفين والمقاولين",
                              [theme.btn("➕ إنشاء إذن صرف عهدة", "primary", self.new)], TEAL))
        self.k = cw.Kpis(3); v.addWidget(self.k)
        bar = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث: رقم الإذن / المستلم / الصنف / السيريال"); self.q.textChanged.connect(self.reload); bar.addWidget(self.q, 1)
        self.st = QComboBox(); self.st.addItems(["كل الحالات", "سارية", "مرتجعة", "مفقودة"]); self.st.currentTextChanged.connect(self.reload); bar.addWidget(self.st)
        bar.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "أذون العهد"))); v.addLayout(bar)
        self.t = cw.table(["رقم إذن العهدة", "تاريخ الصرف", "المستلم", "نوع المستلم", "الوظيفة", "الصنف/المعدة", "العدد", "السيريال", "الحالة", "إجراءات"],
                          (140, 100, 160, 110, 110, 200, 70, 100, 90, 160), multi=False); v.addWidget(self.t, 1)
        self.reload()

    def new(self):
        if _CustodyDialog(self.user, self).exec(): self.reload()

    def reload(self, *_):
        st = self.st.currentText(); st = "" if st == "كل الحالات" else st
        rows = wh.custody_list(q=self.q.text().strip(), status=st)
        cw.fill(self.t, rows, [("number", "b"), ("date", "d"), ("recipient", "r"), ("recipient_type", ""),
                               ("role", ""), ("item_desc", "r"), ("count", ""), ("serial", ""), ("status", "s")])
        cw.add_actions(self.t, rows, lambda r: ([(("truck", "#059669", "تعليم العهدة كمرتجعة"), lambda cid=r["id"]: self._set(cid, "مرتجعة"))] if r["status"] == "سارية" else []))
        sstat = wh.custody_stats()
        self.k.set([("إجمالي أذون الصرف", sstat["total"], BLUE), ("عهد سارية", sstat["active"], GREEN), ("عهد مفقودة", sstat["lost"], RED)])

    def _set(self, cid, status):
        wh.custody_set_status(cid, status); self.reload()


# ───────────────────────────────── سجلات بسيطة (معدات / موردي قطع غيار / مقاولون)
class _RegistryDialog(QDialog):
    def __init__(self, user, kind, parent=None):
        super().__init__(parent); self.user = user; self.kind = kind; self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(460)
        titles = {"equip": "إضافة معدة", "spare_sup": "إضافة مورد قطع غيار", "contractor": "إضافة شخص / فني"}
        self.setWindowTitle(titles.get(kind, "إضافة")); v = QVBoxLayout(self); f = QFormLayout(); self.fields = {}
        specs = {"equip": [("name", "اسم المعدة"), ("code", "كود المعدة"), ("etype", "النوع"), ("factory", "المصنع/الخط")],
                 "spare_sup": [("name", "اسم المورد"), ("code", "الكود"), ("phone", "التليفون"), ("note", "ملاحظات")],
                 "contractor": [("name", "اسم الشخص"), ("national_id", "الرقم القومي"), ("phone", "التليفون"), ("job", "المهنة/التخصص"), ("party", "المقاول/الجهة")]}
        for key, lbl in specs[kind]:
            e = QLineEdit(); self.fields[key] = e; f.addRow(lbl, e)
        v.addLayout(f); self.err = QLabel(""); self.err.setStyleSheet(f"color:{RED};font-weight:bold"); v.addWidget(self.err)
        bar = QHBoxLayout(); bar.addStretch(); bar.addWidget(theme.btn("إلغاء", "", self.reject)); bar.addWidget(theme.btn("💾 حفظ", "primary", self.save)); v.addLayout(bar)

    def save(self):
        g = {k: e.text() for k, e in self.fields.items()}
        try:
            if self.kind == "equip": wh.equip_add(g.get("name"), g.get("code"), g.get("etype"), g.get("factory"), self.user.username)
            elif self.kind == "spare_sup": wh.spare_supplier_add(g.get("name"), g.get("code"), g.get("phone"), g.get("note"), self.user.username)
            else: wh.contractor_add(g.get("name"), g.get("national_id"), g.get("phone"), g.get("job"), g.get("party"), self.user.username)
            self.accept()
        except Exception as e: self.err.setText(str(e))


class _RegistryTab(QWidget):
    SPECS = {
        "equip": ("قائمة المعدات والكبّات", "سجل المعدات والأجهزة بالمصنع", "➕ إضافة معدة جديدة",
                  ["كود", "اسم المعدة", "النوع", "المصنع", "الحالة"], (110, 260, 120, 140, 90),
                  [("code", "b"), ("name", "r"), ("etype", ""), ("factory", ""), ("state", "s")], "equip_list"),
        "spare_sup": ("قائمة موردي قطع الغيار", "الموردون المسجّلون لقطع الغيار", "➕ إضافة مورد جديد",
                      ["الكود", "اسم المورد", "التليفون", "ملاحظات", "الحالة"], (100, 280, 130, 180, 90),
                      [("code", "b"), ("name", "r"), ("phone", ""), ("note", "r"), ("state", "s")], "spare_supplier_list"),
        "contractor": ("دليل غير المعيّنين والمقاولين", "العمالة المؤقتة والفنيون الخارجيون والمقاولون", "➕ إضافة شخص / فني",
                       ["الاسم", "الرقم القومي", "التليفون", "المهنة", "المقاول/الجهة", "الحالة"], (200, 130, 120, 140, 180, 80),
                       [("name", "b"), ("national_id", ""), ("phone", ""), ("job", ""), ("party", "r"), ("state", "s")], "contractor_list"),
    }
    def __init__(self, user, kind):
        super().__init__(); self.user = user; self.kind = kind
        title, sub, addlbl, heads, widths, self._cols, self._getter = self.SPECS[kind]
        v = QVBoxLayout(self)
        v.addWidget(cw.banner(title, sub, [theme.btn(addlbl, "primary", self.new),
                                           theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, title))], BLUE))
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث"); self.q.textChanged.connect(self.reload); v.addWidget(self.q)
        self.t = cw.table(heads, widths, multi=False); v.addWidget(self.t, 1); self.reload()

    def new(self):
        if _RegistryDialog(self.user, self.kind, self).exec(): self.reload()

    def reload(self, *_):
        rows = getattr(wh, self._getter)(q=self.q.text().strip())
        cw.fill(self.t, rows, self._cols)


class FinishedWarehousePage(WarehouseHub): KIND = "finished"


class SpareWarehousePage(WarehouseHub):
    KIND = "spare"
    def extra_tabs(self):
        self.tabs.addTab(_CustodyTab(self.user), "أذون صرف العهد الشخصية")
        self.tabs.addTab(_RegistryTab(self.user, "equip"), "المعدات والكبّات")
        self.tabs.addTab(_RegistryTab(self.user, "spare_sup"), "موردي قطع الغيار")
        self.tabs.addTab(_RegistryTab(self.user, "contractor"), "دليل غير المعيّنين والمقاولين")
class CartonWarehousePage(WarehouseHub): KIND = "carton"
class PackagingWarehousePage(WarehouseHub): KIND = "packaging"
class RawWarehousePage(WarehouseHub): KIND = "raw"
class OilsWarehousePage(WarehouseHub): KIND = "oils"


# ───────────────────────────────── صفحة كل المخازن (تابات كبيرة جنب بعض فوق)
class AllWarehousesPage(QWidget):
    """المخازن الستة كتابات كبيرة جنب بعض؛ تدوس على اسم المخزن فوق تفتح تاباته تحته.
    تحميل كسول: كل مخزن يتبني أول ما تفتح تابه (أسرع في الفتح)."""
    SPECS = [(FinishedWarehousePage, "مخزن الإنتاج التام"), (SpareWarehousePage, "مخزن قطع الغيار"),
             (CartonWarehousePage, "مخزن الكرتون"), (PackagingWarehousePage, "مخزن مهمات التعبئة والتغليف"),
             (RawWarehousePage, "مخزن المواد الخام"), (OilsWarehousePage, "مخزن الزيوت والشحومات")]

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(6, 6, 6, 6); v.setSpacing(0)
        self.tabs = QTabWidget(); self.tabs.setLayoutDirection(Qt.RightToLeft)
        self.tabs.setStyleSheet(
            "QTabBar::tab{padding:12px 26px;margin-left:6px;border-radius:10px 10px 0 0;font-size:11pt;font-weight:bold;"
            "background:#F1F5F9;color:#334155;border:1px solid #CBD5E1;border-bottom:none;}"
            "QTabBar::tab:selected{background:#7A1026;color:white;border-color:#7A1026;}"
            "QTabBar::tab:hover:!selected{background:#E2E8F0;}"
            "QTabWidget::pane{border:1px solid #CBD5E1;border-radius:8px;top:-1px;background:white;}")
        self._built = [False] * len(self.SPECS)
        for _cls, name in self.SPECS:
            holder = QWidget(); hv = QVBoxLayout(holder); hv.setContentsMargins(0, 0, 0, 0)
            self.tabs.addTab(holder, name)
        v.addWidget(self.tabs)
        self.tabs.currentChanged.connect(self._build)
        self._build(0)

    def _build(self, idx):
        if idx < 0 or self._built[idx]: return
        cls = self.SPECS[idx][0]
        holder = self.tabs.widget(idx)
        holder.layout().addWidget(cls(self.user))
        self._built[idx] = True
