"""صفحة التحصيل من العملاء"""
import datetime as dt
from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QDialog, QFormLayout, QComboBox, QDoubleSpinBox, QLineEdit,
                               QDateEdit, QLabel, QInputDialog, QCheckBox)
from sqlalchemy import select
from .. import db, services as sv, collections as col
from ..models import Customer
from . import theme, table_tools as tt, cycle_widgets as cw, import_dialog as imp

COLOR = "#065F46"


class PaymentDialog(QDialog):
    def __init__(self, user, parent=None, customer_id=None):
        super().__init__(parent); self.user = user; self.number = None
        self.setWindowTitle("تحصيل من عميل"); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(560)
        v = QVBoxLayout(self); v.addWidget(theme.h2("إيصال تحصيل جديد"))
        f = QFormLayout()
        self.cust = QComboBox(); self.cust.setEditable(True); self.cust.setInsertPolicy(QComboBox.NoInsert); self.cust.setMinimumHeight(36)
        with db.session() as s:
            for c in s.scalars(select(Customer).where(Customer.active == True).order_by(Customer.kind, Customer.name)):  # noqa
                self.cust.addItem(c.name + (f"  — {c.old_code}" if c.old_code else "") + ("  (وكيل تصدير — $)" if c.kind == "export" else ""), c.id)
        self.cust.lineEdit().setPlaceholderText("اكتب اسم العميل أو كوده…"); self.cust.setCurrentIndex(-1)
        if customer_id: self.cust.setCurrentIndex(self.cust.findData(customer_id))
        self.cust.currentIndexChanged.connect(self.show_bal); f.addRow("العميل", self.cust)
        self.bal = QLabel(""); self.bal.setStyleSheet("font-weight:bold"); f.addRow("الرصيد الحالي", self.bal)
        self.amount = QDoubleSpinBox(); self.amount.setRange(0, 1_000_000_000); self.amount.setDecimals(2); self.amount.setMinimumHeight(36)
        self.amount.setGroupSeparatorShown(True); f.addRow("المبلغ", self.amount)
        self.tf = QLabel(""); self.tf.setStyleSheet("color:#065F46;font-weight:bold;background:#ECFDF5;padding:6px;border-radius:6px"); self.tf.setWordWrap(True)
        f.addRow("المبلغ بالعربي", self.tf)
        self.amount.valueChanged.connect(self._tafqeet); self.cust.currentIndexChanged.connect(self._tafqeet)
        self.date = QDateEdit(QDate.currentDate()); self.date.setCalendarPopup(True); self.date.setDisplayFormat("yyyy-MM-dd"); f.addRow("التاريخ", self.date)
        self.method = QComboBox(); self.method.addItems(col.METHODS); f.addRow("طريقة الدفع", self.method)
        self.ref = QLineEdit(); self.ref.setPlaceholderText("رقم الشيك / الإيصال / التحويل"); f.addRow("رقم المرجع", self.ref)
        from .. import banks
        self.bank = QComboBox(); self.bank.setEditable(True); self.bank.setInsertPolicy(QComboBox.NoInsert); self.bank.setMinimumHeight(36)
        self.bank.addItem("")
        for nm in banks.BANKS: self.bank.addItem(banks.badge(nm), nm)
        self.bank.setCurrentIndex(0)
        self.bank.lineEdit().setPlaceholderText("اختار أو اكتب اسم البنك"); f.addRow("البنك", self.bank)
        self.due = QDateEdit(QDate.currentDate()); self.due.setCalendarPopup(True); self.due.setDisplayFormat("yyyy-MM-dd"); f.addRow("استحقاق الشيك", self.due)
        self.notes = QLineEdit(); f.addRow("ملاحظات", self.notes)
        from . import cf_widgets as _cfw
        self._cf = _cfw.inputs("payment"); _cfw.add_to_form(f, self._cf)
        v.addLayout(f)
        self.method.currentTextChanged.connect(self.sync); self.sync()
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED}"); v.addWidget(self.err)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("💾 حفظ وطباعة الإيصال", "primary", lambda: self.save(True)))
        h.addWidget(theme.btn("حفظ", "", lambda: self.save(False))); h.addWidget(theme.btn("إلغاء", "", self.reject)); v.addLayout(h)
        self.show_bal()

    def _tafqeet(self, *_):
        from ..tafqeet import tafqeet
        cur = "USD" if "(وكيل تصدير" in self.cust.currentText() else "EGP"
        self.tf.setText(tafqeet(self.amount.value(), cur))

    def sync(self, *_):
        chk = self.method.currentText() == "شيك"; self.due.setEnabled(chk)
        self.bank.setEnabled(self.method.currentText() != "نقدي")

    def show_bal(self, *_):
        cid = self.cust.currentData()
        if not cid: self.bal.setText("—"); return
        ci = sv.customer_balance(cid); cur = "$" if "(وكيل تصدير" in self.cust.currentText() else "ج.م"
        b = ci["balance"]
        self.bal.setText((f"عليه {b:,.2f} {cur}" if b >= 0 else f"ليه رصيد دائن {abs(b):,.2f} {cur}") + (f"   (حد الائتمان {ci['limit']:,.2f})" if ci["limit"] else ""))

    def save(self, prn):
        cid = self.cust.currentData()
        if not cid: self.err.setText("اختار العميل من القايمة"); return
        if not theme.ask(self, f"تسجيل تحصيل {self.amount.value():,.2f} من «{self.cust.currentText()}»؟"): return
        try:
            self.number = col.add_payment(cid, self.amount.value(), self.user.username, self.date.date().toPython(), self.method.currentText(),
                                          self.ref.text(), self.bank.currentText().strip(), self.due.date().toPython() if self.method.currentText() == "شيك" else None,
                                          self.notes.text())
        except ValueError as e: self.err.setText(str(e)); return
        from . import cf_widgets as _cfw
        from ..models import Payment as _Pay
        with db.session() as _s:
            _o = _s.query(_Pay).filter_by(number=self.number).first() if self.number else None
            if _o: _o.extra = _cfw.dump(self._cf); _s.commit()
        if prn: print_receipt(self, self.number)
        self.accept()


def print_receipt(parent, number):
    r = next((x for x in col.payments_list(q=number) if x["number"] == number), None)
    if not r: return
    cur = "دولار أمريكي" if r["currency"] == "USD" else "جنيه مصري"
    ci = sv.customer_balance(r["customer_id"])
    company = sv.get_setting("company_name_ar") or "سيراميكا فينيسيا"
    rows = [("رقم الإيصال", r["number"]), ("التاريخ", f"{r['date']:%Y-%m-%d}"), ("استلمنا من", r["customer"]), ("مبلغ وقدره", f"{r['amount']:,.2f} {cur}"),
            ("طريقة الدفع", r["method"] + (f" — رقم {r['ref']}" if r["ref"] else "") + (f" — {r['bank']}" if r["bank"] else "")
             + (f" — استحقاق {r['due']:%Y-%m-%d}" if r["due"] else "")), ("ملاحظات", r["notes"]), ("الرصيد بعد التحصيل", f"{ci['balance']:,.2f}")]
    body = "".join(f"<tr><td style='padding:8px;background:#F1F5F9;width:30%'><b>{a}</b></td><td style='padding:8px'>{b or ''}</td></tr>" for a, b in rows)
    html = f"""<html dir="rtl"><body style="font-family:Tahoma;font-size:11pt">
<h2 style="color:#0B1B2B;margin:0">{company}</h2><h3 style="color:#065F46;margin:4px 0 14px">إيصال استلام نقدية / شيك</h3>
<table width="100%" border="1" cellspacing="0" style="border-collapse:collapse;border-color:#94A3B8">{body}</table>
{"<p style='color:#B91C1C;font-size:14pt'><b>— إيصال ملغي —</b> " + r['cancel'] + "</p>" if r['status'] == 'ملغي' else ""}
<br><br><table width="100%"><tr><td align="center">المستلم: {r['by']}<br><br>..................</td><td align="center">توقيع العميل<br><br>..................</td></tr></table>
</body></html>"""
    tt.print_html(parent, f"إيصال {number}", html, landscape=False)


class CollectionsPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        self.can = sv.has_perm(user, "collections"); self.can_cancel = sv.has_perm(user, "collections_cancel")
        b_new = theme.btn("+ تحصيل جديد", "primary", self.new); b_new.setVisible(self.can)
        v.addWidget(cw.banner("التحصيل من العملاء", "سجّل الفلوس اللي العميل دفعها (نقدي / شيك / تحويل) — رصيد العميل بينزل وبيظهر في كشف الحساب وحد الائتمان",
                              [b_new, theme.btn("تحديث", "", self.reload)], COLOR))
        self.k = cw.Kpis(4); v.addWidget(self.k)
        b = QHBoxLayout(); self.q = cw.search_box("بحث برقم الإيصال / العميل / رقم الشيك…", self.reload); b.addWidget(self.q, 1)
        self.dr = cw.DateRange(0, all_dates=False, on_change=self.reload); b.addWidget(self.dr)
        self.show_c = QCheckBox("وريني الملغي"); self.show_c.setChecked(True); self.show_c.toggled.connect(self.reload); b.addWidget(self.show_c); v.addLayout(b)
        b2 = QHBoxLayout()
        b2.addWidget(theme.btn("🖨 طباعة الإيصال", "", lambda: self._cur() and print_receipt(self, self._cur()["number"])))
        if self.can_cancel: b2.addWidget(theme.btn("✗ إلغاء إيصال", "danger", self.cancel))
        b2.addStretch(); self.sum = theme.hint(""); b2.addWidget(self.sum)
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "التحصيل")))
        if self.can:
            b2.addWidget(theme.btn("⬇ نموذج Excel", "", self.template)); b2.addWidget(theme.btn("⬆ استيراد Excel", "excel", self.imp))
        b2.addWidget(theme.btn("طباعة القائمة", "", lambda: tt.print_view(self, self.t, "التحصيل", ""))); v.addLayout(b2)
        self.t = cw.table(["رقم الإيصال", "التاريخ", "العميل", "المبلغ", "العملة", "طريقة الدفع", "رقم المرجع", "البنك", "استحقاق", "سجّله", "الحالة", "ملاحظات", "إجراءات"],
                          (95, 95, 240, 120, 60, 100, 120, 110, 95, 90, 80, 200))
        v.addWidget(self.t, 1); self.reload()

    def refresh(self): self.reload()

    def reload(self, *_):
        d1, d2 = self.dr.range(); self.rows = col.payments_list(d1, d2, self.q.text(), self.show_c.isChecked())
        cw.fill(self.t, self.rows, [("number", "b"), ("date", "d"), ("customer", "r"), ("amount", "m"), (lambda r: "$" if r["currency"] == "USD" else "ج.م", ""),
                                    ("method", ""), ("ref", ""), ("bank", ""), (lambda r: f"{r['due']:%Y-%m-%d}" if r["due"] else "", ""), ("by", ""),
                                    ("status", "s"), (lambda r: r["cancel"] or r["notes"], "r")])
        cw.add_actions(self.t, self.rows, lambda r: [("print", lambda: print_receipt(self, r["number"]))])
        from . import cf_widgets as _cfw
        from ..models import Payment as _Pay
        _cfw.fill_grid(self.t, "payment", _Pay, [r.get("id") for r in self.rows], 13, has_actions=True)
        st = col.stats(); ok = [r for r in self.rows if r["status"] == "مسجل" and r["currency"] == "EGP"]
        self.k.set([("تحصيل النهارده (ج.م)", f"{st['today']:,.2f}", COLOR), ("تحصيل الشهر (ج.م)", f"{st['month']:,.2f}", theme.PRIMARY),
                    ("شيكات لسه مستحقتش", st["checks"], theme.AMBER), ("المعروض (ج.م)", f"{sum(r['amount'] for r in ok):,.2f}", "#0F172A")])
        self.sum.setText(f"{len(self.rows)} إيصال")

    def _cur(self):
        rid = cw.current_id(self.t)
        return next((r for r in self.rows if r["id"] == rid), None) if rid else None

    def new(self):
        d = PaymentDialog(self.user, self)
        if d.exec(): theme.info(self, f"اتسجل الإيصال {d.number} ✓", "تم"); self.reload()

    def cancel(self):
        r = self._cur()
        if not r: theme.info(self, "اختار الإيصال"); return
        reason, ok = QInputDialog.getText(self, "إلغاء إيصال", f"سبب إلغاء الإيصال {r['number']} ({r['amount']:,.2f}):")
        if not ok: return
        try: col.cancel_payment(r["id"], reason, self.user.username)
        except ValueError as e: theme.warn(self, str(e)); return
        theme.info(self, "اتلغى الإيصال — والرصيد رجع زي ما كان.", "تم"); self.reload()

    def template(self):
        imp.save_template(self, "التحصيل", col.COLS, [["", dt.date.today().isoformat(), "1001", "اسم العميل", 15000, "شيك", "123456", "البنك الأهلي",
                                                     (dt.date.today() + dt.timedelta(days=30)).isoformat(), ""]],
                          notes=("كل سطر = إيصال. رقم الإيصال لو فاضي البرنامج بيديله رقم.", "العميل بالكود أو الاسم زي ما هو في البرنامج.",
                                 "طريقة الدفع: " + " / ".join(col.METHODS) + "."), choices={"طريقة الدفع": col.METHODS})

    def imp(self):
        if imp.run(self, self.user, "التحصيل", col.import_payments): self.reload()
