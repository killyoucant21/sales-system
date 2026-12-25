"""استيراد فواتير (محلي / تصدير) من Excel — احتياطي لو السيستم وقع أو الفاتورة اتعملت بره البرنامج.
بيقرا «نموذج فاتورة Excel» (كل شيت فاتورة) أو جدول عادي (كل سطر صنف ومعاه رقم الفاتورة).
الفواتير بتتعمل نهائية، بتخصم من المخزن، وبتظهر في الضرائب للإرسال. رقم موجود قبل كده بيترفض."""
from __future__ import annotations
import datetime as dt
from sqlalchemy import select, func, or_
from . import db
from .models import Customer, Item, Invoice, InvoiceLine
from . import invoice_form as F

FLAT = ["رقم الفاتورة", "التاريخ", "كود الوكيل", "كود العميل", "اسم الوكيل", "اسم العميل", "سعر الصرف", "رقم إذن التسليم",
        "كود الصنف", "الكراتين", "الكمية م2", "سعر المتر $", "سعر المتر", "خصم %", "طريقة الدفع", "ملاحظات"]


def _flat(path):
    from .services import _rows, _t
    groups = {}
    for i, row in enumerate(_rows(path, FLAT), start=2):
        g = lambda *n: next((row[x] for x in n if x in row and row[x] not in (None, "")), None)
        num = _t(g("رقم الفاتورة")); code = g("كود الصنف")
        if not num or code in (None, ""): continue
        inv = groups.setdefault(num, dict(number=num, date=g("التاريخ"), code=g("كود الوكيل", "كود العميل"), name=g("اسم الوكيل", "اسم العميل"),
                                          rate=g("سعر الصرف"), de=g("رقم إذن التسليم"), notes=g("ملاحظات"), payment=g("طريقة الدفع"),
                                          sheet="الجدول", lines=[]))
        if isinstance(code, float) and code.is_integer(): code = int(code)
        inv["lines"].append(dict(code=str(code).strip(), boxes=F.to_number(g("الكراتين")) or 0, qty=F.to_number(g("الكمية م2")) or 0,
                                 price=F.to_number(g("سعر المتر $", "سعر المتر")) or 0, disc=F.to_number(g("خصم %")) or 0, row=i))
    return list(groups.values())


def _s(v):
    if v is None: return ""
    if isinstance(v, float) and v.is_integer(): v = int(v)
    return str(v).strip().lstrip("#")


# ------- فورمات الملفين الرسمي: «ملخص الفواتير» (فاتورة لكل سطر) + «بنود الأصناف التفصيلية» (صنف لكل سطر) -------
_HALIAS = {"number": ["رقم الفاتورة"], "de": ["إذن التسليم", "رقم إذن التسليم"], "date": ["تاريخ الإصدار", "التاريخ", "تاريخ الفاتورة"],
           "payment": ["نوع الفاتورة", "طريقة الدفع", "الدفع"], "name": ["اسم العميل", "اسم الوكيل", "العميل"],
           "tax": ["الرقم الضريبي", "الرقم الضريبي للعميل"], "rate": ["سعر الصرف"]}
_LALIAS = {"number": ["رقم الفاتورة"], "code": ["كود الصنف الداخلي", "كود الصنف", "الكود"], "gs1": ["كود GS1 الدولي", "كود GS1", "باركود GS1"],
           "qty": ["الكمية بالمتر (Qty)", "الكمية بالمتر", "الكمية م2", "الامتار", "الكمية"], "boxes": ["الكراتين", "الكمية بالكرتونة"],
           "price": ["سعر الوحدة (ج.م)", "سعر الوحدة", "سعر المتر $", "سعر المتر", "السعر"], "disc": ["خصم %", "الخصم"]}


def _master_detail(path):
    """ملف بشيتين: «ملخص الفواتير» فيه بيانات كل فاتورة، و«بنود الأصناف التفصيلية» فيه الأصناف مربوطة برقم الفاتورة."""
    from .table_reader import sheets, norm, to_number
    def hdr_row(rows, must_any, must_none=()):   # صف العناوين = أول صف فيه الأعمدة المطلوبة
        for hi in range(min(6, len(rows))):
            ns = {norm(v) for v in rows[hi] if isinstance(v, str)}
            if norm("رقم الفاتورة") in ns and any(norm(m) in ns for m in must_any) and not any(norm(m) in ns for m in must_none):
                return hi
        return None
    def cmap(headrow, alias):
        ns = [norm(v) if isinstance(v, str) else "" for v in headrow]
        return {k: next((ns.index(norm(a)) for a in al if norm(a) in ns), None) for k, al in alias.items()}
    summary = detail = None
    for name, rows in sheets(path):
        rows = [list(r) for r in rows]
        if not rows: continue
        if summary is None:
            hi = hdr_row(rows, ["اسم العميل", "الرقم الضريبي", "اسم الوكيل"], must_none=["كود الصنف الداخلي", "كود الصنف"])
            if hi is not None: summary = (hi, rows); continue
        if detail is None:
            hi = hdr_row(rows, ["كود الصنف الداخلي", "كود الصنف", "كود GS1 الدولي"])
            if hi is not None: detail = (hi, rows)
    if not summary or not detail: return []
    shi, srows = summary; sm = cmap(srows[shi], _HALIAS)
    if sm["number"] is None: return []
    heads = {}
    for r in srows[shi + 1:]:
        g = lambda k: (r[sm[k]] if sm.get(k) is not None and sm[k] < len(r) else None)
        num = _s(g("number"))
        if not num: continue
        heads[num] = dict(number=num, de=g("de"), date=g("date"), payment=g("payment"),
                          name=g("name"), tax=g("tax"), rate=g("rate"), sheet="ملخص الفواتير", lines=[])
    dhi, drows = detail; dm = cmap(drows[dhi], _LALIAS)
    for i, r in enumerate(drows[dhi + 1:], start=dhi + 2):
        g = lambda k: (r[dm[k]] if dm.get(k) is not None and dm[k] < len(r) else None)
        num = _s(g("number")); code = g("code") or g("gs1")
        if not num or code in (None, "") or num not in heads: continue
        if isinstance(code, float) and code.is_integer(): code = int(code)
        heads[num]["lines"].append(dict(code=str(code).strip(), boxes=to_number(g("boxes")) or 0, qty=to_number(g("qty")) or 0,
                                        price=to_number(g("price")) or 0, disc=to_number(g("disc")) or 0, row=i))
    return [h for h in heads.values() if h["lines"]]


def import_invoices(path: str, apply: bool = True, kind: str = "export") -> dict:
    from .services import _date, calc_line, calc_totals, canon_sorting, _post_stock
    from . import export_sales as ex
    export = kind == "export"
    invs = _master_detail(path) or F.parse(path) or _flat(path)
    errors, preview, new = [], [], 0
    if not invs: errors.append("مالقيتش فواتير في الملف — استخدم فورمات الملفين (ملخص الفواتير + بنود الأصناف)، أو «نموذج فاتورة Excel»، أو جدول فيه «رقم الفاتورة» و«كود الصنف»")
    seen = set()
    with db.session() as s:
        q = select(Customer).where(Customer.kind == "export") if export else select(Customer).where(Customer.kind != "export")
        custs = list(s.scalars(q))
        by_code = {_s(c.old_code): c for c in custs if c.old_code}
        by_name = {(c.name or "").strip(): c for c in custs}
        by_tax = {_s(c.tax_id): c for c in custs if c.tax_id}
        items = {}
        def item(code):
            if code not in items: items[code] = s.scalar(select(Item).where(or_(Item.code == code, Item.gs1 == code)))
            return items[code]
        for inv in invs:
            num = _s(inv.get("number")); where = f"الفاتورة {num} ({inv.get('sheet')})"
            if not num: errors.append(f"{where}: رقم الفاتورة فاضي"); continue
            if num in seen: errors.append(f"{where}: الرقم متكرر في الملف"); continue
            seen.add(num)
            if s.scalar(select(func.count(Invoice.id)).where(Invoice.number == num)):
                errors.append(f"{where}: الرقم ده موجود في البرنامج — مش هيتكرر"); continue
            c = by_code.get(_s(inv.get("code"))) or by_name.get(_s(inv.get("name"))) or by_tax.get(_s(inv.get("tax")))
            if not c:
                errors.append(f"{where}: {'الوكيل' if export else 'العميل'} «{_s(inv.get('code')) or _s(inv.get('name'))}» مش موجود"); continue
            try: day = _date(inv["date"]) if inv.get("date") not in (None, "") else dt.date.today()
            except Exception: errors.append(f"{where}: التاريخ مش مفهوم"); continue
            rate = (F.to_number(inv.get("rate")) or ex.current_rate(day)["rate"]) if export else 1
            lines, bad = [], False
            for l in inv["lines"]:
                it = item(l["code"])
                if not it: errors.append(f"{where} سطر {l['row']}: الصنف {l['code']} مش موجود"); bad = True; continue
                srt = canon_sorting(it.sorting)
                if export and srt not in ("أول", "ثاني"):
                    errors.append(f"{where} سطر {l['row']}: التصدير فرز أول وتاني بس ({it.code} = {it.sorting})"); bad = True; continue
                qty = l["qty"] or round(l["boxes"] * (it.meters_per_box or 0), 3)
                if qty <= 0: errors.append(f"{where} سطر {l['row']}: الكمية صفر"); bad = True; continue
                price = l["price"] or ((ex.export_price_for(it)[0] or it.price_usd) if export else it.price)
                if not price: errors.append(f"{where} سطر {l['row']}: مفيش سعر للصنف {it.code}"); bad = True; continue
                lines.append(dict(it=it, boxes=l["boxes"], qty=qty, price=price, disc=0 if export else l["disc"]))
            if bad or not lines:
                if not lines and not bad: errors.append(f"{where}: مفيش أصناف")
                continue
            vr = 0 if export else 14
            calc = [calc_line(l["qty"], l["price"], l["disc"], vr) for l in lines]; t = calc_totals(calc)
            preview.append(("جديد", num, c.name, f"{len(lines)} صنف", (f"$ {t['total']:,.2f}  —  سعر الصرف {rate:,.2f}" if export else f"{t['total']:,.2f} ج.م")))
            new += 1
            if not apply: continue
            de = _s(inv.get("de")); pay = _s(inv.get("payment")) or "آجل"
            o = Invoice(number=num, date=day, customer_id=c.id, payment=("نقدي" if "نقد" in pay else "آجل"), status="نهائية", created_by="استيراد Excel",
                        notes=("إذن تسليم " + de + " / " if de else "") + "مستوردة من Excel" + (" — " + _s(inv.get("notes")) if _s(inv.get("notes")) else ""),
                        channel="export" if export else ("cash" if "نقد" in pay else "local"), currency="USD" if export else "EGP", rate=rate,
                        subtotal=t["subtotal"], discount=t["discount"], vat=t["vat"], total=t["total"])
            for k, (l, cc) in enumerate(zip(lines, calc), 1):
                it = l["it"]
                o.lines.append(InvoiceLine(line_no=k, item_id=it.id, code=it.code, gs1=it.gs1 or "", description=it.name, size=it.size,
                                           sorting=canon_sorting(it.sorting), color=it.color, boxes=l["boxes"], qty=l["qty"], unit_price=l["price"],
                                           discount_pct=l["disc"], net=cc["net"], vat_rate=vr, vat=cc["vat"], total=cc["total"]))
            s.add(o); s.flush(); _post_stock(s, o, "استيراد Excel")
        if apply: s.commit()
    return dict(new=new, updated=0, errors=errors, preview=preview)


def import_local_invoices(path: str, apply: bool = True) -> dict:
    return import_invoices(path, apply, "local")
