"""خدمات المخازن الموحّدة — الستة مخازن (إنتاج تام / قطع غيار / كرتون / مهمات تعبئة / مواد خام / زيوت وشحومات).
كل الحركات على StockMove (qty = متر مربع للمنتجات أو كمية عامة، boxes = كراتين/عدد). الرصيد = مجموع الكميات.
الوارد موجب والمنصرف سالب. بيعتمد على نفس جدول الحركات اللي المبيعات بتخصم منه، فمفيش ازدواج."""
import datetime as dt
from sqlalchemy import select, func, or_
from . import db
from .models import StockMove, Item, Warehouse

KIND_LABELS = {"finished": "مخزن الإنتاج التام", "spare": "مخزن قطع الغيار", "carton": "مخزن الكرتون",
               "packaging": "مخزن مهمات التعبئة والتغليف", "raw": "مخزن المواد الخام", "oils": "مخزن الزيوت والشحومات"}
# وحدة العرض الأساسية لكل مخزن (الإنتاج التام بالكراتين + متر، الباقي بالعدد/الكمية)
KIND_UNIT = {"finished": "كرتونة", "spare": "عدد", "carton": "كرتونة", "packaging": "وحدة", "raw": "طن/كجم", "oils": "لتر/عدد"}


def _r2(x): return round(float(x or 0), 2)


def all_warehouses():
    """الستة مخازن مرتّبة [{id,name,kind,sort}]."""
    with db.session() as s:
        return [dict(id=w.id, name=w.name, kind=w.kind or "", sort=w.sort or 0)
                for w in s.scalars(select(Warehouse).order_by(Warehouse.sort, Warehouse.id))]


def wh_by_kind(kind):
    with db.session() as s:
        w = s.scalar(select(Warehouse).where(Warehouse.kind == kind))
        return dict(id=w.id, name=w.name, kind=w.kind or "", sort=w.sort or 0) if w else None


def summary(wid, low_level=10):
    """كروت اللوحة: إجمالي الأصناف المكوّدة / أصناف بها رصيد / إجمالي الكميات / منخفضة / نافدة + وارد ومنصرف اليوم."""
    today = dt.date.today()
    with db.session() as s:
        # أرصدة الأصناف في المخزن
        rows = s.execute(select(StockMove.item_id, func.sum(StockMove.qty), func.sum(StockMove.boxes))
                         .where(StockMove.warehouse_id == wid).group_by(StockMove.item_id)).all()
        n_items = len(rows)
        total_qty = _r2(sum(r[1] or 0 for r in rows)); total_boxes = _r2(sum(r[2] or 0 for r in rows))
        low = sum(1 for r in rows if 0 < (r[2] or r[1] or 0) <= low_level)
        out = sum(1 for r in rows if abs(r[1] or 0) < 0.001 and abs(r[2] or 0) < 0.001)
        tin = s.execute(select(func.coalesce(func.sum(StockMove.boxes), 0)).where(
            StockMove.warehouse_id == wid, StockMove.date == today, or_(StockMove.qty > 0, StockMove.boxes > 0))).scalar()
        tout = s.execute(select(func.coalesce(func.sum(StockMove.boxes), 0)).where(
            StockMove.warehouse_id == wid, StockMove.date == today, or_(StockMove.qty < 0, StockMove.boxes < 0))).scalar()
    return dict(n_items=n_items, total_qty=total_qty, total_boxes=total_boxes, low=low, out=out,
                today_in=_r2(tin), today_out=_r2(abs(tout or 0)))


def moves(wid, direction=None, d1=None, d2=None, q="", limit=1000):
    """حركات المخزن للعرض (إذون إضافة / صرف / سجل تدقيق).
    direction: 'in' وارد موجب / 'out' منصرف سالب / None الكل."""
    with db.session() as s:
        sel = (select(StockMove.id, StockMove.date, StockMove.kind, StockMove.qty, StockMove.boxes,
                      StockMove.notes, StockMove.created_by, StockMove.created_at,
                      Item.code, Item.name, Item.size, StockMove.supplier, StockMove.ref_no, StockMove.unit_cost)
               .join(Item, StockMove.item_id == Item.id)
               .where(StockMove.warehouse_id == wid)
               .order_by(StockMove.date.desc(), StockMove.id.desc()).limit(limit))
        if direction == "in": sel = sel.where(or_(StockMove.qty > 0, StockMove.boxes > 0))
        elif direction == "out": sel = sel.where(or_(StockMove.qty < 0, StockMove.boxes < 0))
        if d1: sel = sel.where(StockMove.date >= d1)
        if d2: sel = sel.where(StockMove.date <= d2)
        if q: sel = sel.where(or_(Item.code.contains(q), Item.name.contains(q), StockMove.notes.contains(q),
                                  StockMove.kind.contains(q), StockMove.supplier.contains(q), StockMove.ref_no.contains(q)))
        out = []
        for r in s.execute(sel):
            boxes = _r2(r[4]); cost = _r2(r[13])
            out.append(dict(id=r[0], date=r[1], kind=r[2], qty=_r2(r[3]), boxes=boxes, notes=r[5] or "",
                            user=r[6] or "", at=r[7], code=r[8], name=r[9], size=r[10] or "",
                            supplier=r[11] or "", ref_no=r[12] or "", unit_cost=cost,
                            value=_r2(abs(boxes or r[3] or 0) * cost),
                            number=(r[12] or f"{'IN' if (r[3] or 0) >= 0 else 'OUT'}-{r[0]}")))
        return out


def balances(wid, q="", status=""):
    """أرصدة وجرد المخزن: [{code,name,size,group,unit,opening,qty,boxes,state}]."""
    with db.session() as s:
        sel = (select(Item.id, Item.code, Item.name, Item.size, Item.kind,
                      func.sum(StockMove.qty), func.sum(StockMove.boxes))
               .join(Item, StockMove.item_id == Item.id)
               .where(StockMove.warehouse_id == wid)
               .group_by(Item.id, Item.code, Item.name, Item.size, Item.kind)
               .order_by(Item.code))
        if q: sel = sel.where(or_(Item.code.contains(q), Item.name.contains(q)))
        rows = []
        for r in s.execute(sel):
            qty = _r2(r[5]); boxes = _r2(r[6])
            st = "نافد" if (abs(qty) < 0.001 and abs(boxes) < 0.001) else ("منخفض" if (boxes or qty) <= 10 else "متوفر")
            if status and st != status: continue
            rows.append(dict(item_id=r[0], code=r[1], name=r[2], size=r[3] or "", group=r[4] or "",
                             qty=qty, boxes=boxes, state=st))
        return rows


def bin_card(item_id, wid, d1=None, d2=None):
    """كارتة الصنف (Bin Card): رصيد افتتاحي + حركات تراكمية (وارد/منصرف/رصيد)."""
    with db.session() as s:
        base = select(StockMove).where(StockMove.warehouse_id == wid, StockMove.item_id == item_id).order_by(StockMove.date, StockMove.id)
        opening = 0.0
        if d1:
            opening = s.scalar(select(func.coalesce(func.sum(StockMove.qty), 0)).where(
                StockMove.warehouse_id == wid, StockMove.item_id == item_id, StockMove.date < d1)) or 0.0
            base = base.where(StockMove.date >= d1)
        if d2: base = base.where(StockMove.date <= d2)
        run = _r2(opening); rows = []; tin = 0.0; tout = 0.0
        for m in s.scalars(base):
            v = m.qty or 0; run = _r2(run + v)
            if v >= 0: tin += v
            else: tout += -v
            rows.append(dict(date=m.date, kind=m.kind or "", number=f"{m.id}", source=m.notes or "",
                             vin=_r2(v) if v >= 0 else None, vout=_r2(-v) if v < 0 else None,
                             running=run, user=m.created_by or ""))
        return dict(opening=_r2(opening), rows=rows, total_in=_r2(tin), total_out=_r2(tout), balance=_r2(opening + tin - tout))


def finished_today_sales():
    """لمخزن الإنتاج التام: إجمالي منصرف اليوم من المبيعات مقسوم (محلي/تصدير/دعاية) بالكراتين والمتر."""
    w = wh_by_kind("finished")
    if not w: return dict(local=(0, 0), export=(0, 0), promo=(0, 0), total=(0, 0))
    today = dt.date.today()
    with db.session() as s:
        def pick(kinds):
            r = s.execute(select(func.coalesce(func.sum(-StockMove.boxes), 0), func.coalesce(func.sum(-StockMove.qty), 0)).where(
                StockMove.warehouse_id == w["id"], StockMove.date == today, StockMove.qty < 0,
                or_(*[StockMove.kind.contains(k) for k in kinds]))).first()
            return (_r2(r[0]), _r2(r[1]))
        local = pick(["مبيعات", "تسليم", "محلي"]); export = pick(["تصدير"]); promo = pick(["دعاية"])
        tot = s.execute(select(func.coalesce(func.sum(-StockMove.boxes), 0), func.coalesce(func.sum(-StockMove.qty), 0)).where(
            StockMove.warehouse_id == w["id"], StockMove.date == today, StockMove.qty < 0)).first()
    return dict(local=local, export=export, promo=promo, total=(_r2(tot[0]), _r2(tot[1])))
