"""كود GS1: فحص رقم التحقق، تذكّر الأكواد اللي بتكتبها بإيدك، وكتابتها في الإكسيل."""
import json, os, re, shutil
from .util import app_dir

def clean(code): return re.sub(r"\D", "", str(code or ""))

def check_digit_ok(code):
    """رقم التحقق بتاع GTIN (8/12/13/14 رقم)"""
    s = clean(code)
    if len(s) not in (8, 12, 13, 14): return False
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(s[:-1])))
    return (10 - total % 10) % 10 == int(s[-1])

def norm(code):
    """توحيد كود الصنف للمقارنة: حروف كبيرة، من غير مسافات/شرطات، وبدون .0 في الآخر"""
    return re.sub(r"[\s\-_/\\]", "", re.sub(r"\.0+$", "", str(code or "").strip())).upper()

def suggest(code, sku2, n=3):
    """أقرب أكواد أصناف في ملف المنتجات (اقتراح بس — مش بيتحط لوحده). بيرجّع [(SKU, GS1)]"""
    import difflib
    c = norm(code); keys = [k for k in sku2 if k == norm(k)]
    return [(k, sku2[k]) for k in difflib.get_close_matches(c, keys, n=n, cutoff=0.72)]

def _path(): return os.path.join(app_dir(), "gs1_overrides.json")
def load_overrides():
    try: return {str(k): clean(v) for k, v in json.load(open(_path(), encoding="utf-8")).items() if clean(v)}
    except Exception: return {}
def save_override(code, gs1):
    d = load_overrides(); d[str(code).strip()] = clean(gs1)
    with open(_path(), "w", encoding="utf-8") as f: json.dump(d, f, ensure_ascii=False, indent=2)

def resolve(code, line_gs1, sku2, gtins, overrides):
    """(gs1, تنبيه, مشكلة). الأولوية: كود الشيت لو معروف ← اللي كتبته بإيدك ← ملف المنتجات ← كود الشيت لو سليم"""
    g = clean(line_gs1)
    if g and (not gtins or g in gtins): return g, None, None
    alt = overrides.get(code) or sku2.get(code) or sku2.get(norm(code))
    if alt: return alt, None, None
    if g and check_digit_ok(g): return g, f"GS1 {g} للصنف {code} مش في ملف المنتجات (المصلحة هي اللي هتحكم عليه)", None
    return g, None, f"GS1 غير موجود للصنف {code}"

def write_to_excel(path, mapping):
    """بيكتب GS1 في شيت البنود لكل صف كود الصنف بتاعه في mapping. لازم الملف يكون مقفول. بيرجّع عدد الصفوف."""
    if not path or not path.lower().endswith((".xlsx", ".xlsm")): return 0
    import openpyxl
    bak = os.path.splitext(path)[0] + ".backup" + os.path.splitext(path)[1]
    try:
        if not os.path.exists(bak): shutil.copy2(path, bak)
        wb = openpyxl.load_workbook(path, keep_vba=path.lower().endswith(".xlsm")); ws = wb.worksheets[1]
        hdr = {str(c.value).strip(): c.column for c in ws[1] if c.value}
        cc = hdr.get("كود الصنف الداخلي") or hdr.get("كود الصنف"); gc = hdr.get("كود GS1 الدولي") or hdr.get("كود GS1 / EGS الدولي")
        if not cc or not gc: raise RuntimeError("مش لاقي عمود كود الصنف أو GS1 في شيت البنود")
        n = 0
        for r in range(2, ws.max_row + 1):
            c = str(ws.cell(r, cc).value or "").strip()
            if c in mapping:
                cell = ws.cell(r, gc); cell.number_format = "@"; cell.value = clean(mapping[c]); n += 1
        wb.save(path); return n
    except PermissionError:
        raise RuntimeError("مش قادر أكتب في الملف — اقفله من الإكسيل وجرب تاني")
