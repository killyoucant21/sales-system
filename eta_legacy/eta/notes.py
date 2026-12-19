"""إنشاء إشعار خصم / إضافة من فاتورة موجودة: بيكتبه كسطر جديد في نفس ملف الإكسيل (شيت الفواتير + شيت البنود)،
والبرنامج بيقراه ويبعته زي أي فاتورة. بيشتغل مع ملفات المحلي والتصدير (xlsx/xlsm)."""
import os, shutil, copy
from decimal import Decimal as D

TYPE_H, REF_H = "نوع المستند", "الفاتورة الأصلية"
R2 = D("0.01")
def _d(v):
    try: return D(str(v).replace(",", "").strip() or "0")
    except Exception: return D(0)

def _hdr(ws): return {str(c.value).strip(): c.column for c in ws[1] if c.value}
def _first(h, *names):
    for n in names:
        if n in h: return h[n]
    return None

def next_number(existing, orig, prefix):
    """رقم إشعار غير مكرر: CN-<الأصلية>-1 ثم -2..."""
    n = 1
    while f"{prefix}-{orig}-{n}" in existing: n += 1
    return f"{prefix}-{orig}-{n}"

def add_note(path, orig_key, new_key, typ_ar, picks):
    """picks: {ترتيب البند في الفاتورة الأصلية (من 0): (الكمية, سعر الوحدة بالجنيه لو اتغيّر أو None)}.
    بيرجّع (عدد البنود, الإجمالي). لازم الملف مقفول."""
    import openpyxl
    if not path or not path.lower().endswith((".xlsx", ".xlsm")): raise RuntimeError("إنشاء الإشعار بيشتغل على ملفات xlsx فقط — حوّل الملف الأول")
    bak = os.path.splitext(path)[0] + ".backup" + os.path.splitext(path)[1]
    if not os.path.exists(bak): shutil.copy2(path, bak)
    try: wb = openpyxl.load_workbook(path, keep_vba=path.lower().endswith(".xlsm"))
    except PermissionError: raise RuntimeError("مش قادر أفتح الملف — اقفله من الإكسيل وجرب تاني")
    ws1, ws2 = wb.worksheets[0], wb.worksheets[1]; h1, h2 = _hdr(ws1), _hdr(ws2)
    export = "كود الفاتورة" in h1 and "العملة" in h1
    k1 = h1.get("كود الفاتورة" if export else "رقم الفاتورة"); k2 = h2.get("كود الفاتورة" if export else "رقم الفاتورة")
    if not k1 or not k2: raise RuntimeError("مش لاقي عمود رقم الفاتورة في الملف")
    row = next((r for r in range(2, ws1.max_row + 1) if str(ws1.cell(r, k1).value or "").strip() == orig_key), None)
    if row is None: raise RuntimeError(f"الفاتورة {orig_key} مش موجودة في الملف")
    if any(str(ws1.cell(r, k1).value or "").strip() == new_key for r in range(2, ws1.max_row + 1)): raise RuntimeError(f"الرقم {new_key} موجود قبل كده")
    lrows = [r for r in range(2, ws2.max_row + 1) if str(ws2.cell(r, k2).value or "").strip() == orig_key]
    # أعمدة النوع والفاتورة الأصلية (لو مش موجودة بتتضاف في آخر الشيت)
    for name in (TYPE_H, REF_H):
        if name not in h1:
            c = ws1.max_column + 1; ws1.cell(1, c, name); h1[name] = c
    nr = ws1.max_row + 1
    for c in range(1, ws1.max_column + 1):
        src = ws1.cell(row, c); dst = ws1.cell(nr, c); dst.value = src.value; dst._style = copy.copy(src._style)
    ws1.cell(nr, k1).value = new_key
    for name in ("م",):
        if name in h1: ws1.cell(nr, h1[name]).value = nr - 1
    for name in ("حالة الضرائب", "كود الضرائب (UUID)", "رقم الإرسال (Submission ID)", "أخطاء / ملاحظات الرد", "حالة الفعلي", "UUID فعلي", "Submission ID فعلي",
                 "حالة التجريبي", "UUID تجريبي", "Submission ID تجريبي"):
        if name in h1: ws1.cell(nr, h1[name]).value = None
    for name in ("حالة الفعلي", "حالة التجريبي"):
        if name in h1: ws1.cell(nr, h1[name]).value = "لم ترسل"
    ws1.cell(nr, h1[TYPE_H]).value = typ_ar; ws1.cell(nr, h1[REF_H]).value = orig_key
    tot_s = tot_t = tot_f = D(0)
    for idx, (qty, price) in sorted(picks.items()):
        r0 = lrows[idx]; r = ws2.max_row + 1
        for c in range(1, ws2.max_column + 1):
            src = ws2.cell(r0, c); dst = ws2.cell(r, c); dst.value = src.value; dst._style = copy.copy(src._style)
        ws2.cell(r, k2).value = new_key
        qty = _d(qty)
        if export:
            fx = _d(ws2.cell(r0, h2["سعر الصرف"]).value) if "سعر الصرف" in h2 else D(1)
            sold = _d(ws2.cell(r0, h2["سعر الوحدة بالعملة"]).value) if price is None else _d(price) / (fx or D(1))
            egp = (sold * fx).quantize(D("0.00001")); line = (qty * egp).quantize(R2)
            ws2.cell(r, h2["الكمية (م²)"]).value = float(qty); ws2.cell(r, h2["سعر الوحدة بالعملة"]).value = float(sold)
            ws2.cell(r, h2["سعر الوحدة (ج.م)"]).value = float(egp)
            if "إجمالي البند (ج.م)" in h2: ws2.cell(r, h2["إجمالي البند (ج.م)"]).value = float(line)
            tot_s += line; tot_f += qty * sold
        else:
            qc = _first(h2, "الكمية بالمتر (Qty)", "الكمية (م²)"); pc = _first(h2, "سعر الوحدة (ج.م)")
            p = _d(ws2.cell(r0, pc).value) if price is None else _d(price)
            s = (qty * p).quantize(R2); t = (s * D("0.14")).quantize(R2)
            ws2.cell(r, qc).value = float(qty); ws2.cell(r, pc).value = float(p)
            for names, val in ((("الإجمالي قبل الضريبة (ج.م)", "إجمالي البند (ج.م)"), s), (("مبلغ الضريبة 14% (ج.م)", "قيمة الضريبة (ج.م)"), t), (("الإجمالي شامل الضريبة (ج.م)", "الإجمالي بعد الضريبة"), s + t)):
                c = _first(h2, *names)
                if c: ws2.cell(r, c).value = float(val)
            tot_s += s; tot_t += t
    if export:
        for name, val in (("إجمالي بالعملة الأجنبية", tot_f.quantize(R2)), ("الخصم (ج.م)", D(0)), ("الإجمالي بالجنيه المصري", tot_s)):
            if name in h1: ws1.cell(nr, h1[name]).value = float(val)
        total = tot_s
    else:
        for names, val in ((("الإجمالي قبل الضريبة (ج.م)", "إجمالي المبيعات (ج.م)"), tot_s), (("ضريبة القيمة المضافة 14%",), tot_t), (("الصافي شامل الضريبة (ج.م)", "الإجمالي الشامل (ج.م)"), tot_s + tot_t)):
            c = _first(h1, *names)
            if c: ws1.cell(nr, c).value = float(val)
        total = tot_s + tot_t
    try: wb.save(path)
    except PermissionError: raise RuntimeError("مش قادر أكتب في الملف — اقفله من الإكسيل وجرب تاني")
    return len(picks), total


def make_note_file(folder, doc, orig_uuid, orig_number, new_key, typ_ar, picks):
    # ملاحظة: المصلحة بتشترط إن مرجع أمر الشراء (إذن التسليم) في الإشعار يكون نفس اللي في الفاتورة الأصلية (DR312) — فبنسخه كما هو
    """للفاتورة اللي مش في الملف المفتوح (اتجابت من المصلحة): بيعمل ملف إكسيل جديد جنب الملف الحالي فيه الإشعار وبنوده،
    جاهز للإرسال، والفاتورة الأصلية فيه = الـ UUID. بيرجّع (عدد البنود, الإجمالي, مسار الملف)"""
    import openpyxl, datetime
    rc = doc.get("receiver") or {}; ad = rc.get("address") or {}; export = rc.get("type") == "F"
    wb = openpyxl.Workbook(); a = wb.active; a.title = "ملخص الفواتير"; b = wb.create_sheet("بنود الأصناف التفصيلية")
    lines = doc.get("invoiceLines", []); today = datetime.date.today().isoformat(); tot_s = tot_t = tot_f = D(0)
    if export:
        a.append(["م", "رقم الفاتورة", "كود الفاتورة", "تاريخ الإصدار", "اسم العميل الخارجي", "كود الدولة", "الدولة/المدينة", "العنوان", "العملة", "سعر الصرف",
                  "إجمالي بالعملة الأجنبية", "الخصم (ج.م)", "الإجمالي بالجنيه المصري", "حالة الفعلي", "UUID فعلي", "Submission ID فعلي", "حالة التجريبي", "UUID تجريبي", "Submission ID تجريبي", TYPE_H, REF_H, "كود العميل الخارجي", "إذن التسليم"])
        b.append(["م", "رقم الفاتورة", "كود الفاتورة", "كود الصنف", "كود GS1 / EGS الدولي", "اسم وتوصيف الصنف", "النوع", "المقاس", "الفرز", "اللون", "الكمية (م²)",
                  "سعر الوحدة بالعملة", "سعر الصرف", "سعر الوحدة (ج.م)", "إجمالي البند (ج.م)", "نسبة الضريبة"])
        cur = (lines[0]["unitValue"].get("currencySold") if lines else "") or "USD"; fx0 = lines[0]["unitValue"].get("currencyExchangeRate", 1) if lines else 1
    else:
        a.append(["م", "رقم الفاتورة", "إذن التسليم", "تاريخ الإصدار", "نوع الفاتورة", "اسم العميل", "الرقم الضريبي", "الدولة", "المحافظة", "العنوان", "الإجمالي قبل الضريبة (ج.م)",
                  "ضريبة القيمة المضافة 14%", "الصافي شامل الضريبة (ج.م)", "حالة التجريبي", "UUID تجريبي", "Submission ID تجريبي", "حالة الفعلي", "UUID فعلي", "Submission ID فعلي", TYPE_H, REF_H])
        b.append(["رقم الفاتورة", "كود الصنف الداخلي", "كود GS1 الدولي", "بيان الصنف", "الفرز", "الطن", "اللون", "الكمية بالمتر (Qty)", "سعر الوحدة (ج.م)",
                  "الإجمالي قبل الضريبة (ج.م)", "نسبة الضريبة %", "مبلغ الضريبة 14% (ج.م)", "الإجمالي شامل الضريبة (ج.م)"])
    for idx, (qty, price) in sorted(picks.items()):
        ln = lines[idx]; uv = ln.get("unitValue", {}); qty = _d(qty)
        if export:
            fx = _d(uv.get("currencyExchangeRate", fx0)) or D(1)
            sold = _d(uv.get("amountSold")) if price is None else _d(price) / fx
            egp = (sold * fx).quantize(D("0.00001")); line = (qty * egp).quantize(R2); tot_s += line; tot_f += qty * sold
            b.append([len(b["A"]) , "", new_key, ln.get("internalCode", ""), ln.get("itemCode", ""), ln.get("description", ""), "", "", "", "", float(qty), float(sold), float(fx), float(egp), float(line), "0%"])
        else:
            p = _d(uv.get("amountEGP")) if price is None else _d(price)
            s = (qty * p).quantize(R2); t = (s * D("0.14")).quantize(R2); tot_s += s; tot_t += t
            b.append([new_key, ln.get("internalCode", ""), ln.get("itemCode", ""), ln.get("description", ""), "", "", "", float(qty), float(p), float(s), 14, float(t), float(s + t)])
    place = ad.get("governate", "")
    if export:
        a.append([1, "", new_key, today, rc.get("name", ""), ad.get("country", ""), place, ad.get("street", ""), cur, float(_d(fx0)), float(tot_f.quantize(R2)), 0, float(tot_s),
                  "لم ترسل", "-", "-", "لم ترسل", "-", "-", typ_ar, orig_uuid, rc.get("id", ""), doc.get("purchaseOrderReference", "")]); total = tot_s
    else:
        a.append([1, new_key, doc.get("purchaseOrderReference", ""), today, "آجل", rc.get("name", ""), rc.get("id", ""), ad.get("country", "EG"), place, ad.get("street", ""), float(tot_s), float(tot_t), float(tot_s + tot_t),
                  "لم ترسل", "-", "-", "لم ترسل", "-", "-", typ_ar, orig_uuid]); total = tot_s + tot_t
    safe = "".join(ch for ch in new_key if ch.isalnum() or ch in "-_") or "note"
    path = os.path.join(folder, f"إشعار {safe}.xlsx"); n = 1
    while os.path.exists(path): n += 1; path = os.path.join(folder, f"إشعار {safe} ({n}).xlsx")
    wb.save(path); return len(picks), total, path
