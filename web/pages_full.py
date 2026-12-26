# -*- coding: utf-8 -*-
"""كل شاشات البرنامج (EXE) منقولة للويب ببياناتها الحقيقية.
عارض تلقائي: أي دالة بترجّع list[dict] تتعرض كجدول بأعمدة عربية."""
import datetime as dt
from sales import (db, services as sv, cycle, hr, finance as fin, suppliers as sup,
                   collections as col, export_sales as xp, form41, reports2 as rep)

TODAY = dt.date.today
D1 = dt.date(dt.date.today().year, 1, 1)


def _tbl(cells, cls=""):
    return {"cells": [c if isinstance(c, dict) else {"text": c} for c in cells], "cls": cls}


_PILL = {"مسودة": "warn", "بانتظار الاعتماد": "warn", "معتمد": "ok", "تم التسليم": "ok", "مرفوض": "bad",
         "ملغي": "bad", "خرجت": "ok", "بانتظار الخروج": "warn", "نشط": "ok", "موقوف": "bad", "غياب": "bad",
         "بانتظار إذن التسليم والفاتورة": "warn", "تمت الفوترة": "ok", "معتمد للفوترة": "ok"}

# ترجمة مفاتيح الأعمدة الشائعة للعربية
LBL = {
    "id": "#", "number": "رقم", "date": "التاريخ", "at": "وقت", "by": "بواسطة", "code": "الكود",
    "name": "الاسم", "customer": "العميل", "size": "المقاس", "sorting": "الفرز", "color": "اللون",
    "tone": "الدرجة", "boxes": "الكراتين", "qty": "الأمتار", "meters": "الأمتار", "m_per_box": "م/كرتونة",
    "status": "الحالة", "total": "الإجمالي", "price": "السعر", "unit_price": "سعر الوحدة", "net": "الصافي",
    "vat": "الضريبة", "discount": "الخصم", "payment": "السداد", "governorate": "المحافظة", "dept": "القسم",
    "factory": "المصنع", "sub": "الوردية", "shift": "الوردية", "ref": "المرجع", "desc": "البيان",
    "vin": "وارد", "vout": "صادر", "bal": "الرصيد", "balance": "الرصيد", "category": "النوع", "kind": "النوع",
    "de": "إذن التسليم", "cp": "إذن الصرف", "pe": "التصريح", "country": "الدولة", "car": "السيارة",
    "driver": "السائق", "rep": "المندوب", "cps": "CPS", "annual_total": "سنوي كلي", "annual_left": "سنوي متبقي",
    "casual_total": "عارضة كلي", "casual_left": "عارضة متبقي", "reason": "السبب", "penalty": "الجزاء",
    "to_whom": "إلى", "created_at": "أُنشئ", "created_by": "بواسطة", "amount": "المبلغ", "supplier": "المورد",
    "note": "ملاحظات", "late_minutes": "تأخير(د)", "effect": "المؤثر", "job": "الوظيفة", "phone": "التليفون",
    "insurance_no": "رقم التأمين", "nid": "الرقم القومي", "hire_date": "تاريخ التعيين", "state": "الحالة",
    "method": "طريقة الدفع", "notes": "ملاحظات", "due_date": "الاستحقاق", "bank": "البنك", "cheque": "الشيك",
    "deliveries": "إذون التسليم", "permits": "التصاريح", "customers": "العملاء", "invoice": "الفاتورة",
    "paid": "المدفوع", "remain": "المتبقي", "job": "الوظيفة", "shift_name": "الوردية",
    "deal_type": "نوع التعامل", "wht": "خصم نموذج 41", "items": "عدد الأصناف", "opening": "رصيد افتتاحي",
    "contact": "مسؤول الاتصال", "activity": "النشاط", "complaint": "الشكوى", "diagnosis": "التشخيص",
    "serial": "الرقم المسلسل", "item": "الصنف", "out_time": "الخروج", "back_time": "العودة",
    "action": "الإجراء", "target": "الهدف", "detail": "التفاصيل", "nickname": "الاسم المختصر",
    "cc": "الكود", "city": "المدينة", "tax_id": "الرقم الضريبي", "active": "نشط", "sizes": "المقاسات",
    "spec": "المواصفة", "label": "البيان", "first": "أول", "second": "ثاني", "party": "الطرف",
    "source": "المصدر", "due": "الاستحقاق", "days": "أيام", "change": "التغيّر", "month": "الشهر",
    "out": "الخروج", "back": "العودة", "treatment": "العلاج", "rest": "أيام الراحة", "given": "تاريخ التسليم",
    "returned": "تاريخ الإرجاع", "card": "كود الكارت", "station": "المحطة", "to": "إلى", "gov": "المحافظة",
    "gov_no": "كود المحافظة", "reg_no": "رقم السجل", "by_user": "بواسطة", "qr": "QR", "address": "العنوان",
}

_HIDE = {"customer_id", "item_id", "permit_id", "delivery_ids", "invoices", "permits_txt", "customers_txt",
         "channel", "rate", "currency", "total_egp", "agent_code", "reject_reason", "statuses", "exit_at",
         "approved_at", "submitted_at", "approved_by", "channel_name", "sale_type", "before_tax", "trailer",
         "cancel", "ref", "supplier_id", "supplier_tax", "wht_rate", "vat_rate", "emp_id"}


def _fmt(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:,.2f}" if v % 1 else f"{int(v):,}"
    if isinstance(v, (dt.date, dt.datetime)):
        return v.strftime("%Y-%m-%d")
    return str(v)


def _cf_model(entity):
    from sales import models as M
    return {"clinic": M.ClinicVisit, "custody": M.ITCustody, "letter": M.PostalLetter,
            "certificate": M.Certificate, "exit": M.EmployeeExit, "payment": M.Payment,
            "expense": M.Expense, "cashmove": M.CashMove, "purchase": M.Purchase,
            "supplier": M.Supplier, "item": M.Item, "employee": M.Employee,
            "warning": M.Warning}.get(entity)


def _cf_cols(cf_entity, ids):
    """يرجّع (قائمة الحقول, {id: [قيم]}) للأعمدة الإضافية."""
    from sales import custom_fields as cf
    defs = cf.get_defs(cf_entity) if cf_entity else []
    ids = [i for i in ids if i is not None]
    if not defs or not ids:
        return defs, {}
    model = _cf_model(cf_entity)
    if model is None:
        return defs, {}
    with db.session() as s:
        objs = s.query(model).filter(model.id.in_(ids)).all()
        return defs, {o.id: [cf.read(o).get(d, "") for d in defs] for o in objs}


def auto(data, extra_hide=(), cf_entity=None):
    """يبني (headers, rows) من list[dict]."""
    if not data or not isinstance(data[0], dict):
        return [], []
    hide = _HIDE | set(extra_hide)
    cols = [k for k in data[0].keys() if k not in hide]
    headers = [LBL.get(k, k) for k in cols]
    cf_defs, cf_vals = _cf_cols(cf_entity, [r.get("id") for r in data])
    headers = headers + cf_defs
    rows = []
    for r in data:
        cells = []
        for k in cols:
            v = r.get(k)
            if k == "status":
                cells.append({"text": _fmt(v), "pill": _PILL.get(str(v), "")})
            else:
                cells.append(_fmt(v))
        cells += cf_vals.get(r.get("id"), [""] * len(cf_defs))
        rows.append(_tbl(cells))
    return headers, rows


def page(title, sub, data, color="", kpis=None, extra_hide=(), note=None, cf_entity=None):
    headers, rows = auto(data, extra_hide, cf_entity=cf_entity)
    return dict(heading=title, hdr_class=color, subtitle=sub, headers=headers, rows=rows,
                kpis=kpis, note=note)


# ============ المبيعات المحلية ============
def items_catalog(a):
    from sales.models import Item
    from sales import custom_fields as cf
    defs = cf.get_defs("item")
    with db.session() as s:
        its = s.query(Item).limit(500).all()
        rows = [_tbl([i.code, i.name, i.size, i.sorting, i.color or "", f"{(i.meters_per_box or 0):,.2f}",
                      f"{(i.price or 0):,.2f}"] + [cf.read(i).get(d, "") for d in defs]) for i in its]
        n = s.query(Item).count()
    return dict(heading="دليل أصناف المبيعات", subtitle="كتالوج الأصناف وأسعارها.",
                kpis=[(f"{n:,}", "عدد الأصناف", "#2563EB")],
                headers=["الكود", "الاسم", "المقاس", "الفرز", "اللون", "م/كرتونة", "السعر"] + defs, rows=rows)


def price_edit(a):
    from sales.models import Item
    with db.session() as s:
        its = s.query(Item).limit(500).all()
        rows = []
        for i in its:
            mpb = i.meters_per_box or 0
            price = i.price or 0
            carton = price * mpb
            rows.append(_tbl([i.code, i.name, i.size or "", i.sorting or "", i.color or "",
                              f"{mpb:,.2f}", f"{price:,.2f}", f"{carton:,.2f}", f"{(i.price_usd or 0):,.2f}"]))
        n = len(its)
    return dict(heading="تعديل أسعار الأصناف", subtitle="مركز التسعير — فلتر بالمقاس/الفرز/اللون/الكرتونة/السعر (اضغط على عنوان العمود)، وعدّل بسعر المتر أو الكرتونة، فردي أو جماعي.",
                kpis=[(f"{n:,}", "عدد الأصناف", "#2563EB")],
                headers=["الكود", "الاسم", "المقاس", "الفرز", "اللون", "م²/كرتونة", "سعر المتر", "سعر الكرتونة", "تصدير $"], rows=rows)


def items_gs1(a):
    from sales.models import Item
    with db.session() as s:
        its = s.query(Item).limit(500).all()
        rows = [_tbl([i.code, i.name, i.size, getattr(i, "gs1", "") or "—",
                      {"text": "مكتمل" if getattr(i, "gs1", "") else "ناقص",
                       "pill": "ok" if getattr(i, "gs1", "") else "bad"}]) for i in its]
        miss = sum(1 for i in its if not getattr(i, "gs1", ""))
    return dict(heading="دليل أصناف المبيعات (GS1)", subtitle="أكواد GS1 للأصناف — المكتمل والناقص.",
                kpis=[(miss, "أصناف بدون GS1", "#B45309")],
                headers=["الكود", "الاسم", "المقاس", "GS1", "الحالة"], rows=rows)


def _customers(title, sub, export=False):
    from sales.models import Customer
    with db.session() as s:
        q = s.query(Customer)
        cs = q.limit(600).all()
        rows = [_tbl([c.id, c.name, getattr(c, "phone", "") or "", getattr(c, "governorate", "") or "",
                      f"{sv.customer_balance(c.id).get('balance', 0):,.2f}" if hasattr(sv, "customer_balance") else ""])
                for c in cs]
    return dict(heading=title, subtitle=sub,
                headers=["#", "الاسم", "التليفون", "المحافظة", "الرصيد"], rows=rows)


def customers_local(a):
    return _customers("الوكلاء محلي (العملاء)", "عملاء المبيعات المحلية.")


def customers_export(a):
    rows_src = xp.agents_list() if hasattr(xp, "agents_list") else []
    return page("الوكلاء تصدير (العملاء)", "وكلاء وعملاء التصدير.", rows_src, "#0891B2")


def approve_local(a):
    rows_src = [r for r in cycle.permits_list(channel="local") if r.get("status") in ("بانتظار الاعتماد", "مسودة")]
    return dict(heading="اعتماد تصاريح البيع المحلي", subtitle="التصاريح المنتظرة للاعتماد.",
                kpis=[(len(rows_src), "منتظرة الاعتماد", "#B45309")],
                headers=["#", "رقم التصريح", "التاريخ", "العميل", "الحالة", "الكراتين", "الإجمالي"],
                rows=[_tbl([n, r["number"], str(r["date"]), r["customer"],
                            {"text": r["status"], "pill": _PILL.get(r["status"], "warn")},
                            f"{(r.get('boxes') or 0):,.0f}", f"{(r.get('total') or 0):,.2f}"])
                      for n, r in enumerate(rows_src, 1)],
                note="للاعتماد: افتح «تصاريح المبيعات المحلية» واستخدم فورم الإجراءات.")


def item_inquiry(a):
    return page("استعلام منصرف الأصناف بإذون", "حركة صرف الأصناف على الإذون.",
                cycle.items_inquiry(channel="local"), "#2563EB")


def deliveries_archive(a):
    return page("إذون تسليم محلي (الأرشيف)", "أرشيف إذون التسليم.", cycle.archive_list(), "#2563EB")


def review_deliveries(a):
    rows_src = [r for r in cycle.deliveries_list() if "مراجعة" in str(r.get("status", "")) or "بانتظار" in str(r.get("status", ""))]
    return dict(heading="مراجعة إذون تسليم المبيعات آجل", subtitle="الإذون المنتظرة للمراجعة والفوترة.",
                headers=["#", "رقم الإذن", "التاريخ", "العميل", "الحالة", "الكراتين", "الأمتار"],
                rows=[_tbl([n, r.get("number", ""), str(r.get("date", "")), r.get("customer", ""),
                            {"text": r.get("status", ""), "pill": _PILL.get(r.get("status", ""), "warn")},
                            f"{(r.get('boxes') or 0):,.0f}", f"{(r.get('meters') or 0):,.2f}"])
                      for n, r in enumerate(rows_src, 1)])


def _invoices(title, sub, channel=None):
    inv = sv.recent_invoices(100) if hasattr(sv, "recent_invoices") else []
    return page(title, sub, inv, "#2563EB")


def invoices_local(a):
    return _invoices("فواتير المبيعات المحلية", "الفواتير الصادرة محلياً.")


def issue_invoice(a):
    rows_src = [r for r in cycle.deliveries_list() if r.get("status") not in ("ملغي",)]
    return dict(heading="إصدار إذن التسليم والفاتورة", subtitle="الإذون الجاهزة لإصدار الفاتورة.",
                headers=["#", "رقم الإذن", "التاريخ", "العميل", "الحالة", "الإجمالي"],
                rows=[_tbl([n, r.get("number", ""), str(r.get("date", "")), r.get("customer", ""),
                            {"text": r.get("status", ""), "pill": _PILL.get(r.get("status", ""), "")},
                            f"{(r.get('total') or 0):,.2f}"]) for n, r in enumerate(rows_src, 1)])


def returns(a):
    return page("المرتجعات", "مرتجعات المبيعات.", [], "#2563EB",
                note="المرتجعات تُسجّل من الفاتورة الأصلية.")


# ============ النقدية ============
def issue_cash(a):
    rows_src = [r for r in cycle.deliveries_list()]
    return dict(heading="إصدار إذن التسليم والفاتورة نقدي", subtitle="إذون النقدي لإصدار الفاتورة.",
                headers=["#", "رقم الإذن", "التاريخ", "العميل", "الحالة", "الإجمالي"],
                rows=[_tbl([n, r.get("number", ""), str(r.get("date", "")), r.get("customer", ""),
                            {"text": r.get("status", ""), "pill": _PILL.get(r.get("status", ""), "")},
                            f"{(r.get('total') or 0):,.2f}"]) for n, r in enumerate(rows_src, 1)])


def review_cash(a):
    rows_src = [r for r in cycle.permits_list(channel="cash")]
    return dict(heading="مراجعة وفوترة النقدي", subtitle="تصاريح النقدي للمراجعة والفوترة.",
                headers=["#", "رقم التصريح", "التاريخ", "العميل", "الحالة", "الإجمالي"],
                rows=[_tbl([n, r["number"], str(r["date"]), r["customer"],
                            {"text": r["status"], "pill": _PILL.get(r["status"], "")},
                            f"{(r.get('total') or 0):,.2f}"]) for n, r in enumerate(rows_src, 1)])


# ============ التصدير ============
def cps(a):
    return page("إذون مخزن التصدير (CPS)", "إذون صرف مخزن التصدير.", cycle.cps_list(), "#0891B2")


def export_invoice(a):
    rows_src = [r for r in cycle.permits_list(channel="export")]
    return dict(heading="مراجعة وفوترة التصدير", subtitle="تصاريح التصدير للمراجعة والفوترة.",
                headers=["#", "رقم التصريح", "التاريخ", "العميل", "الدولة", "الحالة", "الإجمالي"],
                rows=[_tbl([n, r["number"], str(r["date"]), r["customer"], r.get("country", ""),
                            {"text": r["status"], "pill": _PILL.get(r["status"], "")},
                            f"{(r.get('total') or 0):,.2f}"]) for n, r in enumerate(rows_src, 1)])


def export_review(a):
    return export_invoice(a) | {"heading": "مراجعة التصدير (المالية)",
                                "subtitle": "مراجعة المالية لمبيعات التصدير."}


def fx_rate(a):
    hist = xp.rate_history() if hasattr(xp, "rate_history") else []
    cur = xp.current_rate() if hasattr(xp, "current_rate") else {}
    rate = (cur.get("rate") if isinstance(cur, dict) else cur) or 0
    return page("سعر صرف العملة (الدولار)", "سجل أسعار صرف الدولار.", hist, "#0891B2",
                kpis=[(f"{rate:,.2f}", "السعر الحالي (ج/دولار)", "#059669")])


def export_prices(a):
    pr = xp.price_rules() if hasattr(xp, "price_rules") else []
    return page("قائمة أسعار التصدير", "قواعد أسعار التصدير.", pr, "#0891B2")


# ============ المالية والحسابات ============
def cash_in(a):
    return page("وارد الصندوق", "المقبوضات النقدية الواردة.", fin.cash_receipts(), "#CA8A04", cf_entity="cashmove")


def cash_out(a):
    return page("صادر الصندوق — المصروفات", "المصروفات النقدية الصادرة.", fin.expenses_list(), "#CA8A04", cf_entity="expense")


def spare_parts(a):
    """مخزون قطع الغيار — دليل بالأرصدة (الفورم بيتضاف في app.py)."""
    from sales import spare_parts as sp
    q = (a.get("q") or "").strip()
    rows_src = sp.parts_list(q)
    headers = ["الكود", "الاسم", "الوحدة", "التصنيف", "المكان", "الرصيد", "حد الطلب", "التكلفة"]
    rows = [_tbl([r["code"], r["name"], r["unit"], r["category"], r["location"], f"{r['balance']:,.2f}",
                  f"{r['min_stock']:,.2f}", f"{r['cost']:,.2f}"]) for r in rows_src]
    low = sum(1 for r in rows_src if r["min_stock"] > 0 and r["balance"] < r["min_stock"])
    val = sum(r["balance"] * r["cost"] for r in rows_src)
    return dict(heading="مخزون قطع الغيار", hdr_class="#B45309", subtitle="دليل قطع الغيار بالأرصدة + وارد ومنصرف.",
                kpis=[(f"{len(rows_src):,}", "عدد الأصناف", "#B45309"), (f"{low}", "تحت حد الطلب", "#DC2626"),
                      (f"{val:,.0f}", "قيمة المخزون بالتكلفة", "#059669")],
                part_opts=[f"{r['code']} — {r['name']}" for r in rows_src],
                headers=headers, rows=rows)


def warehouse_transfer(a):
    """تحويل بين المخازن — فورم + آخر التحويلات."""
    from sales.models import StockMove, Item as _It, Warehouse as _Wh
    whs = sv.warehouses()
    names = [w["name"] for w in whs]
    with db.session() as s:
        recent = list(s.query(StockMove).filter(StockMove.kind.in_(["تحويل صادر", "تحويل وارد"]))
                      .order_by(StockMove.id.desc()).limit(200))
        rows = []
        for m in recent:
            it = s.get(_It, m.item_id); wh = s.get(_Wh, m.warehouse_id)
            rows.append(_tbl([str(m.date), f"{it.code if it else ''} — {it.name if it else ''}", wh.name if wh else "",
                              m.kind, f"{abs(m.qty):,.2f}", f"{abs(m.boxes):,.2f}", m.created_by or ""]))
    return dict(heading="تحويل بين المخازن", hdr_class="#D97706", wh_names=names,
                subtitle="حوّل كمية صنف من مخزن لمخزن تاني (البرنامج بيتأكد إن رصيد المصدر يكفي).",
                headers=["التاريخ", "الصنف", "المخزن", "الاتجاه", "م²", "كراتين", "بواسطة"], rows=rows)


def bank_deposits(a):
    """الإيداعات البنكية (خزنة ← بنك) — قائمة + أرصدة (الفورم بيتضاف في app.py)."""
    rows_src = fin.bank_moves_list(q=(a.get("q") or "").strip())
    headers = ["رقم", "التاريخ", "البنك", "النوع", "المبلغ", "رقم الحساب", "المرجع", "بواسطة"]
    rows = [_tbl([r["number"], r["date"], r["bank"], r["direction"], f"{r['amount']:,.2f}",
                  r["account_no"], r["ref"], r["by"]]) for r in rows_src]
    bals = fin.bank_balances(); total = sum(b["balance"] for b in bals)
    kpis = [(f"{total:,.0f}", "إجمالي رصيد البنوك", "#1D4ED8")]
    for bb in bals[:3]:
        kpis.append((f"{bb['balance']:,.0f}", bb["bank"], "#059669" if bb["balance"] >= 0 else "#DC2626"))
    return dict(heading="الإيداعات البنكية", hdr_class="#1D4ED8", bank_names=fin.bank_names(),
                subtitle="تحويل النقدية بين الخزنة والبنك (إيداع = خزنة ← بنك، سحب = العكس) + متابعة رصيد كل بنك.",
                kpis=kpis, headers=headers, rows=rows)


def cost_profit(a):
    """تكلفة وربحية الأصناف — للعرض فقط."""
    q = (a.get("q") or "").strip()
    rows_src = sv.item_cost_profit(q)
    headers = ["الكود", "الاسم", "المقاس", "الفرز", "التكلفة/م", "السعر/م", "ربح/م", "الهامش %",
               "الرصيد (م²)", "قيمة بالتكلفة", "قيمة بالبيع", "الربح المتوقع"]
    rows = [_tbl([r["code"], r["name"], r["size"], r["sorting"], f"{r['cost']:,.2f}", f"{r['price']:,.2f}",
                  f"{r['profit']:,.2f}", f"{r['margin']:,.1f}", f"{r['qty']:,.2f}", f"{r['stock_cost']:,.2f}",
                  f"{r['stock_sale']:,.2f}", f"{r['stock_profit']:,.2f}"]) for r in rows_src]
    tc = sum(r["stock_cost"] for r in rows_src); ts = sum(r["stock_sale"] for r in rows_src)
    tp = sum(r["stock_profit"] for r in rows_src); mg = (tp / ts * 100) if ts else 0
    return dict(heading="تكلفة وربحية الأصناف", hdr_class="#D97706",
                subtitle="لكل صنف: التكلفة والسعر وهامش الربح، والرصيد الحالي وقيمته بالتكلفة والبيع.",
                kpis=[(f"{len(rows_src):,}", "عدد الأصناف", "#7C3AED"), (f"{tc:,.0f}", "قيمة المخزون بالتكلفة", "#DC2626"),
                      (f"{ts:,.0f}", "قيمته بالبيع", "#059669"), (f"{tp:,.0f} ({mg:.0f}%)", "الربح المتوقع/الهامش", "#2563EB")],
                headers=headers, rows=rows)


def cashbox(a):
    led = fin.cash_ledger(D1, TODAY())
    return page("يومية حركة الخزينة", "حركة الخزينة اليومية (وارد/صادر/رصيد).", led, "#CA8A04",
                kpis=[(f"{fin.cash_balance():,.2f}", "رصيد الخزينة", "#059669")])


def checks(a):
    return page("وارد الشيكات (أوراق القبض)", "الشيكات الواردة ومواعيد استحقاقها.", fin.checks(), "#CA8A04", cf_entity="payment")


def bank_receipts(a):
    return page("المقبوضات البنكية", "التحويلات والإيداعات البنكية.", fin.bank_receipts(), "#CA8A04", cf_entity="payment")


def customer_statement(a):
    return page("كشف حساب العملاء", "أرصدة ومعاملات العملاء.", col.payments_list(), "#CA8A04", cf_entity="payment")


def customer_withdrawals(a):
    return page("حساب مسحوبات العملاء", "مسحوبات العملاء.", [], "#CA8A04",
                note="اختر عميلاً لعرض مسحوباته.")


def credit_cash(a):
    return page("وارد الصندوق - عملاء آجل", "تحصيل من عملاء آجل نقداً.", fin.credit_cash_receipts(), "#CA8A04")


def suppliers_reg(a):
    from sales.models import Supplier
    from sales import custom_fields as cf
    defs = cf.get_defs("supplier")
    with db.session() as s:
        sups = s.query(Supplier).order_by(Supplier.name).limit(1000).all()
        rows = [_tbl([su.code or "", su.name, su.category or "", su.phone or "", su.governorate or "",
                      f"{(su.opening or 0):,.2f}"] + [cf.read(su).get(d, "") for d in defs]) for su in sups]
    return dict(heading="سجل الموردين الموحّد", subtitle="سجل كل الموردين.",
                headers=["الكود", "اسم المورد", "التصنيف", "التليفون", "المحافظة", "رصيد افتتاحي"] + defs, rows=rows)


def suppliers_acc(a):
    return page("دليل وحسابات الموردين", "أرصدة ومعاملات الموردين.", sup.suppliers_list(), "#CA8A04")


def _purchases(title, cat):
    rows_src = sup.purchases_list() if hasattr(sup, "purchases_list") else []
    return page(title, "فواتير المشتريات.", rows_src, "#CA8A04")


def purch_raw(a):
    return _purchases("مشتريات المواد الخام", "raw")


def purch_spare(a):
    return _purchases("مشتريات قطع الغيار", "spare")


def purch_oil(a):
    return _purchases("مشتريات الزيوت والمحروقات", "oil")


def purch_pack(a):
    return _purchases("مشتريات التعبئة والتغليف", "pack")


def purch_maintenance(a):
    return _purchases("مشتريات الصيانة والإصلاح", "maintenance")


def purch_writing(a):
    return _purchases("مشتريات الكتابة والطباعة", "writing")


def purch_monthly(a):
    return page("اليومية الشهرية للمشتريات", "إجمالي المشتريات شهرياً.",
                sup.purchases_list() if hasattr(sup, "purchases_list") else [], "#CA8A04")


def form41_page(a):
    try:
        data = form41.monthly(TODAY().year, TODAY().month) if hasattr(form41, "monthly") else []
        data = data if isinstance(data, list) else []
    except Exception:
        data = []
    return page("إقرار الخصم (نموذج 41)", "إقرار خصم وتحصيل الضريبة من المنبع.", data, "#CA8A04")


# ============ الشؤون الإدارية (الناقص) ============
def leave_balances(a):
    return page("أرصدة إجازات الموظفين", "أرصدة الإجازات السنوية والعارضة.", hr.leave_balances(), "#0E7490")


def shifts_list(a):
    return page("ورديات الموظفين", "ورديات العاملين.", hr.shifts_list(), "#0E7490")


def clinic(a):
    return page("العيادة والخدمات الطبية", "زيارات العيادة.", hr.clinic_list(), "#0E7490", cf_entity="clinic")


def it_custody(a):
    return page("عهد تكنولوجيا المعلومات", "عهد الأجهزة والأصول.", hr.it_custody_list(), "#0E7490", cf_entity="custody")


def postal_qr(a):
    return page("مراسلات الموظفين (QR)", "خطابات ومراسلات الموظفين.", hr.letters_list(), "#0E7490", cf_entity="letter")


def certificates(a):
    return page("الشهادات والمستخرجات", "الشهادات الصادرة للموظفين.", hr.certificates_list(), "#0E7490")


def entitlements(a):
    return page("الاستحقاقات", "استحقاقات الموظفين.", hr.entitlements(), "#0E7490")


def salary_permits(a):
    return page("تدقيق تعديل المرتبات", "طلبات تعديل المرتب.", hr.salary_permits(), "#0E7490")


def exits(a):
    return page("إذن خروج وعودة", "أذونات الخروج والعودة.", hr.exits_list(), "#0E7490", cf_entity="exit")


def delays(a):
    return page("تسجيل التأخيرات", "تأخيرات الموظفين.",
                hr.delays(TODAY().year, TODAY().month) if hasattr(hr, "delays") else [], "#0E7490")


def effects_stats(a):
    try:
        st = hr.effects_stats(TODAY().year, TODAY().month)
    except Exception:
        st = {}
    rows = [_tbl([k, _fmt(v)]) for k, v in (st.items() if isinstance(st, dict) else [])]
    return dict(heading="إحصائيات المؤثرات", subtitle="إجماليات المؤثرات والجزاءات.",
                headers=["البيان", "القيمة"], rows=rows)


def movement_absence(a):
    return page("حركة الموظفين والغياب", "حركة وغياب الموظفين اليوم.",
                hr.absence_list(D1, TODAY()) if hasattr(hr, "absence_list") else [], "#0E7490")


def live_presence(a):
    lp = hr.live_presence() if hasattr(hr, "live_presence") else {}
    inside = lp.get("inside", []) if isinstance(lp, dict) else []
    rows = [_tbl([n, r.get("code", ""), r.get("name", ""), r.get("dept", "")]) for n, r in enumerate(inside, 1)]
    return dict(heading="من بالداخل الآن", subtitle="الموظفون الموجودون بالداخل حالياً.",
                kpis=[(lp.get("n_inside", 0) if isinstance(lp, dict) else 0, "بالداخل", "#059669"),
                      (lp.get("n_left", 0) if isinstance(lp, dict) else 0, "انصرفوا", "#B45309")],
                headers=["#", "الكود", "الاسم", "القسم"], rows=rows)


def card_registration(a):
    from sales.models import Employee
    with db.session() as s:
        emps = s.query(Employee).limit(400).all()
        rows = [_tbl([e.code, e.name, getattr(e, "card_code", "") or "—", getattr(e, "form_emp", "") or ""]) for e in emps]
    return dict(heading="تسجيل كروت الموظفين", subtitle="أكواد كروت الحضور للموظفين.",
                headers=["الكود", "الاسم", "كود الكارت", "القسم"], rows=rows)


def kiosk(a):
    sw = hr.recent_swipes() if hasattr(hr, "recent_swipes") else []
    return page("محطة الحضور (الكارت)", "آخر تمريرات الكارت على المحطة.", sw, "#0E7490")


def checkout(a):
    return page("تسجيل الانصراف والخروج", "تسجيل انصراف الموظفين.",
                hr.exits_list() if hasattr(hr, "exits_list") else [], "#0E7490")


def comprehensive(a):
    try:
        data = hr.comprehensive(TODAY())
        data = data if isinstance(data, list) else []
    except Exception:
        data = []
    return page("التقرير الشامل", "التقرير الشامل لليوم.", data, "#0E7490")


def effects_month(a):
    from sales.models import EmployeeEffect, Employee
    with db.session() as s:
        q = (s.query(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id)
             .order_by(EmployeeEffect.date.desc()).limit(300).all())
        rows = [_tbl([e.emp_code if hasattr(e, "emp_code") else emp.code, emp.name,
                      {"text": e.effect, "pill": "bad" if e.effect == "غياب" else ""}, str(e.date),
                      e.shift or "—"]) for e, emp in q]
    return dict(heading="مؤثرات العاملين", subtitle="كل مؤثرات العاملين.",
                headers=["الكود", "الاسم", "المؤثر", "التاريخ", "الوردية"], rows=rows)


def effects_inquiry(a):
    return effects_month(a) | {"heading": "استعلام المؤثرات", "subtitle": "استعلام عن مؤثرات موظف."}


def leave_sheet(a):
    return page("صحيفة الإجازات ومطابقة الرصيد", "صحيفة إجازات ومطابقة الأرصدة.",
                hr.leave_balances(), "#0E7490")


def audit_log(a):
    return page("سجل التدقيق", "سجل تدقيق عمليات الشؤون الإدارية.",
                hr.audit_log() if hasattr(hr, "audit_log") else [], "#0E7490")


# ============ مكتب الأمن (الناقص) ============
def gate_machine(a):
    gs = hr.gate_settings() if hasattr(hr, "gate_settings") else {}
    rows = [_tbl([k, _fmt(v)]) for k, v in (gs.items() if isinstance(gs, dict) else [])]
    return dict(heading="ضبط ماكينة الحضور والانصراف", subtitle="إعدادات مواعيد الورديات وماكينة البصمة.",
                headers=["الإعداد", "القيمة"], rows=rows)


def security_exit(a):
    rows_src = [r for r in cycle.deliveries_list()]
    return dict(heading="اعتماد خروج الشحنات", subtitle="اعتماد خروج الشحنات من البوابة.",
                headers=["#", "رقم الإذن", "التاريخ", "العميل", "الحالة", "الكراتين"],
                rows=[_tbl([n, r.get("number", ""), str(r.get("date", "")), r.get("customer", ""),
                            {"text": r.get("status", ""), "pill": _PILL.get(r.get("status", ""), "")},
                            f"{(r.get('boxes') or 0):,.0f}"]) for n, r in enumerate(rows_src, 1)])


# ============ الضرائب / الإدارة (الناقص) ============
def eta_accounts(a):
    cnt = sv.eta_counts() if hasattr(sv, "eta_counts") else {}
    rows = [_tbl([k, _fmt(v)]) for k, v in (cnt.items() if isinstance(cnt, dict) else [])]
    return dict(heading="حسابات الضرائب", subtitle="ملخص حسابات الضرائب والفوترة الإلكترونية.",
                headers=["البيان", "القيمة"], rows=rows)


def reports_page(a):
    return dict(heading="التقارير", subtitle="تقارير النظام الجاهزة.",
                headers=["التقرير"], rows=[_tbl([x]) for x in
                ["آخر اليوم", "تقرير الوردية", "مقارنة شهرية", "كشف حساب عميل", "منصرف صنف", "المخزون"]],
                note="التقارير التفصيلية تُفتح من شاشاتها المختصة.")


def manager_board(a):
    d = sv.dashboard_stats() or {}
    g = lambda k: d.get(k) or 0
    rows = [_tbl([k, v]) for k, v in [
        ("مبيعات اليوم", f"{g('sales_today'):,.2f}"), ("فواتير اليوم", g('inv_today')),
        ("مُرسل للضرائب", g('sent_today')), ("عملاء الشهر", g('customers_month'))]]
    return dict(heading="لوحة المدير", hdr_class="teal", subtitle="مؤشرات الأداء المالي.",
                kpis=[(f"{g('sales_today'):,.0f}", "مبيعات اليوم", "#7C3AED"),
                      (g('inv_today'), "فواتير اليوم", "#0E7490")],
                headers=["البيان", "القيمة"], rows=rows)


def chat_page(a):
    return dict(heading="الرسائل والمحادثات", subtitle="رسائل داخلية بين المستخدمين.",
                headers=["—"], rows=[], note="لا توجد رسائل جديدة.")


def profile_page(a):
    return dict(heading="الملف الشخصي", subtitle="بيانات المستخدم الحالي.",
                headers=["—"], rows=[], note="بيانات حسابك تظهر هنا.")


def settings_page(a):
    from sales.models import Setting
    with db.session() as s:
        st = s.query(Setting).limit(100).all()
        rows = [_tbl([getattr(x, "key", ""), getattr(x, "value", "")]) for x in st]
    return dict(heading="الإعدادات", subtitle="إعدادات النظام.", headers=["المفتاح", "القيمة"], rows=rows)


def audit_full(a):
    try:
        data = rep.run("audit") if hasattr(rep, "run") else []
        data = data if isinstance(data, list) else []
    except Exception:
        data = []
    return page("سجل الحركات", "سجل كل حركات النظام.", data or (hr.audit_log(hr_only=False) if hasattr(hr, "audit_log") else []), "#7C3AED")


# ====== الخريطة الكاملة: مفتاح → دالة ======
PAGES_FULL = {
    "items": items_catalog, "price_edit": price_edit, "items_gs1": items_gs1,
    "customers_local": customers_local, "approve_local": approve_local, "issue_local": issue_invoice,
    "deliveries_archive": deliveries_archive, "item_inquiry": item_inquiry, "review_local": review_deliveries,
    "invoices_local": invoices_local, "returns": returns,
    "issue_cash": issue_cash, "review_cash": review_cash,
    "customers_export": customers_export, "cps": cps, "export_invoice": export_invoice,
    "export_review": export_review, "fx_rate": fx_rate, "export_prices": export_prices,
    "fin_cash_in": cash_in, "fin_cash_out": cash_out, "fin_cashbox": cashbox, "fin_checks": checks,
    "fin_bank": bank_receipts, "fin_statement": customer_statement, "fin_withdrawals": customer_withdrawals,
    "fin_credit_cash": credit_cash, "sup_register": suppliers_reg, "sup_accounts": suppliers_acc,
    "purch_raw": purch_raw, "purch_spare": purch_spare, "purch_oil": purch_oil, "purch_pack": purch_pack,
    "purch_monthly": purch_monthly, "form41": form41_page,
    "hr_leave_balances": leave_balances, "hr_shifts": shifts_list, "hr_clinic": clinic,
    "hr_it_custody": it_custody, "hr_postal": postal_qr, "hr_certificates": certificates,
    "hr_entitlements": entitlements, "hr_salary_permits": salary_permits, "hr_exits": exits,
    "hr_delays": delays, "hr_effects_stats": effects_stats, "hr_movement": movement_absence,
    "hr_live": live_presence, "hr_cards": card_registration, "hr_kiosk": kiosk, "hr_checkout": checkout,
    "hr_comprehensive": comprehensive, "hr_effects_all": effects_month, "hr_effects_inquiry": effects_inquiry,
    "hr_leave_sheet": leave_sheet, "hr_audit": audit_log,
    "gate_machine": gate_machine, "security_exit": security_exit,
    "eta_accounts": eta_accounts, "reports": reports_page, "manager": manager_board,
    "chat": chat_page, "profile": profile_page, "settings": settings_page, "audit_full": audit_full,
}

# ====== القائمة الكاملة مطابقة للـEXE (المجموعة، الأيقونة، اللون، [(مفتاح، اسم)]) ======
FULL_NAV = [
    ("المبيعات المحلية", "📄", "#2563EB", [
        ("items", "دليل أصناف المبيعات"), ("price_edit", "تعديل أسعار الأصناف"),
        ("items_gs1", "دليل أصناف المبيعات (GS1)"), ("customers_local", "الوكلاء محلي (العملاء)"),
        ("local_permits", "تصاريح مبيعات آجل"), ("approve_local", "اعتماد تصاريح البيع المحلي"),
        ("deliveries", "إذون تسليم مبيعات محلي"), ("issue_local", "إصدار إذن التسليم والفاتورة"),
        ("deliveries_archive", "إذون تسليم محلي (الأرشيف)"), ("item_inquiry", "استعلام منصرف الأصناف بإذون"),
        ("review_local", "مراجعة إذون تسليم المبيعات آجل"), ("invoices_local", "فواتير المبيعات المحلية"),
        ("returns", "المرتجعات")]),
    ("المبيعات النقدية", "💵", "#059669", [
        ("cash_permits", "تصاريح مبيعات نقدي"), ("issue_cash", "إصدار إذن التسليم والفاتورة نقدي"),
        ("review_cash", "مراجعة وفوترة النقدي")]),
    ("مبيعات التصدير", "🌐", "#0891B2", [
        ("customers_export", "الوكلاء تصدير (العملاء)"), ("export_permits", "تصاريح مبيعات التصدير"),
        ("cps", "إذون مخزن التصدير (CPS)"), ("export_invoice", "مراجعة وفوترة التصدير"),
        ("export_review", "مراجعة التصدير (المالية)"), ("fx_rate", "سعر صرف العملة (الدولار)"),
        ("export_prices", "قائمة أسعار التصدير")]),
    ("المخازن", "📦", "#D97706", [
        ("deliveries", "صرف وتسليم المبيعات"), ("stock", "أرصدة المخزون"), ("warehouse_transfer", "تحويل بين المخازن"), ("warehouse_stocktake", "جرد المخزن"), ("spare_parts", "مخزون قطع الغيار"), ("cost_profit", "تكلفة وربحية الأصناف")]),
    ("الإدارة المالية والحسابات", "🏦", "#CA8A04", [
        ("fin_cash_in", "وارد الصندوق"), ("fin_cash_out", "صادر الصندوق"), ("fin_cashbox", "يومية حركة الخزينة"),
        ("fin_checks", "وارد الشيكات (أوراق القبض)"), ("fin_bank", "المقبوضات البنكية"),
        ("bank_deposits", "الإيداعات البنكية (خزنة ← بنك)"),
        ("fin_statement", "كشف حساب العملاء"), ("fin_withdrawals", "حساب مسحوبات العملاء"),
        ("fin_credit_cash", "وارد الصندوق - عملاء آجل"),
        ("::sub", "يومية المشتريات والموردين", [
            ("sup_register", "سجل الموردين الموحّد"), ("sup_accounts", "دليل وحسابات الموردين"),
            ("purch_raw", "مشتريات المواد الخام"), ("purch_spare", "مشتريات قطع الغيار"),
            ("purch_oil", "مشتريات الزيوت والمحروقات"), ("purch_pack", "مشتريات التعبئة والتغليف"),
            ("purch_maintenance", "مشتريات الصيانة والإصلاح"), ("purch_writing", "مشتريات الكتابة والطباعة"),
            ("purch_monthly", "اليومية الشهرية للمشتريات"), ("form41", "إقرار الخصم (نموذج 41)")]),
        ("manager", "لوحة المدير")]),
    ("الشؤون الإدارية", "👥", "#0E7490", [
        ("hr_directory", "دليل شؤون الموظفين"), ("hr_alerts", "لوحة التنبيهات"),
        ("hr_tasqeen", "تحليل التسكين (داش بورد)"), ("hr_cards", "تسجيل كروت الموظفين"),
        ("hr_kiosk", "محطة الحضور (الكارت)"), ("hr_live", "من بالداخل الآن"),
        ("hr_postal", "مراسلات الموظفين (QR)"), ("hr_comprehensive", "التقرير الشامل"),
        ("hr_effects_all", "مؤثرات الموظفين"), ("hr_effects", "تسجيل المؤثرات والجزاءات"),
        ("hr_effects_stats", "إحصائيات المؤثرات"), ("hr_movement", "حركة الموظفين والغياب"),
        ("hr_delays", "تسجيل التأخيرات"), ("hr_effects_inquiry", "استعلام المؤثرات"),
        ("hr_checkout", "تسجيل الانصراف والخروج"), ("hr_exits", "إذن خروج وعودة"),
        ("hr_leave_balances", "أرصدة إجازات الموظفين"), ("hr_leave_sheet", "صحيفة الإجازات ومطابقة الرصيد"),
        ("hr_warnings", "سجل الإنذارات والجزاءات"), ("hr_certificates", "الشهادات والمستخرجات"),
        ("hr_sheets", "كشوف وبطاقات"),
        ("hr_shifts", "ورديات الموظفين"), ("hr_entitlements", "الاستحقاقات"), ("hr_salary_permits", "تدقيق تعديل المرتبات"),
        ("hr_audit", "سجل التدقيق")]),
    ("عهد تكنولوجيا المعلومات", "💻", "#0E7490", [
        ("hr_it_custody", "عهد تكنولوجيا المعلومات")]),
    ("العيادة والخدمات الطبية", "🏥", "#0E7490", [
        ("hr_clinic", "العيادة والخدمات الطبية")]),
    ("مكتب الأمن", "🛡", "#DC2626", [
        ("gate_attendance", "بيان دخول الموظفين (حضور)"), ("gate_machine", "ضبط ماكينة الحضور والانصراف"),
        ("security_exit", "اعتماد خروج الشحنات"), ("gate_dispatch", "بيان منصرف مكتب أمن البوابة"),
        ("gate_export_cars", "سيارات التصدير بالدول (خروج)")]),
    ("الضرائب", "🧾", "#DB2777", [
        ("eta", "الفواتير الإلكترونية"), ("eta_accounts", "حسابات الضرائب")]),
    ("الإدارة", "⚙", "#7C3AED", [
        ("manager", "لوحة المدير"), ("chat", "الرسائل والمحادثات"), ("profile", "الملف الشخصي"),
        ("reports", "التقارير"), ("admin_users", "المستخدمين والصلاحيات"),
        ("custom_fields", "الحقول الإضافية"), ("audit_full", "سجل الحركات"), ("settings", "الإعدادات"),
        ("web_conn", "إعدادات الاتصال بقاعدة البيانات"), ("data_migrate", "نقل / دمج بيانات من قاعدة محلية")]),
]
