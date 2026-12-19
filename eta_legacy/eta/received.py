"""الفواتير المستلمة (اللي اتبعتت لشركتك على نظام مصلحة الضرائب): بحث بالتاريخ، وتصدير لإكسيل (ملخص + بنود اختياري) وتنزيل PDF اختياري"""
import os
from .api import EtaApi
from .engine import _safe_name

SUMMARY = (("uuid", "UUID"), ("internalId", "رقم الفاتورة (عند المورد)"), ("typeName", "النوع"), ("dateTimeIssued", "تاريخ الإصدار"), ("dateTimeReceived", "تاريخ الاستلام"),
           ("issuerName", "اسم المورد"), ("issuerId", "الرقم الضريبي للمورد"), ("totalSales", "إجمالي المبيعات"), ("totalDiscount", "الخصم"), ("netAmount", "الصافي"),
           ("total", "الإجمالي"), ("status", "الحالة"), ("publicUrl", "رابط المصلحة"))

def export_received(s, d_from, d_to, folder, with_excel=True, with_items=False, with_pdf=True, log=print, stop=lambda: False):
    """بينزّل المستلمة في folder: PDF لكل فاتورة (في فولدر بتاريخ الإصدار «18-12 فواتير الكترونية» واسم الملف «رقم الفاتورة - المورد») و/أو ملف إكسيل ملخص."""
    import openpyxl, datetime
    from .engine import _cairo_day, day_folder
    os.makedirs(folder, exist_ok=True)
    api = EtaApi(s); docs = api.search_range(d_from, d_to, "Received", log, stop)
    log(f"لقيت {len(docs)} فاتورة مستلمة")
    wb = openpyxl.Workbook(); a = wb.active; a.title = "الفواتير المستلمة"; a.append(["م"] + [h for _, h in SUMMARY])
    for n, d in enumerate(docs, 1): a.append([n] + [d.get(k, "") for k, _ in SUMMARY])
    a.freeze_panes = "A2"
    for c, x in {"B": 30, "C": 24, "D": 12, "E": 22, "F": 22, "G": 36, "H": 20}.items(): a.column_dimensions[c].width = x
    b = None
    if with_items: b = wb.create_sheet("البنود"); b.append(["رقم الفاتورة", "UUID", "المورد", "كود الصنف", "كود GS1/EGS", "البيان", "الكمية", "الوحدة", "سعر الوحدة", "إجمالي المبيعات", "الصافي", "الإجمالي"])
    okpdf = 0
    if with_items or with_pdf:
        for i, d in enumerate(docs, 1):
            if stop(): log("اتوقف."); break
            uu = d.get("uuid")
            if with_items:
                j, doc, err = api.get_document(uu)
                if not doc: log(f"{d.get('internalId')}: مقدرتش أجيب البنود — {err}")
                for ln in (doc or {}).get("invoiceLines", []):
                    b.append([d.get("internalId"), uu, d.get("issuerName"), ln.get("internalCode", ""), ln.get("itemCode", ""), ln.get("description", ""), ln.get("quantity"),
                              ln.get("unitType", ""), (ln.get("unitValue") or {}).get("amountEGP"), ln.get("salesTotal"), ln.get("netTotal"), ln.get("total")])
            if with_pdf:
                data, err = api.pdf(uu)
                if data:
                    day = _cairo_day(d.get("dateTimeIssued") or d.get("dateTimeReceived")) or datetime.date.today()
                    sub = os.path.join(folder, day_folder(day)); os.makedirs(sub, exist_ok=True)
                    with open(os.path.join(sub, _safe_name(f"{d.get('internalId')} - {d.get('issuerName')}")[:150] + ".pdf"), "wb") as f: f.write(data)
                    okpdf += 1
                else: log(f"{d.get('internalId')}: PDF فشل — {err}")
            if i % 10 == 0: log(f"اتجهّز {i} من {len(docs)}")
    if with_excel: wb.save(os.path.join(folder, f"فواتير مستلمة {d_from} إلى {d_to}.xlsx"))
    return len(docs), okpdf, folder
