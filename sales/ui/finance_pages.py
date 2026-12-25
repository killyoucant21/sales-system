"""شاشات الشيكات، الخزنة، المصروفات"""
import datetime as dt
from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QComboBox, QInputDialog, QDialog, QFormLayout,
                               QDoubleSpinBox, QLineEdit, QDateEdit, QLabel)
from .. import services as sv, finance as fin
from . import theme, cycle_widgets as cw, table_tools as tt

PURPLE, GREEN, RED = "#7C3AED", theme.GREEN, theme.RED


def _account_combo(current=""):
    """قائمة منسدلة بالتوجيه الحسابي (من شجرة الحسابات) — بترجّع الـ label في currentData."""
    c = QComboBox(); c.addItem("— اختر التوجيه —", "")
    try:
        for o in fin.account_options():
            c.addItem(o["label"], o["label"])
    except Exception:
        pass
    if current:
        i = c.findData(current)
        if i < 0: c.addItem(current, current); i = c.count() - 1
        c.setCurrentIndex(i)
    c.setMaxVisibleItems(18)
    try:
        from .cycle_widgets import _COMBO_POPUP_QSS
        c.setStyleSheet((c.styleSheet() or "") + _COMBO_POPUP_QSS); c.view().setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
    except Exception:
        pass
    return c


class CashMoveDialog(QDialog):
    """إيداع/سحب كاش مع التوجيه الحسابي والبيان."""
    def __init__(self, user, direction, parent=None):
        super().__init__(parent); self.user = user; self.direction = direction; self.number = None
        title = "إيداع / إضافة كاش" if direction == "وارد" else "سحب / إيداع بنك"
        self.setWindowTitle(title); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(460)
        v = QVBoxLayout(self); v.addWidget(theme.h2(title))
        f = QFormLayout()
        self.amount = QDoubleSpinBox(); self.amount.setRange(0, 1e9); self.amount.setDecimals(2); self.amount.setGroupSeparatorShown(True); self.amount.setMinimumHeight(34); f.addRow("المبلغ", self.amount)
        self.date = QDateEdit(QDate.currentDate()); self.date.setCalendarPopup(True); self.date.setDisplayFormat("yyyy-MM-dd"); f.addRow("التاريخ", self.date)
        self.account = _account_combo(); f.addRow("التوجيه الحسابي", self.account)
        self.reason = QLineEdit(); self.reason.setPlaceholderText("سبب الحركة (مثال: إيداع في البنك / عهدة / إضافة رأس مال)"); f.addRow("البيان / السبب", self.reason)
        self.ref = QLineEdit(); f.addRow("مرجع / إيصال", self.ref)
        v.addLayout(f)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{RED}"); v.addWidget(self.err)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("حفظ", "primary", self.save)); h.addWidget(theme.btn("إلغاء", "", self.reject)); v.addLayout(h)

    def save(self):
        try:
            self.number = fin.add_cash(self.direction, self.amount.value(), self.reason.text(), self.user.username,
                                       self.date.date().toPython(), self.ref.text(), account=self.account.currentData() or "")
        except ValueError as e:
            self.err.setText(str(e)); return
        self.accept()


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
        if self.can:
            b2.addWidget(theme.btn("📋 نموذج", "", self._template))
            b2.addWidget(theme.btn("استيراد Excel", "excel", self._imp))
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "الشيكات"))); v.addLayout(b2)
        self.t = cw.table(["رقم الشيك", "العميل", "المبلغ", "البنك", "تاريخ الاستحقاق", "باقي", "الحالة", "تاريخ التسجيل"],
                          (120, 240, 120, 150, 120, 110, 110, 120))
        v.addWidget(self.t, 1); self.reload()

    def refresh(self): self.reload()

    def _imp(self):
        from . import import_dialog as imp
        from .. import finance_import as fi
        if imp.run(self, self.user, "وارد الشيكات", fi.import_checks): self.reload()

    def _template(self):
        from . import import_dialog as imp
        head = ["اسم العميل", "الرقم الضريبي", "رقم الشيك", "المبلغ", "البنك الساحب", "تاريخ الاستلام", "تاريخ الاستحقاق", "ملاحظات"]
        ex = [["حسين رمضان", "", "123456", 100000, "", "2026-12-19", "2026-06-17", ""]]
        imp.save_template(self, "وارد الشيكات", head, ex, notes=(
            "المبلغ واسم العميل إجباريين. لو العميل مش موجود بيتضاف تلقائياً.",
            "كل الشيكات بتدخل حالة «تحت التحصيل». التواريخ بصيغة YYYY-MM-DD."))

    def reload(self, *_):
        self.rows = fin.checks(self.st.currentData(), q=self.q.text())
        def days(r):
            d = r["days"]
            return "—" if d is None else ("النهارده" if d == 0 else (f"فات {abs(d)} يوم" if d < 0 else f"باقي {d} يوم"))
        cw.fill(self.t, self.rows, [("number", "b"), ("customer", "r"), ("amount", "m"), ("bank", ""), ("due", "d"),
                                    (days, ""), ("state", "s"), ("date", "d")])
        from . import cf_widgets as _cfw
        from ..models import Payment as _Pay
        _cfw.fill_grid(self.t, "payment", _Pay, [r.get("id") for r in self.rows], 8)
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
        self.account = _account_combo(); f.addRow("التوجيه الحسابي", self.account)
        self.ref = QLineEdit(); f.addRow("مرجع / إيصال", self.ref)
        self.notes = QLineEdit(); f.addRow("ملاحظات", self.notes)
        from . import cf_widgets as _cfw
        self._cf = _cfw.inputs("expense"); _cfw.add_to_form(f, self._cf)
        v.addLayout(f); self.method.currentTextChanged.connect(self._hint)
        self.hint = theme.hint(""); v.addWidget(self.hint); self._hint()
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{RED}"); v.addWidget(self.err)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("حفظ", "primary", self.save)); h.addWidget(theme.btn("إلغاء", "", self.reject)); v.addLayout(h)

    def _hint(self, *_):
        self.hint.setText("هيتخصم من الخزنة (كاش)" if self.method.currentText() == "نقدي" else "من البنك — مش بيأثر على الخزنة")

    def save(self):
        try: self.number = fin.add_expense(self.cat.currentText(), self.amount.value(), self.user.username,
                                           self.date.date().toPython(), self.method.currentText(), self.ref.text(), self.notes.text(),
                                           account=self.account.currentData() or "")
        except ValueError as e: self.err.setText(str(e)); return
        from . import cf_widgets as _cfw
        from ..models import Expense as _Exp
        with db.session() as _s:
            _eo = _s.query(_Exp).order_by(_Exp.id.desc()).first()
            if _eo: _cfw.save(_eo, self._cf); _s.commit()
        self.accept()


class ExpensesPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user; self.can = sv.has_perm(user, "expenses")
        v = cw.page_layout(self)
        nb = theme.btn("+ مصروف جديد", "primary", self.new); nb.setVisible(self.can)
        v.addWidget(cw.banner("المصروفات", "مصاريف الشركة بالبنود — النقدي بيتخصم من الخزنة، وبيدخل في تقرير الأرباح",
                              [nb, theme.btn("تحديث", "", self.reload)], "#B45309"))
        self.k = cw.Kpis(3); v.addWidget(self.k)
        from .charts import DonutChart
        cc, cl = theme.card(); cl.addWidget(theme.h2("المصروفات حسب البند")); self.donut = DonutChart(h=150); cl.addWidget(self.donut)
        v.addWidget(cc)
        b = QHBoxLayout(); self.q = cw.search_box("بحث…", self.reload); b.addWidget(self.q, 1)
        self.cat = QComboBox(); self.cat.addItem("كل البنود", ""); [self.cat.addItem(c, c) for c in fin.EXPENSE_CATS]; self.cat.currentIndexChanged.connect(self.reload); b.addWidget(self.cat)
        self.dr = cw.DateRange(30, on_change=self.reload); b.addWidget(self.dr); v.addLayout(b)
        b2 = QHBoxLayout()
        if self.can: b2.addWidget(theme.btn("✗ إلغاء مصروف", "danger", self.cancel))
        b2.addWidget(theme.btn("🖨 سند صرف رسمي (أصل + صورة)", "", self.print_voucher))
        b2.addStretch(); self.sum = theme.hint(""); b2.addWidget(self.sum)
        if self.can:
            b2.addWidget(theme.btn("📋 نموذج", "", self._template))
            b2.addWidget(theme.btn("استيراد Excel", "excel", self._imp))
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "المصروفات"))); v.addLayout(b2)
        self.t = cw.table(["رقم", "التاريخ", "البند", "المبلغ", "مصدر الدفع", "مرجع", "سجّله", "الحالة", "ملاحظات"],
                          (80, 95, 160, 120, 90, 110, 100, 80, 220))
        v.addWidget(self.t, 1); self.reload()

    def refresh(self): self.reload()

    def print_voucher(self):
        rid = cw.current_id(self.t)
        row = next((r for r in getattr(self, "rows", []) if r.get("id") == rid), None)
        if not row: theme.info(self, "اختار مصروف من الجدول الأول."); return
        print_disbursement_voucher(self, row)

    def _imp(self):
        from . import import_dialog as imp
        from .. import finance_import as fi
        if imp.run(self, self.user, "المصروفات", fi.import_expenses): self.reload()

    def _template(self):
        from . import import_dialog as imp
        head = ["التاريخ", "البند", "المبلغ", "طريقة الدفع", "التوجيه الحسابي", "المرجع", "ملاحظات"]
        ex = [["2026-12-19", "مصاريف إفطار", 2000, "نقدي", "م إدارية وعمومية", "", ""]]
        imp.save_template(self, "المصروفات", head, ex, notes=(
            "المبلغ إجباري. طريقة الدفع: نقدي (بيتخصم من الخزنة) أو بنك.",
            "التاريخ بصيغة YYYY-MM-DD."), choices={"طريقة الدفع": ["نقدي", "بنك"]})

    def reload(self, *_):
        d1, d2 = self.dr.range(); self.rows = fin.expenses_list(d1, d2, self.q.text(), self.cat.currentData())
        cw.fill(self.t, self.rows, [("number", "b"), ("date", "d"), ("category", "r"), ("amount", "m"), ("method", ""), ("ref", ""),
                                    ("by", ""), ("status", "s"), (lambda r: r["cancel"] or r["notes"], "r")])
        from . import cf_widgets as _cfw
        from ..models import Expense as _Exp
        _cfw.fill_grid(self.t, "expense", _Exp, [r.get("id") for r in self.rows], 9)
        ok = [r for r in self.rows if r["status"] == "مسجل"]
        self.k.set([("إجمالي المعروض", f"{sum(r['amount'] for r in ok):,.2f}", "#B45309"),
                    ("نقدي (من الخزنة)", f"{sum(r['amount'] for r in ok if r['method'] == 'نقدي'):,.2f}", RED),
                    ("بنك", f"{sum(r['amount'] for r in ok if r['method'] == 'بنك'):,.2f}", theme.PRIMARY)])
        self.sum.setText(f"{len(self.rows)} مصروف")
        by = {}
        for r in ok: by[r["category"]] = by.get(r["category"], 0) + r["amount"]
        self.donut.set_data(sorted(by.items(), key=lambda x: -x[1]))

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
        b.addWidget(theme.btn("🖨 إيصال احترافي (أصل + صورة)", "", self.print_receipt))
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
        led = fin.cash_ledger(d1, d2); self._led = led
        cw.fill(self.t, [dict(id=i, **r) for i, r in enumerate(led)],
                [("date", "d"), ("ref", ""), ("desc", "r"), (lambda r: r["vin"] or "", "m"), (lambda r: r["vout"] or "", "m"), ("bal", "m")])
        vin = sum(r["vin"] for r in led); vout = sum(r["vout"] for r in led)
        self.k.set([("الكاش في الخزنة الآن", f"{bal:,.2f}", GREEN), ("وارد الفترة", f"{vin:,.2f}", theme.PRIMARY),
                    ("منصرف الفترة", f"{vout:,.2f}", RED), ("شيكات تحت التحصيل", f"{st['due_amount']:,.2f}", PURPLE)])

    def print_receipt(self):
        rid = cw.current_id(self.t); led = getattr(self, "_led", [])
        if rid is None or rid >= len(led): theme.info(self, "اختار حركة من الكشف الأول."); return
        r = led[rid]
        if not r.get("vin"): theme.info(self, "الإيصال بيتطبع لحركة وارد (إيراد) بس."); return
        print_cash_receipt(self, dict(number=r.get("ref", ""), date=r.get("date", ""), party=r.get("desc", ""),
                                      amount=r.get("vin", 0), desc=r.get("desc", "")))

    def move(self, direction):
        if CashMoveDialog(self.user, direction, self).exec():
            theme.info(self, "اتسجلت ✓", "تم"); self.reload()


# ===================================================================== قوائم عرض بسيطة (وارد/صادر/بنكي)
class _MoneyView(QWidget):
    TITLE = ""; SUB = ""; COLOR = "#0F766E"; GETTER = None; COLS = []; KPI = None

    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        v.addWidget(cw.banner(self.TITLE, self.SUB, [theme.btn("تحديث", "", self.reload)], self.COLOR))
        self.k = cw.Kpis(3); v.addWidget(self.k)
        b = QHBoxLayout(); self.q = cw.search_box("بحث…", self.reload); b.addWidget(self.q, 1)
        self.dr = cw.DateRange(30, on_change=self.reload); b.addWidget(self.dr); v.addLayout(b)
        b2 = QHBoxLayout()
        b2.addWidget(theme.btn("🖨 إيصال احترافي (أصل + صورة)", "", self.print_receipt))
        b2.addStretch(); self.sum = theme.hint(""); b2.addWidget(self.sum)
        if getattr(type(self), "IMPORTER", None):
            b2.addWidget(theme.btn("📋 نموذج", "", self._template))
            b2.addWidget(theme.btn("استيراد Excel", "excel", self._imp))
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, self.TITLE)))
        b2.addWidget(theme.btn("طباعة", "", lambda: tt.print_view(self, self.t, self.TITLE, ""))); v.addLayout(b2)
        self.t = cw.table([c[0] for c in self.COLS], [c[2] for c in self.COLS], multi=False); v.addWidget(self.t, 1); self.reload()

    def refresh(self): self.reload()

    def _imp(self):
        from . import import_dialog as imp
        from .. import finance_import as fi
        if imp.run(self, self.user, self.TITLE, getattr(fi, type(self).IMPORTER)): self.reload()

    def _template(self):
        from . import import_dialog as imp
        head = ["التاريخ", "اسم العميل", "الرقم الضريبي", "المبلغ", "طريقة الدفع", "المرجع", "البنك", "التوجيه الحسابي", "ملاحظات"]
        ex = [["2026-12-19", "اسلام السيد حسن", "", 80000, "نقدي", "94695", "", "حساب العملاء", ""]]
        imp.save_template(self, self.TITLE, head, ex, notes=(
            "المبلغ واسم العميل إجباريين. لو العميل مش موجود بيتضاف تلقائياً.",
            "التاريخ بصيغة YYYY-MM-DD."))

    def reload(self, *_):
        d1, d2 = self.dr.range()
        self.rows = type(self).GETTER(d1, d2, self.q.text())
        cw.fill(self.t, [dict(r, _i=i) for i, r in enumerate(self.rows)], [(c[1], c[3]) for c in self.COLS], id_key="_i")
        if getattr(type(self), "CF_ENTITY", None):
            from . import cf_widgets as _cfw
            from ..models import Payment as _Pay
            _cfw.fill_grid(self.t, type(self).CF_ENTITY, _Pay, [r.get("id") for r in self.rows], len(self.COLS))
        tot = sum(r.get("amount", 0) for r in self.rows)
        self.k.set([("الإجمالي", f"{tot:,.2f}", self.COLOR), ("عدد الحركات", len(self.rows), theme.PRIMARY), ("", "", theme.MUTED)])
        self.sum.setText(f"{len(self.rows)} حركة — {tot:,.2f} ج.م")

    def print_receipt(self):
        rid = cw.current_id(self.t)
        if rid is None or rid >= len(self.rows):
            theme.info(self, "اختار حركة من الجدول الأول عشان تطبع إيصالها."); return
        print_cash_receipt(self, self.rows[rid])


class CashInPage(_MoneyView):
    TITLE = "وارد الصندوق"; SUB = "المقبوضات النقدي: تحصيل العملاء النقدي + إضافات الكاش"; COLOR = GREEN; IMPORTER = "import_collections"
    GETTER = staticmethod(lambda d1, d2, q: __import__("sales.finance", fromlist=["x"]).cash_receipts(d1, d2, q))
    COLS = [("المستند", "number", 100, "b"), ("التاريخ", "date", 100, "d"), ("البيان", "party", 320, "r"),
            ("النوع", "source", 120, ""), ("مرجع", "ref", 120, ""), ("المبلغ", "amount", 130, "m")]


class CashOutPage(_MoneyView):
    TITLE = "صادر الصندوق"; SUB = "المدفوعات النقدي: المصروفات النقدي + السحب/الإيداع في البنك"; COLOR = RED
    GETTER = staticmethod(lambda d1, d2, q: __import__("sales.finance", fromlist=["x"]).cash_payments(d1, d2, q))
    COLS = [("المستند", "number", 100, "b"), ("التاريخ", "date", 100, "d"), ("البيان", "party", 320, "r"),
            ("النوع", "source", 120, ""), ("مرجع", "ref", 120, ""), ("المبلغ", "amount", 130, "m")]


class BankReceiptsPage(_MoneyView):
    TITLE = "المقبوضات البنكية"; SUB = "تحصيل العملاء بتحويل أو إيداع بنكي (مش بيدخل الخزنة النقدي)"; COLOR = theme.PRIMARY; CF_ENTITY = "payment"; IMPORTER = "import_bank"
    GETTER = staticmethod(lambda d1, d2, q: __import__("sales.finance", fromlist=["x"]).bank_receipts(d1, d2, q))
    COLS = [("المستند", "number", 100, "b"), ("التاريخ", "date", 100, "d"), ("العميل", "party", 300, "r"),
            ("البنك", "bank", 160, ""), ("مرجع التحويل", "ref", 130, ""), ("المبلغ", "amount", 130, "m")]


class CreditCashPage(_MoneyView):
    TITLE = "وارد الصندوق - عملاء آجل"; SUB = "التحصيل النقدي من العملاء — بيقلّل مديونيتهم"; COLOR = "#0D9488"; CF_ENTITY = "payment"; IMPORTER = "import_collections"
    GETTER = staticmethod(lambda d1, d2, q: __import__("sales.finance", fromlist=["x"]).credit_cash_receipts(d1, d2, q))
    COLS = [("المستند", "number", 100, "b"), ("التاريخ", "date", 100, "d"), ("العميل", "party", 340, "r"),
            ("مرجع", "ref", 120, ""), ("المبلغ", "amount", 130, "m")]


class AccountTreePage(QWidget):
    """شجرة التوجيه الحسابي: حسابات رئيسية + حسابات/مراكز تكلفة فرعية — بتظهر في «التوجيه الحسابي» في كل حركات الصندوق والبنوك والمصروفات."""
    TITLE = "شجرة التوجيه الحسابي"

    def __init__(self, user):
        from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem
        self._QTWI = QTreeWidgetItem
        super().__init__(); self.user = user; self.can = sv.has_perm(user, "cashbox") or user.is_admin
        v = cw.page_layout(self)
        acts = [theme.btn("↻ تحديث", "", self.reload)]
        if self.can:
            acts = [theme.btn("＋ حساب رئيسي", "green", self.add_main),
                    theme.btn("＋ حساب فرعي", "blue", self.add_sub),
                    theme.btn("✎ إعادة تسمية", "", self.rename),
                    theme.btn("🚫 تفعيل/إيقاف", "", self.toggle),
                    theme.btn("🗑 حذف", "danger", self.remove)] + acts
        v.addWidget(cw.banner(self.TITLE, "الحسابات الرئيسية ومراكز التكلفة الفرعية تحتها — دي اللي بتظهر كـ «التوجيه الحسابي» في وارد/صادر الصندوق والمصروفات وواردات البنوك", acts, "#0F766E"))
        v.addWidget(theme.hint("الحساب الرئيسي = بند أساسي (زي: المرتبات، موردين، مباني وإنشاءات). الفرعي = مركز تكلفة تحت رئيسي. الحركات القديمة بتحتفظ باسم التوجيه حتى لو عدّلت الشجرة."))
        self.tree = QTreeWidget(); self.tree.setHeaderLabels(["الحساب", "النوع", "الحالة"])
        self.tree.setColumnWidth(0, 420); self.tree.setColumnWidth(1, 160); self.tree.setAlternatingRowColors(True)
        v.addWidget(self.tree, 1)
        if not self.can: v.addWidget(theme.hint("🔒 التعديل محتاج صلاحية «الخزنة»."))
        self.reload()

    def refresh(self): self.reload()

    def reload(self, *_):
        self.tree.clear()
        for m in fin.account_tree():
            it = self._QTWI([m["name"], "رئيسي", "نشط" if m["active"] else "موقوف"]); it.setData(0, Qt.UserRole, m["id"])
            f = it.font(0); f.setBold(True); it.setFont(0, f)
            for sub in m["subs"]:
                ch = self._QTWI([sub["name"], "فرعي (مركز تكلفة)", "نشط" if sub["active"] else "موقوف"]); ch.setData(0, Qt.UserRole, sub["id"])
                it.addChild(ch)
            self.tree.addTopLevelItem(it)
        self.tree.expandAll()

    def _sel(self):
        it = self.tree.currentItem()
        return (it, it.data(0, Qt.UserRole)) if it else (None, None)

    def add_main(self):
        name, ok = QInputDialog.getText(self, "حساب رئيسي جديد", "اسم الحساب الرئيسي:")
        if ok and name.strip():
            try: fin.add_account(name, "main", None)
            except ValueError as e: theme.warn(self, str(e)); return
            self.reload()

    def add_sub(self):
        it, nid = self._sel()
        if not it: theme.info(self, "اختار الحساب الرئيسي اللي هتضيف تحته الفرعي."); return
        if it.parent() is not None: it = it.parent(); nid = it.data(0, Qt.UserRole)   # لو مختار فرعي، نضيف تحت رئيسيه
        name, ok = QInputDialog.getText(self, "حساب فرعي جديد", f"مركز تكلفة فرعي تحت «{it.text(0)}»:")
        if ok and name.strip():
            try: fin.add_account(name, "sub", nid)
            except ValueError as e: theme.warn(self, str(e)); return
            self.reload()

    def rename(self):
        it, nid = self._sel()
        if not it: return
        name, ok = QInputDialog.getText(self, "إعادة تسمية", "الاسم الجديد:", text=it.text(0))
        if ok and name.strip(): fin.rename_account(nid, name); self.reload()

    def toggle(self):
        it, nid = self._sel()
        if not it: return
        fin.toggle_account(nid, it.text(2) != "نشط"); self.reload()

    def remove(self):
        it, nid = self._sel()
        if not it: return
        extra = " (ومعاه كل حساباته الفرعية)" if it.parent() is None and it.childCount() else ""
        if theme.ask(self, f"تحذف «{it.text(0)}»{extra}؟\nالحركات القديمة مش هتتأثر (بتحتفظ باسم التوجيه)."):
            fin.delete_account(nid); self.reload()


class PlaceholderPage(QWidget):
    """مكان جاهز لتاب لسه هنتفق على شغله"""
    TITLE = ""; NOTE = "الشاشة دي اتحطت كمكان جاهز — قوللي تشتغل إزاي وأعملها."

    def __init__(self, user):
        super().__init__(); v = cw.page_layout(self)
        v.addWidget(cw.banner(self.TITLE, "تحت الإنشاء", [], "#64748B"))
        lbl = theme.h2("🚧 " + self.TITLE); lbl.setAlignment(Qt.AlignCenter); v.addStretch(); v.addWidget(lbl)
        n = theme.hint(self.NOTE); n.setAlignment(Qt.AlignCenter); v.addWidget(n); v.addStretch()

    def refresh(self): pass


class CustomerWithdrawalsPage(QWidget):
    """حساب مسحوبات العملاء: الفواتير الآجلة للعملاء (الكراتين/الأمتار/الضريبة/الصافي) مع إجماليات وتصدير."""
    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        v.addWidget(cw.banner("حساب مسحوبات العملاء", "الفواتير الآجلة اللي العملاء سحبوها — بالكراتين والأمتار والضريبة والصافي شامل الضريبة",
                              [theme.btn("تحديث", "", self.reload)], "#0F766E"))
        self.k = cw.Kpis(4); v.addWidget(self.k)
        b = QHBoxLayout(); self.q = cw.search_box("بحث برقم الفاتورة / اسم العميل / الرقم الضريبي…", self.reload); b.addWidget(self.q, 1)
        self.dr = cw.DateRange(30, all_dates=True, on_change=self.reload); b.addWidget(self.dr)
        self.scope = QComboBox(); self.scope.addItem("الآجل فقط", True); self.scope.addItem("كل الفواتير", False)
        self.scope.currentIndexChanged.connect(self.reload); b.addWidget(self.scope); v.addLayout(b)
        b2 = QHBoxLayout(); b2.addStretch(); self.sum = theme.hint("")
        b2.addWidget(self.sum)
        b2.addWidget(theme.btn("تصدير Excel (الفواتير)", "excel", lambda: tt.export_view(self, self.t, "مسحوبات العملاء")))
        b2.addWidget(theme.btn("طباعة", "", lambda: tt.print_view(self, self.t, "حساب مسحوبات العملاء", self.dr.text()))); v.addLayout(b2)
        self.t = cw.table(["رقم الفاتورة", "التاريخ", "اسم العميل", "الكراتين", "الأمتار م²", "الإجمالي قبل الضريبة", "الضريبة 14%",
                           "الصافي شامل الضريبة", "الدفع"], (120, 100, 240, 90, 100, 150, 120, 160), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def refresh(self): self.reload()

    def reload(self, *_):
        d1, d2 = self.dr.range()
        rows, kpi = fin.customer_withdrawals(d1, d2, self.q.text().strip(), self.scope.currentData())
        cw.fill(self.t, rows, [("number", "b"), ("date", "d"), ("customer", "r"), ("boxes", "n"), ("meters", "n"),
                               ("before_tax", "m"), ("vat", "m"), ("net", "m"), ("payment", "")])
        self.k.set([("إجمالي الفواتير الآجلة", f"{kpi['count']:,}", theme.PRIMARY),
                    ("الصافي شامل الضريبة", f"{kpi['net']:,.2f}", GREEN),
                    ("الإجمالي قبل الضريبة", f"{kpi['before_tax']:,.2f}", "#0369A1"),
                    ("إجمالي الأمتار م²", f"{kpi['meters']:,.2f}", PURPLE)])
        self.sum.setText(f"{kpi['count']:,} فاتورة — صافي {kpi['net']:,.2f} ج.م")


class _OldCustomerWithdrawalsPage(PlaceholderPage):
    TITLE = "حساب مسحوبات العملاء"


class PurchasesJournalPage(QWidget):
    """يوميات المشتريات والموردين: فواتير الشراء (مدين) ومدفوعات الموردين (دائن) مرتّبة بالتاريخ مع رصيد جارٍ."""
    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        v.addWidget(cw.banner("يوميات المشتريات والموردين", "كل فواتير الشراء ومدفوعات الموردين في الفترة — مدين/دائن ورصيد جارٍ",
                              [theme.btn("تحديث", "", self.reload)], "#B45309"))
        self.k = cw.Kpis(4); v.addWidget(self.k)
        b = QHBoxLayout(); self.q = cw.search_box("بحث برقم الفاتورة / المورد / المرجع…", self.reload); b.addWidget(self.q, 1)
        self.dr = cw.DateRange(30, all_dates=True, on_change=self.reload); b.addWidget(self.dr); v.addLayout(b)
        b2 = QHBoxLayout(); b2.addStretch(); self.sum = theme.hint("")
        b2.addWidget(self.sum)
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "يومية المشتريات والموردين")))
        b2.addWidget(theme.btn("طباعة", "", lambda: tt.print_view(self, self.t, "يومية المشتريات والموردين", self.dr.text()))); v.addLayout(b2)
        self.t = cw.table(["التاريخ", "المستند", "المورد", "البيان", "مدين (شراء)", "دائن (دفع)", "الرصيد الجاري"],
                          (110, 90, 220, 300, 130, 130), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def refresh(self): self.reload()

    def reload(self, *_):
        from .. import suppliers as sup
        d1, d2 = self.dr.range()
        if not d1: d1 = dt.date.today() - dt.timedelta(days=30)
        if not d2: d2 = dt.date.today()
        rows = sup.journal(d1, d2)
        qx = self.q.text().strip()
        if qx:
            rows = [r for r in rows if qx in str(r.get("ref", "")) or qx in str(r.get("supplier", "")) or qx in str(r.get("desc", ""))]
        bal = 0.0; out = []
        for i, r in enumerate(rows):
            bal += (r["debit"] or 0) - (r["credit"] or 0)
            out.append(dict(id=i, date=r["date"], ref=r["ref"], supplier=r["supplier"], desc=r["desc"],
                            debit=r["debit"] or "", credit=r["credit"] or "", bal=round(bal, 2)))
        cw.fill(self.t, out, [("date", "d"), ("ref", "b"), ("supplier", "r"), ("desc", "r"), ("debit", "m"), ("credit", "m"), ("bal", "m")])
        tdeb = sum(r["debit"] or 0 for r in rows); tcred = sum(r["credit"] or 0 for r in rows)
        self.k.set([("عدد الحركات", f"{len(rows):,}", theme.PRIMARY), ("إجمالي المشتريات (مدين)", f"{tdeb:,.2f}", RED),
                    ("إجمالي المدفوعات (دائن)", f"{tcred:,.2f}", GREEN), ("الصافي", f"{tdeb - tcred:,.2f}", "#B45309")])
        self.sum.setText(f"{len(rows):,} حركة — مدين {tdeb:,.2f} / دائن {tcred:,.2f}")


class _OldPurchasesJournalPage(PlaceholderPage):
    TITLE = "يوميات المشتريات والموردين"


# كشف حساب العملاء — اختصار لتقرير كشف الحساب
class CustomerStatementPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        v.addWidget(cw.banner("كشف حساب العملاء", "اختار العميل وشوف فواتيره ومرتجعاته وتحصيلاته والرصيد", [], "#1D4ED8"))
        from PySide6.QtWidgets import QComboBox
        from sqlalchemy import select as _sel
        from ..models import Customer
        b = QHBoxLayout(); self.cust = QComboBox(); self.cust.setEditable(True); self.cust.setMinimumHeight(34); self.cust.setMinimumWidth(320)
        with __import__("sales.db", fromlist=["x"]).session() as s:
            for c in s.scalars(_sel(Customer).where(Customer.active == True).order_by(Customer.name)):  # noqa
                self.cust.addItem(c.name + (f" — {c.old_code}" if c.old_code else ""), c.id)
        self.cust.setCurrentIndex(-1); self.cust.lineEdit().setPlaceholderText("اكتب اسم العميل…")
        b.addWidget(QLabel("العميل")); b.addWidget(self.cust); self.dr = cw.DateRange(90, on_change=self.reload); b.addWidget(self.dr)
        b.addWidget(theme.btn("عرض", "primary", self.reload)); b.addStretch()
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "كشف الحساب")))
        b.addWidget(theme.btn("طباعة", "", lambda: tt.print_view(self, self.t, "كشف حساب العميل", self.cust.currentText()))); v.addLayout(b)
        self.cust.currentIndexChanged.connect(self.reload)
        self.t = cw.table(["التاريخ", "المستند", "البيان", "مدين", "دائن", "الرصيد"], (110, 100, 300, 120, 120, 130), multi=False)
        v.addWidget(self.t, 1); self.lbl = theme.hint(""); v.addWidget(self.lbl)

    def refresh(self): pass

    def reload(self, *_):
        cid = self.cust.currentData()
        if not cid: return
        d1, d2 = self.dr.range(); d1 = d1 or dt.date.today().replace(month=1, day=1); d2 = d2 or dt.date.today()
        try: head, rows, tot = sv.report("كشف حساب عميل", d1, d2, item_code=self.cust.currentData() and self.cust.currentText().split(" — ")[0])
        except Exception as e: theme.warn(self, str(e)); return
        data = [dict(a=r[0], b=r[1], c=r[2], d=r[3], e=r[4], f=r[5], _i=i) for i, r in enumerate(rows)]
        cw.fill(self.t, data, [("a", ""), ("b", ""), ("c", "r"), ("d", "m"), ("e", "m"), ("f", "m")], id_key="_i")
        self.lbl.setText(f"الرصيد النهائي: {tot[5]}")


# ===================================================================== إيصال نقدي احترافي (أصل + صورة)
def _receipt_half(data, label, comp, amount, words):
    return (
        '<div class="rc">'
        f'<div class="hd"><div class="co">{comp}</div><div class="ti">إيصال استلام نقدية</div><div class="lbl">{label}</div></div>'
        f'<div class="rw"><span>رقم الإيصال:</span><b>{data.get("number","")}</b>'
        f'<span style="margin-right:30px">التاريخ:</span><b>{data.get("date","")}</b></div>'
        f'<div class="rw"><span>استلمنا من السيد /</span><b>{data.get("party","") or "………………"}</b></div>'
        f'<div class="rw amt"><span>مبلغًا وقدره:</span><b>{amount:,.2f} ج.م</b></div>'
        f'<div class="rw"><span>فقط لا غير:</span><b>{words}</b></div>'
        f'<div class="rw"><span>وذلك عن:</span><b>{data.get("desc","") or data.get("source","") or "………………"}</b></div>'
        '<div class="sg"><div>المستلم</div><div>المحاسب</div><div>أمين الخزينة</div></div>'
        '</div>')


def print_cash_receipt(parent, data):
    """طباعة إيصال نقدي احترافي: نسختان في صفحة واحدة — أصل + صورة بنفس البيانات."""
    from .. import services as sv
    from ..tafqeet import tafqeet
    comp = sv.get_setting("company_name_ar", "") or "الشركة"
    amount = float(data.get("amount") or 0)
    try: words = tafqeet(amount, "EGP")
    except Exception: words = ""
    style = (
        "<style>"
        ".rc{border:2px solid #0F766E;border-radius:12px;padding:16px 22px;margin:0 0 16px;font-family:Arial}"
        ".hd{display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #0F766E;padding-bottom:8px;margin-bottom:12px}"
        ".co{font-size:17pt;font-weight:bold;color:#0F766E}.ti{font-size:13pt;font-weight:bold}"
        ".lbl{background:#0F766E;color:#fff;padding:4px 14px;border-radius:7px;font-weight:bold}"
        ".rw{margin:10px 0;font-size:11.5pt}.rw span{color:#555;margin-left:8px}.rw b{margin-left:26px}"
        ".amt b{font-size:15pt;color:#0F766E}"
        ".sg{display:flex;justify-content:space-between;margin-top:30px;font-weight:bold;color:#333}"
        "</style>")
    body = style + _receipt_half(data, "أصل", comp, amount, words) + _receipt_half(data, "صورة", comp, amount, words)
    tt.print_html(parent, f"إيصال {data.get('number','')}", body, landscape=False)


# ===================================================================== سند صرف نقدية احترافي (أصل + صورة)
def _voucher_half(data, label, comp, amount, words):
    acc = data.get("account", "") or "………………"
    return (
        '<div class="vc">'
        f'<div class="hd"><div class="co">{comp}</div><div class="ti">سند صرف نقدية</div><div class="lbl">{label}</div></div>'
        f'<div class="rw"><span>رقم السند:</span><b>{data.get("number","")}</b>'
        f'<span style="margin-right:30px">التاريخ:</span><b>{data.get("date","")}</b></div>'
        f'<div class="rw"><span>يُصرف إلى السيد /</span><b>{data.get("party","") or data.get("category","") or "………………"}</b></div>'
        f'<div class="rw amt"><span>مبلغًا وقدره:</span><b>{amount:,.2f} ج.م</b></div>'
        f'<div class="rw"><span>فقط لا غير:</span><b>{words}</b></div>'
        f'<div class="rw"><span>وذلك عن:</span><b>{data.get("desc","") or data.get("notes","") or data.get("category","") or "………………"}</b></div>'
        f'<div class="rw"><span>التوجيه المحاسبي:</span><b>{acc}</b></div>'
        '<div class="sg"><div>المستلم</div><div>المحاسب</div><div>أمين الخزينة</div><div>المدير</div></div>'
        '</div>')


def print_disbursement_voucher(parent, data):
    """طباعة سند صرف نقدية احترافي: نسختان في صفحة واحدة — أصل + صورة، بالتفقيط والتوجيه المحاسبي."""
    from .. import services as sv
    from ..tafqeet import tafqeet
    comp = sv.get_setting("company_name_ar", "") or "الشركة"
    amount = float(data.get("amount") or 0)
    try: words = tafqeet(amount, "EGP")
    except Exception: words = ""
    style = (
        "<style>"
        ".vc{border:2px solid #B91C1C;border-radius:12px;padding:16px 22px;margin:0 0 16px;font-family:Arial}"
        ".hd{display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #B91C1C;padding-bottom:8px;margin-bottom:12px}"
        ".co{font-size:17pt;font-weight:bold;color:#B91C1C}.ti{font-size:13pt;font-weight:bold}"
        ".lbl{background:#B91C1C;color:#fff;padding:4px 14px;border-radius:7px;font-weight:bold}"
        ".rw{margin:10px 0;font-size:11.5pt}.rw span{color:#555;margin-left:8px}.rw b{margin-left:26px}"
        ".amt b{font-size:15pt;color:#B91C1C}"
        ".sg{display:flex;justify-content:space-between;margin-top:30px;font-weight:bold;color:#333}"
        "</style>")
    body = style + _voucher_half(data, "أصل", comp, amount, words) + _voucher_half(data, "صورة", comp, amount, words)
    tt.print_html(parent, f"سند صرف {data.get('number','')}", body, landscape=False)
