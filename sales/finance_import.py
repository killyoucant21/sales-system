"""استيراد بيانات المالية من ملفات Excel — موردين / مشتريات (نموذج 41) / مصروفات / تحصيلات وشيكات / واردات بنوك.
كل دالة: importer(path, apply) -> dict(new, updated, errors, preview) — متوافقة مع import_dialog.run.
بتعيد استخدام منطق البرنامج نفسه (أرقام تلقائية، حساب ض.ق.م وأ.ت.ص) عشان الأرقام تطابق الإدخال اليدوي."""
from __future__ import annotations
import datetime as dt
from sqlalchemy import select
from . import db
from .services import _rows, _t, _f, _date, r2
from .models import Supplier, Purchase, Expense, Payment, Customer, CashMove
from .finance import _next, add_cash
from .form41 import wht_for

_pick = lambda row, *names: next((row[c] for c in names if c in row and row[c] not in (None, "")), None)


def _canon_sup_cat(v) -> str:
    t = _t(v)
    if "قطع" in t or "غيار" in t: return "قطع غيار"
    if "زيت" in t or "زيوت" in t or "محروق" in t: return "زيوت"
    if "تعبئة" in t or "تغليف" in t: return "تعبئة"
    if "خدم" in t: return "خدمات"
    if "خام" in t or "مواد" in t: return "خام"
    return t or "خام"


# ===================================================================== الموردين
def import_suppliers(path, apply=True):
    new = upd = 0; errors = []; preview = []
    with db.session() as s:
        existing = {(sp.tax_id or sp.name): sp for sp in s.scalars(select(Supplier))}
        for n, row in enumerate(_rows(path, ("اسم المورد", "الرقم الضريبي")), start=2):
            name = _t(_pick(row, "اسم المورد", "اسم المورد / الشركة", "الاسم", "اسم المورد الرسمي"))
            if not name:
                if any(_t(v) for v in row.values()): errors.append(f"سطر {n}: اسم المورد فاضي")
                continue
            tax = _t(_pick(row, "الرقم الضريبي", "الرقم الضريبى")).replace("-", "").replace(" ", "")
            if tax.endswith(".0"): tax = tax[:-2]
            vals = dict(name=name, tax_id=tax, code=_t(_pick(row, "الكود", "كود المورد")),
                        reg_no=_t(_pick(row, "السجل التجاري")), category=_canon_sup_cat(_pick(row, "التصنيف", "تصنيف التوريد", "النوع")),
                        activity=_t(_pick(row, "النشاط", "أنشطة التوريد", "نشاط التوريد")), governorate=_t(_pick(row, "المحافظة")),
                        address=_t(_pick(row, "العنوان")), phone=_t(_pick(row, "الهاتف", "التليفون", "الموبايل")),
                        contact=_t(_pick(row, "مسؤول الاتصال", "مسؤول الاتصال / الهاتف")),
                        opening=_f(_pick(row, "رصيد افتتاحي", "الرصيد الافتتاحي")) or 0)
            st = _t(_pick(row, "الحالة")); active = not (st in ("معطل", "موقوف", "غير نشط"))
            o = existing.get(tax or name)
            preview.append(("تحديث" if o else "جديد", vals["code"], name, vals["category"]))
            if o:
                upd += 1
                if apply:
                    for k, v in vals.items():
                        if v not in (None, "", 0): setattr(o, k, v)
                    o.active = active
            else:
                new += 1
                o = Supplier(active=active, **vals)
                if apply: s.add(o)
                existing[tax or name] = o
        if apply: s.commit()
        else: s.rollback()
    return dict(new=new, updated=upd, errors=errors, preview=preview)


# ===================================================================== المشتريات (مستوى الفاتورة — يغذّي نموذج 41)
def _import_purchases(path, apply, kind):
    new = 0; errors = []; preview = []
    with db.session() as s:
        sups = list(s.scalars(select(Supplier)))
        by_tax = {sp.tax_id: sp for sp in sups if sp.tax_id}; by_name = {sp.name.strip(): sp for sp in sups}
        for n, row in enumerate(_rows(path, ("المبلغ قبل الضريبة",)), start=2):
            name = _t(_pick(row, "اسم المورد", "اسم المورد / الشركة", "المورد", "اسم الممول"))
            tax = _t(_pick(row, "الرقم الضريبي", "الرقم الضريبي للمورد", "الرقم الضريبي للممول")).replace("-", "").replace(" ", "")
            if tax.endswith(".0"): tax = tax[:-2]
            before = _f(_pick(row, "المبلغ قبل الضريبة", "المبلغ الأساسي", "القيمة", "القيمة الإجمالية للتعامل"))
            if not name and not tax:
                if before: errors.append(f"سطر {n}: مفيش مورد")
                continue
            if before <= 0:
                errors.append(f"سطر {n}: المبلغ قبل الضريبة صفر ({name})"); continue
            sup = by_tax.get(tax) or by_name.get(name)
            deal = _t(_pick(row, "طبيعة التعامل", "نوع التعامل")) or "توريدات"
            vat_rate = _f(_pick(row, "نسبة ض.ق.م", "نسبة الضريبة")) or 14.0
            wht_rate = _pick(row, "نسبة الخصم", "نسبة أ.ت.ص", "النسبة")
            wht_rate = _f(wht_rate) if wht_rate not in (None, "") else wht_for(deal)
            date = _date(_pick(row, "التاريخ", "تاريخ الاستلام", "تاريخ التعامل", "تاريخ الفاتورة"))
            ref = _t(_pick(row, "رقم فاتورة المورد", "رقم الفاتورة", "المرجع"))
            preview.append(("جديد", ref or "-", name or (sup.name if sup else tax), f"{before:,.2f}"))
            new += 1
            if apply:
                if not sup:
                    sup = Supplier(name=name or tax, tax_id=tax, category=_canon_sup_cat(kind))
                    s.add(sup); s.flush()
                    by_tax[tax] = sup; by_name[sup.name.strip()] = sup
                before = r2(before); vat = r2(before * r2(vat_rate) / 100); wht = r2(before * r2(wht_rate) / 100)
                p = Purchase(number=_next(s, Purchase, "PU", "pu_next"), date=date, supplier_id=sup.id, ref=ref,
                             kind=kind, deal_type=deal, supplier_tax=sup.tax_id or tax, before_tax=before,
                             vat_rate=r2(vat_rate), vat=vat, wht_rate=r2(wht_rate), wht=wht, total=r2(before + vat - wht),
                             status="مسجلة", notes=_t(_pick(row, "ملاحظات")))
                s.add(p)
        if apply: s.commit()
        else: s.rollback()
    return dict(new=new, updated=0, errors=errors, preview=preview)


def import_purchases_raw(path, apply=True): return _import_purchases(path, apply, "خام")
def import_purchases_spare(path, apply=True): return _import_purchases(path, apply, "قطع غيار")
def import_purchases_oil(path, apply=True): return _import_purchases(path, apply, "زيوت")
def import_purchases_pack(path, apply=True): return _import_purchases(path, apply, "تعبئة")
def import_purchases_maintenance(path, apply=True): return _import_purchases(path, apply, "صيانة")
def import_purchases_writing(path, apply=True): return _import_purchases(path, apply, "كتابة وطباعة")


# ===================================================================== المصروفات (صادر الصندوق)
def import_expenses(path, apply=True):
    new = 0; errors = []; preview = []
    with db.session() as s:
        for n, row in enumerate(_rows(path, ("المبلغ",)), start=2):
            amount = _f(_pick(row, "المبلغ", "المبلغ المنصرف", "الصافي"))
            cat = _t(_pick(row, "البند", "التصنيف", "القسم", "البيان"))
            if amount <= 0:
                if cat: errors.append(f"سطر {n}: المبلغ صفر ({cat})")
                continue
            date = _date(_pick(row, "التاريخ", "تاريخ الصرف"))
            method = _t(_pick(row, "طريقة الدفع", "طريقة الصرف")) or "نقدي"
            account = _t(_pick(row, "التوجيه الحسابي", "التوجيه", "الحساب"))
            ref = _t(_pick(row, "المرجع", "رقم السند")); notes = _t(_pick(row, "ملاحظات", "البيان"))
            preview.append(("جديد", ref or "-", cat or "مصروف", f"{amount:,.2f}"))
            new += 1
            if apply:
                e = Expense(number=_next(s, Expense, "EX", "ex_next"), date=date, category=cat or "مصروف",
                            amount=r2(amount), method=("بنك" if "بنك" in method else "نقدي"), account=account, ref=ref, notes=notes)
                s.add(e)
        if apply: s.commit()
        else: s.rollback()
    return dict(new=new, updated=0, errors=errors, preview=preview)


# ===================================================================== التحصيلات / الشيكات / البنوك (Payment)
def _import_payments(path, apply, force_method=""):
    new = 0; errors = []; preview = []
    with db.session() as s:
        custs = list(s.scalars(select(Customer)))
        by_tax = {c.tax_id: c for c in custs if c.tax_id}; by_name = {c.name.strip(): c for c in custs}
        for n, row in enumerate(_rows(path, ("المبلغ",)), start=2):
            amount = _f(_pick(row, "المبلغ", "المبلغ المحصل", "قيمة الشيك", "المبلغ النقدي"))
            name = _t(_pick(row, "اسم العميل", "العميل", "العميل الآجل", "المسدد"))
            tax = _t(_pick(row, "الرقم الضريبي")).replace("-", "").replace(" ", "")
            if tax.endswith(".0"): tax = tax[:-2]
            if amount <= 0:
                if name: errors.append(f"سطر {n}: المبلغ صفر ({name})")
                continue
            if not name and not tax:
                errors.append(f"سطر {n}: مفيش عميل"); continue
            cust = by_tax.get(tax) or by_name.get(name)
            method = force_method or _t(_pick(row, "طريقة الدفع", "طريقة السداد")) or "نقدي"
            date = _date(_pick(row, "التاريخ", "تاريخ الاستلام", "تاريخ الإيصال"))
            ref = _t(_pick(row, "المرجع", "رقم الشيك", "رقم الإيصال", "رقم الشيك الورقي"))
            bank = _t(_pick(row, "البنك", "البنك الساحب", "البنك الموجّه"))
            account = _t(_pick(row, "التوجيه الحسابي", "حساب التوجيه", "الحساب"))
            due = _pick(row, "تاريخ الاستحقاق", "استحقاق الصرف")
            due = _date(due) if due not in (None, "") else None
            is_check = "شيك" in method
            preview.append(("جديد", ref or "-", name or (cust.name if cust else tax), f"{amount:,.2f}"))
            new += 1
            if apply:
                if not cust:
                    cust = Customer(name=name or tax, tax_id=tax)
                    s.add(cust); s.flush()
                    by_tax[tax] = cust; by_name[cust.name.strip()] = cust
                p = Payment(number=_next(s, Payment, "RC", "rc_next"), date=date, customer_id=cust.id, amount=r2(amount),
                            method=("شيك" if is_check else method), ref=ref, bank=bank, account=account, due_date=due,
                            check_state=("تحت التحصيل" if is_check else ""), notes=_t(_pick(row, "ملاحظات", "البيان")))
                s.add(p)
        if apply: s.commit()
        else: s.rollback()
    return dict(new=new, updated=0, errors=errors, preview=preview)


def import_collections(path, apply=True): return _import_payments(path, apply)
def import_checks(path, apply=True): return _import_payments(path, apply, force_method="شيك")
def import_bank(path, apply=True): return _import_payments(path, apply, force_method="تحويل بنكي")


# ===================================================================== وارد / صادر الصندوق العام (CashMove)
def import_cash(path, apply=True, direction="وارد"):
    new = 0; errors = []; preview = []
    for n, row in enumerate(_rows(path, ("المبلغ",)), start=2):
        amount = _f(_pick(row, "المبلغ", "الصافي"))
        reason = _t(_pick(row, "البيان", "السبب", "الملاحظات"))
        if amount <= 0:
            if reason: errors.append(f"سطر {n}: المبلغ صفر")
            continue
        preview.append(("جديد", "-", reason or direction, f"{amount:,.2f}"))
        new += 1
        if apply:
            add_cash(direction, amount, reason or direction, date=_date(_pick(row, "التاريخ")),
                     ref=_t(_pick(row, "المرجع")), account=_t(_pick(row, "التوجيه الحسابي", "الحساب")))
    return dict(new=new, updated=0, errors=errors, preview=preview)
