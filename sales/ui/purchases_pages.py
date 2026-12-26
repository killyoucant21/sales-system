"""يوميات المشتريات والموردين (جوه الإدارة المالية):
سجل الموردين الموحّد + دليل الحسابات + يوميات الشراء بالنوع + اليومية الشهرية + إقرار الخصم نموذج 41."""
import datetime as dt
from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QDialog, QFormLayout, QComboBox, QDoubleSpinBox,
                               QLineEdit, QDateEdit, QLabel, QCheckBox, QTabWidget, QTableWidget, QTableWidgetItem,
                               QSpinBox, QAbstractItemView, QInputDialog)
from .. import db, suppliers as sup, form41, services as sv
from ..tafqeet import tafqeet
from . import theme, cycle_widgets as cw, table_tools as tt

COLOR = "#1E3A8A"
KINDS = {"خام": "المواد الخام", "قطع غيار": "قطع الغيار", "زيوت": "الزيوت والمحروقات", "تعبئة": "التعبئة والتغليف",
         "صيانة": "الصيانة والإصلاح", "كتابة وطباعة": "الكتابة والطباعة"}


def _tafqeet_row(lbl):
    lbl.setStyleSheet("color:#065F46;font-weight:bold;background:#ECFDF5;padding:6px;border-radius:6px")
    lbl.setWordWrap(True)


# ============================================================ سجل الموردين الموحّد
class SupplierDialog(QDialog):
    def __init__(self, parent=None, row=None):
        super().__init__(parent); self.setWindowTitle("مورد"); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(560)
        self.sid = row["id"] if row else None
        v = QVBoxLayout(self); v.addWidget(theme.h2("بيانات المورد"))
        f = QFormLayout()
        self.name = QLineEdit(); f.addRow("اسم المورد الرسمي", self.name)
        self.tax = QLineEdit(); self.tax.setPlaceholderText("الرقم الضريبي"); f.addRow("الرقم الضريبي", self.tax)
        self.reg = QLineEdit(); f.addRow("السجل التجاري", self.reg)
        self.cat = QComboBox(); self.cat.addItems(sup.CATEGORIES); f.addRow("تصنيف التوريد", self.cat)
        self.act = QLineEdit(); self.act.setPlaceholderText("نشاط التوريد"); f.addRow("النشاط", self.act)
        self.contact = QLineEdit(); f.addRow("مسؤول الاتصال", self.contact)
        self.phone = QLineEdit(); f.addRow("الهاتف / الموبايل", self.phone)
        self.gov = QLineEdit(); f.addRow("المحافظة", self.gov)
        self.opening = QDoubleSpinBox(); self.opening.setRange(-1e9, 1e9); self.opening.setGroupSeparatorShown(True); f.addRow("رصيد افتتاحي (علينا)", self.opening)
        self.active = QCheckBox("مفعّل"); self.active.setChecked(True); f.addRow("", self.active)
        from . import cf_widgets as _cfw
        self._cf = _cfw.inputs("supplier"); _cfw.add_to_form(f, self._cf)
        v.addLayout(f)
        if row:
            self.name.setText(row.get("name", "")); self.tax.setText(row.get("tax_id", "")); self.reg.setText(row.get("reg_no", ""))
            self.cat.setCurrentText(row.get("category") or "خام"); self.act.setText(row.get("activity", "")); self.contact.setText(row.get("contact", ""))
            self.phone.setText(row.get("phone", "")); self.gov.setText(row.get("governorate", "")); self.opening.setValue(row.get("opening") or 0)
            self.active.setChecked(bool(row.get("active", True)))
            from ..models import Supplier as _Sup
            with db.session() as _s:
                _so = _s.get(_Sup, self.sid)
                if _so: _cfw.load(self._cf, _so)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED}"); v.addWidget(self.err)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("💾 حفظ", "primary", self.save)); h.addWidget(theme.btn("إلغاء", "", self.reject)); v.addLayout(h)

    def save(self):
        try:
            sup.save_supplier(dict(name=self.name.text(), tax_id=self.tax.text(), reg_no=self.reg.text(), category=self.cat.currentText(),
                                   activity=self.act.text(), contact=self.contact.text(), phone=self.phone.text(),
                                   governorate=self.gov.text(), opening=self.opening.value(), active=self.active.isChecked()), self.sid)
            from . import cf_widgets as _cfw
            from ..models import Supplier as _Sup
            with db.session() as _s:
                _so = _s.get(_Sup, self.sid) if self.sid else _s.query(_Sup).filter_by(name=self.name.text().strip()).order_by(_Sup.id.desc()).first()
                if _so: _cfw.save(_so, self._cf); _s.commit()
            self.accept()
        except Exception as e:
            self.err.setText(str(e))


class SuppliersRegisterPage(QWidget):
    TITLE = "سجل الموردين الموحّد"
    SUB = "الدليل المركزي الشامل لجميع موردي المصنع (قطع غيار • خامات • زيوت • تعبئة • خدمات)"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner(self.TITLE, self.SUB, [theme.btn("➕ إضافة مورد جديد", "primary", self.add)], color=COLOR))
        self.k = cw.Kpis(6); v.addWidget(self.k)
        b = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("اكتب اسم المورد، الكود أو الرقم الضريبي…"); self.q.returnPressed.connect(self.reload)
        self.cat = cw.combo(["الكل"] + sup.CATEGORIES, first=None); self.cat.currentIndexChanged.connect(self.reload)
        b.addWidget(self.q, 1); b.addWidget(QLabel("التصنيف")); b.addWidget(self.cat)
        b.addWidget(theme.btn("🔎 تصفية", "primary", self.reload))
        b.addWidget(theme.btn("✏️ تعديل", "", self.edit))
        b.addWidget(theme.btn("📋 نموذج", "", self.template))
        b.addWidget(theme.btn("استيراد Excel", "excel", self.imp))
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "سجل_الموردين")))
        v.addLayout(b)
        self.t = cw.table(["الكود", "اسم المورد الرسمي", "الرقم الضريبي", "السجل التجاري", "التصنيف", "النشاط",
                           "مسؤول الاتصال", "الهاتف", "المحافظة", "الرصيد علينا", "الحالة"],
                          (70, 240, 110, 100, 90, 140, 130, 110, 90, 110), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def reload(self, *_):
        cat = "" if self.cat.currentText() == "الكل" else self.cat.currentText()
        self.rows = sup.suppliers_list(q=self.q.text().strip(), category=cat)
        st = sup.supplier_stats()
        self.k.set([("إجمالي الموردين", st["total"], COLOR), ("الموردين المفعّلين", st["active"], theme.GREEN),
                    ("قطع غيار", st["by"].get("قطع غيار", 0), "#DC2626"), ("خامات ومواد أولية", st["by"].get("خام", 0), "#D97706"),
                    ("زيوت ومحروقات", st["by"].get("زيوت", 0), "#0E7490"), ("تعبئة وتغليف", st["by"].get("تعبئة", 0), "#0F766E")])
        self.t.setRowCount(0)
        for r in self.rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            vals = [r["code"], r["name"], r["tax_id"], r["reg_no"], r["category"], r["activity"], r["contact"], r["phone"],
                    r["governorate"], f"{r['balance']:,.2f}", "مفعّل" if r["active"] else "موقوف"]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val)); it.setTextAlignment(Qt.AlignCenter)
                if c == 0: it.setData(Qt.UserRole, r["id"])
                self.t.setItem(i, c, it)
        from . import cf_widgets as _cfw
        from ..models import Supplier as _Sup
        _cfw.fill_grid(self.t, "supplier", _Sup, [r.get("id") for r in self.rows], 11)

    def _sel(self):
        r = self.t.currentRow()
        return self.rows[r] if 0 <= r < len(self.rows) else None

    def imp(self):
        from . import import_dialog as imp
        from .. import finance_import as fi
        if imp.run(self, self.user, "سجل الموردين", fi.import_suppliers): self.reload()

    def template(self):
        from . import import_dialog as imp
        head = ["اسم المورد", "الرقم الضريبي", "الكود", "السجل التجاري", "التصنيف", "النشاط",
                "المحافظة", "العنوان", "الهاتف", "مسؤول الاتصال", "رصيد افتتاحي", "الحالة"]
        ex = [["المتحدة للتوريدات العمومية", "625800214", "208", "", "زيوت", "توريد زيوت ومحروقات",
               "القاهرة", "", "01000000000", "عمرو عاشور", 0, "نشط"]]
        imp.save_template(self, "سجل الموردين", head, ex, notes=(
            "اسم المورد إجباري. لو الرقم الضريبي (أو الاسم) موجود بيتحدّث، ولو جديد بيتضاف.",
            "التصنيف: خام / قطع غيار / زيوت / تعبئة / خدمات.",
            "الحالة: نشط أو معطل."), choices={"الحالة": ["نشط", "معطل"], "التصنيف": ["خام", "قطع غيار", "زيوت", "تعبئة", "خدمات"]})

    def add(self):
        if SupplierDialog(self).exec(): self.reload()

    def edit(self):
        r = self._sel()
        if not r: theme.info(self, "اختار مورد الأول."); return
        if SupplierDialog(self, r).exec(): self.reload()

    def refresh(self): self.reload()


class SuppliersAccountsPage(SuppliersRegisterPage):
    """دليل وحسابات الموردين (FI Suppliers) — نفس الدليل بتركيز على الأرصدة."""
    TITLE = "دليل وحسابات الموردين"
    SUB = "إدارة بيانات الموردين وأرقام التسجيل الضريبي وتصنيفات التوريد لمخازن الشركة"


# ============================================================ فاتورة مشتريات (بالضريبة والخصم)
class PurchaseInvoiceDialog(QDialog):
    def __init__(self, user, kind, parent=None):
        super().__init__(parent); self.user = user; self.kind = kind
        self.setWindowTitle("تسجيل فاتورة"); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(680)
        v = QVBoxLayout(self); v.addWidget(theme.h2(f"فاتورة مشتريات — {KINDS.get(kind, kind)}"))
        f = QFormLayout()
        self.sup = QComboBox(); self.sup.setEditable(True); self.sup.setInsertPolicy(QComboBox.NoInsert); self.sup.setMinimumHeight(34)
        for r in sup.suppliers_list(active_only=True):
            self.sup.addItem(f"{r['name']}  — {r['code']}", r["id"])
        self.sup.setCurrentIndex(-1); self.sup.lineEdit().setPlaceholderText("اختار المورد…"); f.addRow("المورد", self.sup)
        self.ref = QLineEdit(); self.ref.setPlaceholderText("رقم فاتورة المورد"); f.addRow("رقم الفاتورة", self.ref)
        self.date = QDateEdit(QDate.currentDate()); self.date.setCalendarPopup(True); self.date.setDisplayFormat("yyyy-MM-dd"); f.addRow("تاريخ الاستلام", self.date)
        self.deal = QComboBox(); self.deal.addItems(form41.DEAL_TYPES); self.deal.currentTextChanged.connect(self.recalc); f.addRow("طبيعة التعامل", self.deal)
        v.addLayout(f)
        # بنود الفاتورة
        self.lt = QTableWidget(0, 3); self.lt.setHorizontalHeaderLabels(["كود الصنف", "الكمية", "سعر الوحدة"])
        self.lt.horizontalHeader().setStretchLastSection(True); self.lt.setMinimumHeight(140)
        self.lt.cellChanged.connect(self.recalc); v.addWidget(self.lt)
        hb = QHBoxLayout(); hb.addWidget(theme.btn("➕ سطر", "", self.add_line)); hb.addWidget(theme.btn("🗑 حذف سطر", "", self.del_line)); hb.addStretch(); v.addLayout(hb)
        self.add_line()
        # الضرائب
        g = QFormLayout()
        self.vat = QDoubleSpinBox(); self.vat.setRange(0, 100); self.vat.setValue(14); self.vat.setSuffix(" %"); self.vat.valueChanged.connect(self.recalc); g.addRow("ض.ق.م", self.vat)
        self.wht = QDoubleSpinBox(); self.wht.setRange(0, 100); self.wht.setSuffix(" %"); self.wht.valueChanged.connect(self.recalc); g.addRow("خصم أ.ت.ص (نموذج 41)", self.wht)
        self.sum = QLabel(""); self.sum.setStyleSheet("font-weight:bold"); g.addRow("الإجماليات", self.sum)
        v.addLayout(g)
        self.tf = QLabel(""); _tafqeet_row(self.tf); v.addWidget(self.tf)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED}"); v.addWidget(self.err)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("💾 حفظ الفاتورة", "primary", self.save)); h.addWidget(theme.btn("إلغاء", "", self.reject)); v.addLayout(h)
        self.recalc()

    def add_line(self):
        i = self.lt.rowCount(); self.lt.insertRow(i)
        for c in range(3): self.lt.setItem(i, c, QTableWidgetItem(""))

    def del_line(self):
        r = self.lt.currentRow()
        if r >= 0: self.lt.removeRow(r); self.recalc()

    def _lines(self):
        out = []
        for i in range(self.lt.rowCount()):
            code = (self.lt.item(i, 0).text() if self.lt.item(i, 0) else "").strip()
            if not code: continue
            qty = sv._f(self.lt.item(i, 1).text() if self.lt.item(i, 1) else 0)
            cost = sv._f(self.lt.item(i, 2).text() if self.lt.item(i, 2) else 0)
            out.append(dict(code=code, qty=qty, unit_cost=cost))
        return out

    def recalc(self, *_):
        if not hasattr(self, "wht"): return                 # لسه بيتبني
        if not self.wht.signalsBlocked():
            self.wht.blockSignals(True); self.wht.setValue(form41.wht_for(self.deal.currentText())); self.wht.blockSignals(False)
        before = sum(ln["qty"] * ln["unit_cost"] for ln in self._lines())
        vat = round(before * self.vat.value() / 100, 2); wht = round(before * self.wht.value() / 100, 2); net = round(before + vat - wht, 2)
        self.sum.setText(f"قبل الضريبة {before:,.2f}  +  ض.ق.م {vat:,.2f}  −  خصم {wht:,.2f}  =  صافي {net:,.2f} ج.م")
        self.tf.setText("التفقيط: " + tafqeet(net, "EGP"))

    def save(self):
        try:
            sid = self.sup.currentData()
            if not sid: raise ValueError("اختار المورد")
            lines = self._lines()
            if not lines: raise ValueError("ضيف سطر واحد على الأقل")
            sup.add_purchase(sid, lines, user_name=self.user.username, date=self.date.date().toPython(), ref=self.ref.text(),
                             kind=self.kind, deal_type=self.deal.currentText(), vat_rate=self.vat.value(), wht_rate=self.wht.value())
            self.accept()
        except Exception as e:
            self.err.setText(str(e))


class PurchaseJournalPage(QWidget):
    KIND = "خام"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        title = f"يومية مشتريات {KINDS.get(self.KIND, self.KIND)}"
        v.addWidget(cw.banner(title, "تسجيل ومتابعة فواتير المشتريات واحتساب ض.ق.م والخصم أ.ت.ص (نموذج 41)",
                              [theme.btn("➕ تسجيل فاتورة جديدة", "primary", self.new)], color=COLOR))
        self.k = cw.Kpis(5); v.addWidget(self.k)
        self.dr = cw.DateRange(all_dates=True, on_change=self.reload); v.addWidget(self.dr)
        b = QHBoxLayout(); b.addStretch(); b.addWidget(theme.btn("🚫 إلغاء فاتورة", "", self.cancel))
        b.addWidget(theme.btn("📋 نموذج Excel", "", self.template))
        b.addWidget(theme.btn("استيراد Excel", "excel", self.imp))
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, f"مشتريات_{self.KIND}"))); v.addLayout(b)
        self.t = cw.table(["رقم الإذن", "رقم الفاتورة", "التاريخ", "المورد", "الرقم الضريبي", "المبلغ قبل الضريبة",
                           "ض.ق.م 14%", "الخصم أ.ت.ص", "صافي المستحق", "الحالة"], (80, 100, 90, 200, 110, 120, 100, 100, 110), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def reload(self, *_):
        d1, d2 = self.dr.range(); self.rows = sup.purchases_list(d1=d1, d2=d2, kind=self.KIND)
        st = sup.purchases_stats(d1=d1, d2=d2, kind=self.KIND)
        self.k.set([("إجمالي الفواتير", st["count"], COLOR), ("إجمالي المشتريات", float(st["base"]), theme.GREEN),
                    ("ض.ق.م المضافة", float(st["vat"]), "#0E7490"), ("الخصم والتحصيل (أ.ت.ص)", float(st["wht"]), "#DC2626"),
                    ("مشتريات اليوم", float(st["today"]), "#D97706")])
        self.t.setRowCount(0)
        for r in self.rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            vals = [r["number"], r["ref"], str(r["date"]), r["supplier"], r["supplier_tax"], f"{r['before_tax']:,.2f}",
                    f"{r['vat']:,.2f}", f"{r['wht']:,.2f}", f"{r['total']:,.2f}", r["status"]]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val)); it.setTextAlignment(Qt.AlignCenter)
                if c == 0: it.setData(Qt.UserRole, r["id"])
                if r["status"] == "ملغاة": it.setForeground(Qt.red)
                self.t.setItem(i, c, it)

    def new(self):
        if PurchaseInvoiceDialog(self.user, self.KIND, self).exec(): self.reload()

    def cancel(self):
        r = self.t.currentRow()
        if not (0 <= r < len(self.rows)): theme.info(self, "اختار فاتورة الأول."); return
        reason, ok = QInputDialog.getText(self, "إلغاء", "سبب الإلغاء:")
        if ok and reason.strip():
            sup.cancel_purchase(self.rows[r]["id"], reason, self.user.username); self.reload()

    _IMPORTERS = {"خام": "import_purchases_raw", "قطع غيار": "import_purchases_spare",
                  "زيوت": "import_purchases_oil", "تعبئة": "import_purchases_pack",
                  "صيانة": "import_purchases_maintenance", "كتابة وطباعة": "import_purchases_writing"}

    def imp(self):
        from . import import_dialog as imp
        from .. import finance_import as fi
        fn = getattr(fi, self._IMPORTERS.get(self.KIND, "import_purchases_raw"))
        if imp.run(self, self.user, f"مشتريات {KINDS.get(self.KIND, self.KIND)}", fn): self.reload()

    def template(self):
        from . import import_dialog as imp
        head = ["اسم المورد", "الرقم الضريبي", "رقم فاتورة المورد", "التاريخ", "طبيعة التعامل",
                "المبلغ قبل الضريبة", "نسبة ض.ق.م", "نسبة الخصم", "ملاحظات"]
        ex = [["المتحدة للتوريدات العمومية", "625800214", "6122", "2026-10-03", "زيوت ومحروقات", 8000, 14, 3, ""]]
        imp.save_template(self, f"مشتريات {KINDS.get(self.KIND, self.KIND)}", head, ex, notes=(
            "المبلغ قبل الضريبة إجباري. المورد بيتعرّف بالرقم الضريبي أو الاسم (لو مش موجود بيتضاف تلقائياً).",
            "طبيعة التعامل بتحدّد نسبة الخصم أ.ت.ص (نموذج 41) لو سبت «نسبة الخصم» فاضية: توريدات/مقاولات/نقل 1% · خدمات/زيوت/مطبوعات 3% · عمولة/مهن حرة 5%.",
            "التاريخ بصيغة YYYY-MM-DD. الفاتورة بتدخل «مسجلة» وبتظهر في نموذج 41 تلقائياً."),
            choices={"طبيعة التعامل": ["توريدات", "مقاولات", "خدمات", "زيوت ومحروقات", "عمولة / سمسرة", "مهن حرة", "نقل وشحن", "مطبوعات ودعاية", "أخرى"]})

    def refresh(self): self.reload()


class RawPurchasesPage(PurchaseJournalPage): KIND = "خام"
class SparePurchasesPage(PurchaseJournalPage): KIND = "قطع غيار"
class OilPurchasesPage(PurchaseJournalPage): KIND = "زيوت"
class PackPurchasesPage(PurchaseJournalPage): KIND = "تعبئة"
class MaintenancePurchasesPage(PurchaseJournalPage): KIND = "صيانة"
class WritingPurchasesPage(PurchaseJournalPage): KIND = "كتابة وطباعة"


# ============================================================ اليومية الشهرية
class MonthlyPurchasesPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("اليومية الشهرية للمشتريات", "كشف إجمالي وتفصيلي لحركات وفواتير المشتريات والضرائب والخصومات خلال الشهر", color=COLOR))
        self.k = cw.Kpis(4); v.addWidget(self.k)
        b = QHBoxLayout()
        self.year = QSpinBox(); self.year.setRange(2020, 2100); self.year.setValue(dt.date.today().year)
        self.month = QComboBox(); self.month.addItems([f"{m:02d} - {n}" for m, n in enumerate(
            ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"], 1)])
        self.month.setCurrentIndex(dt.date.today().month - 1)
        b.addWidget(QLabel("السنة")); b.addWidget(self.year); b.addWidget(QLabel("الشهر")); b.addWidget(self.month)
        b.addWidget(theme.btn("📊 استعراض اليومية", "primary", self.reload)); b.addStretch()
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "اليومية_الشهرية"))); v.addLayout(b)
        self.t = cw.table(["#", "النوع", "رقم الإذن", "رقم الفاتورة", "التاريخ", "المورد", "الرقم الضريبي",
                           "المبلغ الأساسي", "ض.ق.م", "الخصم أ.ت.ص", "صافي المستحق"], (50, 80, 80, 100, 90, 200, 110, 110, 90, 100), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def reload(self, *_):
        d = form41.monthly(self.year.value(), self.month.currentIndex() + 1)
        self.k.set([("عدد الفواتير", d["count"], COLOR), ("إجمالي المشتريات", float(d["base"]), theme.GREEN),
                    ("ض.ق.م المضافة", float(d["vat"]), "#0E7490"), ("صافي المستحق للموردين", float(d["net"]), "#DC2626")])
        self.t.setRowCount(0)
        for r in d["rows"]:
            i = self.t.rowCount(); self.t.insertRow(i)
            vals = [r["n"], KINDS.get(r["kind"], r["kind"]), r["number"], r["invoice"], str(r["date"]), r["supplier"],
                    r["tax_no"], f"{r['base']:,.2f}", f"{r['vat']:,.2f}", f"{r['wht']:,.2f}", f"{r['net']:,.2f}"]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val)); it.setTextAlignment(Qt.AlignCenter); self.t.setItem(i, c, it)

    def refresh(self): self.reload()


# ============================================================ إقرار الخصم نموذج 41
class Form41Page(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("إقرار الخصم والتحصيل الربع سنوي (نموذج 41)",
                              "تقرير مبالغ الخصم تحت حساب الضريبة المسددة للموردين لتقديمها لمصلحة الضرائب المصرية",
                              [theme.btn("🖨 طباعة نموذج 41 المعتمد", "", self.print_form)], color="#991B1B"))
        self.k = cw.Kpis(3); v.addWidget(self.k)
        b = QHBoxLayout()
        self.year = QSpinBox(); self.year.setRange(2020, 2100); self.year.setValue(dt.date.today().year)
        self.q = QComboBox(); self.q.addItems([lbl for lbl, _, _ in form41.QUARTERS]); self.q.setCurrentIndex((dt.date.today().month - 1) // 3)
        b.addWidget(QLabel("السنة الضريبية")); b.addWidget(self.year); b.addWidget(QLabel("الربع السنوي")); b.addWidget(self.q, 1)
        b.addWidget(theme.btn("⤓ استخراج نموذج 41", "primary", self.reload))
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "نموذج_41"))); v.addLayout(b)
        self.t = cw.table(["#", "الرقم الضريبي للممول", "اسم الممول (المورد)", "رقم الفاتورة", "تاريخ التعامل",
                           "طبيعة التعامل", "القيمة الإجمالية للتعامل", "النسبة", "الضريبة المحصلة"],
                          (50, 150, 220, 100, 100, 130, 150, 70), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def reload(self, *_):
        self.rep = form41.report(self.year.value(), self.q.currentIndex() + 1)
        self.k.set([("عدد العمليات الخاضعة للخصم", self.rep["count"], "#991B1B"),
                    ("إجمالي وعاء الخصم (القيمة الأساسية)", float(self.rep["base"]), theme.GREEN),
                    ("إجمالي الضريبة المستقطعة (الواجب توريدها)", float(self.rep["tax"]), "#D97706")])
        self.t.setRowCount(0)
        for r in self.rep["rows"]:
            i = self.t.rowCount(); self.t.insertRow(i)
            vals = [r["n"], r["tax_no"], r["supplier"], r["invoice"], str(r["date"]), r["deal_type"],
                    f"{r['base']:,.2f}", f"{r['rate']:g}%", f"{r['tax']:,.2f}"]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val)); it.setTextAlignment(Qt.AlignCenter); self.t.setItem(i, c, it)

    def print_form(self):
        if not self.rep["rows"]: theme.info(self, "مفيش عمليات في الربع ده."); return
        head = ["#", "الرقم الضريبي", "اسم الممول", "رقم الفاتورة", "التاريخ", "طبيعة التعامل", "القيمة", "النسبة", "الضريبة المحصلة"]
        rows = [[r["n"], r["tax_no"], r["supplier"], r["invoice"], str(r["date"]), r["deal_type"], f"{r['base']:,.2f}", f"{r['rate']:g}%", f"{r['tax']:,.2f}"] for r in self.rep["rows"]]
        meta = [("الفترة الضريبية", self.rep["label"]), ("السنة", str(self.rep["year"]))]
        totals = [("إجمالي وعاء الخصم", f"{self.rep['base']:,.2f} ج.م"), ("إجمالي الضريبة المحصلة", f"{self.rep['tax']:,.2f} ج.م"),
                  ("فقط", tafqeet(self.rep["tax"], "EGP"))]
        html = cw.document_html("نموذج 41 — الخصم والتحصيل من المنبع", "", meta, head, rows, totals=totals)
        tt.print_html(self, "نموذج 41", html)

    def refresh(self): self.reload()


# ============================================================ الهَب الرئيسي (تاب داخل الإدارة المالية)
class PurchasesHub(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        self.tabs = QTabWidget(); v.addWidget(self.tabs)
        self.pages = [
            ("سجل الموردين الموحّد", SuppliersRegisterPage(user)),
            ("دليل وحسابات الموردين", SuppliersAccountsPage(user)),
            ("مشتريات المواد الخام", RawPurchasesPage(user)),
            ("مشتريات قطع الغيار", SparePurchasesPage(user)),
            ("مشتريات الزيوت والمحروقات", OilPurchasesPage(user)),
            ("مشتريات التعبئة والتغليف", PackPurchasesPage(user)),
            ("اليومية الشهرية للمشتريات", MonthlyPurchasesPage(user)),
            ("إقرار الخصم (نموذج 41)", Form41Page(user)),
        ]
        for name, pg in self.pages:
            self.tabs.addTab(pg, name)
        self.tabs.currentChanged.connect(self._refresh_tab)

    def _refresh_tab(self, i):
        pg = self.pages[i][1]
        if hasattr(pg, "refresh"): pg.refresh()

    def refresh(self):
        if self.pages: self.pages[self.tabs.currentIndex()][1].refresh()
