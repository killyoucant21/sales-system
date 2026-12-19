"""منطق البرنامج (من غير أي كود واجهة) — الواجهة وأي نسخة ويب بعدين بيستخدموا نفس الدوال."""
from __future__ import annotations
import datetime as dt
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import select, func
from . import db
from .models import Setting, User, Customer, Item, Invoice, InvoiceLine, Warehouse
from .security import hash_password, check_password, PERMS


def r2(x) -> float:
    return float(Decimal(str(x or 0)).quantize(Decimal("0.01"), ROUND_HALF_UP))


# ------------------------------------------------------------------ إعدادات
def get_setting(key, default=""):
    with db.session() as s:
        o = s.get(Setting, key)
        return o.value if o else default


def set_settings(values: dict):
    with db.session() as s:
        for k, v in values.items():
            o = s.get(Setting, k)
            if o: o.value = str(v)
            else: s.add(Setting(key=k, value=str(v)))
        s.commit()


# ------------------------------------------------------------------ مستخدمين
def users_count():
    with db.session() as s:
        return s.scalar(select(func.count(User.id))) or 0


def create_user(username, password, full_name="", is_admin=False, perms=()):
    username = username.strip()
    if not username or len(password) < 4:
        raise ValueError("اسم المستخدم مطلوب والباسورد 4 حروف على الأقل")
    with db.session() as s:
        if s.scalar(select(User).where(User.username == username)):
            raise ValueError("اسم المستخدم ده موجود")
        u = User(username=username, full_name=full_name, pw_hash=hash_password(password), is_admin=is_admin,
                 perms=",".join(p for p in perms if p in PERMS))
        s.add(u); s.commit(); return u.id


def login(username, password):
    with db.session() as s:
        u = s.scalar(select(User).where(User.username == username.strip(), User.active == True))  # noqa
        if u and check_password(password, u.pw_hash):
            return u
    return None


def can(user, perm) -> bool:
    return bool(user and (user.is_admin or perm in (user.perms or "").split(",")))


def update_user(uid, full_name=None, perms=None, is_admin=None, active=None, new_password=None):
    with db.session() as s:
        u = s.get(User, uid)
        if full_name is not None: u.full_name = full_name
        if perms is not None: u.perms = ",".join(p for p in perms if p in PERMS)
        if is_admin is not None: u.is_admin = is_admin
        if active is not None: u.active = active
        if new_password:
            if len(new_password) < 4: raise ValueError("الباسورد 4 حروف على الأقل")
            u.pw_hash = hash_password(new_password)
        if not (u.is_admin and u.active):
            others = s.scalar(select(func.count(User.id)).where(User.id != uid, User.is_admin == True, User.active == True))  # noqa
            if not others: raise ValueError("لازم يفضل مدير واحد نشط على الأقل")
        s.commit()


# ------------------------------------------------------------------ استيراد Excel
def _rows(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    it = ws.iter_rows(values_only=True)
    hdr = [str(h).strip() if h is not None else "" for h in next(it)]
    for r in it:
        if any(v not in (None, "") for v in r):
            yield {hdr[i]: r[i] for i in range(min(len(hdr), len(r))) if hdr[i]}
    wb.close()


def _t(v):
    if v is None: return ""
    if isinstance(v, float) and v.is_integer(): v = int(v)
    return str(v).strip()


def _f(v):
    try: return float(v)
    except (TypeError, ValueError): return 0.0


# أسماء الأعمدة المقبولة (الملف الجديد + الملف القديم)
ITEM_COLS = {
    "code": ("كود الصنف", "كود"), "gs1": ("باركود GS1", "GS1"), "name": ("اسم الصنف", "الاسم"), "size": ("المقاس",),
    "category": ("الفئة العامة",), "kind": ("النوع", "التصنيف"), "sorting": ("الفرز",), "pricing_spec": ("مواصفات التسعير",),
    "color": ("اللون",), "tiles": ("البلاطات",), "meters": ("المتر", "السعه المترية", "السعة المترية"), "price": ("السعر",),
    "status": ("الحالة",), "added": ("تاريخ الإضافة",),
}


def import_items(path):
    """بيستورد/بيحدّث الأصناف من Excel (على أساس الكود). بيرجّع dict بالإحصائيات."""
    pick = lambda row, key: next((row[c] for c in ITEM_COLS[key] if c in row), None)
    new = upd = skipped = 0; dup = []; seen = set()
    with db.session() as s:
        existing = {i.code: i for i in s.scalars(select(Item))}
        for row in _rows(path):
            code = _t(pick(row, "code"))
            if not code: skipped += 1; continue
            if code in seen: dup.append(code)
            seen.add(code)
            vals = dict(gs1=_t(pick(row, "gs1")), name=_t(pick(row, "name")), size=_t(pick(row, "size")),
                        category=_t(pick(row, "category")), kind=_t(pick(row, "kind")), sorting=_t(pick(row, "sorting")),
                        pricing_spec=_t(pick(row, "pricing_spec")), color=_t(pick(row, "color")),
                        tiles_per_box=_f(pick(row, "tiles")), meters_per_box=_f(pick(row, "meters")),
                        price=_f(pick(row, "price")), active=_t(pick(row, "status")) != "معطل",
                        added_at=_t(pick(row, "added"))[:16])
            o = existing.get(code)
            if o:
                for k, v in vals.items():
                    if k == "price" and not v: continue          # ملف قديم مفيهوش سعر: ما نمسحش السعر
                    setattr(o, k, v)
                upd += 1
            else:
                o = Item(code=code, **vals); s.add(o); existing[code] = o; new += 1
        s.commit()
    return dict(new=new, updated=upd, skipped=skipped, duplicates=dup)


def import_customers(path):
    new = upd = 0
    pick = lambda row, *names: next((row[c] for c in names if c in row), None)
    with db.session() as s:
        existing = {(c.tax_id or c.name): c for c in s.scalars(select(Customer))}
        for row in _rows(path):
            name = _t(pick(row, "اسم العميل", "الاسم"))
            if not name: continue
            tax = _t(pick(row, "الرقم الضريبي", "الرقم الضريبي/القومي", "الرقم الضريبى"))
            rt = _t(pick(row, "نوع المستلم"))
            rt = "B" if rt.startswith("B") or "شركة" in rt else "P"
            vals = dict(name=name, tax_id=tax, receiver_type=rt, governorate=_t(pick(row, "المحافظة")),
                        address=_t(pick(row, "العنوان")), phone=_t(pick(row, "التليفون", "الهاتف")))
            o = existing.get(tax or name)
            if o:
                for k, v in vals.items():
                    if v: setattr(o, k, v)
                upd += 1
            else:
                o = Customer(**vals); s.add(o); existing[tax or name] = o; new += 1
        s.commit()
    return dict(new=new, updated=upd)


# ------------------------------------------------------------------ الفواتير
def calc_line(qty, price, discount_pct=0.0, vat_rate=14.0):
    gross = r2(_f(qty) * _f(price))
    net = r2(gross * (1 - _f(discount_pct) / 100))
    vat = r2(net * _f(vat_rate) / 100)
    return dict(net=net, vat=vat, total=r2(net + vat), gross=gross)


def calc_totals(lines):
    sub = r2(sum(l["gross"] for l in lines)); net = r2(sum(l["net"] for l in lines))
    vat = r2(sum(l["vat"] for l in lines))
    return dict(subtotal=sub, discount=r2(sub - net), net=net, vat=vat, total=r2(net + vat))


def next_number(s) -> str:
    prefix = (s.get(Setting, "inv_prefix").value if s.get(Setting, "inv_prefix") else "A-")
    o = s.get(Setting, "inv_next")
    n = int(o.value or 1)
    while s.scalar(select(Invoice.id).where(Invoice.number == f"{prefix}{n}")):
        n += 1
    return f"{prefix}{n}", n, o


def save_invoice(data: dict, lines: list, user_name="", invoice_id=None):
    """data: date, customer_id, warehouse_id, payment, notes, status — lines: list of dict (code, qty, unit_price, ...)"""
    if not data.get("customer_id"): raise ValueError("اختار العميل")
    clean = [l for l in lines if (l.get("code") or "").strip() and _f(l.get("qty")) > 0]
    if not clean: raise ValueError("الفاتورة فاضية — ضيف صنف بكمية")
    with db.session() as s:
        if invoice_id:
            inv = s.get(Invoice, invoice_id)
            if inv.status != "مسودة": raise ValueError("الفاتورة دي مش مسودة — مينفعش تتعدّل")
            inv.lines.clear(); s.flush()
        else:
            number, n, cnt = next_number(s)
            inv = Invoice(number=number, created_by=user_name); s.add(inv)
            cnt.value = str(n + 1)
        inv.date = data["date"]; inv.customer_id = data["customer_id"]; inv.warehouse_id = data.get("warehouse_id")
        inv.payment = data.get("payment", "آجل"); inv.notes = data.get("notes", ""); inv.status = data.get("status", "مسودة")
        calc = []
        for i, l in enumerate(clean, 1):
            vr = _f(l.get("vat_rate", 14)); c = calc_line(l["qty"], l["unit_price"], l.get("discount_pct", 0), vr)
            calc.append(c)
            inv.lines.append(InvoiceLine(line_no=i, item_id=l.get("item_id"), code=l["code"].strip(), gs1=l.get("gs1", ""),
                                         description=l.get("description", ""), size=l.get("size", ""), sorting=l.get("sorting", ""),
                                         color=l.get("color", ""), boxes=_f(l.get("boxes")), qty=_f(l["qty"]),
                                         unit_price=_f(l["unit_price"]), discount_pct=_f(l.get("discount_pct")),
                                         net=c["net"], vat_rate=vr, vat=c["vat"], total=c["total"]))
        t = calc_totals(calc)
        inv.subtotal, inv.discount, inv.vat, inv.total = t["subtotal"], t["discount"], t["vat"], t["total"]
        s.commit()
        return inv.id


def set_status(invoice_id, status):
    with db.session() as s:
        inv = s.get(Invoice, invoice_id)
        if inv.status == "ملغاة": raise ValueError("الفاتورة ملغاة بالفعل")
        inv.status = status; s.commit()


def delete_draft(invoice_id):
    with db.session() as s:
        inv = s.get(Invoice, invoice_id)
        if inv.status != "مسودة": raise ValueError("الحذف للمسودات بس — الفاتورة النهائية بتتلغي")
        s.delete(inv); s.commit()


def seed_customers_if_empty():
    """أول تشغيل: يضيف العملاء الجاهزين (assets/customers_seed.xlsx) لو جدول العملاء فاضي"""
    import os
    p = db.resource("assets", "customers_seed.xlsx")
    with db.session() as s:
        if s.scalar(select(func.count(Customer.id))) or not os.path.exists(p): return 0
    return import_customers(p)["new"]


# ------------------------------------------------------------------ استيراد المخازن
def import_warehouses(path):
    """ملف فيه عمود «المخزن» (أو «اسم المخزن»). بيضيف الجديد بس."""
    new = 0
    with db.session() as s:
        have = {w.name for w in s.scalars(select(Warehouse))}
        for row in _rows(path):
            name = _t(next((row[c] for c in ("المخزن", "اسم المخزن", "الاسم") if c in row), None))
            if name and name not in have:
                s.add(Warehouse(name=name)); have.add(name); new += 1
        s.commit()
    return dict(new=new)


# ------------------------------------------------------------------ استيراد / تصدير الفواتير
INVOICE_IMPORT_COLS = ["رقم الفاتورة في الملف", "التاريخ", "العميل", "الرقم الضريبي للعميل", "المخزن", "الدفع",
                       "كود الصنف", "الكراتين", "الكمية م2", "السعر", "الخصم %", "ملاحظات"]


def invoice_template_rows():
    return [["1", dt.date.today().isoformat(), "اسم العميل زي ما هو في البرنامج", "", "المخزن الرئيسي", "آجل",
             "كود الصنف", "", "100", "250", "0", ""]]


def _date(v):
    if isinstance(v, dt.datetime): return v.date()
    if isinstance(v, dt.date): return v
    t = _t(v)
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
        try: return dt.datetime.strptime(t, fmt).date()
        except ValueError: pass
    return dt.date.today()


def import_invoices(path, user_name=""):
    """كل صف = سطر صنف. الصفوف اللي ليها نفس «رقم الفاتورة في الملف» بتبقى فاتورة واحدة.
    الفواتير بتدخل «مسودة» بأرقام البرنامج نفسه، عشان تتراجع قبل ما تبقى نهائية."""
    pick = lambda row, *names: next((row[c] for c in names if c in row and row[c] not in (None, "")), None)
    groups, errors = {}, []
    with db.session() as s:
        items = {i.code: i for i in s.scalars(select(Item))}
        custs = list(s.scalars(select(Customer)))
        by_tax = {c.tax_id: c for c in custs if c.tax_id}; by_name = {c.name.strip(): c for c in custs}
        whs = {w.name: w.id for w in s.scalars(select(Warehouse))}
    for n, row in enumerate(_rows(path), start=2):
        key = _t(pick(row, "رقم الفاتورة في الملف", "رقم الفاتورة")) or f"صف{n}"
        code = _t(pick(row, "كود الصنف", "الكود"))
        it = items.get(code)
        if not it: errors.append(f"صف {n}: الصنف «{code}» مش موجود في الأصناف"); continue
        g = groups.get(key)
        if g is None:
            tax = _t(pick(row, "الرقم الضريبي للعميل", "الرقم الضريبي")); name = _t(pick(row, "العميل", "اسم العميل"))
            c = by_tax.get(tax) or by_name.get(name)
            if not c: errors.append(f"صف {n}: العميل «{name or tax}» مش موجود في العملاء"); continue
            g = groups[key] = dict(data=dict(date=_date(pick(row, "التاريخ")), customer_id=c.id,
                                             warehouse_id=whs.get(_t(pick(row, "المخزن"))), payment=_t(pick(row, "الدفع")) or "آجل",
                                             notes=(_t(pick(row, "ملاحظات")) + f" (مستورد من Excel: {key})").strip(), status="مسودة"),
                                   lines=[])
        price = _f(pick(row, "السعر")) or it.price
        g["lines"].append(dict(item_id=it.id, code=it.code, gs1=it.gs1, description=it.name, size=it.size, sorting=it.sorting,
                               color=it.color, boxes=_f(pick(row, "الكراتين")), qty=_f(pick(row, "الكمية م2", "الكمية")),
                               unit_price=price, discount_pct=_f(pick(row, "الخصم %", "الخصم")),
                               vat_rate=_f(get_setting("vat_rate", "14"))))
    created = []
    for key, g in groups.items():
        try: created.append(save_invoice(g["data"], g["lines"], user_name))
        except ValueError as e: errors.append(f"فاتورة {key}: {e}")
    return dict(created=len(created), errors=errors)


INVOICE_HEAD = ["رقم الفاتورة", "التاريخ", "العميل", "الرقم الضريبي للعميل", "المخزن", "الدفع", "الحالة",
                "الإجمالي قبل الخصم", "الخصم", "الضريبة", "الإجمالي"]
LINE_HEAD = ["رقم الفاتورة", "م", "كود الصنف", "GS1", "الصنف", "المقاس", "الفرز", "اللون", "الكراتين", "الكمية م2",
             "السعر", "الخصم %", "الصافي", "الضريبة", "الإجمالي"]


def invoices_export_data(invoice_ids):
    """بيرجّع شيتين: الفواتير + بنودها (لتصدير فاتورة واحدة أو أكتر)"""
    from sqlalchemy.orm import selectinload
    with db.session() as s:
        invs = list(s.scalars(select(Invoice).where(Invoice.id.in_(list(invoice_ids)))
                              .options(selectinload(Invoice.lines), selectinload(Invoice.customer), selectinload(Invoice.warehouse))
                              .order_by(Invoice.date, Invoice.id)))
        heads = [[i.number, i.date.isoformat(), i.customer.name, i.customer.tax_id, i.warehouse.name if i.warehouse else "",
                  i.payment, i.status, i.subtotal, i.discount, i.vat, i.total] for i in invs]
        lines = [[i.number, l.line_no, l.code, l.gs1, l.description, l.size, l.sorting, l.color, l.boxes, l.qty,
                  l.unit_price, l.discount_pct, l.net, l.vat, l.total] for i in invs for l in i.lines]
    return heads, lines
