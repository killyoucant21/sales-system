"""الشيكات المستحقة + الخزنة + المصروفات."""
from __future__ import annotations
import datetime as dt
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload
from . import db
from .models import Payment, Expense, CashMove, Customer, Setting

EXPENSE_CATS = ["كهرباء ومياه", "إيجار", "نقل وشحن", "صيانة", "مرتبات", "مصاريف إدارية", "عمولات", "ضرائب ورسوم",
                "دعاية وتسويق", "مشتريات نثرية", "بنزين وانتقالات", "أخرى"]


def _next(s, model, prefix, key):
    c = s.get(Setting, key) or Setting(key=key, value="1"); n = int(c.value or 1)
    while s.scalar(select(func.count(model.id)).where(model.number == f"{prefix}-{n}")): n += 1
    c.value = str(n + 1); s.merge(c); return f"{prefix}-{n}"


# ----------------------------------------------------------------- الشيكات
def checks(state="", d1=None, d2=None, q="") -> list[dict]:
    """الشيكات اللي اتسجّلت في التحصيل: state = '' الكل / 'due' تحت التحصيل / 'cashed' محصّل / 'bounced' مرتد"""
    with db.session() as s:
        st = select(Payment).options(selectinload(Payment.customer)).where(Payment.method == "شيك").order_by(Payment.due_date, Payment.id)
        if d1: st = st.where(Payment.due_date >= d1)
        if d2: st = st.where(Payment.due_date <= d2)
        if q:
            like = f"%{q}%"; st = st.join(Customer).where(or_(Payment.ref.like(like), Customer.name.like(like), Payment.bank.like(like)))
        out = []
        for p in s.scalars(st):
            cs = p.check_state or ("مرتد" if p.status == "ملغي" else "تحت التحصيل")
            if state == "due" and cs != "تحت التحصيل": continue
            if state == "cashed" and cs != "محصّل": continue
            if state == "bounced" and cs != "مرتد": continue
            days = (p.due_date - dt.date.today()).days if p.due_date else None
            out.append(dict(id=p.id, number=p.number, customer=p.customer.name, customer_id=p.customer_id, amount=p.amount, currency=p.currency,
                            ref=p.ref, bank=p.bank, due=p.due_date, date=p.date, state=cs, days=days, notes=p.notes))
        return out


def set_check(payment_id, state, user_name="", reason=""):
    """علّم الشيك: «محصّل» أو «مرتد». المرتد بيلغي الإيصال فالرصيد يرجع على العميل."""
    from . import collections as col
    with db.session() as s:
        p = s.get(Payment, payment_id)
        if not p or p.method != "شيك": raise ValueError("مش شيك")
        if p.status == "ملغي": raise ValueError("الشيك ملغي")
    if state == "مرتد":
        col.cancel_payment(payment_id, reason or "شيك مرتد", user_name)
        with db.session() as s:
            s.get(Payment, payment_id).check_state = "مرتد"; s.commit()
        return
    with db.session() as s:
        p = s.get(Payment, payment_id); p.check_state = state; s.commit()


def checks_stats():
    today = dt.date.today(); soon = today + dt.timedelta(days=7)
    with db.session() as s:
        base = select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.method == "شيك", Payment.status == "مسجل",
                                                                        or_(Payment.check_state == "", Payment.check_state == "تحت التحصيل"))
        cnt = lambda w: int(s.scalar(select(func.count(Payment.id)).where(Payment.method == "شيك", Payment.status == "مسجل",
                                     or_(Payment.check_state == "", Payment.check_state == "تحت التحصيل")).where(w)) or 0)
        return dict(due_amount=float(s.scalar(base) or 0), overdue=cnt(Payment.due_date < today), soon=cnt(Payment.due_date.between(today, soon)))


def checks_due_alert() -> int:
    today = dt.date.today(); soon = today + dt.timedelta(days=7)
    with db.session() as s:
        return int(s.scalar(select(func.count(Payment.id)).where(Payment.method == "شيك", Payment.status == "مسجل",
                   or_(Payment.check_state == "", Payment.check_state == "تحت التحصيل"), Payment.due_date <= soon)) or 0)


# ----------------------------------------------------------------- المصروفات
def add_expense(category, amount, user_name="", date=None, method="نقدي", ref="", notes="", number=None):
    amount = round(float(amount or 0), 2)
    if amount <= 0: raise ValueError("اكتب المبلغ")
    if not (category or "").strip(): raise ValueError("اختار بند المصروف")
    with db.session() as s:
        if number and s.scalar(select(func.count(Expense.id)).where(Expense.number == number)): raise ValueError("رقم المصروف موجود")
        e = Expense(number=number or _next(s, Expense, "EX", "ex_next"), date=date or dt.date.today(), category=category.strip(),
                    amount=amount, method=method, ref=(ref or "").strip(), notes=(notes or "").strip(), created_by=user_name)
        s.add(e); s.commit(); return e.number


def cancel_expense(expense_id, reason, user_name=""):
    if not (reason or "").strip(): raise ValueError("اكتب سبب الإلغاء")
    with db.session() as s:
        e = s.get(Expense, expense_id)
        if not e or e.status == "ملغي": raise ValueError("ملغي بالفعل")
        e.status = "ملغي"; e.cancel_reason = f"{reason.strip()} — {user_name} {dt.datetime.now():%Y-%m-%d %H:%M}"[:200]; s.commit(); return e.number


def expenses_list(d1=None, d2=None, q="", category="") -> list[dict]:
    with db.session() as s:
        st = select(Expense).order_by(Expense.date.desc(), Expense.id.desc())
        if d1: st = st.where(Expense.date >= d1)
        if d2: st = st.where(Expense.date <= d2)
        if category: st = st.where(Expense.category == category)
        if q:
            like = f"%{q}%"; st = st.where(or_(Expense.number.like(like), Expense.category.like(like), Expense.notes.like(like), Expense.ref.like(like)))
        return [dict(id=e.id, number=e.number, date=e.date, category=e.category, amount=e.amount, method=e.method, ref=e.ref,
                     notes=e.notes, status=e.status, cancel=e.cancel_reason, by=e.created_by) for e in s.scalars(st.limit(5000))]


# ----------------------------------------------------------------- الخزنة
def add_cash(direction, amount, reason, user_name="", date=None, ref="", number=None):
    amount = round(float(amount or 0), 2)
    if amount <= 0: raise ValueError("اكتب المبلغ")
    if direction not in ("وارد", "منصرف"): raise ValueError("النوع")
    if not (reason or "").strip(): raise ValueError("اكتب السبب")
    with db.session() as s:
        m = CashMove(number=number or _next(s, CashMove, "CM", "cm_next"), date=date or dt.date.today(), direction=direction,
                     amount=amount, reason=reason.strip(), ref=(ref or "").strip(), created_by=user_name)
        s.add(m); s.commit(); return m.number


def cash_balance(until=None) -> float:
    """الكاش في الخزنة = تحصيل نقدي + وارد يدوي − مصروفات نقدي − منصرف يدوي"""
    with db.session() as s:
        f = lambda q: float(s.scalar(q) or 0)
        pin = select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status == "مسجل", Payment.method == "نقدي", Payment.currency == "EGP")
        exp = select(func.coalesce(func.sum(Expense.amount), 0)).where(Expense.status == "مسجل", Expense.method == "نقدي")
        cin = select(func.coalesce(func.sum(CashMove.amount), 0)).where(CashMove.status == "مسجل", CashMove.direction == "وارد")
        cout = select(func.coalesce(func.sum(CashMove.amount), 0)).where(CashMove.status == "مسجل", CashMove.direction == "منصرف")
        if until:
            pin = pin.where(Payment.date <= until); exp = exp.where(Expense.date <= until)
            cin = cin.where(CashMove.date <= until); cout = cout.where(CashMove.date <= until)
        return round(f(pin) + f(cin) - f(exp) - f(cout), 2)


def cash_ledger(d1, d2) -> list[dict]:
    """كشف حركة الخزنة في فترة (وارد/منصرف) مرتّب بالتاريخ، مع رصيد أول المدة"""
    from . import collections as col
    rows = []
    with db.session() as s:
        for p in s.scalars(select(Payment).options(selectinload(Payment.customer)).where(Payment.status == "مسجل", Payment.method == "نقدي",
                           Payment.currency == "EGP", Payment.date >= d1, Payment.date <= d2)):
            rows.append(dict(date=p.date, ref=p.number, desc=f"تحصيل نقدي — {p.customer.name}", vin=p.amount, vout=0.0))
        for e in s.scalars(select(Expense).where(Expense.status == "مسجل", Expense.method == "نقدي", Expense.date >= d1, Expense.date <= d2)):
            rows.append(dict(date=e.date, ref=e.number, desc=f"مصروف — {e.category}" + (f" ({e.notes})" if e.notes else ""), vin=0.0, vout=e.amount))
        for m in s.scalars(select(CashMove).where(CashMove.status == "مسجل", CashMove.date >= d1, CashMove.date <= d2)):
            rows.append(dict(date=m.date, ref=m.number, desc=m.reason, vin=m.amount if m.direction == "وارد" else 0.0,
                             vout=m.amount if m.direction == "منصرف" else 0.0))
    rows.sort(key=lambda r: (r["date"], r["ref"]))
    bal = cash_balance(d1 - dt.timedelta(days=1)); out = [dict(date=d1, ref="", desc="رصيد أول المدة", vin=0.0, vout=0.0, bal=bal)]
    for r in rows: bal += r["vin"] - r["vout"]; r["bal"] = round(bal, 2); out.append(r)
    return out


# ----------------------------------------------------------------- قوائم عرض (وارد/صادر/بنكي)
def _pay_rows(methods, d1, d2, q):
    with db.session() as s:
        st = select(Payment).options(selectinload(Payment.customer)).where(Payment.status == "مسجل", Payment.method.in_(methods)).order_by(Payment.date.desc(), Payment.id.desc())
        if d1: st = st.where(Payment.date >= d1)
        if d2: st = st.where(Payment.date <= d2)
        if q:
            like = f"%{q}%"; st = st.join(Customer).where(or_(Payment.number.like(like), Payment.ref.like(like), Customer.name.like(like)))
        return [dict(id=p.id, number=p.number, date=p.date, party=p.customer.name, amount=p.amount, method=p.method, ref=p.ref, bank=p.bank, notes=p.notes) for p in s.scalars(st.limit(5000))]


def cash_receipts(d1=None, d2=None, q=""):
    """وارد الصندوق: تحصيل نقدي من العملاء + إضافات كاش يدوية"""
    rows = [dict(r, source="تحصيل عميل") for r in _pay_rows(["نقدي"], d1, d2, q)]
    with db.session() as s:
        st = select(CashMove).where(CashMove.status == "مسجل", CashMove.direction == "وارد").order_by(CashMove.date.desc(), CashMove.id.desc())
        if d1: st = st.where(CashMove.date >= d1)
        if d2: st = st.where(CashMove.date <= d2)
        if q: st = st.where(or_(CashMove.number.like(f"%{q}%"), CashMove.reason.like(f"%{q}%")))
        rows += [dict(id="C" + str(m.id), number=m.number, date=m.date, party=m.reason, amount=m.amount, method="كاش", ref=m.ref, source="إضافة كاش", notes="") for m in s.scalars(st)]
    return sorted(rows, key=lambda r: r["date"], reverse=True)


def cash_payments(d1=None, d2=None, q=""):
    """صادر الصندوق: مصروفات نقدي + سحب/إيداع بنك"""
    rows = []
    for e in expenses_list(d1, d2, q):
        if e["status"] == "مسجل" and e["method"] == "نقدي":
            rows.append(dict(id="E" + str(e["id"]), number=e["number"], date=e["date"], party=e["category"], amount=e["amount"], source="مصروف", ref=e["ref"], notes=e["notes"]))
    with db.session() as s:
        st = select(CashMove).where(CashMove.status == "مسجل", CashMove.direction == "منصرف").order_by(CashMove.date.desc())
        if d1: st = st.where(CashMove.date >= d1)
        if d2: st = st.where(CashMove.date <= d2)
        if q: st = st.where(or_(CashMove.number.like(f"%{q}%"), CashMove.reason.like(f"%{q}%")))
        rows += [dict(id="C" + str(m.id), number=m.number, date=m.date, party=m.reason, amount=m.amount, source="سحب/إيداع بنك", ref=m.ref, notes="") for m in s.scalars(st)]
    return sorted(rows, key=lambda r: r["date"], reverse=True)


def bank_receipts(d1=None, d2=None, q=""):
    """المقبوضات البنكية: تحويل / إيداع بنكي"""
    return _pay_rows(["تحويل بنكي", "إيداع بنكي"], d1, d2, q)


def credit_cash_receipts(d1=None, d2=None, q=""):
    """وارد الصندوق - عملاء آجل: التحصيل النقدي من العملاء (بيقلّل مديونيتهم)"""
    with db.session() as s:
        agents = {c.id for c in s.scalars(select(Customer).where(Customer.kind != "export"))}
    return [r for r in _pay_rows(["نقدي"], d1, d2, q)]
