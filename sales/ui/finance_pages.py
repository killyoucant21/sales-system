"""شاشات الشيكات، الخزنة، المصروفات"""
import datetime as dt
from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QComboBox, QInputDialog, QDialog, QFormLayout,
                               QDoubleSpinBox, QLineEdit, QDateEdit, QLabel)
from .. import services as sv, finance as fin
from . import theme, cycle_widgets as cw, table_tools as tt

PURPLE, GREEN, RED = "#7C3AED", theme.GREEN, theme.RED


# ===================================================================== الشيكات
class ChecksPage(QWidget):
    VIEWS = [("تحت التحصيل", "due"), ("محصّلة", "cashed"), ("مرتدة", "bounced"), ("الكل", "")]

    def __init__(self, user):
        super().__init__(); self.user = user; self.can = sv.has_perm(user, "checks")
        v = cw.page_layout(self)
        v.addWidget(cw.banner("الشيكات", "كل الشيكات اللي اتسجّلت في التحصيل — تنبيه قبل الاستحقاق، وعلّم الشيك «تحصّل» أو «ارتد»",
                              [theme.btn("تحديث", "", self.reload)], PURPLE))
        self.k = cw.Kpis(3); v.addWidget(self.k)
        b = QHBoxLayout(); self.q = cw.search_box("بحث برقم الشيك / العميل / البنك…", self.reload); b.addWidget(self.q, 1)
        self.st = QComboBox()
        for t, k in self.VIEWS: self.st.addItem(t, k)
        self.st.currentIndexChanged.connect(self.reload); b.addWidget(self.st); v.addLayout(b)
        b2 = QHBoxLayout()
        if self.can:
            b2.addWidget(theme.btn("✓ تحصّل", "green", lambda: self._set("محصّل")))
            b2.addWidget(theme.btn("✗ ارتد (يرجع على العميل)", "danger", lambda: self._set("مرتد")))
        b2.addStretch(); self.sum = theme.hint(""); b2.addWidget(self.sum)
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "الشيكات"))); v.addLayout(b2)
        self.t = cw.table(["رقم الشيك", "العميل", "المبلغ", "البنك", "تاريخ الاستحقاق", "باقي", "الحالة", "تاريخ التسجيل"],
                          (120, 240, 120, 150, 120, 110, 110, 120))
        v.addWidget(self.t, 1); self.reload()

    def refresh(self): self.reload()

    def reload(self, *_):
        self.rows = fin.checks(self.st.currentData(), q=self.q.text())
        def days(r):
            d = r["days"]
            return "—" if d is None else ("النهارده" if d == 0 else (f"فات {abs(d)} يوم" if d < 0 else f"باقي {d} يوم"))
        cw.fill(self.t, self.rows, [("number", "b"), ("customer", "r"), ("amount", "m"), ("bank", ""), ("due", "d"),
                                    (days, ""), ("state", "s"), ("date", "d")])
        s = fin.checks_stats()
        self.k.set([("تحت التحصيل (ج.م)", f"{s['due_amount']:,.2f}", PURPLE), ("فات ميعادها", s["overdue"], RED),
                    ("خلال 7 أيام", s["soon"], theme.AMBER)])
        self.sum.setText(f"{len(self.rows)} شيك")

    def _set(self, state):
        rid = cw.current_id(self.t)
        if not rid: theme.info(self, "اختار الشيك الأول"); return
        r = next(x for x in self.rows if x["id"] == rid)
        reason = ""
        if state == "مرتد":
            reason, ok = QInputDialog.getText(self, "شيك مرتد", f"سبب ارتداد شيك {r['ref'] or r['number']} ({r['amount']:,.2f})؟")
            if not ok: return
        elif not theme.ask(self, f"تعليم شيك {r['ref'] or r['number']} بمبلغ {r['amount']:,.2f} إنه اتحصّل؟"): return
        try: fin.set_check(rid, state, self.user.username, reason)
        except ValueError as e: theme.warn(self, str(e)); return
        theme.info(self, "اتحصّل ✓" if state == "محصّل" else "اتعلّم مرتد — والمبلغ رجع على العميل.", "تم"); self.reload()


# ===================================================================== المصروفات
class ExpenseDialog(QDialog):
    def __init__(self, user, parent=None):
        super().__init__(parent); self.user = user; self.number = None
        self.setWindowTitle("مصروف جديد"); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(460)
        v = QVBoxLayout(self); v.addWidget(theme.h2("تسجيل مصروف"))
        f = QFormLayout()
        self.cat = QComboBox(); self.cat.setEditable(True); self.cat.addItems(fin.EXPENSE_CATS); self.cat.setCurrentIndex(-1); self.cat.setMinimumHeight(34); f.addRow("البند", self.cat)
        self.amount = QDoubleSpinBox(); self.amount.setRange(0, 1e9); self.amount.setDecimals(2); self.amount.setGroupSeparatorShown(True); self.amount.setMinimumHeight(34); f.addRow("المبلغ", self.amount)
        self.date = QDateEdit(QDate.currentDate()); self.date.setCalendarPopup(True); self.date.setDisplayFormat("yyyy-MM-dd"); f.addRow("التاريخ", self.date)
        self.method = QComboBox(); self.method.addItems(["نقدي", "بنك"]); f.addRow("مصدر الدفع", self.method)
        self.ref = QLineEdit(); f.addRow("مرجع / إيصال", self.ref)
        self.notes = QLineEdit(); f.addRow("ملاحظات", self.notes)
        v.addLayout(f); self.method.currentTextChanged.connect(self._hint)
        self.hint = theme.hint(""); v.addWidget(self.hint); self._hint()
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{RED}"); v.addWidget(self.err)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("حفظ", "primary", self.save)); h.addWidget(theme.btn("إلغاء", "", self.reject)); v.addLayout(h)

    def _hint(self, *_):
        self.hint.setText("هيتخصم من الخزنة (كاش)" if self.method.currentText() == "نقدي" else "من البنك — مش بيأثر على الخزنة")

    def save(self):
        try: self.number = fin.add_expense(self.cat.currentText(), self.amount.value(), self.user.username,
                                           self.date.date().toPython(), self.method.currentText(), self.ref.text(), self.notes.text())
        except ValueError as e: self.err.setText(str(e)); return
        self.accept()


class ExpensesPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user; self.can = sv.has_perm(user, "expenses")
        v = cw.page_layout(self)
        nb = theme.btn("+ مصروف جديد", "primary", self.new); nb.setVisible(self.can)
        v.addWidget(cw.banner("المصروفات", "مصاريف الشركة بالبنود — النقدي بيتخصم من الخزنة، وبيدخل في تقرير الأرباح",
                              [nb, theme.btn("تحديث", "", self.reload)], "#B45309"))
        self.k = cw.Kpis(3); v.addWidget(self.k)
        b = QHBoxLayout(); self.q = cw.search_box("بحث…", self.reload); b.addWidget(self.q, 1)
        self.cat = QComboBox(); self.cat.addItem("كل البنود", ""); [self.cat.addItem(c, c) for c in fin.EXPENSE_CATS]; self.cat.currentIndexChanged.connect(self.reload); b.addWidget(self.cat)
        self.dr = cw.DateRange(30, on_change=self.reload); b.addWidget(self.dr); v.addLayout(b)
        b2 = QHBoxLayout()
        if self.can: b2.addWidget(theme.btn("✗ إلغاء مصروف", "danger", self.cancel))
        b2.addStretch(); self.sum = theme.hint(""); b2.addWidget(self.sum)
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "المصروفات"))); v.addLayout(b2)
        self.t = cw.table(["رقم", "التاريخ", "البند", "المبلغ", "مصدر الدفع", "مرجع", "سجّله", "الحالة", "ملاحظات"],
                          (80, 95, 160, 120, 90, 110, 100, 80, 220))
        v.addWidget(self.t, 1); self.reload()

    def refresh(self): self.reload()

    def reload(self, *_):
        d1, d2 = self.dr.range(); self.rows = fin.expenses_list(d1, d2, self.q.text(), self.cat.currentData())
        cw.fill(self.t, self.rows, [("number", "b"), ("date", "d"), ("category", "r"), ("amount", "m"), ("method", ""), ("ref", ""),
                                    ("by", ""), ("status", "s"), (lambda r: r["cancel"] or r["notes"], "r")])
        ok = [r for r in self.rows if r["status"] == "مسجل"]
        self.k.set([("إجمالي المعروض", f"{sum(r['amount'] for r in ok):,.2f}", "#B45309"),
                    ("نقدي (من الخزنة)", f"{sum(r['amount'] for r in ok if r['method'] == 'نقدي'):,.2f}", RED),
                    ("بنك", f"{sum(r['amount'] for r in ok if r['method'] == 'بنك'):,.2f}", theme.PRIMARY)])
        self.sum.setText(f"{len(self.rows)} مصروف")

    def new(self):
        d = ExpenseDialog(self.user, self)
        if d.exec(): theme.info(self, f"اتسجل {d.number} ✓", "تم"); self.reload()

    def cancel(self):
        rid = cw.current_id(self.t)
        if not rid: theme.info(self, "اختار المصروف"); return
        reason, ok = QInputDialog.getText(self, "إلغاء مصروف", "السبب:")
        if not ok: return
        try: fin.cancel_expense(rid, reason, self.user.username)
        except ValueError as e: theme.warn(self, str(e)); return
        theme.info(self, "اتلغى ✓", "تم"); self.reload()


# ===================================================================== الخزنة
class CashboxPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user; self.can = sv.has_perm(user, "cashbox")
        v = cw.page_layout(self)
        btns = [theme.btn("تحديث", "", self.reload)]
        if self.can:
            btns = [theme.btn("+ إيداع/إضافة كاش", "green", lambda: self.move("وارد")),
                    theme.btn("− سحب/إيداع بنك", "danger", lambda: self.move("منصرف"))] + btns
        v.addWidget(cw.banner("الخزنة", "الكاش الموجود فعلًا — بيزيد بالتحصيل النقدي، وبينقص بالمصروفات النقدي والسحب", btns, GREEN))
        self.k = cw.Kpis(4); v.addWidget(self.k)
        b = QHBoxLayout(); b.addStretch(); self.dr = cw.DateRange(7, on_change=self.reload); b.addWidget(self.dr)
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "كشف الخزنة")))
        b.addWidget(theme.btn("طباعة الكشف", "", lambda: tt.print_view(self, self.t, "كشف الخزنة", ""))); v.addLayout(b)
        self.t = cw.table(["التاريخ", "المستند", "البيان", "وارد", "منصرف", "الرصيد"], (110, 90, 420, 120, 120, 130), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def refresh(self): self.reload()

    def reload(self, *_):
        bal = fin.cash_balance(); st = fin.checks_stats()
        d1, d2 = self.dr.range()
        if not d1: d1 = dt.date.today() - dt.timedelta(days=7)
        if not d2: d2 = dt.date.today()
        led = fin.cash_ledger(d1, d2)
        cw.fill(self.t, [dict(id=i, **r) for i, r in enumerate(led)],
                [("date", "d"), ("ref", ""), ("desc", "r"), (lambda r: r["vin"] or "", "m"), (lambda r: r["vout"] or "", "m"), ("bal", "m")])
        vin = sum(r["vin"] for r in led); vout = sum(r["vout"] for r in led)
        self.k.set([("الكاش في الخزنة الآن", f"{bal:,.2f}", GREEN), ("وارد الفترة", f"{vin:,.2f}", theme.PRIMARY),
                    ("منصرف الفترة", f"{vout:,.2f}", RED), ("شيكات تحت التحصيل", f"{st['due_amount']:,.2f}", PURPLE)])

    def move(self, direction):
        amt, ok = QInputDialog.getDouble(self, "إيداع/إضافة كاش" if direction == "وارد" else "سحب/إيداع بنك", "المبلغ:", 0, 0, 1e9, 2)
        if not ok or amt <= 0: return
        reason, ok = QInputDialog.getText(self, "السبب", "سبب الحركة (مثال: إيداع في البنك / عهدة / إضافة رأس مال):")
        if not ok or not reason.strip(): return
        try: fin.add_cash(direction, amt, reason, self.user.username)
        except ValueError as e: theme.warn(self, str(e)); return
        theme.info(self, "اتسجلت ✓", "تم"); self.reload()
