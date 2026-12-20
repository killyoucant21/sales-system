"""التحصيل من العملاء: تسجيل / إلغاء (بسبب) / قايمة / استيراد Excel — والرصيد = فواتير الآجل − المرتجعات − التحصيل."""
from __future__ import annotations
import datetime as dt
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload
from . import db
from .models import Payment, Customer, Setting

METHODS = ["نقدي", "شيك", "تحويل بنكي", "إيداع بنكي"]


def _next(s):
    c = s.get(Setting, "rc_next") or Setting(key="rc_next", value="1"); n = int(c.value or 1)
    while s.scalar(select(func.count(Payment.id)).where(Payment.number == f"RC-{n}")): n += 1
    c.value = str(n + 1); s.merge(c); return f"RC-{n}"


def add_payment(customer_id, amount, user_name="", date=None, method="نقدي", ref="", bank="", due_date=None, notes="", number=None):
    amount = round(float(amount or 0), 2)
    if amount <= 0: raise ValueError("اكتب المبلغ")
    if method not in METHODS: raise ValueError("طريقة الدفع مش معروفة")
    if method == "شيك" and not (ref or "").strip(): raise ValueError("اكتب رقم الشيك")
    with db.session() as s:
        c = s.get(Customer, customer_id)
        if not c: raise ValueError("اختار العميل")
        if number and s.scalar(select(func.count(Payment.id)).where(Payment.number == number)): raise ValueError(f"رقم الإيصال {number} موجود قبل كده")
        p = Payment(number=number or _next(s), date=date or dt.date.today(), customer_id=c.id, amount=amount,
                    currency="USD" if c.kind == "export" else "EGP", method=method, ref=(ref or "").strip(), bank=(bank or "").strip(),
                    due_date=due_date, notes=(notes or "").strip(), created_by=user_name,
                    check_state="تحت التحصيل" if method == "شيك" else "")
        s.add(p); s.commit(); return p.number


def cancel_payment(payment_id, reason, user_name=""):
    if not (reason or "").strip(): raise ValueError("اكتب سبب الإلغاء")
    with db.session() as s:
        p = s.get(Payment, payment_id)
        if not p or p.status == "ملغي": raise ValueError("الإيصال ملغي بالفعل")
        p.status = "ملغي"; p.cancel_reason = f"{reason.strip()} — {user_name} {dt.datetime.now():%Y-%m-%d %H:%M}"[:200]; s.commit()
        return p.number


def paid_total(customer_id, until=None) -> float:
    with db.session() as s:
        q = select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.customer_id == customer_id, Payment.status == "مسجل")
        if until: q = q.where(Payment.date <= until)
        return float(s.scalar(q) or 0)


def payments_list(d1=None, d2=None, q="", include_canceled=True) -> list[dict]:
    with db.session() as s:
        st = select(Payment).options(selectinload(Payment.customer)).order_by(Payment.date.desc(), Payment.id.desc())
        if d1: st = st.where(Payment.date >= d1)
        if d2: st = st.where(Payment.date <= d2)
        if not include_canceled: st = st.where(Payment.status == "مسجل")
        if q:
            like = f"%{q}%"
            st = st.join(Customer, Payment.customer_id == Customer.id).where(or_(Payment.number.like(like), Payment.ref.like(like), Customer.name.like(like),
                                                                                  Customer.old_code.like(like)))
        return [dict(id=p.id, number=p.number, date=p.date, customer=p.customer.name, customer_id=p.customer_id, amount=p.amount, currency=p.currency,
                     method=p.method, ref=p.ref, bank=p.bank, due=p.due_date, notes=p.notes, status=p.status, cancel=p.cancel_reason,
                     by=p.created_by, at=p.created_at) for p in s.scalars(st.limit(5000))]


def stats():
    today = dt.date.today(); m1 = today.replace(day=1)
    with db.session() as s:
        base = select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.status == "مسجل", Payment.currency == "EGP")
        return dict(today=float(s.scalar(base.where(Payment.date == today)) or 0), month=float(s.scalar(base.where(Payment.date >= m1)) or 0),
                    checks=int(s.scalar(select(func.count(Payment.id)).where(Payment.status == "مسجل", Payment.method == "شيك",
                                                                            Payment.due_date >= today)) or 0))


COLS = ["رقم الإيصال", "التاريخ", "كود العميل", "اسم العميل", "المبلغ", "طريقة الدفع", "رقم الشيك / الإيصال", "البنك", "تاريخ الاستحقاق", "ملاحظات"]


def import_payments(path, apply=True) -> dict:
    from .services import _rows, _t, _f, _date
    new = 0; errors = []; preview = []
    with db.session() as s:
        cs = list(s.scalars(select(Customer)))
        by_code = {str(c.old_code).strip(): c for c in cs if c.old_code}; by_name = {c.name.strip(): c for c in cs}
        seen = set()
        for i, row in enumerate(_rows(path, COLS), start=2):
            g = lambda *n: next((row[x] for x in n if x in row and row[x] not in (None, "")), None)
            amt = _f(g("المبلغ")); code = _t(g("كود العميل")); name = _t(g("اسم العميل"))
            if not amt and not code and not name: continue
            c = by_code.get(code.lstrip("#")) or by_name.get(name)
            if not c: errors.append(f"سطر {i}: العميل «{code or name}» مش موجود"); continue
            if amt <= 0: errors.append(f"سطر {i}: المبلغ"); continue
            num = _t(g("رقم الإيصال")) or None
            if num and (num in seen or s.scalar(select(func.count(Payment.id)).where(Payment.number == num))):
                errors.append(f"سطر {i}: رقم الإيصال {num} متكرر"); continue
            if num: seen.add(num)
            meth = _t(g("طريقة الدفع")) or "نقدي"
            meth = next((m for m in METHODS if m in meth or meth in m), "نقدي")
            try: day = _date(g("التاريخ")) if g("التاريخ") else dt.date.today(); due = _date(g("تاريخ الاستحقاق")) if g("تاريخ الاستحقاق") else None
            except Exception: errors.append(f"سطر {i}: التاريخ"); continue
            preview.append(("جديد", num or "(رقم تلقائي)", c.name, f"{amt:,.2f}", meth))
            new += 1
            if apply:
                s.add(Payment(number=num or _next(s), date=day, customer_id=c.id, amount=round(amt, 2), currency="USD" if c.kind == "export" else "EGP",
                              method=meth, ref=_t(g("رقم الشيك / الإيصال")), bank=_t(g("البنك")), due_date=due, notes=_t(g("ملاحظات")), created_by="استيراد Excel"))
                s.flush()
        if apply: s.commit()
    return dict(new=new, updated=0, errors=errors, preview=preview)
