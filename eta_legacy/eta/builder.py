import os
import io
from . import gs1 as G
from dataclasses import dataclass, field
from decimal import Decimal
from .util import r5, rounder
from .tables import read_tables, read_bytes, sv, dv

H_LOCAL = dict(key="رقم الفاتورة", status="حالة الضرائب", uuid="كود الضرائب (UUID)",
               sub="رقم الإرسال (Submission ID)", err="أخطاء / ملاحظات الرد")

@dataclass
class Inv:
    row: int; kind: str; key: str; key_header: str; internal_id: str; customer: str
    total: Decimal; status: str; uuid: str; cols: tuple; doc: dict
    problems: list = field(default_factory=list); warnings: list = field(default_factory=list); missing: list = field(default_factory=list)
    doc_type: str = "I"; ref: str = ""; err: str = ""        # I فاتورة / C إشعار خصم / D إشعار إضافة، و«الفاتورة الأصلية» للإشعارات
    @property
    def type_ar(self): return DOC_AR.get(self.doc_type, "فاتورة")
    @property
    def sendable(self): return self.status not in ("Valid", "Submitted") and not self.problems

DOC_AR = {"I": "فاتورة", "C": "إشعار خصم", "D": "إشعار إضافة"}
H_TYPE, H_REF = "نوع المستند", "الفاتورة الأصلية"

def doc_type_of(v):
    """بيفهم النوع من الخلية: فاتورة / إشعار خصم / إشعار إضافة (أو C / D / credit / debit)"""
    t = sv(v).strip().lower()
    if not t: return "I"
    if t in ("c", "credit", "credit note") or "خصم" in t or "دائن" in t: return "C"
    if t in ("d", "debit", "debit note") or "اضافة" in t or "إضافة" in t or "اضافه" in t or "مدين" in t: return "D"
    if t in ("i", "invoice") or "فاتورة" in t or "فاتوره" in t: return "I"
    return "?"

def _looks_uuid(x): return len(x) == 26 and x.isalnum() and x.upper() == x

def resolve_refs(invs):
    """بيربط الإشعارات (خصم/إضافة) بـ UUID الفاتورة الأصلية لو هي في نفس الملف أو مكتوب UUID مباشرة. الباقي بيتكمّل وقت الإرسال من المصلحة"""
    by = {i.internal_id: i for i in invs}
    for i in invs:
        if i.doc_type == "I": continue
        r = i.ref.strip()
        if not r: i.problems.append(f"{i.type_ar}: اكتب الفاتورة الأصلية في عمود «{H_REF}»"); continue
        if r == i.internal_id: i.problems.append("الإشعار مشاور على نفسه"); continue
        o = by.get(r)
        if o is not None:
            if o.doc_type != "I": i.problems.append(f"الفاتورة الأصلية {r} نفسها إشعار — لازم تكون فاتورة")
            elif o.uuid: i.doc["references"] = [o.uuid]
        elif _looks_uuid(r): i.doc["references"] = [r]

def load_products(path):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(read_bytes(path)), read_only=True, data_only=True)
    it = wb["Product"].iter_rows(values_only=True)
    hdr = [sv(x) for x in next(it)]; ib, isk = hdr.index("Barcode"), hdr.index("Sku Number")
    sku2, all_ = {}, set()
    for r in it:
        bc, sku = sv(r[ib]), sv(r[isk])
        if bc:
            all_.add(bc)
            if sku: sku2[sku] = bc; sku2.setdefault(G.norm(sku), bc)
    return sku2, all_

def products_file(s):
    """ملف المنتجات: اللي في إعدادات الحساب لو متحدد وموجود، غير كده الملف الجاهز جوه البرنامج"""
    p = getattr(s, "products_path", "")
    if p and os.path.exists(p): return p
    from .images import asset
    d = asset("products-with-glns.xlsx"); return d if os.path.exists(d) else ""

def _issuer(s):
    return {"address": {"branchID": "0", "country": "EG", "governate": s.issuer_governate, "regionCity": s.issuer_city,
                        "street": s.issuer_street, "buildingNumber": s.issuer_building},
            "type": "B", "id": s.issuer_rin, "name": s.issuer_name}

def _status_cols(summary_headers, env):
    """أعمدة الحالة: التجريبي والفعلي ليهم أعمدة منفصلة دايماً (بتتعمل لوحدها لو مش موجودة).
    الاستثناء: ملف قديم فيه عمود 'حالة الضرائب' بس — بنعتبره بتاع الفعلي."""
    sfx = "فعلي" if env == "prod" else "تجريبي"
    if env == "prod" and "حالة الفعلي" not in summary_headers and H_LOCAL["status"] in summary_headers:
        return (H_LOCAL["status"], H_LOCAL["uuid"], H_LOCAL["sub"], H_LOCAL["err"])
    return (f"حالة ال{sfx}", f"UUID {sfx}", f"Submission ID {sfx}", "ملاحظات الرد")

def _clean_status(v):
    v = sv(v); return "" if v in ("-", "لم ترسل") else v

def load_invoices(path, s):
    global _R, _UNIT
    _R = rounder(getattr(s, 'decimals', 5)); _UNIT = getattr(s, 'unit_type', 'MTK') or 'MTK'
    tables = read_tables(path)
    if len(tables) < 2: raise ValueError("الملف لازم يكون فيه شيتين: الفواتير والبنود")
    summ, lines = tables[0], tables[1]
    pf = products_file(s); sku2, gtins = load_products(pf) if pf else ({}, set())
    global _SKU2; _SKU2 = sku2
    export = "العملة" in summ.headers and "كود الفاتورة" in summ.headers
    key_h = "كود الفاتورة" if export else H_LOCAL["key"]
    for need in (key_h, "تاريخ الإصدار"):
        if need not in summ.headers: raise ValueError(f"العمود '{need}' مش موجود في الشيت الأول")
    cols = _status_cols(summ.headers, s.env)
    _OV.clear(); _OV.update(G.load_overrides())
    by = {}
    for l in lines.rows: by.setdefault(sv(l.get(key_h)), []).append(l)
    out = []
    for h in summ.rows:
        key = sv(h.get(key_h))
        if not key: continue
        ls = by.get(key, [])
        _WARN.clear(); _MISS.clear()
        inv = (_export if export else _local)(h, ls, key, key_h, cols, s, sku2, gtins)
        inv.warnings += _WARN; inv.missing += list(dict.fromkeys(_MISS))
        t = doc_type_of(h.get(H_TYPE))
        if t == "?": inv.problems.append(f"نوع المستند «{sv(h.get(H_TYPE))}» مش مفهوم (اكتب: فاتورة / إشعار خصم / إشعار إضافة)"); t = "I"
        inv.doc_type = t; inv.ref = sv(h.get(H_REF)); inv.doc["documentType"] = t
        inv.err = sv(h.get(cols[3])) if inv.status not in ("Valid", "") or sv(h.get(cols[3])) not in ("", "-") else ""
        out.append(inv)
    resolve_refs(out)
    return out

_SKU2 = {}
_R, _UNIT = r5, 'MTK'   # التقريب والوحدة (من إعدادات الحساب)
_OV, _WARN, _MISS = {}, [], []      # أكواد GS1 اللي كتبتها بإيدك + تنبيهات وأصناف ناقصة للفاتورة الحالية

def _gs1(l, code, sku2, gtins, probs, col):
    g, warn, prob = G.resolve(code, sv(l.get(col)), sku2, gtins, _OV)
    if warn: _WARN.append(warn)
    if prob:
        probs.append(prob); _MISS.append((code, sv(l.get("بيان الصنف")) or sv(l.get("اسم وتوصيف الصنف"))))
    return g

def _local(h, ls, key, key_h, cols, s, sku2, gtins):
    probs, items = [], []
    if sv(h.get("الدولة")) not in ("", "EG"): probs.append("الدولة مش مصر — استخدم ملف التصدير")
    tot_s = tot_t = Decimal(0)
    for l in ls:
        code = sv(l.get("كود الصنف الداخلي")); qty, price = dv(l.get("الكمية بالمتر (Qty)")), dv(l.get("سعر الوحدة (ج.م)"))
        sales = _R(qty * price); tax = _R(sales * 14 / 100); tot_s += sales; tot_t += tax
        items.append({"description": f'{sv(l.get("بيان الصنف"))} {sv(l.get("الفرز"))}'.strip(), "itemType": "GS1",
            "itemCode": _gs1(l, code, sku2, gtins, probs, "كود GS1 الدولي"), "unitType": _UNIT, "quantity": r5(qty),
            "internalCode": code, "salesTotal": sales, "total": _R(sales + tax), "valueDifference": 0, "totalTaxableFees": 0,
            "netTotal": sales, "itemsDiscount": 0,
            "unitValue": {"currencySold": "EGP", "amountEGP": _R(price)},
            "taxableItems": [{"taxType": "T1", "amount": tax, "subType": "V009", "rate": 14}]})
    if not items: probs.append("مفيش بنود")
    total = tot_s + tot_t; ftot = dv(h.get("الصافي شامل الضريبة (ج.م)"))
    if items and abs(total - ftot) > Decimal("0.05"): probs.append(f"فرق في الإجمالي: محسوب {total:.2f} / الملف {ftot:.2f}")
    taxid = sv(h.get("الرقم الضريبي"))
    doc = {"issuer": _issuer(s),
        "receiver": {"address": {"country": "EG", "governate": sv(h.get("المحافظة")) or s.def_governate, "regionCity": s.def_city,
                                 "street": sv(h.get("العنوان")) or s.def_street, "buildingNumber": "1"},
                     "type": "P" if len(taxid) == 14 else "B", "id": taxid, "name": sv(h.get("اسم العميل"))},
        "documentType": "I", "documentTypeVersion": "1.0", "dateTimeIssued": sv(h.get("تاريخ الإصدار"))[:10] + "T00:00:00Z",
        "taxpayerActivityCode": s.activity_code, "internalID": key}
    if sv(h.get("إذن التسليم")): doc["purchaseOrderReference"] = sv(h.get("إذن التسليم"))
    doc.update({"invoiceLines": items, "totalDiscountAmount": 0, "totalSalesAmount": tot_s, "netAmount": tot_s,
        "taxTotals": [{"taxType": "T1", "amount": tot_t}], "totalAmount": total, "extraDiscountAmount": 0, "totalItemsDiscountAmount": 0})
    return Inv(h["_row"], "local", key, key_h, key, sv(h.get("اسم العميل")), total, _clean_status(h.get(cols[0])), sv(h.get(cols[1])), cols, doc, probs)

def _export(h, ls, key, key_h, cols, s, sku2, gtins):
    probs, warns, items = [], [], []
    cur = sv(h.get("العملة")) or "USD"; fx_h = dv(h.get("سعر الصرف"))
    tot_s = Decimal(0)
    for l in ls:
        code = sv(l.get("كود الصنف")); qty = dv(l.get("الكمية (م²)")); fx = dv(l.get("سعر الصرف")) or fx_h
        sold = dv(l.get("سعر الوحدة بالعملة")); price = _R(sold * fx)
        if not fx: probs.append(f"سعر الصرف ناقص للصنف {code}")
        sales = _R(qty * price); tot_s += sales
        fin = dv(l.get("إجمالي البند (ج.م)"))
        if fin and abs(fin - sales) > Decimal("1"): warns.append(f"{code}: إجمالي الملف {fin} / المحسوب {sales:.2f}")
        items.append({"description": " ".join(x for x in (sv(l.get("اسم وتوصيف الصنف")), sv(l.get("المقاس")), sv(l.get("الفرز")), sv(l.get("اللون"))) if x),
            "itemType": "GS1", "itemCode": _gs1(l, code, sku2, gtins, probs, "كود GS1 / EGS الدولي"), "unitType": _UNIT,
            "quantity": r5(qty), "internalCode": code, "salesTotal": sales, "total": sales, "valueDifference": 0,
            "totalTaxableFees": 0, "netTotal": sales, "itemsDiscount": 0,
            "unitValue": {"currencySold": cur, "amountEGP": price, "amountSold": r5(sold), "currencyExchangeRate": r5(fx)},
            "taxableItems": [{"taxType": "T1", "amount": 0, "subType": "V001", "rate": 0}]})
    if not items: probs.append("مفيش بنود")
    extra = dv(h.get("الخصم (ج.م)")); total = tot_s - extra; ftot = dv(h.get("الإجمالي بالجنيه المصري"))
    if items and abs(total - ftot) > Decimal("1"): warns.append(f"إجمالي الملف {ftot:.2f} / المحسوب {total:.2f} (راجع أسعار الصرف والكميات)")
    cc = sv(h.get("كود الدولة")); place = sv(h.get("الدولة/المدينة")) or cc
    # المصلحة بتشترط رقم/كود للعميل الأجنبي (receiver.id) حتى لو مش رقم ضريبي، زي EX-100200. لو الملف مفيهوش عمود «كود العميل الخارجي» بنولّد كود ثابت من اسمه (نفس العميل = نفس الكود دايماً)
    rid = sv(h.get("كود العميل الخارجي")) or sv(h.get("رقم العميل الخارجي")) or sv(h.get("كود العميل"))
    if not rid:
        import zlib
        rid = "EX-" + str(100000 + zlib.crc32(sv(h.get("اسم العميل الخارجي")).strip().lower().encode("utf-8")) % 900000)
        warns.append(f"كود العميل الأجنبي اتولّد تلقائي ({rid}). لو عايز كود معين اكتبه في عمود «كود العميل الخارجي»")
    doc = {"issuer": _issuer(s),
        "receiver": {"address": {"country": cc, "governate": place, "regionCity": place, "street": sv(h.get("العنوان")) or place, "buildingNumber": "1"},
                     "type": "F", "id": rid, "name": sv(h.get("اسم العميل الخارجي"))},
        "documentType": "I", "documentTypeVersion": "1.0", "dateTimeIssued": sv(h.get("تاريخ الإصدار"))[:10] + "T00:00:00Z",
        "taxpayerActivityCode": s.activity_code, "internalID": key, "invoiceLines": items,
        "totalDiscountAmount": 0, "totalSalesAmount": tot_s, "netAmount": tot_s, "taxTotals": [{"taxType": "T1", "amount": 0}],
        "totalAmount": total, "extraDiscountAmount": extra, "totalItemsDiscountAmount": 0}
    if sv(h.get("إذن التسليم")): doc["purchaseOrderReference"] = sv(h.get("إذن التسليم"))
    inv = Inv(h["_row"], "export", key, key_h, key, sv(h.get("اسم العميل الخارجي")), total, _clean_status(h.get(cols[0])), sv(h.get(cols[1])), cols, doc, probs, warns)
    return inv
