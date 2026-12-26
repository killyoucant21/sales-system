"""الشيكات المستحقة + الخزنة + المصروفات."""
from __future__ import annotations
import datetime as dt
from sqlalchemy import select, func, or_, case
from sqlalchemy.orm import selectinload
from . import db
from .models import Payment, Expense, CashMove, Customer, Setting, AccountNode, Invoice, InvoiceLine, RoutingLine, BankMove

EXPENSE_CATS = ["كهرباء ومياه", "إيجار", "نقل وشحن", "صيانة", "مرتبات", "مصاريف إدارية", "عمولات", "ضرائب ورسوم",
                "دعاية وتسويق", "مشتريات نثرية", "بنزين وانتقالات", "أخرى"]


def _next(s, model, prefix, key):
    return db.next_number(s, key, prefix, model, model.number)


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
            pn = s.get(Payment, payment_id); pn.check_state = "مرتد"; num = pn.number; s.commit()
        _audit("شيك مرتد", num, reason or "", user_name)
        return
    with db.session() as s:
        p = s.get(Payment, payment_id); p.check_state = state; num = p.number; s.commit()
    _audit(f"شيك {state}", num, "", user_name)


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
def _audit(action, target="", detail="", user=""):
    """تسجيل الحركة في سجل الرقابة والتدقيق (AuditLog) — بيتجاهل أي خطأ عشان ما يوقفش العملية."""
    try:
        from .hr import log_action
        log_action(action, target, detail, user or None)
    except Exception:
        pass


def _r2(x): return round(float(x or 0), 2)


# ===================================================================== الإيداعات البنكية (خزنة ← بنك)
def add_bank_deposit(bank, amount, user_name="", date=None, account_no="", ref="", notes="", direction="إيداع"):
    """إيداع: بياخد كاش من الخزنة (منصرف) ويزوّد رصيد البنك. سحب: العكس (بنك ← خزنة = وارد للخزنة).
    بيربط حركة البنك بحركة الخزنة عشان الاتنين يتظبطوا مع بعض."""
    amount = _r2(amount)
    if amount <= 0: raise ValueError("اكتب المبلغ")
    if not (bank or "").strip(): raise ValueError("اكتب اسم البنك")
    if direction not in ("إيداع", "سحب"): raise ValueError("النوع")
    bank = bank.strip()
    # حركة الخزنة المقابلة: إيداع = منصرف من الخزنة، سحب = وارد للخزنة
    cash_dir = "منصرف" if direction == "إيداع" else "وارد"
    reason = f"{direction} بنكي — {bank}"
    cm_num = add_cash(cash_dir, amount, reason, user_name=user_name, date=date, ref=ref, account=f"بنك {bank}")
    with db.session() as s:
        num = _next(s, BankMove, "BK", "bk_next")
        s.add(BankMove(number=num, date=date or dt.date.today(), bank=bank, direction=direction, amount=amount,
                       account_no=(account_no or "").strip(), ref=(ref or "").strip(), cash_move_number=cm_num,
                       notes=(notes or "").strip(), created_by=user_name))
        s.commit()
    _audit(f"{direction} بنكي", num, f"{bank} — {amount:,.2f}", user_name)
    return num


def bank_moves_list(d1=None, d2=None, bank="", q=""):
    with db.session() as s:
        st = select(BankMove).order_by(BankMove.id.desc())
        if d1: st = st.where(BankMove.date >= d1)
        if d2: st = st.where(BankMove.date <= d2)
        if bank: st = st.where(BankMove.bank == bank)
        if q: st = st.where(BankMove.bank.contains(q) | BankMove.ref.contains(q) | BankMove.number.contains(q))
        return [dict(id=m.id, number=m.number, date=str(m.date), bank=m.bank, direction=m.direction, amount=_r2(m.amount),
                     account_no=m.account_no, ref=m.ref, cash=m.cash_move_number, notes=m.notes, by=m.created_by)
                for m in s.scalars(st.limit(3000))]


def bank_balances():
    """رصيد كل بنك = مجموع الإيداعات − السحوبات."""
    with db.session() as s:
        rows = s.execute(select(BankMove.bank,
                                func.coalesce(func.sum(case((BankMove.direction == "إيداع", BankMove.amount), else_=-BankMove.amount)), 0))
                         .group_by(BankMove.bank)).all()
        return [dict(bank=b, balance=_r2(bal)) for b, bal in rows if b]


def bank_names():
    with db.session() as s:
        return [b for (b,) in s.execute(select(BankMove.bank).distinct()).all() if b]


def save_routing(doc_type, doc_id, lines):
    """يحفظ سطور التوجيه الحسابي لمستند (صرف/وارد/صادر خزنة) — بيستبدل القديم.
    lines: list[dict(main, sub, amount, discount, net, notes)]."""
    with db.session() as s:
        for old in s.scalars(select(RoutingLine).where(RoutingLine.doc_type == doc_type, RoutingLine.doc_id == doc_id)):
            s.delete(old)
        for i, ln in enumerate(lines or []):
            amt = _r2(ln.get("amount")); disc = _r2(ln.get("discount"))
            nt = ln.get("net"); net = _r2(nt) if nt not in (None, "") else _r2(amt - disc)
            main = (ln.get("main") or "").strip(); sub = (ln.get("sub") or "").strip()
            if not main and not sub and amt == 0: continue
            s.add(RoutingLine(doc_type=doc_type, doc_id=doc_id, main_account=main, sub_account=sub,
                              amount=amt, discount=disc, net=net, notes=(ln.get("notes") or "").strip(), sort=i))
        s.commit()


def routing_for(doc_type, doc_id) -> list[dict]:
    with db.session() as s:
        rows = s.scalars(select(RoutingLine).where(RoutingLine.doc_type == doc_type, RoutingLine.doc_id == doc_id)
                         .order_by(RoutingLine.sort, RoutingLine.id)).all()
        return [dict(id=r.id, main=r.main_account, sub=r.sub_account, amount=r.amount,
                     discount=r.discount, net=r.net, notes=r.notes) for r in rows]


def routing_total(doc_type, doc_id) -> float:
    return _r2(sum(r["net"] for r in routing_for(doc_type, doc_id)))


def add_expense(category, amount, user_name="", date=None, method="نقدي", ref="", notes="", number=None, account="", routing=None):
    amount = round(float(amount or 0), 2)
    if amount <= 0: raise ValueError("اكتب المبلغ")
    if not (category or "").strip(): raise ValueError("اختار بند المصروف")
    with db.session() as s:
        if number and s.scalar(select(func.count(Expense.id)).where(Expense.number == number)): raise ValueError("رقم المصروف موجود")
        e = Expense(number=number or _next(s, Expense, "EX", "ex_next"), date=date or dt.date.today(), category=category.strip(),
                    amount=amount, method=method, ref=(ref or "").strip(), notes=(notes or "").strip(), account=(account or "").strip(), created_by=user_name)
        s.add(e); s.commit(); num = e.number; eid = e.id
    if routing: save_routing("expense", eid, routing)
    _audit("صرف نقدية", num, f"{category.strip()} — {amount:,.2f} — توجيه: {account or '—'}", user_name)
    return num


def cancel_expense(expense_id, reason, user_name=""):
    if not (reason or "").strip(): raise ValueError("اكتب سبب الإلغاء")
    with db.session() as s:
        e = s.get(Expense, expense_id)
        if not e or e.status == "ملغي": raise ValueError("ملغي بالفعل")
        e.status = "ملغي"; e.cancel_reason = f"{reason.strip()} — {user_name} {dt.datetime.now():%Y-%m-%d %H:%M}"[:200]; s.commit(); num = e.number
    _audit("إلغاء سند صرف", num, reason.strip(), user_name)
    return num


def expenses_list(d1=None, d2=None, q="", category="") -> list[dict]:
    with db.session() as s:
        st = select(Expense).order_by(Expense.date.desc(), Expense.id.desc())
        if d1: st = st.where(Expense.date >= d1)
        if d2: st = st.where(Expense.date <= d2)
        if category: st = st.where(Expense.category == category)
        if q:
            like = f"%{q}%"; st = st.where(or_(Expense.number.like(like), Expense.category.like(like), Expense.notes.like(like), Expense.ref.like(like)))
        return [dict(id=e.id, number=e.number, date=e.date, category=e.category, amount=e.amount, method=e.method, ref=e.ref,
                     account=e.account, notes=e.notes, status=e.status, cancel=e.cancel_reason, by=e.created_by) for e in s.scalars(st.limit(5000))]


# ----------------------------------------------------------------- الخزنة
def add_cash(direction, amount, reason, user_name="", date=None, ref="", number=None, account="", routing=None):
    amount = round(float(amount or 0), 2)
    if amount <= 0: raise ValueError("اكتب المبلغ")
    if direction not in ("وارد", "منصرف"): raise ValueError("النوع")
    if not (reason or "").strip(): raise ValueError("اكتب السبب")
    with db.session() as s:
        m = CashMove(number=number or _next(s, CashMove, "CM", "cm_next"), date=date or dt.date.today(), direction=direction,
                     amount=amount, reason=reason.strip(), ref=(ref or "").strip(), account=(account or "").strip(), created_by=user_name)
        s.add(m); s.commit(); num = m.number; mid = m.id
    if routing: save_routing("cashin" if direction == "وارد" else "cashout", mid, routing)
    _audit(f"خزنة {direction}", num, f"{amount:,.2f} — {reason.strip()}", user_name)
    return num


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


# ====================================================================== شجرة التوجيه الحسابي
# الحسابات الرئيسية الافتراضية (من النظام القديم) — المستخدم يقدر يضيف/يعدّل/يضيف حسابات فرعية (مراكز تكلفة)
DEFAULT_MAIN_ACCOUNTS = [
    "حساب رئيسي", "حساب العملاء", "حساب موردين", "موردين", "مدينون", "دائنون",
    "المرتبات", "إيرادات متنوعة", "توريد", "حساب شخصي", "حساب مصروفات تشغيل",
    "م إدارية وعمومية", "إدارة عموم", "مبالغ تحت التسوية", "مباني وإنشاءات",
    "وسائل نقل وانتقال", "صيانة وإصلاحات", "مصاريف بنكية",
]


def seed_accounts_if_empty():
    with db.session() as s:
        if s.scalar(select(func.count(AccountNode.id))):
            return
        for i, name in enumerate(DEFAULT_MAIN_ACCOUNTS):
            s.add(AccountNode(name=name, kind="main", parent_id=None, sort=i, active=True))
        s.commit()


def account_tree() -> list[dict]:
    """الشجرة كاملة: كل حساب رئيسي ومعاه حساباته الفرعية (مراكز التكلفة)."""
    seed_accounts_if_empty()
    with db.session() as s:
        nodes = list(s.scalars(select(AccountNode).order_by(AccountNode.sort, AccountNode.id)))
    mains = [n for n in nodes if n.parent_id is None]
    subs_by = {}
    for n in nodes:
        if n.parent_id is not None:
            subs_by.setdefault(n.parent_id, []).append(n)
    out = []
    for m in mains:
        out.append(dict(id=m.id, name=m.name, active=m.active,
                        subs=[dict(id=x.id, name=x.name, active=x.active) for x in subs_by.get(m.id, [])]))
    return out


def account_options(active_only=True) -> list[dict]:
    """قائمة مسطّحة للاستخدام في القوائم المنسدلة (التوجيه الحسابي): [{id, label}].
    الحساب الفرعي بيظهر «الرئيسي ← الفرعي»."""
    seed_accounts_if_empty()
    with db.session() as s:
        nodes = list(s.scalars(select(AccountNode).order_by(AccountNode.sort, AccountNode.id)))
    names = {n.id: n.name for n in nodes}
    out = []
    for n in nodes:
        if active_only and not n.active:
            continue
        if n.parent_id is None:
            out.append(dict(id=n.id, label=n.name))
        else:
            out.append(dict(id=n.id, label=f"{names.get(n.parent_id, '')} ← {n.name}"))
    return out


def account_label(node_id) -> str:
    if not node_id:
        return ""
    with db.session() as s:
        n = s.get(AccountNode, int(node_id)) if str(node_id).isdigit() else None
        if not n:
            return ""
        if n.parent_id is None:
            return n.name
        p = s.get(AccountNode, n.parent_id)
        return f"{p.name if p else ''} ← {n.name}"


def add_account(name, kind="main", parent_id=None):
    name = (name or "").strip()
    if not name:
        raise ValueError("اكتب اسم الحساب")
    with db.session() as s:
        mx = s.scalar(select(func.coalesce(func.max(AccountNode.sort), 0))) or 0
        node = AccountNode(name=name, kind=("sub" if parent_id else "main"),
                           parent_id=int(parent_id) if parent_id else None, sort=mx + 1, active=True)
        s.add(node); s.commit(); return node.id


def rename_account(node_id, name):
    with db.session() as s:
        n = s.get(AccountNode, int(node_id))
        if n:
            n.name = (name or "").strip() or n.name; s.commit()


def toggle_account(node_id, active):
    with db.session() as s:
        n = s.get(AccountNode, int(node_id))
        if n:
            n.active = bool(active); s.commit()


def delete_account(node_id):
    """بيحذف الحساب (ومعاه فروعه لو رئيسي). مش بيأثر على حركات قديمة (بتحتفظ باسم التوجيه كنص)."""
    with db.session() as s:
        n = s.get(AccountNode, int(node_id))
        if not n:
            return
        if n.parent_id is None:
            for sub in s.scalars(select(AccountNode).where(AccountNode.parent_id == n.id)):
                s.delete(sub)
        s.delete(n); s.commit()


# ----------------------------------------------------------------- حساب مسحوبات العملاء (الفواتير الآجلة)
def customer_withdrawals(d1=None, d2=None, q="", only_credit=True):
    """الفواتير الآجلة للعملاء (مسحوباتهم) في فترة — مع الكراتين والأمتار والضريبة والصافي.
    بيرجّع (rows, kpis). only_credit=True يعرض الآجل بس؛ False يعرض الكل."""
    from sqlalchemy.orm import selectinload
    rows = []
    with db.session() as s:
        st = (select(Invoice).options(selectinload(Invoice.customer), selectinload(Invoice.lines))
              .where(Invoice.status == "نهائية", Invoice.kind == "sale"))
        if only_credit: st = st.where(Invoice.payment == "آجل")
        if d1: st = st.where(Invoice.date >= d1)
        if d2: st = st.where(Invoice.date <= d2)
        if q:
            like = f"%{q.strip()}%"
            st = st.join(Customer, Invoice.customer_id == Customer.id).where(
                or_(Invoice.number.like(like), Customer.name.like(like), Customer.tax_id.like(like)))
        for inv in s.scalars(st.order_by(Invoice.date.desc(), Invoice.id.desc()).limit(5000)):
            boxes = round(sum(l.boxes or 0 for l in inv.lines), 2)
            meters = round(sum(l.qty or 0 for l in inv.lines), 2)
            before = round((inv.subtotal or 0) - (inv.discount or 0), 2)
            rows.append(dict(id=inv.id, number=inv.number, date=inv.date, customer=inv.customer.name if inv.customer else "",
                             boxes=boxes, meters=meters, before_tax=before, vat=round(inv.vat or 0, 2),
                             net=round(inv.total or 0, 2), payment=inv.payment))
    kpis = dict(count=len(rows), net=round(sum(r["net"] for r in rows), 2),
                meters=round(sum(r["meters"] for r in rows), 2), before_tax=round(sum(r["before_tax"] for r in rows), 2))
    return rows, kpis
