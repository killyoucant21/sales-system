"""منطق البرنامج (من غير أي كود واجهة) — الواجهة وأي نسخة ويب بعدين بيستخدموا نفس الدوال."""
from __future__ import annotations
import datetime as dt
from decimal import Decimal, ROUND_HALF_UP
from sqlalchemy import select, func
from . import db
from .models import Setting, User, Customer, Item, Invoice, InvoiceLine, Warehouse, StockMove, EtaSendLog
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


SHIFTS = {1: ("الوردية الأولى", "07:30", "15:00"), 2: ("الوردية التانية", "15:00", "22:30"), 3: ("الوردية التالتة", "22:30", "07:30")}
SHIFT_LIMITED = ()        # مفيش تقييد بالوردية — الصلاحية بس هي اللي بتتحكم (أي وقت)


def current_shift(now=None) -> int:
    t = (now or dt.datetime.now()).strftime("%H:%M")
    if "07:30" <= t < "15:00": return 1
    if "15:00" <= t < "22:30": return 2
    return 3


def shift_label(n) -> str:
    nm, a, b = SHIFTS[n]; return f"{nm} ({a} – {b})"


def can(user, perm, now=None) -> bool:
    if not user: return False
    if user.is_admin: return True
    if perm not in (user.perms or "").split(","): return False
    sh = (getattr(user, "review_shifts", "") or "").strip()
    if perm in SHIFT_LIMITED and sh:
        return str(current_shift(now)) in sh.split(",")
    return True


def has_perm(user, perm) -> bool:
    """عنده الصلاحية (من غير ما نبص على الوردية) — للعرض بس؛ التنفيذ بيتشيك بـ can()"""
    return bool(user and (user.is_admin or perm in (user.perms or "").split(",")))


def shift_block_msg(user, what="المراجعة") -> str:
    sh = [int(x) for x in (getattr(user, "review_shifts", "") or "").split(",") if x.strip().isdigit()]
    return (f"صلاحية {what} عندك في " + " و".join(shift_label(n) for n in sh) + " بس — دلوقتي " + shift_label(current_shift())) if sh else f"مالكش صلاحية {what}"


def update_user(uid, full_name=None, perms=None, is_admin=None, active=None, new_password=None, review_shifts=None,
                email=None, job_title=None, inv_scope=None, old_password=None, photo=None):
    with db.session() as s:
        u = s.get(User, uid)
        if review_shifts is not None: u.review_shifts = ",".join(str(x) for x in sorted({int(x) for x in review_shifts}) if x in (1, 2, 3))
        if photo is not None: u.photo = photo
        if email is not None: u.email = email.strip()
        if job_title is not None: u.job_title = job_title.strip()
        if inv_scope is not None and inv_scope in ("local", "export", "both"): u.inv_scope = inv_scope
        if new_password and old_password is not None:   # تغيير المستخدم لباسوره بنفسه — لازم القديم يكون صح
            if not check_password(old_password, u.pw_hash): raise ValueError("كلمة المرور الحالية غلط")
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
def _rows(path, expected=()):
    """صفوف أي ملف جداول (xlsx/xls/xlsb/ods/csv/html…) — شوف table_reader"""
    from .table_reader import read_rows
    return read_rows(path, expected)


SORTINGS = ["أول", "ثاني", "تجاري", "رابع"]


def canon_sorting(v) -> str:
    """توحيد كتابة الفرز: اول/أول/فرز اول/1 → أول … (اللي مش معروف بيفضل زي ما هو)"""
    t = str(v or "").strip()
    if not t: return ""
    u = t.replace("ى", "ي").replace("أ", "ا").replace("إ", "ا")
    if u in ("1", "A") or "اول" in u: return "أول"
    if u in ("2", "B") or "ثاني" in u or "تاني" in u: return "ثاني"
    if u in ("3", "C") or "تجار" in u: return "تجاري"
    if u in ("4", "D") or "رابع" in u: return "رابع"
    return t


def normalize_sortings() -> int:
    """بيوحّد الفرز في الأصناف والسطور القديمة (بيتشغّل مع فتح البرنامج — سريع ومش بيلمس حاجة متوحّدة)"""
    from .models import PermitLine, DeliveryLine, InvoiceLine
    n = 0
    with db.session() as s:
        for M in (Item, PermitLine, DeliveryLine, InvoiceLine):
            vals = [v for (v,) in s.execute(select(M.sorting).distinct()) if v and canon_sorting(v) != v]
            for v in vals:
                n += s.query(M).filter(M.sorting == v).update({M.sorting: canon_sorting(v)}, synchronize_session=False)
        s.commit()
    return n


def _t(v):
    if v is None: return ""
    if isinstance(v, float) and v.is_integer(): v = int(v)
    return str(v).strip()


def _f(v):
    from .table_reader import to_number
    return to_number(v)


# أسماء الأعمدة المقبولة (الملف الجديد + الملف القديم)
ITEM_COLS = {
    "code": ("كود الصنف", "كود"), "gs1": ("باركود GS1", "GS1"), "name": ("اسم الصنف", "الاسم"), "size": ("المقاس",),
    "category": ("الفئة العامة",), "kind": ("النوع", "التصنيف"), "sorting": ("الفرز",), "pricing_spec": ("مواصفات التسعير",),
    "color": ("اللون",), "tiles": ("البلاطات",), "meters": ("المتر", "السعه المترية", "السعة المترية"), "price": ("السعر", "السعر (ج.م)"), "price_usd": ("السعر بالدولار", "سعر التصدير ($)", "السعر ($)"),
    "min_stock": ("حد الطلب (م2)", "حد الطلب", "الحد الأدنى"), "status": ("الحالة",), "added": ("تاريخ الإضافة",),
}


ITEM_EDITABLE_FIELDS = {"price", "price_usd", "min_stock"}


def set_item_field(item_id, field, value):
    """تعديل حقل رقمي مسموح على صنف مباشرة (مثلاً سعر التصدير بالدولار من دليل أصناف التصدير).
    بيسجّل تغيير السعر في سجل الأسعار لو كان السعر المحلي. بيرجّع True لو اتعدّل."""
    if field not in ITEM_EDITABLE_FIELDS: return False
    if field == "price":
        from . import cycle as cy
        return cy.set_item_price(item_id, value)
    with db.session() as s:
        it = s.get(Item, item_id)
        if not it: return False
        setattr(it, field, round(float(value or 0), 2)); s.commit(); return True


def delete_items(ids):
    """بيحذف الأصناف المحددة. اللي عليهم حركات (فواتير/تصاريح/إذون) مابيتحذفوش عشان الروابط متبوظش — بيتعملوا «معطل».
    بيرجّع (عدد المحذوف، عدد المعطّل)."""
    from sqlalchemy.exc import IntegrityError
    deleted = skipped = 0
    with db.session() as s:
        for iid in ids:
            it = s.get(Item, iid)
            if not it:
                continue
            try:
                with s.begin_nested():          # savepoint لكل صنف لوحده
                    s.delete(it); s.flush()
                deleted += 1
            except IntegrityError:
                it = s.get(Item, iid)
                if it:
                    it.active = False
                skipped += 1
        s.commit()
    return deleted, skipped


def import_items(path, apply=True):
    """بيستورد/بيحدّث الأصناف من Excel (على أساس الكود). apply=False: معاينة من غير حفظ."""
    pick = lambda row, key: next((row[c] for c in ITEM_COLS[key] if c in row), None)
    new = upd = skipped = 0; dup = []; seen = set(); errors = []; preview = []
    with db.session() as s:
        existing = {i.code: i for i in s.scalars(select(Item))}
        for n, row in enumerate(_rows(path, [c for v in ITEM_COLS.values() for c in v]), start=2):
            code = _t(pick(row, "code"))
            if not code:
                if any(_t(v) for v in row.values()): errors.append(f"سطر {n}: كود الصنف فاضي")
                skipped += 1; continue
            if code in seen: dup.append(code); errors.append(f"سطر {n}: الكود {code} متكرر في الملف (هياخد آخر سطر)")
            seen.add(code)
            vals = dict(gs1=_t(pick(row, "gs1")), name=_t(pick(row, "name")), size=_t(pick(row, "size")),
                        category=_t(pick(row, "category")), kind=_t(pick(row, "kind")), sorting=canon_sorting(_t(pick(row, "sorting"))),
                        pricing_spec=_t(pick(row, "pricing_spec")), color=_t(pick(row, "color")),
                        tiles_per_box=_f(pick(row, "tiles")), meters_per_box=_f(pick(row, "meters")),
                        price=_f(pick(row, "price")), price_usd=_f(pick(row, "price_usd")), min_stock=_f(pick(row, "min_stock")), active=_t(pick(row, "status")) != "معطل",
                        added_at=_t(pick(row, "added"))[:16])
            o = existing.get(code)
            if not o and not vals["name"]: errors.append(f"سطر {n}: صنف جديد ({code}) من غير اسم"); continue
            preview.append(("تحديث" if o else "جديد", code, vals["name"] or (o.name if o else ""),
                            f"{vals['price']:,.2f} ج.م" if vals["price"] else "", f"$ {vals['price_usd']:,.2f}" if vals["price_usd"] else ""))
            if o:
                upd += 1
                if apply:
                    for k, v in vals.items():
                        if k in ("price", "price_usd", "min_stock") and not v: continue   # ملف مفيهوش السعر: ما نمسحش السعر الموجود
                        setattr(o, k, v)
            else:
                new += 1
                if apply: o = Item(code=code, **vals); s.add(o); existing[code] = o
                else: existing[code] = Item(code=code)
        if apply: s.commit()
        else: s.rollback()
    return dict(new=new, updated=upd, skipped=skipped, duplicates=dup, errors=errors, preview=preview)


def import_gs1(path, apply=True, create_missing=False):
    """استيراد ملف باركود GS1 الرسمي (اللي بينزل من مصلحة GS1) — بيربط كل باركود بصنفه عن طريق «Sku Number» = كود الصنف.
    بيحدّث الـ GS1 للأصناف الموجودة، وبيملا الاسم/المقاس/المتر لو كانوا فاضيين عند الصنف. الأصناف اللي مش موجودة بتتعدّى (إلا لو create_missing)."""
    # أسماء أعمدة ملف GS1 (إنجليزي) + البديل العربي لو حد عرّبه
    C = {"barcode": ("Barcode", "GTIN", "GS1", "باركود", "باركود GS1"), "code": ("Sku Number", "SKU", "Sku", "كود الصنف", "الكود"),
         "name_ar": ("Description Arabic", "Functional Name Arabic", "اسم الصنف", "الوصف بالعربي"),
         "name_en": ("Description English", "Functional Name English"), "variant": ("Variant English", "Variant Arabic", "المقاس"),
         "net": ("Net Content", "المتر", "السعة المترية"), "active": ("IsDiscontinued", "Active", "الحالة")}
    pick = lambda row, key: next((row[c] for c in C[key] if c in row), None)
    matched = created = filled = skipped = same = 0; errors = []; preview = []; seen = set()
    with db.session() as s:
        by_code = {i.code: i for i in s.scalars(select(Item))}
        by_code_l = {i.code.strip().lower(): i for i in by_code.values()}
        gs1_taken = {i.gs1: i.code for i in by_code.values() if i.gs1}
        for n, row in enumerate(_rows(path, [c for v in C.values() for c in v]), start=2):
            bc = _t(pick(row, "barcode")); code = _t(pick(row, "code"))
            if bc.endswith(".0"): bc = bc[:-2]
            if code.endswith(".0"): code = code[:-2]
            if not bc and not code: continue
            if not bc: errors.append(f"سطر {n}: مفيش باركود GS1 ({code})"); skipped += 1; continue
            if not code: errors.append(f"سطر {n}: الباركود {bc} من غير كود صنف (Sku) — مش هيتربط بصنف"); skipped += 1; continue
            if not bc.isdigit(): errors.append(f"سطر {n}: الباركود «{bc}» مش أرقام"); skipped += 1; continue
            if bc in seen: errors.append(f"سطر {n}: الباركود {bc} متكرر في الملف"); continue
            seen.add(bc)
            if bc in gs1_taken and gs1_taken[bc] != code:
                errors.append(f"سطر {n}: الباركود {bc} متسجّل قبل كده على صنف تاني ({gs1_taken[bc]})"); skipped += 1; continue
            it = by_code.get(code) or by_code_l.get(code.strip().lower())
            nm = _t(pick(row, "name_ar")) or _t(pick(row, "name_en")); sz = _t(pick(row, "variant")); net = _f(pick(row, "net"))
            if not it:
                if not create_missing: skipped += 1; preview.append(("مش موجود — اتعدّى", code, nm, bc)); continue
                if not nm: errors.append(f"سطر {n}: صنف جديد ({code}) من غير اسم"); continue
                it = Item(code=code, name=nm, size=sz, meters_per_box=net, gs1=bc); created += 1
                preview.append(("جديد", code, nm, bc))
                if apply: s.add(it); by_code[code] = it
                continue
            if it.gs1 == bc: same += 1
            else:
                matched += 1; preview.append(("تحديث الباركود", code, it.name, bc))
                if apply: it.gs1 = bc
            if apply:                                   # نملا الناقص بس، من غير ما نلغي حاجة موجودة
                if nm and not it.name: it.name = nm; filled += 1
                if sz and not it.size: it.size = sz
                if net and not it.meters_per_box: it.meters_per_box = net
        if apply: s.commit()
        else: s.rollback()
    return dict(new=created, updated=matched, same=same, skipped=skipped, filled=filled, errors=errors, preview=preview)


def import_customers(path, apply=True):
    """العملاء المحليين (الوكلاء التصدير ليهم استيراد لوحدهم). apply=False: معاينة بس."""
    new = upd = 0; errors = []; preview = []
    pick = lambda row, *names: next((row[c] for c in names if c in row), None)
    with db.session() as s:
        existing = {(c.tax_id or c.name): c for c in s.scalars(select(Customer).where(Customer.kind != "export"))}
        for n, row in enumerate(_rows(path, ("اسم العميل", "الرقم الضريبي", "نوع المستلم", "المحافظة", "العنوان", "التليفون", "اسم الشهرة")), start=2):
            name = _t(pick(row, "اسم العميل", "الاسم"))
            if not name:
                if any(_t(v) for v in row.values()): errors.append(f"سطر {n}: اسم العميل فاضي")
                continue
            tax = _t(pick(row, "الرقم الضريبي", "الرقم الضريبي/القومي", "الرقم الضريبى"))
            tax = tax.replace("-", "").replace(" ", "")
            if tax.endswith(".0"): tax = tax[:-2]
            if tax and any(ch.isalpha() for ch in tax): errors.append(f"سطر {n}: الرقم الضريبي لازم أرقام بس ({name})"); continue
            rt = _t(pick(row, "نوع المستلم"))
            rt = "B" if rt.startswith("B") or "شركة" in rt else "P"
            vals = dict(name=name, tax_id=tax, receiver_type=rt, governorate=_t(pick(row, "المحافظة")),
                        address=_t(pick(row, "العنوان")), phone=_t(pick(row, "التليفون", "الهاتف", "الموبايل")),
                        nickname=_t(pick(row, "اسم الشهرة")), old_code=_t(pick(row, "الكود في النظام القديم", "الكود القديم", "الكود")))
            o = existing.get(tax or name)
            preview.append(("تحديث" if o else "جديد", vals["old_code"], name, vals["governorate"]))
            if o:
                upd += 1
                if apply:
                    for k, v in vals.items():
                        if v: setattr(o, k, v)
            else:
                new += 1
                o = Customer(**vals)
                if apply: s.add(o)
                existing[tax or name] = o
        if apply: s.commit()
        else: s.rollback()
    return dict(new=new, updated=upd, errors=errors, preview=preview)


# ------------------------------------------------------------------ الفواتير
def bulk_update_prices(field, mode, amount, category="", user=""):
    """تحديث أسعار الأصناف جماعيًا.
    field: 'price' (سعر محلي) أو 'price_usd' (سعر تصدير).
    mode: 'percent' (نسبة %)، 'add' (إضافة/خصم مبلغ)، 'set' (سعر ثابت جديد).
    category: فاضي = كل الأصناف، أو فئة معيّنة. بيرجّع عدد الأصناف اللي اتغيّرت."""
    from .models import Item
    field = "price_usd" if field == "price_usd" else "price"
    amount = _f(amount)
    n = 0
    with db.session() as s:
        q = s.query(Item).filter(Item.active == True)  # noqa: E712
        if category:
            q = q.filter(Item.category == category)
        for it in q.all():
            cur = getattr(it, field) or 0
            if mode == "percent":
                nv = r2(cur * (1 + amount / 100.0))
            elif mode == "add":
                nv = r2(cur + amount)
            else:
                nv = r2(amount)
            if nv < 0:
                nv = 0
            setattr(it, field, nv); n += 1
        s.commit()
    try:
        log_action("تحديث أسعار جماعي", category or "كل الأصناف", f"{field} / {mode} / {amount} — {n} صنف")
    except Exception:
        pass
    return n


def bulk_customer_credit(governorate, limit, user=""):
    """تحديد حد ائتمان جماعي للعملاء المحليين. governorate فاضي = الكل. بيرجّع العدد."""
    from .models import Customer
    lim = _f(limit)
    n = 0
    with db.session() as s:
        q = s.query(Customer).filter(Customer.kind != "export")
        gov = (governorate or "").strip()
        if gov:
            q = q.filter(Customer.governorate == gov)
        for c in q.all():
            c.credit_limit = lim; n += 1
        s.commit()
    return n


def calc_line(qty, price, discount_pct=0.0, vat_rate=14.0):
    gross = r2(_f(qty) * _f(price))
    net = r2(gross * (1 - _f(discount_pct) / 100))
    vat = r2(net * _f(vat_rate) / 100)
    return dict(net=net, vat=vat, total=r2(net + vat), gross=gross)


def calc_totals(lines):
    sub = r2(sum(l["gross"] for l in lines)); net = r2(sum(l["net"] for l in lines))
    vat = r2(sum(l["vat"] for l in lines))
    return dict(subtotal=sub, discount=r2(sub - net), net=net, vat=vat, total=r2(net + vat))


def next_number(s, prefix_key="inv_prefix", next_key="inv_next", default_prefix="A-") -> str:
    prefix = (s.get(Setting, prefix_key).value if s.get(Setting, prefix_key) else default_prefix)
    o = s.get(Setting, next_key)
    if o is None:
        o = Setting(key=next_key, value="1"); s.add(o); s.flush()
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
            if (data.get("payment") or "") == "نقدي":          # فاتورة نقدي = بادئة N-
                number, n, cnt = next_number(s, "cashinv_prefix", "cashinv_next", "N-")
            else:
                number, n, cnt = next_number(s)
            inv = Invoice(number=number, created_by=user_name); s.add(inv)
            cnt.value = str(n + 1)
        inv.date = data["date"]; inv.customer_id = data["customer_id"]; inv.warehouse_id = data.get("warehouse_id")
        inv.payment = data.get("payment", "آجل"); inv.notes = data.get("notes", ""); inv.status = data.get("status", "مسودة")
        if inv.status == "نهائية" and getattr(inv, "delivery_id", None):
            from .models import Delivery
            d = s.get(Delivery, inv.delivery_id)
            if d and d.status != "تمت الفوترة":
                inv.status = "مسودة"           # فاتورة إذن تسليم بتبقى نهائية لما المراجعة تعتمدها (أو بعد خروج التصدير)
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
        s.flush()
        if inv.status == "نهائية": _post_stock(s, inv, user_name)
        s.commit()
        return inv.id


def set_status(invoice_id, status, user_name=""):
    with db.session() as s:
        inv = s.get(Invoice, invoice_id)
        if inv.status == "ملغاة": raise ValueError("الفاتورة ملغاة بالفعل")
        if status == "ملغاة" and inv.eta_status in ("Valid", "Submitted", "في الانتظار"):
            raise ValueError("الفاتورة دي متبعتة لمصلحة الضرائب (" + inv.eta_status + ").\n"
                             "مينفعش تتلغي من هنا: اعمل لها مرتجع، أو ألغيها من بوابة المصلحة الأول.")
        if status == "ملغاة" and inv.kind == "sale":
            rets = s.scalar(select(func.count(Invoice.id)).where(Invoice.ref_invoice_id == inv.id, Invoice.status != "ملغاة"))
            if rets: raise ValueError("الفاتورة عليها مرتجعات — ألغي المرتجعات الأول")
        was_final = inv.status == "نهائية"
        inv.status = status; s.flush()
        if status == "نهائية" and not was_final: _post_stock(s, inv, user_name)
        if status == "ملغاة" and was_final: _post_stock(s, inv, user_name, reverse=True)
        if status == "ملغاة" and inv.delivery_id:          # الإذن يرجع "معتمد للفوترة" عشان يتفوتر تاني
            from .models import Delivery
            d = s.get(Delivery, inv.delivery_id)
            if d and d.invoice_id == inv.id: d.status = "بانتظار إذن التسليم والفاتورة"; d.invoice_id = None
        s.commit()


def delete_draft(invoice_id):
    with db.session() as s:
        inv = s.get(Invoice, invoice_id)
        if inv.status != "مسودة": raise ValueError("الحذف للمسودات بس — الفاتورة النهائية بتتلغي")
        s.delete(inv); s.commit()


def seed_items_if_empty():
    """أول تشغيل: كتالوج الأصناف الجاهز (assets/items_seed.xlsx — 12,933 صنف بباركود GS1) لو جدول الأصناف فاضي"""
    import os
    p = db.resource("assets", "items_seed.xlsx")
    with db.session() as s:
        if s.scalar(select(func.count(Item.id))) or not os.path.exists(p): return 0
    return import_items(p)["new"]


def sync_items_catalog():
    """بيزامن كتالوج الأصناف المرفق (assets/items_seed.xlsx) مع قاعدة البيانات:
    بيقارن بالكود → بيحدّث القديم وبيضيف الجديد (مواصفات التسعير وكله) من غير ما يمسح بياناتك
    (السعر مابيتمسحش لو الملف فاضي). بيشتغل مرة واحدة لكل نسخة كتالوج (مش كل تشغيل) عشان السرعة."""
    import os, hashlib
    p = db.resource("assets", "items_seed.xlsx")
    if not os.path.exists(p): return 0
    try:
        sig = hashlib.md5(open(p, "rb").read()).hexdigest()
    except Exception:
        return 0
    if get_setting("items_catalog_sig", "") == sig:
        return 0                               # نفس الكتالوج اتزامن قبل كده — مفيش داعي
    res = import_items(p)
    set_settings({"items_catalog_sig": sig})
    return res["new"] + res["updated"]


def seed_export_agents_if_empty():
    """أول تشغيل: يضيف وكلاء التصدير الجاهزين (assets/export_agents_seed.tsv) لو مفيش وكلاء تصدير"""
    import os, csv
    from . import export_sales as ex
    p = db.resource("assets", "export_agents_seed.tsv")
    with db.session() as s:
        if s.scalar(select(func.count(Customer.id)).where(Customer.kind == "export")) or not os.path.exists(p): return 0
        n = 0
        with open(p, encoding="utf-8") as f:
            for r in csv.DictReader(f, delimiter="\t"):
                s.add(Customer(name=r["name"].strip(), nickname=r["short"].strip(), kind="export", receiver_type="F",
                               country=r["country"].strip(), country_code=r["cc"].strip() or ex.COUNTRY_CODES.get(r["country"].strip(), ""), address=r["address"].strip(),
                               old_code=r["code"].strip(), notes="يحتاج مراجعة الاسم من الورق" if r.get("check") else ""))
                n += 1
        s.commit()
    return n


def seed_customers_if_empty():
    """أول تشغيل: يضيف العملاء الجاهزين (assets/customers_seed.xlsx) لو جدول العملاء فاضي"""
    import os
    p = db.resource("assets", "customers_seed.xlsx")
    with db.session() as s:
        if s.scalar(select(func.count(Customer.id)).where(Customer.kind != "export")) or not os.path.exists(p): return 0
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



# ------------------------------------------------------------------ المخزون
def default_warehouse_id(s):
    return s.scalar(select(Warehouse.id).where(Warehouse.active == True).order_by(Warehouse.id).limit(1))  # noqa


def _post_stock(s, inv, user_name="", reverse=False):
    """الفاتورة النهائية بتخصم من المخزن، والمرتجع بيرجّع للمخزن، والإلغاء بيعكس الحركة"""
    if getattr(inv, "delivery_id", None): return      # المخزون اتخصم وقت إذن المخزن
    sign = -1 if inv.kind == "sale" else 1
    if reverse: sign = -sign
    kind = "إلغاء " + ("فاتورة" if inv.kind == "sale" else "مرتجع") if reverse else ("مبيعات" if inv.kind == "sale" else "مرتجع مبيعات")
    wh = inv.warehouse_id or default_warehouse_id(s)
    for l in inv.lines:
        if not l.item_id: continue
        s.add(StockMove(date=inv.date, item_id=l.item_id, warehouse_id=wh, qty=sign * (l.qty or 0), boxes=sign * (l.boxes or 0),
                        kind=kind, invoice_id=inv.id, notes=inv.number, created_by=user_name))


def add_stock_move(item_id, warehouse_id, qty, boxes=0.0, kind="وارد", date=None, notes="", user_name="",
                   supplier="", ref_no="", unit_cost=0.0):
    """إضافة رصيد يدوي: «رصيد افتتاحي» / «وارد» / «تسوية» (التسوية ممكن تكون بالسالب).
    supplier/ref_no/unit_cost = بيانات إذن المخازن اللي بتتورّد من موردين."""
    if not item_id or not warehouse_id: raise ValueError("اختار الصنف والمخزن")
    if not _f(qty) and not _f(boxes): raise ValueError("اكتب الكمية")
    with db.session() as s:
        s.add(StockMove(date=date or dt.date.today(), item_id=item_id, warehouse_id=warehouse_id, qty=_f(qty), boxes=_f(boxes),
                        kind=kind, notes=notes, created_by=user_name,
                        supplier=(supplier or "").strip(), ref_no=(ref_no or "").strip(), unit_cost=_f(unit_cost))); s.commit()


def warehouses(active_only=True) -> list[dict]:
    """قائمة المخازن [{id, name}]."""
    with db.session() as s:
        st = select(Warehouse).order_by(Warehouse.id)
        if active_only: st = st.where(Warehouse.active == True)  # noqa
        return [dict(id=w.id, name=w.name) for w in s.scalars(st)]


def _item_id_by_code(s, code):
    return s.scalar(select(Item.id).where(Item.code == code))


def transfer_stock(item_code, from_wh, to_wh, qty, boxes=0.0, user_name="", date=None, notes=""):
    """تحويل بين المخازن: بيطلّع من المخزن المصدر (سالب) ويدخل المخزن الهدف (موجب) بنفس الكمية — حركتين مربوطتين.
    بيتأكد إن الرصيد في المصدر يكفي."""
    qty = _f(qty); boxes = _f(boxes)
    if not item_code: raise ValueError("اختار الصنف")
    if not from_wh or not to_wh: raise ValueError("اختار المخزن المصدر والهدف")
    if int(from_wh) == int(to_wh): raise ValueError("المخزن المصدر والهدف لازم يكونوا مختلفين")
    if qty <= 0 and boxes <= 0: raise ValueError("اكتب الكمية")
    with db.session() as s:
        iid = _item_id_by_code(s, item_code) if not str(item_code).isdigit() else int(item_code)
        if not iid: raise ValueError(f"الصنف «{item_code}» مش موجود")
        bal = r2(s.scalar(select(func.coalesce(func.sum(StockMove.qty), 0)).where(StockMove.item_id == iid, StockMove.warehouse_id == int(from_wh))))
        if qty > bal + 0.0001:
            raise ValueError(f"الرصيد في المخزن المصدر ({bal:,.2f} م²) أقل من كمية التحويل ({qty:,.2f} م²)")
        d = date or dt.date.today(); nt = (notes or "").strip()
        s.add(StockMove(date=d, item_id=iid, warehouse_id=int(from_wh), qty=-qty, boxes=-boxes, kind="تحويل صادر",
                        notes=nt or "تحويل بين المخازن", created_by=user_name))
        s.add(StockMove(date=d, item_id=iid, warehouse_id=int(to_wh), qty=qty, boxes=boxes, kind="تحويل وارد",
                        notes=nt or "تحويل بين المخازن", created_by=user_name))
        s.commit()
    try:
        from .hr import log_action
        log_action("تحويل مخزون", str(item_code), f"{qty:,.2f} م² من مخزن {from_wh} إلى {to_wh}", user_name or None)
    except Exception:
        pass


def stocktake_rows(warehouse_id, q=""):
    """صفوف الجرد: كل صنف له رصيد في المخزن + الرصيد الدفتري الحالي (عشان يكتب الفعلي جنبه)."""
    rows = stock_balances(warehouse_id=warehouse_id, q=q, only_nonzero=False)
    return [dict(item_id=r[0], code=r[1], name=r[2], size=r[3], sorting=r[4], system_qty=r2(r[6])) for r in rows]


def post_stocktake(warehouse_id, counts, user_name="", date=None):
    """ترحيل الجرد: counts = {item_id: counted_qty}. بيعمل حركة تسوية بفرق (الفعلي − الدفتري) لكل صنف اختلف.
    بيرجّع عدد الأصناف اللي اتسوّت وإجمالي الفرق."""
    if not warehouse_id: raise ValueError("اختار المخزن")
    d = date or dt.date.today(); n = 0; total_diff = 0.0
    with db.session() as s:
        for iid, counted in (counts or {}).items():
            counted = _f(counted)
            book = r2(s.scalar(select(func.coalesce(func.sum(StockMove.qty), 0)).where(StockMove.item_id == int(iid), StockMove.warehouse_id == int(warehouse_id))))
            diff = r2(counted - book)
            if abs(diff) < 0.0001: continue
            s.add(StockMove(date=d, item_id=int(iid), warehouse_id=int(warehouse_id), qty=diff, boxes=0,
                            kind="تسوية جرد", notes=f"جرد: الفعلي {counted:,.2f} − الدفتري {book:,.2f}", created_by=user_name))
            n += 1; total_diff += diff
        s.commit()
    try:
        from .hr import log_action
        log_action("جرد مخزن", str(warehouse_id), f"تسوية {n} صنف — صافي الفرق {total_diff:,.2f} م²", user_name or None)
    except Exception:
        pass
    return dict(adjusted=n, total_diff=r2(total_diff))


def stock_balances(warehouse_id=None, q="", only_nonzero=True):
    """[(item_id, code, name, size, sorting, warehouse, qty, boxes)]"""
    with db.session() as s:
        sel = (select(Item.id, Item.code, Item.name, Item.size, Item.sorting, Warehouse.name,
                      func.sum(StockMove.qty), func.sum(StockMove.boxes))
               .join(Item, StockMove.item_id == Item.id).join(Warehouse, StockMove.warehouse_id == Warehouse.id)
               .group_by(Item.id, Item.code, Item.name, Item.size, Item.sorting, Warehouse.name)
               .order_by(Item.code, Warehouse.name))
        if warehouse_id: sel = sel.where(StockMove.warehouse_id == warehouse_id)
        if q: sel = sel.where(Item.code.contains(q) | Item.name.contains(q) | Item.gs1.contains(q))
        rows = [tuple(r) for r in s.execute(sel)]
    if only_nonzero: rows = [r for r in rows if abs(r[6] or 0) > 0.0001 or abs(r[7] or 0) > 0.0001]
    return [r[:6] + (r2(r[6]), r2(r[7])) for r in rows]


def item_cost_profit(q="") -> list[dict]:
    """تكلفة وربحية الأصناف: لكل صنف التكلفة/م والسعر/م وهامش الربح، والرصيد الحالي وقيمته بالتكلفة والبيع.
    تقرير للعرض فقط — من بيانات الأصناف والأرصدة الموجودة."""
    with db.session() as s:
        bal = (select(StockMove.item_id, func.coalesce(func.sum(StockMove.qty), 0).label("q"))
               .group_by(StockMove.item_id).subquery())
        sel = (select(Item.code, Item.name, Item.size, Item.sorting, Item.cost, Item.price, func.coalesce(bal.c.q, 0))
               .outerjoin(bal, bal.c.item_id == Item.id).where(Item.active == True).order_by(Item.code))  # noqa
        if q: sel = sel.where(Item.code.contains(q) | Item.name.contains(q))
        rows = s.execute(sel).all()
    out = []
    for code, name, size, sorting, cost, price, qty in rows:
        cost = r2(cost); price = r2(price); qty = r2(qty)
        profit = r2(price - cost); margin = r2(profit / price * 100) if price else 0
        out.append(dict(code=code, name=name, size=size or "", sorting=sorting or "",
                        cost=cost, price=price, profit=profit, margin=margin, qty=qty,
                        stock_cost=r2(qty * cost), stock_sale=r2(qty * price), stock_profit=r2(qty * profit)))
    return out


def low_stock() -> list[dict]:
    """الأصناف اللي ليها «حد طلب» ورصيدها (كل المخازن) أقل منه"""
    with db.session() as s:
        bal = (select(StockMove.item_id, func.coalesce(func.sum(StockMove.qty), 0).label("q"), func.coalesce(func.sum(StockMove.boxes), 0).label("b"))
               .group_by(StockMove.item_id).subquery())
        rows = s.execute(select(Item.id, Item.code, Item.name, Item.size, Item.sorting, Item.min_stock, func.coalesce(bal.c.q, 0), func.coalesce(bal.c.b, 0))
                         .outerjoin(bal, bal.c.item_id == Item.id).where(Item.min_stock > 0, Item.active == True))  # noqa
        out = [dict(id=r[0], code=r[1], name=r[2], size=r[3], sorting=r[4], min=r2(r[5]), qty=r2(r[6]), boxes=r2(r[7]), short=r2(r[5] - r[6]))
               for r in rows if (r[6] or 0) < r[5]]
    return sorted(out, key=lambda x: -x["short"])


def item_balance(item_id, warehouse_id=None):
    with db.session() as s:
        sel = select(func.coalesce(func.sum(StockMove.qty), 0)).where(StockMove.item_id == item_id)
        if warehouse_id: sel = sel.where(StockMove.warehouse_id == warehouse_id)
        return r2(s.scalar(sel))


def stock_moves(item_code="", warehouse_id=None, d1=None, d2=None):
    with db.session() as s:
        sel = (select(StockMove.date, Item.code, Item.name, Warehouse.name, StockMove.kind, StockMove.qty, StockMove.boxes,
                      StockMove.notes, StockMove.created_by)
               .join(Item, StockMove.item_id == Item.id).join(Warehouse, StockMove.warehouse_id == Warehouse.id)
               .order_by(StockMove.date, StockMove.id))
        if item_code: sel = sel.where(Item.code == item_code)
        if warehouse_id: sel = sel.where(StockMove.warehouse_id == warehouse_id)
        if d1: sel = sel.where(StockMove.date >= d1)
        if d2: sel = sel.where(StockMove.date <= d2)
        return [tuple(r) for r in s.execute(sel.limit(20000))]


def import_stock(path, kind="رصيد افتتاحي", user_name=""):
    """ملف فيه: كود الصنف، المخزن، الكمية م2 (واختياري الكراتين). المخزن الفاضي = المخزن الرئيسي."""
    pick = lambda row, *names: next((row[c] for c in names if c in row and row[c] not in (None, "")), None)
    added, errors = 0, []
    with db.session() as s:
        items = {i.code: i.id for i in s.scalars(select(Item))}
        whs = {w.name: w.id for w in s.scalars(select(Warehouse))}; dflt = default_warehouse_id(s)
        for n, row in enumerate(_rows(path), start=2):
            code = _t(pick(row, "كود الصنف", "الكود")); iid = items.get(code)
            if not iid: errors.append(f"صف {n}: الصنف «{code}» مش موجود"); continue
            wn = _t(pick(row, "المخزن")); wid = whs.get(wn) if wn else dflt
            if not wid: errors.append(f"صف {n}: المخزن «{wn}» مش موجود"); continue
            qty, boxes = _f(pick(row, "الكمية م2", "الكمية", "الرصيد")), _f(pick(row, "الكراتين"))
            if not qty and not boxes: continue
            s.add(StockMove(date=_date(pick(row, "التاريخ")) if pick(row, "التاريخ") else dt.date.today(), item_id=iid, warehouse_id=wid,
                            qty=qty, boxes=boxes, kind=kind, notes=_t(pick(row, "ملاحظات")), created_by=user_name)); added += 1
        s.commit()
    return dict(added=added, errors=errors)


STOCK_IMPORT_COLS = ["كود الصنف", "المخزن", "الكمية م2", "الكراتين", "التاريخ", "ملاحظات"]


# ------------------------------------------------------------------ المرتجعات
def returnable_lines(invoice_id):
    """بنود الفاتورة الأصلية مع الكمية اللي لسه ممكن ترجع"""
    with db.session() as s:
        inv = s.get(Invoice, invoice_id)
        if inv is None or inv.kind != "sale": raise ValueError("اختار فاتورة مبيعات")
        if inv.status != "نهائية": raise ValueError("المرتجع بيتعمل على فاتورة نهائية بس")
        done = {}
        for r in s.scalars(select(Invoice).where(Invoice.ref_invoice_id == inv.id, Invoice.status != "ملغاة")):
            for l in r.lines: done[l.code] = done.get(l.code, 0) + l.qty
        out = []
        for l in inv.lines:
            used = min(l.qty, done.get(l.code, 0)); done[l.code] = done.get(l.code, 0) - used; left = r2(l.qty - used)
            out.append(dict(line_id=l.id, item_id=l.item_id, code=l.code, gs1=l.gs1, description=l.description, size=l.size,
                            sorting=l.sorting, color=l.color, sold=l.qty, left=max(0.0, left), unit_price=l.unit_price,
                            discount_pct=l.discount_pct, vat_rate=l.vat_rate,
                            boxes_per_m=(l.boxes / l.qty) if l.qty else 0))
        return dict(number=inv.number, customer_id=inv.customer_id, customer=inv.customer.name, warehouse_id=inv.warehouse_id,
                    payment=inv.payment, date=inv.date, eta_status=inv.eta_status, lines=out)


def create_return(invoice_id, qtys: dict, user_name="", date=None, notes="", status="مسودة", return_id=None):
    """qtys: {line_id: الكمية المرتجعة}. المرتجع بياخد أسعار وخصم الفاتورة الأصلية."""
    info = returnable_lines(invoice_id)
    lines = []
    for l in info["lines"]:
        q = _f(qtys.get(l["line_id"]))
        if q <= 0: continue
        if return_id is None and q > l["left"] + 0.0001:
            raise ValueError(f"الصنف {l['code']}: المتاح للمرتجع {l['left']:g} بس")
        lines.append(dict(item_id=l["item_id"], code=l["code"], gs1=l["gs1"], description=l["description"], size=l["size"],
                          sorting=l["sorting"], color=l["color"], boxes=r2(q * l["boxes_per_m"]), qty=q,
                          unit_price=l["unit_price"], discount_pct=l["discount_pct"], vat_rate=l["vat_rate"]))
    if not lines: raise ValueError("اكتب كمية مرتجعة لصنف واحد على الأقل")
    clean = [l for l in lines]
    with db.session() as s:
        if return_id:
            ret = s.get(Invoice, return_id)
            if ret.status != "مسودة": raise ValueError("المرتجع ده مش مسودة")
            ret.lines.clear(); s.flush()
        else:
            number, n, cnt = next_number(s, "ret_prefix", "ret_next", "R-")
            ret = Invoice(number=number, created_by=user_name, kind="return", ref_invoice_id=invoice_id); s.add(ret)
            cnt.value = str(n + 1)
        ret.date = date or dt.date.today(); ret.customer_id = info["customer_id"]; ret.warehouse_id = info["warehouse_id"]
        ret.payment = info["payment"]; ret.notes = notes or f"مرتجع من الفاتورة {info['number']}"; ret.status = status
        calc = []
        for i, l in enumerate(clean, 1):
            c = calc_line(l["qty"], l["unit_price"], l["discount_pct"], l["vat_rate"]); calc.append(c)
            ret.lines.append(InvoiceLine(line_no=i, net=c["net"], vat=c["vat"], total=c["total"], **l))
        t = calc_totals(calc)
        ret.subtotal, ret.discount, ret.vat, ret.total = t["subtotal"], t["discount"], t["vat"], t["total"]
        s.flush()
        if status == "نهائية": _post_stock(s, ret, user_name)
        s.commit(); return ret.id


# ------------------------------------------------------------------ الفاتورة الإلكترونية (طابور وسيط التوقيع)
ETA_QUEUED = "في الانتظار"


def queue_eta(invoice_ids):
    """بيعلّم الفواتير إنها «في الانتظار» — وسيط التوقيع على جهاز التوكن بيلقطها ويبعتها"""
    ok, errors = 0, []
    with db.session() as s:
        for iid in invoice_ids:
            inv = s.get(Invoice, iid)
            if inv.status != "نهائية":
                errors.append(f"{inv.number}: لسه مش نهائية" + (" — مستنية المراجعة في المالية" if getattr(inv, "delivery_id", None) else "")); continue
            if inv.eta_status in ("Valid", "Submitted", ETA_QUEUED): errors.append(f"{inv.number}: حالتها {inv.eta_status}"); continue
            if inv.kind == "return":
                ref = inv.ref_invoice
                if not ref or ref.eta_status != "Valid" or not ref.eta_uuid:
                    errors.append(f"{inv.number}: الفاتورة الأصلية {ref.number if ref else ''} لازم تكون Valid عند المصلحة الأول"); continue
            _fill_gs1_from_catalog(s, inv)
            missing = [l.code for l in inv.lines if not (l.gs1 or "").strip()]
            if missing: errors.append(f"{inv.number}: أصناف من غير كود GS1: {', '.join(missing[:5])} — دوس «تعديل GS1» وكمّلها"); continue
            inv.eta_status = ETA_QUEUED; inv.eta_error = ""; ok += 1
        s.commit()
    return dict(queued=ok, errors=errors)


ETA_REJECTED = ("Invalid", "Rejected", "Error")


def eta_target() -> dict:
    """الشركة والبيئة اللي الإرسال رايح عليها (بيتحدد من صفحة «الفواتير الإلكترونية» ووسيط التوقيع بيمشي عليه)"""
    return dict(company=get_setting("eta_target_company", ""), env=get_setting("eta_target_env", "preprod") or "preprod")


def set_eta_target(company: str, env: str, user=None):
    if env not in ("preprod", "prod"): raise ValueError("البيئة لازم تجريبي أو فعلي")
    if env == "prod" and user is not None and not can(user, "eta_live"):
        raise PermissionError("مالكش صلاحية الإرسال الفعلي — اسأل مدير النظام")
    set_settings({"eta_target_company": company or "", "eta_target_env": env})


def record_eta_sent(items, env, source="app"):
    """بيسجّل/بيحدّث إرسال فواتير في سجل الإرسال الموحّد (EtaSendLog) — من البرنامج أو من ملف Excel.
    items: iterable of dict(number, kind='local'/'export'/'return', total, status='Submitted'/'Valid').
    بيطابق بالرقم + البيئة (upsert) عشان إعادة الإرسال ماتتعدّش مرتين. بيرجّع عدد الجديد."""
    now = dt.datetime.now(); today = now.date(); added = 0
    with db.session() as s:
        for it in items:
            num = str(it.get("number") or "").strip()
            status = (it.get("status") or "Submitted")
            if not num or status not in ("Submitted", "Valid"): continue
            row = s.scalar(select(EtaSendLog).where(EtaSendLog.number == num, EtaSendLog.env == env))
            if row:
                row.status = status; row.sent_at = now; row.day = today; row.source = source
                if it.get("kind"): row.kind = it["kind"]
                if it.get("total") is not None: row.total = float(it["total"] or 0)
            else:
                s.add(EtaSendLog(number=num, kind=(it.get("kind") or "local"), env=env, status=status,
                                 total=float(it.get("total") or 0), source=source, sent_at=now, day=today)); added += 1
        s.commit()
    return added


def eta_dashboard(env: str, day=None) -> dict:
    """أرقام صفحة الفواتير الإلكترونية. العدّادات اللي بتخص الإرسال بتتحسب من سجل الإرسال الموحّد
    (EtaSendLog) عشان تشتغل سواء الإرسال من البرنامج أو من ملف Excel؛ وحالات المراجعة/الانتظار من الفواتير."""
    day = day or dt.date.today()
    with db.session() as s:
        lcnt = lambda *w: s.scalar(select(func.count(EtaSendLog.id)).where(EtaSendLog.env == env, *w)) or 0
        lsum = lambda *w: float(s.scalar(select(func.coalesce(func.sum(EtaSendLog.total), 0)).where(EtaSendLog.env == env, *w)) or 0)
        today = (EtaSendLog.day == day)
        cnt = lambda *w: s.scalar(select(func.count(Invoice.id)).where(Invoice.status == "نهائية", *w)) or 0
        return dict(
            sent_today=lcnt(today),
            today_total=lcnt(),                                   # إجمالي الفواتير المُرسلة على البيئة
            today_value=lsum(today),                              # قيمة اللي اتبعت النهاردة
            today_local=lcnt(today, EtaSendLog.kind == "local"),
            today_export=lcnt(today, EtaSendLog.kind == "export"),
            sent=lcnt(),                                          # إجمالي المُرسل
            submitted=lcnt(EtaSendLog.status == "Submitted"),
            pending=cnt(Invoice.eta_status.in_(["", ETA_QUEUED, "جاري الإرسال"])),
            valid=lcnt(EtaSendLog.status == "Valid"),
            rejected=cnt(Invoice.eta_status.in_(ETA_REJECTED)),
        )


def eta_counts():
    with db.session() as s:
        return dict(s.execute(select(Invoice.eta_status, func.count(Invoice.id)).where(Invoice.eta_status != "")
                              .group_by(Invoice.eta_status)).all())


# ------------------------------------------------------------------ التقارير
REPORTS = ["تقرير آخر اليوم (بالوردية)", "تقرير تسليم الوردية", "مقارنة شهرية", "الأصناف الأكتر والأقل مبيعاً", "كشف حساب عميل",
           "نقص المخزون (تحت حد الطلب)", "المبيعات اليومية", "المبيعات حسب العميل", "المبيعات حسب الصنف", "المرتجعات", "أرصدة المخزون",
           "حركة صنف", "الفاتورة الإلكترونية"]


def report(name, d1, d2, warehouse_id=None, item_code=""):
    """بيرجّع (العناوين, الصفوف, سطر الإجمالي أو None)"""
    from . import reports2
    if name in reports2.NAMES: return reports2.run(name, d1, d2, warehouse_id, item_code)
    from sqlalchemy.orm import selectinload
    with db.session() as s:
        base = select(Invoice).where(Invoice.date >= d1, Invoice.date <= d2, Invoice.status == "نهائية")
        if warehouse_id: base = base.where(Invoice.warehouse_id == warehouse_id)
        invs = list(s.scalars(base.options(selectinload(Invoice.lines), selectinload(Invoice.customer))))
    sales = [i for i in invs if i.kind == "sale"]; rets = [i for i in invs if i.kind == "return"]
    if name == "المبيعات اليومية":
        days = {}
        for i in invs:
            d = days.setdefault(i.date, [0, 0.0, 0.0, 0.0, 0.0])
            if i.kind == "sale": d[0] += 1; d[1] += i.subtotal - i.discount; d[2] += i.vat; d[3] += i.total
            else: d[4] += i.total
        rows = [[k.isoformat(), v[0], r2(v[1]), r2(v[2]), r2(v[3]), r2(v[4]), r2(v[3] - v[4])] for k, v in sorted(days.items())]
        head = ["اليوم", "عدد الفواتير", "الصافي قبل الضريبة", "الضريبة", "إجمالي المبيعات", "المرتجعات", "الصافي بعد المرتجعات"]
        tot = ["الإجمالي"] + [r2(sum(r[c] for r in rows)) for c in range(1, 7)]
        return head, rows, tot
    if name == "المبيعات حسب العميل":
        by = {}
        for i in invs:
            d = by.setdefault(i.customer.name, [i.customer.tax_id, 0, 0.0, 0.0])
            if i.kind == "sale": d[1] += 1; d[2] += i.total
            else: d[3] += i.total
        rows = sorted(([k, v[0], v[1], r2(v[2]), r2(v[3]), r2(v[2] - v[3])] for k, v in by.items()), key=lambda r: -r[5])
        head = ["العميل", "الرقم الضريبي", "عدد الفواتير", "المبيعات", "المرتجعات", "الصافي"]
        return head, rows, ["الإجمالي", "", sum(r[2] for r in rows), r2(sum(r[3] for r in rows)), r2(sum(r[4] for r in rows)), r2(sum(r[5] for r in rows))]
    if name == "المبيعات حسب الصنف":
        by = {}
        for i in invs:
            for l in i.lines:
                d = by.setdefault(l.code, [l.description, l.size, 0.0, 0.0, 0.0])
                if i.kind == "sale": d[2] += l.qty; d[4] += l.net
                else: d[3] += l.qty; d[4] -= l.net
        rows = sorted(([k, v[0], v[1], r2(v[2]), r2(v[3]), r2(v[2] - v[3]), r2(v[4])] for k, v in by.items()), key=lambda r: -r[6])
        head = ["كود الصنف", "الصنف", "المقاس", "الكمية المباعة م2", "المرتجع م2", "الصافي م2", "القيمة قبل الضريبة"]
        return head, rows, ["الإجمالي", "", ""] + [r2(sum(r[c] for r in rows)) for c in range(3, 7)]
    if name == "المرتجعات":
        with db.session() as s:
            refs = {i.id: i.number for i in s.scalars(select(Invoice).where(Invoice.id.in_([r.ref_invoice_id for r in rets if r.ref_invoice_id])))}
        rows = [[r.number, r.date.isoformat(), refs.get(r.ref_invoice_id, ""), r.customer.name, r2(r.subtotal - r.discount), r2(r.vat), r2(r.total), r.eta_status]
                for r in sorted(rets, key=lambda x: (x.date, x.id))]
        head = ["رقم المرتجع", "التاريخ", "الفاتورة الأصلية", "العميل", "الصافي", "الضريبة", "الإجمالي", "حالة الضرائب"]
        return head, rows, ["الإجمالي", "", "", "", r2(sum(r[4] for r in rows)), r2(sum(r[5] for r in rows)), r2(sum(r[6] for r in rows)), ""]
    if name == "أرصدة المخزون":
        rows = [list(r[1:]) for r in stock_balances(warehouse_id, item_code)]
        head = ["كود الصنف", "الصنف", "المقاس", "الفرز", "المخزن", "الرصيد م2", "الكراتين"]
        return head, rows, ["الإجمالي", "", "", "", "", r2(sum(r[5] for r in rows)), r2(sum(r[6] for r in rows))]
    if name == "حركة صنف":
        if not item_code: raise ValueError("اكتب كود الصنف في خانة البحث")
        rows, bal = [], 0.0
        for r in stock_moves(item_code, warehouse_id, None, d2):
            bal += r[5] or 0
            if r[0] >= d1: rows.append([r[0].isoformat(), r[3], r[4], r[7], r2(r[5]) if r[5] > 0 else "", r2(-r[5]) if r[5] < 0 else "", r2(bal), r[8]])
        head = ["التاريخ", "المخزن", "الحركة", "المرجع", "وارد م2", "منصرف م2", "الرصيد", "المستخدم"]
        return head, rows, None
    if name == "الفاتورة الإلكترونية":
        rows = [[i.number, "مرتجع" if i.kind == "return" else "فاتورة", i.date.isoformat(), i.customer.name, r2(i.total),
                 i.eta_status or "لم ترسل", i.eta_env, i.eta_uuid, i.eta_error] for i in sorted(invs, key=lambda x: (x.date, x.id))]
        head = ["الرقم", "النوع", "التاريخ", "العميل", "الإجمالي", "حالة الضرائب", "البيئة", "UUID", "ملاحظات الرد"]
        return head, rows, None
    raise ValueError("تقرير مش معروف")



# ------------------------------------------------------------------ لوحة التحكم
def single_warehouse() -> bool:
    with db.session() as s:
        return (s.scalar(select(func.count(Warehouse.id)).where(Warehouse.active == True)) or 0) <= 1  # noqa


def customer_balance(customer_id):
    """رصيد العميل = فواتير الآجل النهائية − مرتجعات الآجل − التحصيل"""
    with db.session() as s:
        q = lambda kind: s.scalar(select(func.coalesce(func.sum(Invoice.total), 0)).where(
            Invoice.customer_id == customer_id, Invoice.kind == kind, Invoice.status == "نهائية", Invoice.payment == "آجل")) or 0
        c = s.get(Customer, customer_id)
        first = s.scalar(select(func.min(Invoice.date)).where(Invoice.customer_id == customer_id))
        from .models import Payment
        paid = s.scalar(select(func.coalesce(func.sum(Payment.amount), 0)).where(Payment.customer_id == customer_id, Payment.status == "مسجل")) or 0
        return dict(balance=r2(q("sale") - q("return") - paid), limit=r2(c.credit_limit or 0) if c else 0, paid=r2(paid),
                    since=(c.since if c and c.since else (str(first.year) if first else "")), name=c.name if c else "",
                    tax_id=c.tax_id if c else "")


def dashboard_stats():
    today = dt.date.today(); yday = today - dt.timedelta(days=1); month = today.replace(day=1)
    prev_month = (month - dt.timedelta(days=1)).replace(day=1)
    with db.session() as s:
        live = (Invoice.status == "نهائية", Invoice.kind == "sale")
        tot = lambda a, b=None: s.scalar(select(func.coalesce(func.sum(Invoice.total), 0)).where(*live, Invoice.date >= a, Invoice.date <= (b or a))) or 0
        cnt = lambda *w: s.scalar(select(func.count(Invoice.id)).where(*w)) or 0
        t_today, t_yday = tot(today), tot(yday)
        n_today = cnt(*live, Invoice.date == today)
        sent_today = cnt(*live, Invoice.date == today, Invoice.eta_status.in_(["Valid", "Submitted"]))
        cust_m = s.scalar(select(func.count(func.distinct(Invoice.customer_id))).where(*live, Invoice.date >= month)) or 0
        cust_pm = s.scalar(select(func.count(func.distinct(Invoice.customer_id))).where(*live, Invoice.date >= prev_month, Invoice.date < month)) or 0
        drafts = cnt(Invoice.status == "مسودة")
        pending_eta = cnt(Invoice.eta_status.in_(["في الانتظار", "جاري الإرسال"]))
    low = int(float(get_setting("low_stock", "50") or 50))
    bal = stock_balances(only_nonzero=False)
    low_items = sum(1 for r in bal if (r[6] or 0) < low)
    pct = ((t_today - t_yday) / t_yday * 100) if t_yday else None
    return dict(sales_today=r2(t_today), pct=pct, inv_today=n_today, sent_today=sent_today, customers_month=cust_m,
                customers_diff=cust_m - cust_pm, low_items=low_items, low_limit=low, drafts=drafts, pending_eta=pending_eta)


MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


def sales_series(mode="سنوي"):
    """[(التسمية, القيمة)] — سنوي: شهور السنة / ربع سنوي: الأرباع / شهري: أيام الشهر"""
    today = dt.date.today()
    with db.session() as s:
        rows = s.execute(select(Invoice.date, Invoice.kind, Invoice.total).where(
            Invoice.status == "نهائية", Invoice.date >= dt.date(today.year, 1, 1))).all()
    val = lambda r: r[2] if r[1] == "sale" else -r[2]
    if mode == "شهري":
        days = [0.0] * 31
        for r in rows:
            if r[0].month == today.month: days[r[0].day - 1] += val(r)
        n = (dt.date(today.year + (today.month == 12), today.month % 12 + 1, 1) - dt.timedelta(days=1)).day
        return [(str(d + 1), r2(days[d])) for d in range(n)]
    if mode == "ربع سنوي":
        q = [0.0] * 4
        for r in rows: q[(r[0].month - 1) // 3] += val(r)
        return [(f"الربع {i + 1}", r2(q[i])) for i in range(4)]
    m = [0.0] * 12
    for r in rows: m[r[0].month - 1] += val(r)
    return [(MONTHS_AR[i], r2(m[i])) for i in range(12)]


def profit_series(year=None):
    """[(الشهر, الإيراد, التكلفة, صافي الربح)] على مدار السنة — بعد المرتجعات."""
    year = year or dt.date.today().year
    rev = [0.0] * 12; cost = [0.0] * 12
    with db.session() as s:
        rows = s.execute(select(Invoice.date, Invoice.kind, InvoiceLine.qty, InvoiceLine.total, Item.cost)
                         .join(InvoiceLine, InvoiceLine.invoice_id == Invoice.id)
                         .join(Item, Item.id == InvoiceLine.item_id, isouter=True)
                         .where(Invoice.status == "نهائية", Invoice.currency != "USD",
                                Invoice.date >= dt.date(year, 1, 1), Invoice.date <= dt.date(year, 12, 31))).all()
    for d, kind, qty, total, c in rows:
        sign = 1 if kind == "sale" else -1
        rev[d.month - 1] += sign * (total or 0)
        cost[d.month - 1] += sign * ((qty or 0) * (c or 0))
    return [(MONTHS_AR[i], r2(rev[i]), r2(cost[i]), r2(rev[i] - cost[i])) for i in range(12)]


def channel_breakdown(year=None):
    """توزيع المبيعات على القنوات: محلي آجل / نقدي / تصدير (بالجنيه، التصدير محوّل تقريبيًا بالدولار المسجّل)."""
    year = year or dt.date.today().year
    local_credit = local_cash = export = 0.0
    with db.session() as s:
        rows = s.execute(select(Invoice.kind, Invoice.total, Invoice.currency, Invoice.payment).where(
            Invoice.status == "نهائية", Invoice.date >= dt.date(year, 1, 1), Invoice.date <= dt.date(year, 12, 31))).all()
    for kind, total, cur, pay in rows:
        v = (total or 0) * (1 if kind == "sale" else -1)
        if cur == "USD": export += v
        elif (pay or "") == "نقدي": local_cash += v
        else: local_credit += v
    return [("محلي آجل", r2(local_credit)), ("نقدي", r2(local_cash)), ("تصدير (دولار)", r2(export))]


def profit_totals(year=None):
    ps = profit_series(year)
    rev = sum(p[1] for p in ps); cost = sum(p[2] for p in ps); profit = rev - cost
    margin = (profit / rev * 100) if rev else 0
    return dict(revenue=r2(rev), cost=r2(cost), profit=r2(profit), margin=round(margin, 1))


def user_activity_series(username, days=14):
    """[(يوم, عدد الحركات)] لنشاط مستخدم معيّن آخر N يوم — للوحة الشخصية."""
    from .models import AuditLog
    today = dt.date.today(); start = today - dt.timedelta(days=days - 1)
    counts = {start + dt.timedelta(days=i): 0 for i in range(days)}
    with db.session() as s:
        rows = s.execute(select(AuditLog.at).where(AuditLog.username == username, AuditLog.at >= dt.datetime.combine(start, dt.time()))).all()
    for (at,) in rows:
        d = at.date()
        if d in counts: counts[d] += 1
    return [(d.strftime("%m-%d"), counts[d]) for d in sorted(counts)]


def top_items(n=5, since=None):
    since = since or dt.date.today().replace(month=1, day=1)
    with db.session() as s:
        rows = s.execute(select(InvoiceLine.code, InvoiceLine.description, InvoiceLine.size, Invoice.kind, InvoiceLine.qty)
                         .join(Invoice, InvoiceLine.invoice_id == Invoice.id)
                         .where(Invoice.status == "نهائية", Invoice.date >= since)).all()
    by = {}
    for code, desc, size, kind, qty in rows:
        d = by.setdefault(code, [desc, size, 0.0]); d[2] += qty if kind == "sale" else -qty
    out = sorted(((c, v[0], v[1], r2(v[2])) for c, v in by.items()), key=lambda x: -x[3])[:n]
    return out


def recent_invoices(n=6):
    from sqlalchemy.orm import joinedload
    with db.session() as s:
        return [dict(id=i.id, number=i.number, customer=i.customer.name, date=i.date, kind=i.kind, total=i.total,
                     status=i.status, eta=i.eta_status, payment=i.payment)
                for i in s.scalars(select(Invoice).options(joinedload(Invoice.customer)).where(Invoice.status != "مسودة")
                                   .order_by(Invoice.date.desc(), Invoice.id.desc()).limit(n))]


# ------------------------------------------------------------------ قسم الفواتير الإلكترونية
def eta_documents(d1, d2, status="", kind="", q="", channel=""):
    """الفواتير والمرتجعات النهائية في الفترة مع حالتها عند المصلحة — channel: local (مبيعات محلي) / export (تصدير) / "" الاتنين"""
    from sqlalchemy.orm import joinedload
    with db.session() as s:
        sel = (select(Invoice).options(joinedload(Invoice.customer), joinedload(Invoice.ref_invoice))
               .where(Invoice.date >= d1, Invoice.date <= d2, Invoice.status == "نهائية"))
        if kind: sel = sel.where(Invoice.kind == kind)
        if channel == "export": sel = sel.where(Invoice.currency == "USD")
        elif channel == "local": sel = sel.where(Invoice.currency != "USD")
        if status == "لم ترسل": sel = sel.where(Invoice.eta_status == "")
        elif status == "مرفوضة": sel = sel.where(Invoice.eta_status.in_(["Invalid", "Rejected", "Error"]))
        elif status == "في الانتظار": sel = sel.where(Invoice.eta_status.in_([ETA_QUEUED, "جاري الإرسال"]))
        elif status: sel = sel.where(Invoice.eta_status == status)
        if q: sel = sel.join(Customer, Invoice.customer_id == Customer.id).where(
            Invoice.number.contains(q) | Customer.name.contains(q) | Invoice.eta_uuid.contains(q)
            | Customer.tax_id.contains(q) | Invoice.kind.contains(q))
        return [dict(id=i.id, number=i.number, kind=i.kind, date=i.date, customer=i.customer.name, tax_id=i.customer.tax_id, total=i.total,
                     channel="export" if i.currency == "USD" else "local",
                     eta=i.eta_status, uuid=i.eta_uuid, env=i.eta_env, err=i.eta_error, sent=i.eta_sent_at,
                     ref=i.ref_invoice.number if i.ref_invoice else "")
                for i in s.scalars(sel.order_by(Invoice.date.desc(), Invoice.id.desc()).limit(5000))]


def eta_unstick(invoice_ids):
    """لو وسيط اتقفل في نص الإرسال: «جاري الإرسال» ترجع «في الانتظار»"""
    with db.session() as s:
        n = 0
        for iid in invoice_ids:
            inv = s.get(Invoice, iid)
            if inv.eta_status == "جاري الإرسال": inv.eta_status = ETA_QUEUED; n += 1
        s.commit(); return n


def eta_cancel_queue(invoice_ids):
    with db.session() as s:
        n = 0
        for iid in invoice_ids:
            inv = s.get(Invoice, iid)
            if inv.eta_status == ETA_QUEUED: inv.eta_status = ""; n += 1
        s.commit(); return n


# ------------------------------------------------------------------ GS1
def gs1_ok(code) -> bool:
    import re
    s = re.sub(r"\D", "", str(code or ""))
    if len(s) not in (8, 12, 13, 14): return False
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(s[:-1])))
    return (10 - total % 10) % 10 == int(s[-1])


_SUG = None


def gs1_suggest(code, n=4):
    """أقرب أكواد أصناف ليها GS1 (من كتالوج البرنامج) — اقتراح بس. [(كود, GS1, اسم)]"""
    import difflib
    global _SUG
    if _SUG is None:
        with db.session() as s:
            _SUG = {i.code.upper(): (i.code, i.gs1, f"{i.name} {i.size} {i.sorting}".strip()) for i in s.scalars(select(Item).where(Item.gs1 != ""))}
    hit = _SUG.get(str(code).strip().upper())
    out = [hit] if hit else []
    for k in difflib.get_close_matches(str(code).strip().upper(), list(_SUG), n=n, cutoff=0.7):
        if _SUG[k] not in out: out.append(_SUG[k])
    return out[:n]


def set_items_gs1(mapping: dict) -> int:
    """mapping: {كود الصنف: GS1} — بيحدّث كتالوج البرنامج"""
    global _SUG
    n = 0
    with db.session() as s:
        for code, g in mapping.items():
            it = s.scalar(select(Item).where(Item.code == code))
            if it and g: it.gs1 = g; n += 1
        s.commit()
    _SUG = None
    return n



ETA_LOCKED = ("Valid", "Submitted", "في الانتظار", "جاري الإرسال")


def _fill_gs1_from_catalog(s, inv):
    """سطر من غير GS1 والكتالوج فيه كود للصنف ده: بيتكمّل لوحده (قبل الإرسال)"""
    n = 0
    for l in inv.lines:
        if (l.gs1 or "").strip(): continue
        it = s.get(Item, l.item_id) if l.item_id else s.scalar(select(Item).where(Item.code == l.code))
        if it and (it.gs1 or "").strip(): l.gs1 = it.gs1.strip(); n += 1
    return n


def invoice_gs1_lines(invoice_id):
    """[(كود, وصف, GS1)] لكل أصناف الفاتورة (من غير تكرار)"""
    with db.session() as s:
        inv = s.get(Invoice, invoice_id); out, seen = [], set()
        for l in inv.lines:
            if l.code not in seen: seen.add(l.code); out.append((l.code, " ".join(x for x in (l.description, l.size, l.sorting) if x), l.gs1 or ""))
        return dict(number=inv.number, eta=inv.eta_status, status=inv.status, lines=out)


def set_invoice_gs1(invoice_id, mapping: dict, save_catalog=True) -> int:
    """بيعدّل كود GS1 بس في سطور الفاتورة (حتى لو نهائية) — الكميات والأسعار والإجمالي زي ما هم.
    مش مسموح لو الفاتورة متبعتة أو في الطابور."""
    with db.session() as s:
        inv = s.get(Invoice, invoice_id)
        if inv.eta_status in ETA_LOCKED:
            raise ValueError(f"الفاتورة {inv.number} حالتها عند المصلحة «{inv.eta_status}» — مينفعش يتعدّل الـ GS1 بتاعها دلوقتي")
        n = 0
        for l in inv.lines:
            g = mapping.get(l.code)
            if g is not None and g != l.gs1: l.gs1 = g; n += 1
        s.commit()
    if save_catalog: set_items_gs1(mapping)
    return n


def missing_gs1(invoice_ids):
    """قبل الإرسال: بيكمّل اللي يتكمّل من الكتالوج، وبيرجّع الناقص {كود: (وصف, [أرقام الفواتير])}"""
    out = {}
    with db.session() as s:
        for iid in invoice_ids:
            inv = s.get(Invoice, iid)
            if inv is None or inv.eta_status in ETA_LOCKED: continue
            _fill_gs1_from_catalog(s, inv)
            for l in inv.lines:
                if not (l.gs1 or "").strip():
                    d = out.setdefault(l.code, [" ".join(x for x in (l.description, l.size, l.sorting) if x), []])
                    if inv.number not in d[1]: d[1].append(inv.number)
        s.commit()
    return {k: (v[0], v[1]) for k, v in out.items()}


def apply_gs1_to_invoices(invoice_ids, mapping: dict) -> int:
    """بيحط الأكواد في كل الفواتير المختارة (اللي مش مقفولة) + الكتالوج"""
    n = 0
    with db.session() as s:
        for iid in invoice_ids:
            inv = s.get(Invoice, iid)
            if inv is None or inv.eta_status in ETA_LOCKED: continue
            for l in inv.lines:
                g = mapping.get(l.code)
                if g and l.gs1 != g:
                    l.gs1 = g; n += 1
        s.commit()
    set_items_gs1(mapping)
    return n


def delete_customers(ids):
    """بيحذف العملاء المحددين. اللي عليهم حركات (تصاريح/فواتير) مابيتحذفوش — بيتعملوا «غير نشط».
    بيرجّع (عدد المحذوف، عدد المعطّل)."""
    from sqlalchemy.exc import IntegrityError
    deleted = skipped = 0
    with db.session() as s:
        for cid in ids:
            c = s.get(Customer, cid)
            if not c:
                continue
            try:
                with s.begin_nested():
                    s.delete(c); s.flush()
                deleted += 1
            except IntegrityError:
                c = s.get(Customer, cid)
                if c:
                    c.active = False
                skipped += 1
        s.commit()
    return deleted, skipped


def sales_statement_m2(day=None, cum_from=None, q="", channel="local"):
    """بيان المبيعات بالمتر المربع: لكل عميل م² بالفرز (أول/ثاني/تجاري/رابع) — مسحوبات اليوم + التراكمي + رصيد ما قبله.
    المصدر: إذون التسليم اللي خرجت فعلًا (منصرف). cum_from = بداية التراكمي، day = اليوم."""
    from .models import Delivery, DeliveryLine, Permit
    from .cycle import D_OUT, D_APPROVED, D_INVOICED
    day = day or dt.date.today()
    cum_from = cum_from or day.replace(day=1)
    SORTS = ["أول", "ثاني", "تجاري", "رابع"]
    delivered = (D_OUT, D_APPROVED, D_INVOICED)
    rows = {}
    with db.session() as s:
        sel = (select(Delivery.customer_id, Customer.name, Delivery.date, DeliveryLine.sorting, DeliveryLine.qty)
               .join(DeliveryLine, DeliveryLine.delivery_id == Delivery.id)
               .join(Customer, Customer.id == Delivery.customer_id)
               .join(Permit, Permit.id == Delivery.permit_id)
               .where(Permit.channel == channel, Delivery.status.in_(delivered),
                      Delivery.date >= cum_from, Delivery.date <= day))
        if q: sel = sel.where(Customer.name.contains(q.strip()))
        for cid, name, d, sort, qty in s.execute(sel):
            srt = canon_sorting(sort)
            if srt not in SORTS: srt = "رابع"            # أي فرز غير معروف → رابع عشان ما نضيّعش المتر
            r = rows.setdefault(cid, dict(customer=name, today={k: 0.0 for k in SORTS}, cum={k: 0.0 for k in SORTS}))
            qv = float(qty or 0)
            r["cum"][srt] += qv
            if d == day: r["today"][srt] += qv
    out = []
    for cid, r in rows.items():
        tt = sum(r["today"].values()); ct = sum(r["cum"].values())
        out.append(dict(customer=r["customer"],
                        prior=r2(ct - tt),
                        today={k: r2(r["today"][k]) for k in SORTS}, today_total=r2(tt),
                        cum={k: r2(r["cum"][k]) for k in SORTS}, cum_total=r2(ct)))
    out.sort(key=lambda x: -x["cum_total"])
    tot = dict(today={k: r2(sum(rr["today"][k] for rr in rows.values())) for k in SORTS},
               cum={k: r2(sum(rr["cum"][k] for rr in rows.values())) for k in SORTS})
    tot["today_total"] = r2(sum(tot["today"].values())); tot["cum_total"] = r2(sum(tot["cum"].values()))
    tot["prior"] = r2(tot["cum_total"] - tot["today_total"])
    return dict(rows=out, totals=tot, sorts=SORTS, day=day, cum_from=cum_from)
