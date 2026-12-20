import os, html as _h
from PySide6.QtCore import QMarginsF, QUrl
from PySide6.QtGui import QPdfWriter, QPageSize, QPageLayout, QTextDocument, QFont, QDesktopServices
from sqlalchemy import select
from sqlalchemy.orm import joinedload
from .. import db, services as sv
from ..models import Invoice

E = lambda x: _h.escape("" if x is None else str(x))
M = lambda x: f"{float(x or 0):,.2f}"
Q = lambda x: f"{float(x or 0):,.2f}".rstrip("0").rstrip(".") if float(x or 0) % 1 else f"{int(float(x or 0)):,}"


def invoice_html(inv_id) -> str:
    with db.session() as s:
        inv = s.scalar(select(Invoice).options(joinedload(Invoice.customer), joinedload(Invoice.warehouse), joinedload(Invoice.lines), joinedload(Invoice.ref_invoice)).where(Invoice.id == inv_id))
        g = lambda k, d="": sv.get_setting(k, d)
        logo = db.resource("assets", "logo.png"); logo_tag = f'<img src="{logo}" width="90">' if os.path.exists(logo) else ""
        export = (getattr(inv, "currency", "EGP") or "EGP") == "USD"
        rate = float(getattr(inv, "rate", 1) or 1)
        cur = "$" if export else "ج.م"
        NAVY, TEAL = "#0B1B2B", "#0F766E"
        rows = ""
        for k, l in enumerate(inv.lines):
            bg = "#F8FAFC" if k % 2 else "#FFFFFF"
            rows += (f"<tr bgcolor='{bg}'><td align='center'>{l.line_no}</td><td align='center' style='white-space:nowrap'>{E(l.code)}</td><td>{E(l.description)}</td>"
                     f"<td align='center' style='white-space:nowrap'>{E(l.size)}</td><td align='center'>{E(l.sorting)}</td><td align='center'>{E(getattr(l, 'tone', '') or '')}</td>"
                     f"<td align='center'>{Q(l.boxes)}</td><td align='center'>{Q(l.qty)}</td><td align='center' style='white-space:nowrap'>{M(l.unit_price)}</td>"
                     f"<td align='center' style='white-space:nowrap'>{(Q(l.discount_pct) + '%') if l.discount_pct else '-'}</td>"
                     f"<td align='center' style='white-space:nowrap'>{M(l.net)}</td>"
                     + ("" if export else f"<td align='center' style='white-space:nowrap'>{M(l.vat)}</td>")
                     + f"<td align='center' style='white-space:nowrap'><b>{M(l.total)}</b></td></tr>")
        c = inv.customer
        boxes = sum(float(l.boxes or 0) for l in inv.lines); meters = sum(float(l.qty or 0) for l in inv.lines)
        status_note = "<p style='color:#b91c1c' align='center'><b>فاتورة ملغاة</b></p>" if inv.status == "ملغاة" else (
            "<p style='color:#b45309' align='center'>مسودة — " + ("بتبقى نهائية بعد «تم التصريح» من الأمن" if (getattr(inv, "currency", "") == "USD") else "بتبقى نهائية بعد المراجعة في المالية") + "</p>" if inv.status == "مسودة" else "")
        title = "مرتجع مبيعات (إشعار خصم)" if inv.kind == "return" else ("فاتورة تصدير — Export Invoice" if export else "فاتورة مبيعات ضريبية")
        eta = ""
        if getattr(inv, "eta_uuid", ""):
            eta = f"<tr><td colspan='2'><b>كود الفاتورة الإلكترونية (UUID):</b> {E(inv.eta_uuid)}</td></tr>"
        cust_rows = (f"<tr><td><b>العميل الدولي:</b> {E(c.name)}</td><td><b>الدولة:</b> {E(getattr(c, 'country', '') or '')} ({E(getattr(c, 'country_code', '') or '')})</td></tr>"
                     f"<tr><td><b>كود الوكيل:</b> {E(c.old_code)}</td><td><b>العنوان / ميناء الاستلام:</b> {E(c.address)}</td></tr>") if export else (
                     f"<tr><td><b>العميل:</b> {E(c.name)}</td><td><b>الرقم الضريبي:</b> {E(c.tax_id)}</td></tr>"
                     f"<tr><td><b>العنوان:</b> {E(c.governorate)} {E(c.address)}</td><td><b>الدفع:</b> {E(inv.payment)}</td></tr>")
        vat_head = "" if export else "<th width='8%'>الضريبة</th>"
        totals = (f"<tr><td><b>الإجمالي قبل الخصم</b></td><td align='center'>{M(inv.subtotal)} {cur}</td></tr>"
                  f"<tr><td><b>الخصم</b></td><td align='center'>{M(inv.discount)} {cur}</td></tr>")
        if export:
            totals += (f"<tr bgcolor='#CCFBF1'><td><b>الإجمالي (Total USD)</b></td><td align='center'><b>$ {M(inv.total)}</b></td></tr>"
                       f"<tr><td><b>سعر الصرف</b></td><td align='center'>{rate:,.2f} ج.م / $</td></tr>"
                       f"<tr><td><b>المعادل بالجنيه</b></td><td align='center'>{M(inv.total * rate)} ج.م</td></tr>")
        else:
            totals += (f"<tr><td><b>ضريبة القيمة المضافة 14%</b></td><td align='center'>{M(inv.vat)} ج.م</td></tr>"
                       f"<tr bgcolor='#CCFBF1'><td><b>الإجمالي النهائي</b></td><td align='center'><b>{M(inv.total)} ج.م</b></td></tr>")
        export_note = ("<p style='color:#065F46'>الشحنة معفاة من ضريبة القيمة المضافة (تصدير) — الأسعار تسليم أرض المصنع.</p>" if export else "")
        return f"""<html dir="rtl"><body style="font-family:Tahoma; font-size:10pt; color:#0F172A">
<table width="100%" cellpadding="0" cellspacing="0"><tr>
<td width="70%"><span style="font-size:17pt;font-weight:bold;color:{NAVY}">{E(g('company_name_ar'))}</span><br>
<span style="color:{TEAL};font-weight:bold">{E(g('company_name_en'))}</span><br>
<span style="color:#475569">الرقم الضريبي: {E(g('tax_id'))} &nbsp; {E(g('address'))} {E(g('phone'))}</span></td>
<td align="left">{logo_tag}</td></tr></table>
<hr style="color:{TEAL}">
<p align="center" style="font-size:15pt;font-weight:bold;color:{NAVY}">{title}</p>{status_note}
<table width="100%" border="1" cellpadding="5" cellspacing="0" style="border-collapse:collapse; border-color:#CBD5E1">
<tr><td width="50%"><b>{"رقم المرتجع" if inv.kind == "return" else "رقم الفاتورة"}:</b> <span style="color:{TEAL};font-weight:bold">{E(inv.number)}</span>{(" — عن الفاتورة " + E(inv.ref_invoice.number)) if inv.kind == "return" and inv.ref_invoice else ""}</td>
<td><b>التاريخ:</b> {inv.date:%Y-%m-%d}</td></tr>
{cust_rows}
<tr><td colspan="2"><b>المرجع:</b> {E(inv.notes)}</td></tr>{eta}</table><br>
<table width="100%" border="1" cellpadding="3" cellspacing="0" style="border-collapse:collapse; font-size:7.5pt; border-color:#CBD5E1">
<tr bgcolor="{NAVY}" style="color:white"><th width="3%">م</th><th width="12%">الكود</th><th width="18%">الصنف</th><th width="7%">المقاس</th><th width="5%">فرز</th><th width="5%">تون</th>
<th width="6%">كراتين</th><th width="7%">م²</th><th width="8%">السعر {cur}</th><th width="5%">خصم</th><th width="9%">الصافي</th>{vat_head}<th width="9%">الإجمالي</th></tr>{rows}
<tr bgcolor="#F1F5F9"><td colspan="6" align="center"><b>الإجمالي</b></td><td align="center"><b>{Q(boxes)}</b></td><td align="center"><b>{Q(meters)}</b></td><td colspan="{5 if export else 6}"></td></tr></table><br>
<table width="100%"><tr><td width="55%" valign="top">{export_note}
<p style="color:#475569">توقيع المبيعات: ................ &nbsp;&nbsp; توقيع المراجعة: ................</p></td>
<td valign="top"><table border="1" cellpadding="5" cellspacing="0" style="border-collapse:collapse; border-color:#CBD5E1" width="100%">{totals}</table></td></tr></table>
</body></html>"""


def save_pdf(inv_id, path):
    from PySide6.QtCore import QSizeF
    w = QPdfWriter(path); w.setPageSize(QPageSize(QPageSize.A4)); w.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Millimeter)
    w.setResolution(96)
    doc = QTextDocument(); doc.setDefaultFont(QFont("Tahoma", 9)); doc.setDocumentMargin(0)
    r = w.pageLayout().paintRectPixels(96); doc.setPageSize(QSizeF(r.width(), r.height()))      # عشان الجداول تاخد عرض الصفحة كله
    doc.setHtml(invoice_html(inv_id))
    doc.print_(w)
    return path


def default_pdf_path(inv_id):
    with db.session() as s:
        inv = s.get(Invoice, inv_id); num = inv.number; day = inv.date
    d = os.path.join(os.path.expanduser("~"), "Documents", "VeneziaSales_PDF", f"{day:%Y-%m-%d}")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, f"{num}.pdf".replace("/", "-"))


def print_invoice(inv_id, open_after=True):
    p = save_pdf(inv_id, default_pdf_path(inv_id))
    if open_after: QDesktopServices.openUrl(QUrl.fromLocalFile(p))
    return p
