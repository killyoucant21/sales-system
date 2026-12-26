"""الدورة المستندية للمبيعات (محلي آجل — ونفس الجداول للنقدي والتصدير بعدين):
تصريح بيع (Pe) ← اعتماد الحسابات ← إذن مخزن CP + إذن تسليم De ← بوابة الأمن (خروج) ← مراجعة ← فاتورة"""
from __future__ import annotations
import datetime as dt
import uuid
from sqlalchemy import select, func, or_
from sqlalchemy.orm import selectinload
from . import db
from .models import (Setting, Customer, Item, Invoice, InvoiceLine, StockMove, Permit, PermitLine, Delivery,
                     DeliveryLine, PriceLog, ArchiveDelivery)
from .services import r2, _f, _t, calc_line, calc_totals, next_number, default_warehouse_id, _rows, _date

# حالات التصريح
P_DRAFT, P_PENDING, P_APPROVED, P_REJECTED = "مسودة", "بانتظار الاعتماد", "معتمد", "مرفوض"
P_PARTIAL, P_DONE, P_CANCEL = "مصروف جزئي", "مصروف بالكامل", "ملغى"
# حالات إذن التسليم
D_WAIT, D_OUT, D_APPROVED, D_INVOICED, D_CANCEL = "بانتظار الخروج", "خرجت", "معتمد للفوترة", "تمت الفوترة", "ملغى"
# الدورة (ورقة محمد 20/12): المخزن يعمل إذن صرف ← يرجع للمبيعات تطلّع إذن التسليم + الفاتورة وتطبعهم ← الأمن ← المراجعة في المالية
# (المراجعة يا تعتمد = خلصت وجاهزة للضرائب، يا ترجّعها للمبيعات تتعدّل). التصدير مبيروحش مراجعة: بعد الأمن بيخلص على طول.
D_ISSUED = "بانتظار إذن التسليم والفاتورة"
D_FIX = "مرتجع للمبيعات للتعديل"
EVENING_HOUR = 15
CHANNELS = {"local": "محلي", "cash": "نقدي", "export": "تصدير"}
SALE_TYPES = ["بيع عادي", "دعاية وإعلان", "عينات"]


def _counter(s, key, prefix, model, start=1):
    col = model.cp_number if key == "cp_next" else model.number
    return db.next_number(s, key, prefix, model, col, sep="", start=start)


def _pref(s, key, default):
    o = s.get(Setting, key)
    return o.value if o and o.value else default


def m2(boxes, m_per_box):
    return r2(_f(boxes) * _f(m_per_box))


# ====================================================================== تصاريح البيع
def save_permit(data: dict, lines: list, user_name="", permit_id=None, submit=False):
    """data: date, customer_id, payment, notes, channel — lines: item_id/code, tone, boxes, qty, unit_price, discount_pct"""
    if not data.get("customer_id"): raise ValueError("اختار العميل")
    with db.session() as s:
        clean = []
        for l in lines:
            code = _t(l.get("code"))
            if not code: continue
            it = s.get(Item, l["item_id"]) if l.get("item_id") else s.scalar(select(Item).where(Item.code == code))
            mpb = _f(l.get("m_per_box")) or (it.meters_per_box if it else 0)
            boxes = _f(l.get("boxes")); qty = _f(l.get("qty")) or m2(boxes, mpb)
            if qty <= 0: continue
            clean.append((l, it, mpb, boxes, r2(qty)))
        if not clean: raise ValueError("التصريح فاضي — ضيف صنف بعدد كراتين")
        if data.get("channel") == "export":
            from .services import canon_sorting
            bad = [it.code for _, it, *_ in clean if it and canon_sorting(it.sorting) not in ("أول", "ثاني")]
            if bad: raise ValueError(f"التصدير فرز أول وثاني بس — الأصناف دي مينفعش: {', '.join(bad[:8])}")
        if permit_id:
            p = s.get(Permit, permit_id)
            if p.status not in (P_DRAFT, P_REJECTED): raise ValueError(f"التصريح حالته «{p.status}» — مينفعش يتعدّل")
            p.lines.clear(); s.flush()
        else:
            p = Permit(number=_counter(s, "pe_next", _pref(s, "pe_prefix", "Pe-"), Permit), created_by=user_name)
            s.add(p)
        p.date = data.get("date") or dt.date.today(); p.customer_id = data["customer_id"]
        p.payment = data.get("payment", "آجل"); p.notes = data.get("notes", ""); p.channel = data.get("channel", "local")
        p.sale_type = data.get("sale_type") or "بيع عادي"
        p.currency = data.get("currency") or ("USD" if p.channel == "export" else "EGP"); p.rate = float(data.get("rate") or 1)
        p.status = P_DRAFT; p.reject_reason = ""
        calc = []
        for i, (l, it, mpb, boxes, qty) in enumerate(clean, 1):
            price = _f(l.get("unit_price")) if l.get("unit_price") not in (None, "") else (it.price if it else 0)
            vr = _f(l.get("vat_rate", 14)); c = calc_line(qty, price, l.get("discount_pct", 0), vr); calc.append(c)
            p.lines.append(PermitLine(
                line_no=i, item_id=it.id if it else None, code=_t(l.get("code")),
                description=l.get("description") or (it.name if it else ""), size=l.get("size") or (it.size if it else ""),
                sorting=l.get("sorting") or (it.sorting if it else ""), color=l.get("color") or (it.color if it else ""),
                tone=_t(l.get("tone")), m_per_box=mpb, boxes=boxes, qty=qty, unit_price=price,
                discount_pct=_f(l.get("discount_pct")), net=c["net"], vat_rate=vr, vat=c["vat"], total=c["total"]))
        t = calc_totals(calc)
        p.subtotal, p.discount, p.vat, p.total = t["subtotal"], t["discount"], t["vat"], t["total"]
        p.boxes = r2(sum(x[3] for x in clean)); p.meters = r2(sum(x[4] for x in clean))
        if submit:
            p.status = P_PENDING; p.submitted_at = dt.datetime.now()
        s.commit()
        return p.id


def get_permit(permit_id):
    with db.session() as s:
        return s.scalar(select(Permit).options(selectinload(Permit.lines), selectinload(Permit.customer))
                        .where(Permit.id == permit_id))


def submit_permits(ids, user_name=""):
    n = 0
    with db.session() as s:
        for p in s.scalars(select(Permit).where(Permit.id.in_(ids))):
            if p.status in (P_DRAFT, P_REJECTED):
                p.status = P_PENDING; p.submitted_at = dt.datetime.now(); n += 1
        s.commit()
    return n


def instant_approve(permit_id, user_name=""):
    """المبيعات النقدية: اعتماد فوري — التصريح يبقى جاهز للصرف في المخزن على طول"""
    with db.session() as s:
        p = s.get(Permit, permit_id)
        if p.status not in (P_DRAFT, P_PENDING, P_REJECTED): raise ValueError(f"التصريح حالته «{p.status}»")
        now = dt.datetime.now()
        p.status = P_APPROVED; p.submitted_at = p.submitted_at or now; p.approved_by = user_name; p.approved_at = now; p.reject_reason = ""
        s.commit()


def over_credit(ids) -> list[dict]:
    """التصاريح الآجل اللي هتعدّي حد ائتمان العميل لو اتعتمدت (رصيد العميل + التصاريح المعتمدة اللي لسه متفوترتش + التصريح ده)"""
    from .services import customer_balance
    out, extra = [], {}
    with db.session() as s:
        ps = list(s.scalars(select(Permit).where(Permit.id.in_(ids), Permit.status == P_PENDING, Permit.payment == "آجل").order_by(Permit.id)))
        for p in ps:
            ci = customer_balance(p.customer_id)
            if not ci["limit"]: continue
            if p.customer_id not in extra:
                extra[p.customer_id] = s.scalar(select(func.coalesce(func.sum(Permit.total), 0)).where(
                    Permit.customer_id == p.customer_id, Permit.status.in_((P_APPROVED, P_PARTIAL)), Permit.payment == "آجل")) or 0
            after = ci["balance"] + extra[p.customer_id] + (p.total or 0)
            extra[p.customer_id] += p.total or 0
            if after > ci["limit"] + 0.01:
                out.append(dict(id=p.id, number=p.number, customer=ci["name"], limit=ci["limit"], after=round(after, 2)))
    return out


def approve_permits(ids, user_name="", override=False):
    """override: اللي معاه صلاحية «اعتماد تصريح بيعدّي حد الائتمان» — من غيرها التصاريح اللي بتعدّي الحد مبتتعتمدش"""
    over = over_credit(ids)
    if over and not override:
        raise ValueError("التصاريح دي بتعدّي حد ائتمان العميل ومحتاجة موافقة صاحب الصلاحية:\n"
                         + "\n".join(f"• {o['number']} — {o['customer']}: الحد {o['limit']:,.2f} والرصيد هيبقى {o['after']:,.2f}" for o in over))
    n = 0
    with db.session() as s:
        for p in s.scalars(select(Permit).where(Permit.id.in_(ids))):
            if p.status == P_PENDING:
                p.status = P_APPROVED; p.approved_by = user_name; p.approved_at = dt.datetime.now(); n += 1
        s.commit()
    return n


def reject_permit(permit_id, reason, user_name=""):
    with db.session() as s:
        p = s.get(Permit, permit_id)
        if p.status not in (P_PENDING, P_APPROVED): raise ValueError(f"التصريح حالته «{p.status}»")
        if _delivered_any(s, p): raise ValueError("التصريح اتصرف عليه — مينفعش يترفض")
        p.status = P_REJECTED; p.reject_reason = reason or ""; p.approved_by = user_name; p.approved_at = dt.datetime.now()
        s.commit()


def _delivered_any(s, p):
    return (s.scalar(select(func.count(Delivery.id)).where(Delivery.permit_id == p.id, Delivery.status != D_CANCEL)) or 0) > 0


def cancel_permit(permit_id, user_name=""):
    with db.session() as s:
        p = s.get(Permit, permit_id)
        if p.status in (P_CANCEL,): raise ValueError("التصريح ملغى بالفعل")
        if _delivered_any(s, p):
            if p.status == P_PARTIAL:      # إقفال الباقي: التصريح يتقفل على اللي اتصرف
                p.status = P_DONE; s.commit(); return "closed"
            raise ValueError("التصريح اتصرف بالكامل — مينفعش يتلغي")
        p.status = P_CANCEL; s.commit(); return "cancelled"


def delete_permit(permit_id):
    with db.session() as s:
        p = s.get(Permit, permit_id)
        if p.status not in (P_DRAFT, P_REJECTED): raise ValueError("الحذف للمسودات بس")
        s.delete(p); s.commit()


def _permit_row(p):
    c = p.customer
    return dict(id=p.id, number=p.number, date=p.date, customer=c.name if c else "", customer_id=p.customer_id,
                governorate=c.governorate if c else "", status=p.status, boxes=p.boxes, meters=p.meters,
                before_tax=r2(p.subtotal - p.discount), vat=p.vat, total=p.total, payment=p.payment,
                created_by=p.created_by, created_at=p.created_at, submitted_at=p.submitted_at,
                approved_by=p.approved_by, approved_at=p.approved_at, reject_reason=p.reject_reason, channel=p.channel,
                channel_name=CHANNELS.get(p.channel, p.channel), sale_type=p.sale_type or "بيع عادي",
                currency=p.currency or "EGP", rate=p.rate or 1, total_egp=r2((p.total or 0) * (p.rate or 1)),
                country=c.country if c else "", agent_code=c.old_code if c else "",
                wh_released=bool(p.wh_released), released_by=p.released_by, released_at=p.released_at)


def direct_to_warehouse(permit_ids, user_name=""):
    """المبيعات بتوجّه إذن الصرف للمخزن (بعد الاعتماد): بتعلّم التصريح «موجّه للمخزن» وتطبع إذن التسليم.
    المخزن مايشوفش التصريح في «صرف وتسليم المبيعات» غير بعد التوجيه ده. (من غير أي خصم — الخصم بيفضل عند صرف المخزن)."""
    n = 0
    with db.session() as s:
        for p in s.scalars(select(Permit).where(Permit.id.in_(permit_ids))):
            if p.status in (P_APPROVED, P_PARTIAL) and not p.wh_released:
                p.wh_released = True; p.released_by = user_name; p.released_at = dt.datetime.now(); n += 1
        s.commit()
    return n


def permits_list(d1=None, d2=None, status="", q="", channel="local", evening=None, statuses=None, released=None):
    with db.session() as s:
        st = select(Permit).options(selectinload(Permit.customer)).join(Customer)
        if channel: st = st.where(Permit.channel == channel)
        if d1: st = st.where(Permit.date >= d1)
        if d2: st = st.where(Permit.date <= d2)
        if status: st = st.where(Permit.status == status)
        if statuses: st = st.where(Permit.status.in_(statuses))
        if released is not None: st = st.where(Permit.wh_released == released)
        if q:
            like = f"%{q.strip()}%"
            st = st.where(or_(Permit.number.like(like), Customer.name.like(like), Customer.nickname.like(like)))
        rows = [_permit_row(p) for p in s.scalars(st.order_by(Permit.id.desc()))]
    if evening is not None:
        def ev(r):
            t = r["submitted_at"] or r["created_at"]
            return bool(t and t.hour >= EVENING_HOUR)
        rows = [r for r in rows if ev(r) == evening]
    return rows


def permit_stats(channel="local"):
    today = dt.date.today()
    with db.session() as s:
        base = select(func.count(Permit.id)).where(Permit.channel == channel)
        cnt = lambda *w: s.scalar(base.where(*w)) or 0
        tb = s.execute(select(func.coalesce(func.sum(Permit.boxes), 0), func.coalesce(func.sum(Permit.meters), 0))
                       .where(Permit.channel == channel, Permit.date == today, Permit.status != P_CANCEL)).one()
        return dict(total=cnt(), draft=cnt(Permit.status == P_DRAFT), pending=cnt(Permit.status == P_PENDING),
                    approved=cnt(Permit.status.in_((P_APPROVED, P_PARTIAL, P_DONE))),
                    today_boxes=r2(tb[0]), today_meters=r2(tb[1]))


# ====================================================================== إذن المخزن + إذن التسليم
def permit_remaining(permit_id):
    p = get_permit(permit_id)
    out = []
    for l in p.lines:
        rb = r2(l.boxes - l.delivered_boxes); rq = r2(l.qty - l.delivered_qty)
        out.append(dict(id=l.id, item_id=l.item_id, code=l.code, description=l.description, size=l.size, sorting=l.sorting, color=l.color,
                        tone=l.tone, m_per_box=l.m_per_box, boxes=l.boxes, qty=l.qty, rem_boxes=max(rb, 0),
                        rem_qty=max(rq, 0), unit_price=l.unit_price))
    return p, out


def create_delivery(permit_id, boxes: dict, user_name="", car="", driver="", driver_phone="", notes="",
                    date=None, tones: dict | None = None, cp_number=None, trailer="", rep="", country=""):
    """boxes: {permit_line_id: عدد الكراتين المصروفة} — المخزن: إذن صرف مخازن إنتاج تام (CP) ويخصم من المخزون.
    الإذن بيروح للمبيعات (D_ISSUED) تطلّع إذن التسليم والفاتورة."""
    tones = tones or {}
    with db.session() as s:
        p = s.scalar(select(Permit).options(selectinload(Permit.lines)).where(Permit.id == permit_id))
        if p.status not in (P_APPROVED, P_PARTIAL): raise ValueError(f"التصريح حالته «{p.status}» — لازم يكون معتمد من الحسابات")
        d = Delivery(number=_counter(s, "de_next", _pref(s, "de_prefix", "De-"), Delivery),
                     cp_number=cp_number or _counter(s, "cp_next", _pref(s, "cp_prefix", "CP-"), Delivery),
                     permit_id=p.id, customer_id=p.customer_id, warehouse_id=default_warehouse_id(s),
                     date=date or dt.date.today(), car=car, driver=driver, driver_phone=driver_phone, notes=notes,
                     trailer=trailer, rep=rep, country=country, created_by=user_name, status=D_ISSUED)
        calc = []; tb = tq = 0; i = 0
        for l in p.lines:
            b = _f(boxes.get(l.id))
            if b <= 0: continue
            rem = r2(l.boxes - l.delivered_boxes)
            if b > rem + 1e-6: raise ValueError(f"الصنف {l.code}: المطلوب {b:g} كرتونة والباقي في التصريح {rem:g} بس")
            q = l.qty - l.delivered_qty if abs(b - rem) < 1e-6 else m2(b, l.m_per_box)
            q = r2(q); i += 1
            c = calc_line(q, l.unit_price, l.discount_pct, l.vat_rate); calc.append(c)
            d.lines.append(DeliveryLine(line_no=i, permit_line_id=l.id, item_id=l.item_id, code=l.code,
                                        description=l.description, size=l.size, sorting=l.sorting, color=l.color,
                                        tone=_t(tones.get(l.id)) or l.tone, m_per_box=l.m_per_box, boxes=b, qty=q,
                                        unit_price=l.unit_price, discount_pct=l.discount_pct, net=c["net"],
                                        vat_rate=l.vat_rate, vat=c["vat"], total=c["total"]))
            l.delivered_boxes = r2(l.delivered_boxes + b); l.delivered_qty = r2(l.delivered_qty + q)
            tb += b; tq += q
        if not d.lines: raise ValueError("مفيش كميات للصرف")
        t = calc_totals(calc)
        d.subtotal, d.discount, d.vat, d.total = t["subtotal"], t["discount"], t["vat"], t["total"]
        d.boxes, d.meters = r2(tb), r2(tq)
        s.add(d); s.flush()
        for dl in d.lines:
            if dl.item_id:
                s.add(StockMove(date=d.date, item_id=dl.item_id, warehouse_id=d.warehouse_id, qty=-dl.qty, boxes=-dl.boxes,
                                kind="صرف تسليم", notes=f"{d.cp_number} / {d.number} / {p.number}", created_by=user_name))
        done = all(l.delivered_boxes >= l.boxes - 1e-6 for l in p.lines)
        p.status = P_DONE if done else P_PARTIAL
        s.commit()
        return d.id


def _cps_counter(s):
    st = s.get(Setting, "cps_next") or Setting(key="cps_next", value="1")
    n = int(st.value or 1)
    while s.scalar(select(func.count(Delivery.id)).where(Delivery.cp_number == f"CPS-{n}")): n += 1
    st.value = str(n + 1); s.merge(st)
    return f"CPS-{n}"


def create_cps(permit_ids: list, user_name="", car="", trailer="", driver="", driver_phone="", rep="", country="", notes=""):
    """التصدير: إذن مخزن تصدير موحد (CPS) لكذا تصريح — كل تصريح بيتصرف بالكامل في إذن تسليم خاص بيه، وكلهم تحت نفس رقم CPS"""
    if not permit_ids: raise ValueError("اختار تصريح تصدير واحد على الأقل")
    with db.session() as s:
        ps = list(s.scalars(select(Permit).where(Permit.id.in_(permit_ids))))
        bad = [p.number for p in ps if p.channel != "export" or p.status not in (P_APPROVED, P_PARTIAL)]
        if bad: raise ValueError("التصاريح دي مش تصدير معتمد جاهز للصرف: " + "، ".join(bad))
        cps = _cps_counter(s); s.commit()
    dids = []
    for pid in permit_ids:
        _, rem = permit_remaining(pid)
        dids.append(create_delivery(pid, {l["id"]: l["rem_boxes"] for l in rem}, user_name, car, driver, driver_phone, notes,
                                    cp_number=cps, trailer=trailer, rep=rep, country=country))
    return cps, dids


def cps_list(d1=None, d2=None, q="", status=""):
    """إذون مخزن التصدير مجمّعة بالـ CPS"""
    rows = deliveries_list(d1, d2, "", q, channel="export")
    groups = {}
    for r in rows:
        if r["status"] == D_CANCEL: continue
        g = groups.setdefault(r["cp_number"], dict(id=r["cp_number"], cps=r["cp_number"], date=r["date"], permits=[], deliveries=[], customers=[],
                                                    country=r.get("country", ""), car=r["car"], trailer=r.get("trailer", ""), driver=r["driver"],
                                                    rep=r.get("rep", ""), boxes=0, meters=0, total=0, statuses=set(), exit_at=r["exit_at"],
                                                    delivery_ids=[], invoices=[]))
        g["permits"].append(r["permit"]); g["deliveries"].append(r["number"]); g["delivery_ids"].append(r["id"])
        if r["customer"] not in g["customers"]: g["customers"].append(r["customer"])
        g["boxes"] += r["boxes"]; g["meters"] += r["meters"]; g["total"] += r["total"]; g["statuses"].add(r["status"])
        if r["invoice"]: g["invoices"].append(r["invoice"])
    out = []
    for g in groups.values():
        st = g["statuses"]
        g["status"] = (D_ISSUED if D_ISSUED in st else D_WAIT if D_WAIT in st else (D_INVOICED if st == {D_INVOICED} else D_OUT))
        g["permits_txt"] = " / ".join(g["permits"]); g["customers_txt"] = " / ".join(g["customers"])
        g["boxes"] = r2(g["boxes"]); g["meters"] = r2(g["meters"]); g["total"] = r2(g["total"])
        if not status or g["status"] == status: out.append(g)
    return out


def export_issue_invoices(delivery_ids, user_name=""):
    """التصدير: موظف التصدير بيطلّع إذن التسليم + الفاتورة بعد إذن المخزن (CPS) — زي المبيعات"""
    return sales_issue(delivery_ids, user_name)


def get_delivery(delivery_id):
    with db.session() as s:
        return s.scalar(select(Delivery).options(selectinload(Delivery.lines), selectinload(Delivery.customer),
                                                 selectinload(Delivery.permit), selectinload(Delivery.invoice))
                        .where(Delivery.id == delivery_id))


def cancel_delivery(delivery_id, user_name=""):
    with db.session() as s:
        d = s.scalar(select(Delivery).options(selectinload(Delivery.lines)).where(Delivery.id == delivery_id))
        if d.status not in (D_ISSUED, D_WAIT): raise ValueError(f"الإذن حالته «{d.status}» — الإلغاء قبل خروج العربية بس")
        if d.invoice_id:                       # الفاتورة لسه مسودة (مخرجتش) — بتتلغي مع الإذن
            inv = s.get(Invoice, d.invoice_id)
            if inv and inv.status == "مسودة": inv.status = "ملغاة"
        p = s.scalar(select(Permit).options(selectinload(Permit.lines)).where(Permit.id == d.permit_id))
        pl = {l.id: l for l in p.lines}
        for dl in d.lines:
            l = pl.get(dl.permit_line_id)
            if l: l.delivered_boxes = r2(l.delivered_boxes - dl.boxes); l.delivered_qty = r2(l.delivered_qty - dl.qty)
            if dl.item_id:
                s.add(StockMove(date=dt.date.today(), item_id=dl.item_id, warehouse_id=d.warehouse_id, qty=dl.qty,
                                boxes=dl.boxes, kind="إلغاء صرف", notes=f"{d.cp_number} / {d.number}", created_by=user_name))
        d.status = D_CANCEL
        any_left = any(l.delivered_boxes > 1e-6 for l in p.lines)
        p.status = P_PARTIAL if any_left else P_APPROVED
        s.commit()


def _delivery_row(d):
    c = d.customer
    return dict(id=d.id, number=d.number, cp_number=d.cp_number, permit=d.permit.number if d.permit else "",
                channel=d.permit.channel if d.permit else "local", channel_name=CHANNELS.get(d.permit.channel if d.permit else "local", ""),
                permit_id=d.permit_id, date=d.date, customer=c.name if c else "", governorate=c.governorate if c else "",
                tax_id=c.tax_id if c else "", status=d.status, boxes=d.boxes, meters=d.meters,
                before_tax=r2(d.subtotal - d.discount), vat=d.vat, total=d.total, car=d.car, driver=d.driver,
                created_by=d.created_by, created_at=d.created_at, exit_by=d.exit_by, exit_at=d.exit_at,
                reviewed_by=d.reviewed_by, reviewed_at=d.reviewed_at, review_notes=getattr(d, "review_notes", "") or "",
                invoice=d.invoice.number if d.invoice else "", invoice_id=d.invoice_id,
                trailer=d.trailer, rep=d.rep, country=d.country, driver_phone=d.driver_phone,
                currency=(d.permit.currency if d.permit else "EGP") or "EGP", rate=(d.permit.rate if d.permit else 1) or 1)


def deliveries_list(d1=None, d2=None, status="", q="", statuses=None, channel="local"):
    with db.session() as s:
        st = (select(Delivery).options(selectinload(Delivery.customer), selectinload(Delivery.permit),
                                       selectinload(Delivery.invoice))
              .join(Customer, Delivery.customer_id == Customer.id).join(Permit, Delivery.permit_id == Permit.id))
        if channel: st = st.where(Permit.channel == channel)
        if d1: st = st.where(Delivery.date >= d1)
        if d2: st = st.where(Delivery.date <= d2)
        if status: st = st.where(Delivery.status == status)
        if statuses: st = st.where(Delivery.status.in_(statuses))
        if q:
            like = f"%{q.strip()}%"
            st = st.where(or_(Delivery.number.like(like), Delivery.cp_number.like(like), Permit.number.like(like),
                              Customer.name.like(like), Delivery.car.like(like), Delivery.driver.like(like)))
        return [_delivery_row(d) for d in s.scalars(st.order_by(Delivery.id.desc()))]


def delivery_stats(d1=None, d2=None, channel="local"):
    with db.session() as s:
        st = select(Delivery.status, func.count(Delivery.id)).join(Permit, Delivery.permit_id == Permit.id) \
            .where(Delivery.status != D_CANCEL)
        if channel: st = st.where(Permit.channel == channel)
        if d1: st = st.where(Delivery.date >= d1)
        if d2: st = st.where(Delivery.date <= d2)
        c = dict(s.execute(st.group_by(Delivery.status)).all())
    return dict(total=sum(c.values()), wait=c.get(D_WAIT, 0), out=c.get(D_OUT, 0), approved=c.get(D_APPROVED, 0),
                invoiced=c.get(D_INVOICED, 0), issued=c.get(D_ISSUED, 0), fix=c.get(D_FIX, 0))


# ---------------------------------------------------------------- بوابة الأمن
def gate_exit(ids, user_name=""):
    """الأمن: المطابقة وخروج العربية. المحلي/النقدي → المراجعة في المالية. التصدير → بيخلص على طول (مبيروحش مراجعة)."""
    n = 0
    with db.session() as s:
        for d in s.scalars(select(Delivery).options(selectinload(Delivery.permit)).where(Delivery.id.in_(ids))):
            if d.status == D_WAIT:
                d.exit_by = user_name; d.exit_at = dt.datetime.now(); n += 1
                if d.permit and d.permit.channel == "export": _finish(s, d, user_name)
                else: d.status = D_OUT
        s.commit()
    return n


def _finish(s, d, user_name=""):
    """الإذن خلص: الفاتورة بتبقى نهائية وجاهزة للإرسال للضرائب"""
    d.status = D_INVOICED
    if d.invoice_id:
        inv = s.get(Invoice, d.invoice_id)
        if inv and inv.status == "مسودة":
            inv.status = "نهائية"
            inv.date = dt.date.today()      # الفواتير بتتعمل ورديات وبتتراجع تاني يوم: التاريخ الرسمي = يوم المراجعة (وبيتبعت للضرائب في نفس اليوم)


# ---------------------------------------------------------------- المراجعة
def review_approve(ids, user_name="", notes=""):
    """المراجعة بتعتمد الإذن بس (معتمد للفوترة) — الفاتورة النهائية بقت خطوة منفصلة بعد المراجعة."""
    n = 0
    with db.session() as s:
        for d in s.scalars(select(Delivery).where(Delivery.id.in_(ids))):
            if d.status == D_OUT:
                d.reviewed_by = user_name; d.reviewed_at = dt.datetime.now()
                if notes: d.review_notes = notes
                d.status = D_APPROVED          # معتمد للفوترة — مستني الفاتورة النهائية (خطوة 7)
                n += 1
        s.commit()
    return n


def review_return(ids, reason, user_name=""):
    """المراجعة لقت الورق مش مطابق: الإذن والفاتورة يرجعوا للمبيعات تتعدّل"""
    if not (reason or "").strip(): raise ValueError("اكتب سبب الرجوع (إيه اللي مش مطابق)")
    n = 0
    with db.session() as s:
        for d in s.scalars(select(Delivery).where(Delivery.id.in_(ids))):
            if d.status == D_OUT:
                d.status = D_FIX; d.review_notes = reason.strip(); d.reviewed_by = user_name; d.reviewed_at = dt.datetime.now(); n += 1
        s.commit()
    return n


def review_undo(ids):
    n = 0
    with db.session() as s:
        for d in s.scalars(select(Delivery).where(Delivery.id.in_(ids))):
            if d.status == D_APPROVED:
                d.status = D_OUT; d.reviewed_by = ""; d.reviewed_at = None; n += 1
        s.commit()
    return n


# ---------------------------------------------------------------- المبيعات: إذن التسليم + الفاتورة
def sales_issue(ids, user_name=""):
    """بعد إذن صرف المخزن: المبيعات بتطلّع إذن التسليم والفاتورة (مسودة لحد المراجعة) — والإذن يروح للأمن.
    ولو الإذن راجع من المراجعة للتعديل: بيرجع للمراجعة تاني. بيرجّع أرقام الفواتير."""
    out = []
    with db.session() as s:
        for d in s.scalars(select(Delivery).options(selectinload(Delivery.lines), selectinload(Delivery.permit))
                           .where(Delivery.id.in_(ids)).order_by(Delivery.id)):
            if d.status == D_ISSUED:
                if not d.invoice_id: out.append(_make_invoice(s, d, user_name, "مسودة"))
                d.status = D_OUT if d.exit_at else D_WAIT       # فاتورة جديدة بدل ملغاة بعد الخروج ← على المراجعة على طول
            elif d.status == D_FIX:
                d.status = D_OUT; out.append(s.get(Invoice, d.invoice_id).number if d.invoice_id else "")
        s.commit()
    return out


def _make_invoice(s, d, user_name, status="نهائية"):
    p = d.permit
    if p and p.channel == "export":
        c = s.get(Setting, "exinv_next") or Setting(key="exinv_next", value="1"); n = int(c.value or 1)
        pre = _pref(s, "exinv_prefix", "E-")
        while s.scalar(select(func.count(Invoice.id)).where(Invoice.number == f"{pre}{n}")): n += 1
        number = f"{pre}{n}"; c.value = str(n + 1); s.merge(c)
    elif p and p.channel == "cash":
        number, n, cnt = next_number(s, "cashinv_prefix", "cashinv_next", "N-"); cnt.value = str(n + 1)
    else:
        number, n, cnt = next_number(s); cnt.value = str(n + 1)
    inv = Invoice(number=number, date=dt.date.today(), customer_id=d.customer_id, warehouse_id=d.warehouse_id,
                  payment=p.payment if p else "آجل", status=status, created_by=user_name,
                  notes=f"إذن تسليم {d.number} / إذن مخزن {d.cp_number} / تصريح {p.number if p else ''}",
                  delivery_id=d.id, channel=p.channel if p else "local",
                  currency=(p.currency if p else "EGP") or "EGP", rate=(p.rate if p else 1) or 1,
                  subtotal=d.subtotal, discount=d.discount, vat=d.vat, total=d.total)
    for l in d.lines:
        inv.lines.append(InvoiceLine(line_no=l.line_no, item_id=l.item_id, code=l.code,
                                     gs1=(s.get(Item, l.item_id).gs1 if l.item_id else ""),
                                     description=l.description, size=l.size, sorting=l.sorting, color=l.color,
                                     tone=l.tone, boxes=l.boxes, qty=l.qty, unit_price=l.unit_price,
                                     discount_pct=l.discount_pct, net=l.net, vat_rate=l.vat_rate, vat=l.vat,
                                     total=l.total))
    s.add(inv); s.flush(); d.invoice_id = inv.id
    return number


# ---------------------------------------------------------------- إصدار الفواتير (الطريقة القديمة — للإذون المعتمدة من غير فاتورة)
def issue_invoices(ids=None, user_name=""):
    """الخطوة الأخيرة (7): إصدار الفاتورة النهائية للإذون المعتمدة من المراجعة (D_APPROVED).
    لو عليها فاتورة مسودة أصلًا → تبقى نهائية وجاهزة للضرائب؛ لو من غير فاتورة (إذن قديم) → فاتورة جديدة نهائية.
    بترجّع أرقام الفواتير."""
    out = []
    with db.session() as s:
        st = select(Delivery).options(selectinload(Delivery.lines), selectinload(Delivery.permit)).where(Delivery.status == D_APPROVED)
        if ids is not None: st = st.where(Delivery.id.in_(ids))
        for d in s.scalars(st.order_by(Delivery.id)):
            if d.invoice_id:
                _finish(s, d, user_name)                 # الفاتورة المسودة تبقى نهائية بتاريخ اليوم
                inv = s.get(Invoice, d.invoice_id)
                out.append(inv.number if inv else "")
            else:
                out.append(_make_invoice(s, d, user_name, "نهائية")); d.status = D_INVOICED
        s.commit()
    return out


# ====================================================================== استعلام منصرف الأصناف
def items_inquiry(item_q="", d1=None, d2=None, q="", sorting="", status="", channel="local"):
    with db.session() as s:
        st = (select(DeliveryLine, Delivery, Customer.name, Permit.number)
              .join(Delivery, DeliveryLine.delivery_id == Delivery.id)
              .join(Customer, Delivery.customer_id == Customer.id).join(Permit, Delivery.permit_id == Permit.id)
              .where(Delivery.status != D_CANCEL, Permit.channel == channel))
        if item_q:
            like = f"%{item_q.strip()}%"
            st = st.where(or_(DeliveryLine.code.like(like), DeliveryLine.description.like(like)))
        if d1: st = st.where(Delivery.date >= d1)
        if d2: st = st.where(Delivery.date <= d2)
        if sorting: st = st.where(DeliveryLine.sorting == sorting)
        if status: st = st.where(Delivery.status == status)
        if q:
            like = f"%{q.strip()}%"
            st = st.where(or_(Customer.name.like(like), Delivery.number.like(like), Delivery.car.like(like),
                              Delivery.cp_number.like(like), Permit.number.like(like)))
        rows = []
        for l, d, cname, pnum in s.execute(st.order_by(Delivery.id.desc(), DeliveryLine.line_no)):
            rows.append(dict(de=d.number, cp=d.cp_number, pe=pnum, customer=cname, code=l.code, name=l.description,
                             size=l.size, sorting=l.sorting, color=l.color, tone=l.tone, m_per_box=l.m_per_box,
                             boxes=l.boxes, qty=l.qty, status=d.status, date=d.date, did=d.id,
                             car=d.car, driver=d.driver, driver_phone=d.driver_phone,
                             at=d.exit_at or d.created_at, by=d.exit_by or d.created_by))
    stats = dict(meters=r2(sum(r["qty"] for r in rows)), boxes=r2(sum(r["boxes"] for r in rows)),
                 deliveries=len({r["de"] for r in rows}), customers=len({r["customer"] for r in rows}), lines=len(rows))
    return rows, stats


# ====================================================================== الأصناف: كروت وتعديل الأسعار
def item_stats():
    with db.session() as s:
        cnt = lambda *w: s.scalar(select(func.count(Item.id)).where(*w)) or 0
        kinds = dict(s.execute(select(Item.kind, func.count(Item.id)).group_by(Item.kind)).all())
    total = cnt(); active = cnt(Item.active == True)  # noqa
    pick = lambda *keys: sum(v for k, v in kinds.items() if k and any(x in k for x in keys))
    return dict(total=total, active=active, disabled=total - active, floors=pick("أرض", "ارض"),
                walls=pick("حوائط", "حائط"), decor=pick("ديكور"))


def item_filter_values():
    with db.session() as s:
        col = lambda c: [v for v in s.scalars(select(c).distinct().order_by(c)) if v]
        return dict(kinds=col(Item.kind), sizes=col(Item.size), sortings=col(Item.sorting), colors=col(Item.color),
                    specs=col(Item.pricing_spec))


def _item_query(kind="", size="", sorting="", q="", color="", spec="", active_only=True):
    st = select(Item)
    if active_only: st = st.where(Item.active == True)  # noqa
    if kind: st = st.where(Item.kind == kind)
    if size: st = st.where(Item.size == size)
    if sorting: st = st.where(Item.sorting == sorting)
    if color: st = st.where(Item.color == color)
    if spec: st = st.where(Item.pricing_spec == spec)
    if q:
        like = f"%{q.strip()}%"
        # بحث بالكود/الاسم/GS1/اللون/مواصفات التسعير + سعر المتر لو كتبت رقم
        conds = [Item.code.like(like), Item.name.like(like), Item.gs1.like(like), Item.color.like(like), Item.pricing_spec.like(like)]
        qq = q.strip().replace(",", "")
        try:
            pv = float(qq)
            conds.append(Item.price == pv); conds.append(Item.meters_per_box == pv)   # بحث بسعر المتر أو متر الكرتونة
        except ValueError:
            pass
        st = st.where(or_(*conds))
    return st


METHODS = {"inc": "زيادة مبلغ", "dec": "تخفيض مبلغ", "inc_pct": "زيادة نسبة %", "dec_pct": "تخفيض نسبة %", "set": "سعر جديد مباشر"}


def new_price(old, method, value):
    v = _f(value)
    if method == "inc": return r2(old + v)
    if method == "dec": return r2(max(old - v, 0))
    if method == "inc_pct": return r2(old * (1 + v / 100))
    if method == "dec_pct": return r2(max(old * (1 - v / 100), 0))
    if method == "set": return r2(v)
    raise ValueError("طريقة التعديل مش معروفة")


def pricing_rows(kind="", size="", sorting="", q="", color="", spec="", limit=None):
    """أصناف الفلتر بأسعارها الحالية (للعرض الحي في صفحة تعديل الأسعار قبل المعاينة)."""
    with db.session() as s:
        st = _item_query(kind, size, sorting, q, color, spec).order_by(Item.code)
        items = s.scalars(st.limit(limit) if limit else st).all()
        return [dict(id=i.id, code=i.code, name=i.name, kind=i.kind, size=i.size, sorting=i.sorting,
                     pricing_spec=i.pricing_spec, old=r2(i.price), new=r2(i.price), diff=0.0) for i in items]


def set_item_price(item_id, new_price, user_name=""):
    """تعديل سعر صنف واحد مباشرة من شاشة العرض (بيتسجل في سجل الأسعار)."""
    batch = dt.datetime.now().strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:4]
    np = r2(new_price)
    with db.session() as s:
        it = s.get(Item, item_id)
        if not it: return False
        old = r2(it.price or 0)
        if abs(old - np) < 0.005: return False
        s.add(PriceLog(batch=batch, item_id=it.id, code=it.code, name=it.name, old_price=old,
                       new_price=np, method="تعديل مباشر", user=user_name))
        it.price = np; s.commit(); return True


def price_preview(method, value, kind="", size="", sorting="", q="", color="", spec="", limit=None):
    if method not in METHODS: raise ValueError("اختار طريقة التعديل")
    if _f(value) <= 0 and method != "set": raise ValueError("اكتب قيمة التعديل")
    with db.session() as s:
        st = _item_query(kind, size, sorting, q, color, spec).order_by(Item.code)
        items = s.scalars(st.limit(limit) if limit else st).all()
    return [dict(id=i.id, code=i.code, name=i.name, kind=i.kind, size=i.size, sorting=i.sorting, old=r2(i.price),
                 new=new_price(i.price or 0, method, value)) for i in items]


def price_apply(rows, method, value, user_name=""):
    batch = dt.datetime.now().strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:4]
    label = f"{METHODS.get(method, method)} {value}"
    n = 0
    with db.session() as s:
        for r in rows:
            it = s.get(Item, r["id"])
            if not it or r2(it.price) == r2(r["new"]): continue
            s.add(PriceLog(batch=batch, item_id=it.id, code=it.code, name=it.name, old_price=r2(it.price),
                           new_price=r2(r["new"]), method=label, user=user_name))
            it.price = r2(r["new"]); n += 1
        s.commit()
    return n, batch


def price_log(q="", d1=None, d2=None, limit=3000):
    with db.session() as s:
        st = select(PriceLog)
        if q:
            like = f"%{q.strip()}%"
            st = st.where(or_(PriceLog.code.like(like), PriceLog.name.like(like), PriceLog.user.like(like)))
        if d1: st = st.where(PriceLog.at >= dt.datetime.combine(d1, dt.time.min))
        if d2: st = st.where(PriceLog.at <= dt.datetime.combine(d2, dt.time.max))
        return [dict(at=l.at, code=l.code, name=l.name, old=l.old_price, new=l.new_price, diff=r2(l.new_price - l.old_price),
                     method=l.method, user=l.user, batch=l.batch)
                for l in s.scalars(st.order_by(PriceLog.id.desc()).limit(limit))]


def price_log_count():
    with db.session() as s:
        return s.scalar(select(func.count(PriceLog.id))) or 0


PRICE_IMPORT_COLS = {"code": ("كود الصنف", "كود", "الكود", "code"), "price": ("السعر الجديد", "السعر", "price", "new_price")}


def import_prices(path, apply=True, user_name=""):
    """استيراد أسعار من ملف (كود الصنف + السعر الجديد). بيطابق بالكود، وكل تغيير بيتسجّل في السجل.
    apply=False = معاينة بس. بيرجّع dict فيه الصفوف والإحصائيات."""
    rows = _rows(path, expected=("كود الصنف", "السعر الجديد"))
    if not rows: raise ValueError("الملف فاضي أو مفيش عمود «كود الصنف» و«السعر الجديد»")

    def pick(r, keys):
        for k in keys:
            for col in r:
                if str(col).strip() == k: return r[col]
        return None

    changed, same, missing, preview = 0, 0, [], []
    with db.session() as s:
        for r in rows:
            code = _t(pick(r, PRICE_IMPORT_COLS["code"]))
            if not code: continue
            price = pick(r, PRICE_IMPORT_COLS["price"])
            if price in (None, ""): continue
            new = r2(_f(price))
            it = s.scalar(select(Item).where(or_(Item.code == code, Item.gs1 == code)))
            if not it: missing.append(code); continue
            old = r2(it.price or 0)
            if old == new: same += 1; continue
            preview.append(dict(id=it.id, code=it.code, name=it.name, old=old, new=new))
        if apply and preview:
            batch = dt.datetime.now().strftime("%Y%m%d%H%M%S") + "-" + uuid.uuid4().hex[:4]
            for r in preview:
                it = s.get(Item, r["id"])
                if not it: continue
                s.add(PriceLog(batch=batch, item_id=it.id, code=it.code, name=it.name, old_price=r2(it.price),
                               new_price=r2(r["new"]), method="استيراد من Excel", user=user_name))
                it.price = r2(r["new"]); changed += 1
            s.commit()
    return dict(changed=changed if apply else len(preview), same=same, missing=missing, preview=preview, applied=apply)


# ====================================================================== أرشيف النظام القديم
ARCHIVE_COLS = {
    "number": ["رقم الإذن", "رقم الاذن", "الإذن", "الاذن", "إذن التسليم", "رقم إذن التسليم"],
    "ref": ["CPF", "التصريح", "رقم التصريح", "المرجع"],
    "customer": ["العميل", "اسم العميل"],
    "governorate": ["المحافظة"],
    "date": ["التاريخ", "تاريخ التسليم"],
    "boxes": ["الكراتين", "كراتين", "عدد الكراتين"],
    "meters": ["الأمتار", "الامتار", "م2", "متر"],
    "before_tax": ["قبل الضريبة", "القيمة قبل الضريبة"],
    "total": ["الإجمالي", "الاجمالي", "القيمة الإجمالية", "الإجمالي شامل الضريبة", "بعد الضريبة"],
    "exit_status": ["حالة الخروج", "الحالة"],
    "responsible": ["المسؤول", "المسئول"],
}


def archive_template():
    return [[v[0] for v in ARCHIVE_COLS.values()]]


def import_archive(path, replace=False):
    rows = _rows(path)
    if not rows: raise ValueError("الملف فاضي")
    head = [_t(h) for h in rows[0]]
    idx = {}
    for key, names in ARCHIVE_COLS.items():
        for n in names:
            if n in head: idx[key] = head.index(n); break
    if "number" not in idx and "customer" not in idx:
        raise ValueError("مش لاقي عمود «رقم الإذن» أو «العميل» في أول صف")
    g = lambda r, k: r[idx[k]] if k in idx and idx[k] < len(r) else None
    n = 0
    with db.session() as s:
        if replace: s.query(ArchiveDelivery).delete()
        for r in rows[1:]:
            if not any(v not in (None, "") for v in r): continue
            s.add(ArchiveDelivery(number=_t(g(r, "number")), ref=_t(g(r, "ref")), customer=_t(g(r, "customer")),
                                  governorate=_t(g(r, "governorate")), date=_date(g(r, "date")),
                                  boxes=_f(g(r, "boxes")), meters=_f(g(r, "meters")), before_tax=_f(g(r, "before_tax")),
                                  total=_f(g(r, "total")), exit_status=_t(g(r, "exit_status")),
                                  responsible=_t(g(r, "responsible"))))
            n += 1
        s.commit()
    return n


def archive_list(q="", d1=None, d2=None, customer="", governorate="", limit=2000):
    with db.session() as s:
        st = select(ArchiveDelivery)
        if q:
            like = f"%{q.strip()}%"
            st = st.where(or_(ArchiveDelivery.number.like(like), ArchiveDelivery.ref.like(like),
                              ArchiveDelivery.customer.like(like)))
        if d1: st = st.where(ArchiveDelivery.date >= d1)
        if d2: st = st.where(ArchiveDelivery.date <= d2)
        if customer: st = st.where(ArchiveDelivery.customer == customer)
        if governorate: st = st.where(ArchiveDelivery.governorate == governorate)
        sq = st.subquery()
        agg = s.execute(select(func.count(sq.c.id), func.coalesce(func.sum(sq.c.boxes), 0),
                               func.coalesce(func.sum(sq.c.meters), 0), func.coalesce(func.sum(sq.c.total), 0))).one()
        out_cnt = s.scalar(select(func.count()).select_from(st.where(ArchiveDelivery.exit_status.like("%خرج%")).subquery())) or 0
        rows = [dict(number=a.number, ref=a.ref, customer=a.customer, governorate=a.governorate, date=a.date,
                     boxes=a.boxes, meters=a.meters, before_tax=a.before_tax, total=a.total, exit_status=a.exit_status,
                     responsible=a.responsible)
                for a in s.scalars(st.order_by(ArchiveDelivery.date.desc(), ArchiveDelivery.id.desc()).limit(limit))]
    return rows, dict(count=agg[0], boxes=r2(agg[1]), meters=r2(agg[2]), total=r2(agg[3]), out=out_cnt)


def archive_filter_values():
    with db.session() as s:
        col = lambda c: [v for v in s.scalars(select(c).distinct().order_by(c)) if v]
        return dict(customers=col(ArchiveDelivery.customer), governorates=col(ArchiveDelivery.governorate))



# ====================================================================== مكتب الأمن: بيان المنصرف اليومي
SORT_COLS = ["أول", "ثاني", "تجاري", "رابع"]


def _sort_key(sorting: str) -> str:
    from .services import canon_sorting
    k = canon_sorting(sorting)
    return k if k in SORT_COLS else "أول"


def daily_dispatch(day=None, channel=None):
    """بيان المنصرف اليومي (اللي خرج من البوابة في اليوم ده) مجمّع بالمقاس والسعة (متر الكرتونة) × الفرز بالمتر"""
    day = day or dt.date.today()
    start = dt.datetime.combine(day, dt.time()); end = start + dt.timedelta(days=1)
    with db.session() as s:
        st = (select(DeliveryLine, Delivery).join(Delivery, DeliveryLine.delivery_id == Delivery.id).join(Permit, Delivery.permit_id == Permit.id)
              .where(Delivery.exit_at >= start, Delivery.exit_at < end, Delivery.status != D_CANCEL))
        if channel: st = st.where(Permit.channel == channel)
        groups, cars = {}, set()
        for l, d in s.execute(st):
            k = (l.size or "—", round(l.m_per_box or 0, 3))
            g = groups.setdefault(k, dict(size=k[0], mpb=k[1], boxes=0, **{c: 0.0 for c in SORT_COLS}))
            g[_sort_key(l.sorting)] += l.qty or 0; g["boxes"] += l.boxes or 0; cars.add(d.id)
    rows = []
    for g in sorted(groups.values(), key=lambda x: (x["size"], x["mpb"])):
        g["total"] = r2(sum(g[c] for c in SORT_COLS))
        for c in SORT_COLS: g[c] = r2(g[c])
        g["boxes"] = r2(g["boxes"]); rows.append(g)
    tot = dict(size="الإجمالي", mpb="", boxes=r2(sum(r["boxes"] for r in rows)), total=r2(sum(r["total"] for r in rows)),
               **{c: r2(sum(r[c] for r in rows)) for c in SORT_COLS})
    return dict(day=day, rows=rows, total=tot, deliveries=len(cars))


# ====================================================================== واتساب للعميل عند الخروج
def whatsapp_link(delivery_id) -> tuple[str, str]:
    """(رابط wa.me, رقم العميل) — الرقم من بيانات العميل. لو مفيش رقم بيرجّع ("", "")"""
    import urllib.parse, re
    d = get_delivery(delivery_id)
    c = d.customer; phone = re.sub(r"\D", "", (c.phone if c else "") or "")
    if not phone: return "", ""
    if phone.startswith("00"): phone = phone[2:]
    elif phone.startswith("01") and len(phone) == 11: phone = "2" + phone          # مصر: 01xxxxxxxxx → 201xxxxxxxxx
    msg = (f"السلام عليكم {c.name}\n"
           f"شحنتكم خرجت من مصنع سيراميكا فينيسيا ✅\n"
           f"إذن التسليم: {d.number}  —  إذن المخزن: {d.cp_number}\n"
           f"الكمية: {d.boxes:,.0f} كرتونة / {d.meters:,.2f} م2\n"
           f"العربية: {d.car or '-'}  —  السائق: {d.driver or '-'}" + (f" ({d.driver_phone})" if d.driver_phone else "") + "\n"
           f"وقت الخروج: {(d.exit_at or dt.datetime.now()):%Y-%m-%d %H:%M}\n"
           f"شكرًا لتعاملكم معنا")
    return "https://wa.me/" + phone + "?text=" + urllib.parse.quote(msg), phone


# ====================================================================== التنبيهات (الجرس + لوحة التحكم)
ALERTS = [
    # key, عنوان, الصفحة اللي تفتح, لون, أيقونة
    ("approve_local", "تصاريح آجل مستنية اعتماد الحسابات", "اعتماد تصاريح البيع المحلي", "#D97706", "approve"),
    ("rejected", "تصاريح اترفضت ومحتاجة تعديل", "تصاريح مبيعات آجل", "#DC2626", "permit"),
    ("ready_issue", "تصاريح معتمدة مستنية صرف من المخزن", "إذون تسليم مبيعات محلي", "#0D9488", "truck"),
    ("sales_issue", "إذون صرف مستنية المبيعات تطلّع إذن التسليم والفاتورة", "إصدار إذن التسليم والفاتورة", "#0F766E", "invoice"),
    ("cash_issue", "إذون صرف نقدي مستنية إذن التسليم والفاتورة", "إصدار إذن التسليم والفاتورة نقدي", "#16A34A", "invoice"),
    ("fix", "فواتير راجعة من المراجعة للتعديل", "إصدار إذن التسليم والفاتورة", "#DC2626", "edit"),
    ("ready_cps", "تصاريح تصدير مستنية إذن CPS", "إذون مخزن التصدير (CPS)", "#2563EB", "globe"),
    ("gate", "عربيات مستنية خروج من البوابة", "اعتماد خروج الشحنات", "#B91C1C", "gate"),
    ("review_local", "إذون آجل خرجت ومستنية مراجعة", "مراجعة إذون تسليم المبيعات آجل", "#7C3AED", "review"),
    ("review_cash", "إذون نقدي خرجت ومستنية مراجعة", "مراجعة وفوترة النقدي", "#16A34A", "review"),
    ("to_invoice", "إذون معتمدة مستنية إصدار فاتورة", "مراجعة إذون تسليم المبيعات آجل", "#3730A3", "invoice"),
    ("export_invoice", "شحنات تصدير مستنية إذن التسليم والفاتورة", "مراجعة وفوترة التصدير", "#1D4ED8", "invoice"),
    ("gs1_missing", "أصناف ناقصة باركود GS1", "دليل أصناف المبيعات (GS1)", "#DC2626", "barcode"),
    ("low_stock", "أصناف رصيدها قل عن حد الطلب", "أرصدة المخزون", "#EA580C", "box"),
    ("checks_due", "شيكات قرّب ميعاد استحقاقها", "الشيكات", "#7C3AED", "wallet"),
    ("eta_late", "فواتير نهائية من أيام فاتت لسه متبعتتش للضرائب", "الفواتير الإلكترونية", "#DC2626", "send"),
    ("review_export", "فواتير تصدير خرجت ومستنية مراجعة المالية", "مراجعة التصدير (المالية)", "#0E7490", "review"),
]


def alert_counts():
    """عدد الشغل المستني في كل مرحلة — بيتحسب بـ count بس (خفيف)"""
    with db.session() as s:
        def pc(channel, *sts):
            return s.scalar(select(func.count(Permit.id)).where(Permit.channel == channel, Permit.status.in_(sts))) or 0

        def dc(channels, *sts):
            return s.scalar(select(func.count(Delivery.id)).join(Permit, Delivery.permit_id == Permit.id)
                            .where(Permit.channel.in_(channels), Delivery.status.in_(sts))) or 0
        return {
            "approve_local": pc("local", P_PENDING),
            "rejected": pc("local", P_REJECTED),
            "ready_issue": pc("local", P_APPROVED, P_PARTIAL) + pc("cash", P_APPROVED, P_PARTIAL),
            "ready_cps": pc("export", P_APPROVED, P_PARTIAL),
            "gate": dc(("local", "cash", "export"), D_WAIT),
            "review_local": dc(("local",), D_OUT),
            "review_cash": dc(("cash",), D_OUT),
            "to_invoice": dc(("local", "cash"), D_APPROVED),
            "sales_issue": dc(("local",), D_ISSUED),
            "cash_issue": dc(("cash",), D_ISSUED),
            "fix": dc(("local", "cash"), D_FIX),
            "export_invoice": dc(("export",), D_ISSUED),
            "gs1_missing": s.scalar(select(func.count(Item.id)).where(Item.active == True,  # noqa
                                    or_(Item.gs1 == "", Item.gs1.is_(None), func.length(Item.gs1) < 8))) or 0,   # فاضي أو أقل من 8 أرقام (زي «1»)
            "low_stock": len(__import__("sales.services", fromlist=["x"]).low_stock()),
            "checks_due": __import__("sales.finance", fromlist=["x"]).checks_due_alert(),
            "eta_late": s.scalar(select(func.count(Invoice.id)).where(Invoice.status == "نهائية", Invoice.date < dt.date.today(),
                                                                   or_(Invoice.eta_status.in_(("", "Error")), Invoice.eta_status.is_(None)))) or 0,
            "review_export": s.scalar(select(func.count(Delivery.id)).join(Permit, Delivery.permit_id == Permit.id)
                                      .where(Permit.channel == "export", Delivery.status == D_INVOICED,
                                             or_(Delivery.reviewed_by == "", Delivery.reviewed_by.is_(None)))) or 0,
        }


def alerts(visible_pages=None):
    """قايمة التنبيهات اللي فيها شغل (count > 0)؛ visible_pages: الصفحات المسموحة للمستخدم"""
    c = alert_counts(); out = []
    for key, title, page, color, ic in ALERTS:
        if visible_pages is not None and page not in visible_pages: continue
        if c.get(key): out.append(dict(key=key, title=title, page=page, color=color, icon=ic, count=c[key]))
    return out


# ====================================================================== مراجعة التصدير اللاحقة (المالية — بعد الخروج ومن غير ما توقف الشحنة)
def _export_done(s, ids):
    q = (select(Delivery).join(Permit, Delivery.permit_id == Permit.id)
         .where(Delivery.id.in_(ids), Permit.channel == "export", Delivery.status == D_INVOICED))
    return list(s.scalars(q))


def export_post_review(ids, user_name="", notes=""):
    """المالية راجعت فاتورة التصدير بعد الخروج: مطابقة ✓"""
    with db.session() as s:
        ds = _export_done(s, ids)
        for d in ds:
            d.reviewed_by = user_name; d.reviewed_at = dt.datetime.now()
            if notes: d.review_notes = notes
        s.commit(); return len(ds)


def export_post_flag(ids, note, user_name=""):
    """فيها ملاحظة (سعر/كمية/وكيل…): بتفضل مفتوحة لحد ما تتحل (إشعار خصم أو تصحيح) وبعدها تتعلّم مطابقة"""
    note = (note or "").strip()
    if not note: raise ValueError("اكتب الملاحظة — إيه اللي مش مطابق")
    with db.session() as s:
        ds = _export_done(s, ids)
        for d in ds:
            d.review_notes = f"⚠ {note} — {user_name} {dt.datetime.now():%Y-%m-%d %H:%M}"[:300]
            d.reviewed_by = ""; d.reviewed_at = None
        s.commit(); return len(ds)


# ====================================================================== بيانات الشحن والجمارك (تصدير)
SHIP_FIELDS = [("container", "الحاوية / Container"), ("port_loading", "ميناء الشحن / Port of Loading"),
               ("port_discharge", "ميناء الوصول / Port of Discharge"), ("net_weight", "الوزن الصافي / N.W"),
               ("gross_weight", "الوزن القائم / G.W"), ("stands", "الستاندات / Stands"), ("pallets", "البالتات / Pallets")]


def shipping(did) -> dict:
    with db.session() as s:
        d = s.get(Delivery, did)
        return {k: (getattr(d, k, "") or "") for k, _ in SHIP_FIELDS} if d else {}


def save_shipping(did, data: dict, user=""):
    with db.session() as s:
        d = s.get(Delivery, did)
        if not d: raise ValueError("الإذن مش موجود")
        if d.status in (D_INVOICED, D_CANCEL): raise ValueError("الشحنة خلصت (تم التصريح) — مينفعش تتعدل بياناتها")
        for k, _ in SHIP_FIELDS:
            if k in data: setattr(d, k, str(data[k] or "").strip())
        s.commit()


def delivery_vs_permit(delivery_id):
    """كشف مقارنة الفروق بين التصريح الأصلي وإذن المخزن الفعلي (المنصرف) — لكل صنف + إجماليات."""
    with db.session() as s:
        d = s.scalar(select(Delivery).options(selectinload(Delivery.lines), selectinload(Delivery.permit).selectinload(Permit.lines)).where(Delivery.id == delivery_id))
        if not d or not d.permit: return None
        p = d.permit
        dl_by_item = {}
        for dl in d.lines:
            key = dl.permit_line_id or ("i", dl.item_id, dl.code)
            dl_by_item[key] = dl
        rows = []; pb = pq = pv = db_ = dq = dv = 0.0
        for pl in p.lines:
            dl = dl_by_item.get(pl.id) or dl_by_item.get(("i", pl.item_id, pl.code))
            d_boxes = (dl.boxes if dl else 0) or 0; d_qty = (dl.qty if dl else 0) or 0; d_val = (dl.total if dl else 0) or 0
            p_boxes = pl.boxes or 0; p_qty = pl.qty or 0; p_val = pl.total or 0
            fb = r2(d_boxes - p_boxes); fq = r2(d_qty - p_qty); fv = r2(d_val - p_val)
            st = "مطابق" if abs(fb) < 1e-6 and abs(fq) < 1e-6 else ("عجز/نقص بالمخزن" if fb < 0 else "زيادة")
            rows.append(dict(code=pl.code, name=pl.description, size=pl.size, sorting=pl.sorting, color=pl.color, tone=pl.tone,
                             p_boxes=r2(p_boxes), p_qty=r2(p_qty), d_boxes=r2(d_boxes), d_qty=r2(d_qty),
                             f_boxes=fb, f_qty=fq, f_value=fv, status=st))
            pb += p_boxes; pq += p_qty; pv += p_val; db_ += d_boxes; dq += d_qty; dv += d_val
        has_diff = any(r["status"] != "مطابق" for r in rows)
        return dict(number=d.number, cp_number=d.cp_number, permit=p.number, rows=rows, has_diff=has_diff,
                    sum=dict(p_boxes=r2(pb), p_qty=r2(pq), p_value=r2(pv), d_boxes=r2(db_), d_qty=r2(dq), d_value=r2(dv),
                             f_boxes=r2(db_ - pb), f_qty=r2(dq - pq), f_value=r2(dv - pv)))
