"""مخزون قطع الغيار (SP) — منفصل عن مخزون السيراميك. مطابق لموديول SP في البرنامج القديم:
دليل قطع الغيار + وارد + منصرف + أرصدة + حركة صنف."""
from __future__ import annotations
import datetime as dt
from sqlalchemy import select, func, or_, case
from . import db
from .models import SparePart, SparePartMove, Setting


def _r2(x): return round(float(x or 0), 2)


def _next_num(s):
    c = s.get(Setting, "sp_move_next") or Setting(key="sp_move_next", value="1")
    n = int(c.value or 1); c.value = str(n + 1); s.add(c); return f"SP-{n}"


def add_part(code, name, unit="قطعة", category="", location="", min_stock=0, cost=0, opening=0, notes="", part_id=None):
    if not (name or "").strip(): raise ValueError("اكتب اسم الصنف")
    with db.session() as s:
        if part_id:
            p = s.get(SparePart, int(part_id))
            if not p: raise ValueError("الصنف مش موجود")
        else:
            if code and s.scalar(select(func.count(SparePart.id)).where(SparePart.code == code)):
                raise ValueError("كود قطعة الغيار موجود")
            p = SparePart()
        p.code = (code or "").strip(); p.name = name.strip(); p.unit = (unit or "قطعة").strip()
        p.category = (category or "").strip(); p.location = (location or "").strip()
        p.min_stock = _r2(min_stock); p.cost = _r2(cost); p.opening = _r2(opening); p.notes = (notes or "").strip()
        s.add(p); s.commit(); return p.id


def parts_list(q="", active_only=True) -> list[dict]:
    with db.session() as s:
        bal = (select(SparePartMove.part_id,
                      func.coalesce(func.sum(case((SparePartMove.direction == "وارد", SparePartMove.qty), else_=-SparePartMove.qty)), 0).label("mv"))
               .group_by(SparePartMove.part_id).subquery())
        st = select(SparePart, func.coalesce(bal.c.mv, 0)).outerjoin(bal, bal.c.part_id == SparePart.id).order_by(SparePart.code, SparePart.id)
        if active_only: st = st.where(SparePart.active == True)  # noqa
        if q: st = st.where(or_(SparePart.code.contains(q), SparePart.name.contains(q), SparePart.category.contains(q)))
        out = []
        for p, mv in s.execute(st):
            out.append(dict(id=p.id, code=p.code, name=p.name, unit=p.unit, category=p.category, location=p.location,
                            min_stock=_r2(p.min_stock), cost=_r2(p.cost), balance=_r2(p.opening + (mv or 0)),
                            notes=p.notes))
        return out


def part_balance(part_id) -> float:
    with db.session() as s:
        p = s.get(SparePart, int(part_id))
        if not p: return 0.0
        mv = s.scalar(select(func.coalesce(func.sum(case((SparePartMove.direction == "وارد", SparePartMove.qty), else_=-SparePartMove.qty)), 0))
                      .where(SparePartMove.part_id == int(part_id)))
        return _r2(p.opening + (mv or 0))


def add_move(part_id, direction, qty, cost=0, supplier="", recipient="", ref="", reason="", user_name="", date=None):
    """وارد (+) أو منصرف (−). المنصرف بيتأكد إن الرصيد يكفي."""
    qty = _r2(qty)
    if not part_id: raise ValueError("اختار صنف قطع الغيار")
    if direction not in ("وارد", "منصرف"): raise ValueError("نوع الحركة")
    if qty <= 0: raise ValueError("اكتب الكمية")
    if direction == "منصرف":
        bal = part_balance(part_id)
        if qty > bal + 0.0001: raise ValueError(f"الرصيد ({bal:,.2f}) أقل من كمية الصرف ({qty:,.2f})")
    with db.session() as s:
        num = _next_num(s)
        s.add(SparePartMove(number=num, date=date or dt.date.today(), part_id=int(part_id), direction=direction,
                            qty=qty, cost=_r2(cost), supplier=(supplier or "").strip(), recipient=(recipient or "").strip(),
                            ref=(ref or "").strip(), reason=(reason or "").strip(), created_by=user_name))
        s.commit()
    try:
        from .hr import log_action
        log_action(f"قطع غيار {direction}", num, f"صنف {part_id} — {qty:,.2f}", user_name or None)
    except Exception:
        pass
    return num


def moves_list(part_id=None, d1=None, d2=None, direction="") -> list[dict]:
    with db.session() as s:
        st = select(SparePartMove, SparePart).join(SparePart, SparePartMove.part_id == SparePart.id).order_by(SparePartMove.id.desc())
        if part_id: st = st.where(SparePartMove.part_id == int(part_id))
        if d1: st = st.where(SparePartMove.date >= d1)
        if d2: st = st.where(SparePartMove.date <= d2)
        if direction: st = st.where(SparePartMove.direction == direction)
        return [dict(number=m.number, date=str(m.date), code=p.code, name=p.name, direction=m.direction,
                     qty=_r2(m.qty), unit=p.unit, party=(m.supplier or m.recipient), ref=m.ref, reason=m.reason,
                     by=m.created_by) for m, p in s.execute(st.limit(2000))]


def low_parts() -> list[dict]:
    return [p for p in parts_list() if p["min_stock"] > 0 and p["balance"] < p["min_stock"]]
