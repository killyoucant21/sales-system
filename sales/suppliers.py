"""الموردين والمشتريات: فاتورة شراء بتزوّد المخزن ورصيد المورد + مدفوعات الموردين + يومية."""
from __future__ import annotations
import datetime as dt
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload
from . import db
from .models import Supplier, Purchase, PurchaseLine, SupplierPayment, Item, StockMove, Setting, Warehouse


def _next(s, model, prefix, key):
    c = s.get(Setting, key) or Setting(key=key, value="1"); n = int(c.value or 1)
    while s.scalar(select(func.count(model.id)).where(model.number == f"{prefix}-{n}")): n += 1
    c.value = str(n + 1); s.merge(c); return f"{prefix}-{n}"


# --------------------------------------------------------- الموردين
CATEGORIES = ["خام", "قطع غيار", "زيوت", "تعبئة", "خدمات"]


def save_supplier(data, sid=None):
    if not (data.get("name") or "").strip(): raise ValueError("اكتب اسم المورد")
    with db.session() as s:
        o = s.get(Supplier, sid) if sid else Supplier()
        for k in ("code", "name", "phone", "contact", "tax_id", "reg_no", "category", "activity", "governorate", "address", "notes"):
            if k in data: setattr(o, k, (data.get(k) or "").strip())
        o.opening = round(float(data.get("opening") or 0), 2); o.active = bool(data.get("active", True))
        if not sid:
            s.add(o); s.flush()
            if not o.code: o.code = str(2000 + o.id)       # كود آلي زي النظام
        s.commit(); return o.id


def suppliers_list(q="", active_only=False, category=""):
    with db.session() as s:
        st = select(Supplier).order_by(Supplier.name)
        if active_only: st = st.where(Supplier.active == True)   # noqa
        if category: st = st.where(Supplier.category == category)
        if q: st = st.where(or_(Supplier.name.contains(q), Supplier.phone.contains(q), Supplier.code.contains(q), Supplier.tax_id.contains(q)))
        out = []
        for sup in s.scalars(st):
            out.append(dict(id=sup.id, code=sup.code, name=sup.name, phone=sup.phone, contact=sup.contact, tax_id=sup.tax_id,
                            reg_no=sup.reg_no, category=sup.category, activity=sup.activity, governorate=sup.governorate,
                            opening=sup.opening, balance=supplier_balance(sup.id), active=sup.active, notes=sup.notes))
        return out


def supplier_stats():
    with db.session() as s:
        total = s.scalar(select(func.count(Supplier.id))) or 0
        active = s.scalar(select(func.count(Supplier.id)).where(Supplier.active == True)) or 0  # noqa
        by = {}
        for cat in CATEGORIES:
            by[cat] = s.scalar(select(func.count(Supplier.id)).where(Supplier.category == cat)) or 0
        return dict(total=total, active=active, by=by)


def supplier_balance(supplier_id, until=None) -> float:
    """اللي علينا للمورد = رصيد افتتاحي + المشتريات − المدفوعات"""
    with db.session() as s:
        sup = s.get(Supplier, supplier_id)
        if not sup: return 0.0
        pq = select(func.coalesce(func.sum(Purchase.total), 0)).where(Purchase.supplier_id == supplier_id, Purchase.status == "مسجلة")
        yq = select(func.coalesce(func.sum(SupplierPayment.amount), 0)).where(SupplierPayment.supplier_id == supplier_id, SupplierPayment.status == "مسجل")
        if until: pq = pq.where(Purchase.date <= until); yq = yq.where(SupplierPayment.date <= until)
        return round((sup.opening or 0) + float(s.scalar(pq) or 0) - float(s.scalar(yq) or 0), 2)


# --------------------------------------------------------- المشتريات
def add_purchase(supplier_id, lines, user_name="", date=None, warehouse_id=None, ref="", notes="", number=None, set_cost=True,
                 kind="خام", deal_type="توريدات", vat_rate=14.0, wht_rate=None):
    """lines: [{code/item_id, boxes, qty, unit_cost}] — بتزوّد المخزن، بتحدّث تكلفة الصنف،
    وبتحسب ض.ق.م 14% وخصم أ.ت.ص (نموذج 41). صافي المستحق = قبل الضريبة + ض.ق.م − خصم أ.ت.ص."""
    from .services import _f, r2
    from .form41 import wht_for
    if not lines: raise ValueError("ضيف صنف واحد على الأقل")
    if wht_rate is None: wht_rate = wht_for(deal_type)
    with db.session() as s:
        sup = s.get(Supplier, supplier_id)
        if not sup: raise ValueError("اختار المورد")
        wh = warehouse_id or s.scalar(select(Warehouse.id).order_by(Warehouse.id))
        p = Purchase(number=number or _next(s, Purchase, "PU", "pu_next"), date=date or dt.date.today(), supplier_id=supplier_id,
                     warehouse_id=wh, ref=(ref or "").strip(), notes=(notes or "").strip(), created_by=user_name,
                     kind=kind, deal_type=deal_type, supplier_tax=sup.tax_id or "", vat_rate=r2(vat_rate), wht_rate=r2(wht_rate))
        before = 0.0
        for ln in lines:
            it = s.get(Item, ln["item_id"]) if ln.get("item_id") else s.scalar(select(Item).where(or_(Item.code == ln.get("code"), Item.gs1 == ln.get("code"))))
            if not it: raise ValueError(f"الصنف «{ln.get('code')}» مش موجود")
            boxes = _f(ln.get("boxes")); qty = _f(ln.get("qty")) or round(boxes * (it.meters_per_box or 0), 3); cost = _f(ln.get("unit_cost"))
            if qty <= 0: raise ValueError(f"الكمية صفر للصنف {it.code}")
            lt = round(qty * cost, 2); before += lt
            p.lines.append(PurchaseLine(item_id=it.id, code=it.code, description=it.name, boxes=boxes, qty=qty, unit_cost=cost, total=lt))
            s.add(StockMove(date=p.date, item_id=it.id, warehouse_id=wh, qty=qty, boxes=boxes, kind="مشتريات", notes=f"شراء {p.number}", created_by=user_name))
            if set_cost and cost: it.cost = cost          # آخر سعر شراء = تكلفة الصنف
        p.before_tax = r2(before)
        p.vat = r2(before * r2(vat_rate) / 100)
        p.wht = r2(before * r2(wht_rate) / 100)
        p.total = r2(p.before_tax + p.vat - p.wht)        # صافي المستحق للمورد
        s.add(p); s.commit(); return p.number


def cancel_purchase(purchase_id, reason, user_name=""):
    if not (reason or "").strip(): raise ValueError("اكتب السبب")
    with db.session() as s:
        p = s.get(Purchase, purchase_id)
        if not p or p.status == "ملغاة": raise ValueError("ملغاة بالفعل")
        p.status = "ملغاة"; p.cancel_reason = f"{reason.strip()} — {user_name} {dt.datetime.now():%Y-%m-%d %H:%M}"[:200]
        for ln in p.lines:                                 # نرجّع المخزن
            s.add(StockMove(date=dt.date.today(), item_id=ln.item_id, warehouse_id=p.warehouse_id, qty=-ln.qty, boxes=-ln.boxes,
                            kind="إلغاء مشتريات", notes=f"إلغاء {p.number}", created_by=user_name))
        s.commit(); return p.number


def purchases_list(d1=None, d2=None, q="", supplier_id=None, kind=""):
    with db.session() as s:
        st = select(Purchase).options(selectinload(Purchase.supplier)).order_by(Purchase.date.desc(), Purchase.id.desc())
        if d1: st = st.where(Purchase.date >= d1)
        if d2: st = st.where(Purchase.date <= d2)
        if supplier_id: st = st.where(Purchase.supplier_id == supplier_id)
        if kind: st = st.where(Purchase.kind == kind)
        if q:
            like = f"%{q}%"; st = st.join(Supplier).where(or_(Purchase.number.like(like), Purchase.ref.like(like), Supplier.name.like(like)))
        return [dict(id=p.id, number=p.number, date=p.date, supplier=p.supplier.name, supplier_id=p.supplier_id, ref=p.ref,
                     kind=p.kind, deal_type=p.deal_type, supplier_tax=p.supplier_tax, before_tax=p.before_tax, vat=p.vat,
                     vat_rate=p.vat_rate, wht=p.wht, wht_rate=p.wht_rate, total=p.total, items=len(p.lines), status=p.status,
                     cancel=p.cancel_reason, notes=p.notes, by=p.created_by) for p in s.scalars(st.limit(5000))]


def purchases_stats(d1=None, d2=None, kind=""):
    """كروت يومية المشتريات: عدد الفواتير، إجمالي المشتريات (قبل الضريبة)، ض.ق.م، خصم أ.ت.ص، مشتريات اليوم."""
    with db.session() as s:
        st = select(func.count(Purchase.id), func.coalesce(func.sum(Purchase.before_tax), 0), func.coalesce(func.sum(Purchase.vat), 0),
                    func.coalesce(func.sum(Purchase.wht), 0)).where(Purchase.status == "مسجلة")
        if d1: st = st.where(Purchase.date >= d1)
        if d2: st = st.where(Purchase.date <= d2)
        if kind: st = st.where(Purchase.kind == kind)
        n, base, vat, wht = s.execute(st).one()
        today = s.scalar(select(func.coalesce(func.sum(Purchase.before_tax), 0)).where(Purchase.status == "مسجلة", Purchase.date == dt.date.today(), *([Purchase.kind == kind] if kind else []))) or 0
        return dict(count=int(n or 0), base=round(float(base or 0), 2), vat=round(float(vat or 0), 2),
                    wht=round(float(wht or 0), 2), today=round(float(today or 0), 2))


# --------------------------------------------------------- مدفوعات الموردين
def pay_supplier(supplier_id, amount, user_name="", date=None, method="نقدي", ref="", notes="", number=None):
    from .services import _f
    amount = round(_f(amount), 2)
    if amount <= 0: raise ValueError("اكتب المبلغ")
    with db.session() as s:
        if not s.get(Supplier, supplier_id): raise ValueError("اختار المورد")
        y = SupplierPayment(number=number or _next(s, SupplierPayment, "SP", "sp_next"), date=date or dt.date.today(),
                            supplier_id=supplier_id, amount=amount, method=method, ref=(ref or "").strip(), notes=(notes or "").strip(), created_by=user_name)
        s.add(y); s.commit(); return y.number


def cancel_supplier_payment(payment_id, reason, user_name=""):
    if not (reason or "").strip(): raise ValueError("اكتب السبب")
    with db.session() as s:
        y = s.get(SupplierPayment, payment_id)
        if not y or y.status == "ملغي": raise ValueError("ملغي بالفعل")
        y.status = "ملغي"; y.cancel_reason = f"{reason.strip()} — {user_name} {dt.datetime.now():%Y-%m-%d %H:%M}"[:200]; s.commit(); return y.number


def supplier_payments_list(d1=None, d2=None, q="", supplier_id=None):
    with db.session() as s:
        st = select(SupplierPayment).options(selectinload(SupplierPayment.supplier)).order_by(SupplierPayment.date.desc(), SupplierPayment.id.desc())
        if d1: st = st.where(SupplierPayment.date >= d1)
        if d2: st = st.where(SupplierPayment.date <= d2)
        if supplier_id: st = st.where(SupplierPayment.supplier_id == supplier_id)
        if q:
            like = f"%{q}%"; st = st.join(Supplier).where(or_(SupplierPayment.number.like(like), Supplier.name.like(like)))
        return [dict(id=y.id, number=y.number, date=y.date, supplier=y.supplier.name, supplier_id=y.supplier_id, amount=y.amount,
                     method=y.method, ref=y.ref, notes=y.notes, status=y.status, cancel=y.cancel_reason, by=y.created_by) for y in s.scalars(st.limit(5000))]


def journal(d1, d2, supplier_id=None):
    """يومية المشتريات والموردين: فواتير شراء (مدين علينا) + مدفوعات (دائن) مرتّبة بالتاريخ"""
    rows = []
    for p in purchases_list(d1, d2, supplier_id=supplier_id):
        if p["status"] == "مسجلة": rows.append(dict(date=p["date"], ref=p["number"], supplier=p["supplier"], desc=f"فاتورة شراء ({p['items']} صنف)" + (f" — {p['ref']}" if p["ref"] else ""), debit=p["total"], credit=0.0))
    for y in supplier_payments_list(d1, d2, supplier_id=supplier_id):
        if y["status"] == "مسجل": rows.append(dict(date=y["date"], ref=y["number"], supplier=y["supplier"], desc=f"دفعة للمورد ({y['method']})", debit=0.0, credit=y["amount"]))
    return sorted(rows, key=lambda r: (r["date"], r["ref"]))
