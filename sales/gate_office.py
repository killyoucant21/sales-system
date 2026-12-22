"""منطق مكتب الأمن: المنصرف اليومي بالبوابة + سيارات التصدير بالدول."""
from sqlalchemy import select
from . import db, services as sv
from .models import Delivery

DISPATCHED = ("خرجت", "معتمد للفوترة", "تمت الفوترة")
GRADES = ("أول", "ثاني", "تجاري", "رابع")


def _kind_of(permit):
    if permit is None:
        return "محلي"
    if permit.sale_type == "دعاية وإعلان":
        return "دعاية"
    if permit.channel == "export":
        return "تصدير"
    return "محلي"


def _exit_date(d):
    return d.exit_at.date() if d.exit_at else d.date


def gate_dispatch(date, kind="الكل"):
    """بيان منصرف البوابة: صفوف بالمقاس والسعة والدرجات (متر) + مؤشرات محلي/تصدير/دعاية."""
    kpis = {k: {"m": 0.0, "c": 0.0, "permits": set()} for k in ("محلي", "تصدير", "دعاية")}
    grid = {}
    with db.session() as s:
        for d in s.scalars(select(Delivery).where(Delivery.status.in_(DISPATCHED))).all():
            if _exit_date(d) != date:
                continue
            k = _kind_of(d.permit)
            if kind not in ("الكل", "") and k != kind:
                continue
            kpis[k]["c"] += d.boxes or 0
            kpis[k]["permits"].add(d.permit_id or d.id)
            for l in d.lines:
                g = sv.canon_sorting(l.sorting) or "أول"
                if g not in GRADES:
                    g = "أول"
                meters = (l.boxes or 0) * (l.m_per_box or 0)
                key = (l.size or "—", round(l.m_per_box or 0, 2))
                cell = grid.setdefault(key, {x: 0.0 for x in GRADES})
                cell[g] += meters
                kpis[k]["m"] += meters
    rows = []
    for (sz, cp) in sorted(grid, key=lambda x: (str(x[0]), x[1])):
        c = grid[(sz, cp)]
        rows.append({"size": sz, "cap": cp, **{g: c[g] for g in GRADES}, "total": sum(c.values())})
    totals = {g: sum(r[g] for r in rows) for g in GRADES}
    totals["total"] = sum(totals[g] for g in GRADES)
    out_kpis = {k: {"m": v["m"], "c": v["c"], "n": len(v["permits"])} for k, v in kpis.items()}
    allk = kind in ("الكل", "")
    grand_m = sum(v["m"] for v in out_kpis.values()) if allk else out_kpis.get(kind, {}).get("m", 0)
    grand_c = sum(v["c"] for v in out_kpis.values()) if allk else out_kpis.get(kind, {}).get("c", 0)
    return {"rows": rows, "totals": totals, "kpis": out_kpis,
            "grand_m": grand_m, "grand_c": grand_c, "n_items": len(rows)}


def export_cars_by_country(date=None):
    """سيارات التصدير بالدول: لكل دولة عدد السيارات، خرجت/داخل المصنع، إجمالي الأمتار والكراتين."""
    with db.session() as s:
        dels = [d for d in s.scalars(select(Delivery).where(
            Delivery.status.in_(DISPATCHED + ("بانتظار الخروج",)))).all()
            if d.permit and d.permit.channel == "export" and (date is None or _exit_date(d) == date)]
        by_country = {}
        total_cars = total_out = total_in = 0
        total_m = total_c = 0.0
        for d in dels:
            cty = d.country or "—"
            c = by_country.setdefault(cty, {"country": cty, "cars": 0, "out": 0, "inside": 0,
                                            "meters": 0.0, "cartons": 0.0, "permits": set()})
            c["cars"] += 1; total_cars += 1
            c["permits"].add(d.permit_id or d.id)
            c["meters"] += d.meters or 0; c["cartons"] += d.boxes or 0
            total_m += d.meters or 0; total_c += d.boxes or 0
            if d.status == "بانتظار الخروج":
                c["inside"] += 1; total_in += 1
            else:
                c["out"] += 1; total_out += 1
        countries = []
        for c in by_country.values():
            c["permits"] = len(c["permits"]); countries.append(c)
        countries.sort(key=lambda x: -x["meters"])
    return {"countries": countries, "total_cars": total_cars, "total_out": total_out,
            "total_in": total_in, "total_m": total_m, "total_c": total_c, "n_countries": len(countries)}
