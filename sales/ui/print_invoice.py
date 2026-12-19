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
        logo = db.resource("assets", "logo.png"); logo_tag = f'<img src="{logo}" width="70">' if os.path.exists(logo) else ""
        rows = ""
        for l in inv.lines:
            rows += (f"<tr><td align='center'>{l.line_no}</td><td align='center' style='white-space:nowrap'>{E(l.code)}</td><td>{E(l.description)}</td>"
                     f"<td align='center' style='white-space:nowrap'>{E(l.size)}</td><td align='center'>{E(l.sorting)}</td><td align='center'>{Q(l.boxes)}</td>"
                     f"<td align='center'>{Q(l.qty)}</td><td align='center' style='white-space:nowrap'>{M(l.unit_price)}</td>"
                     f"<td align='center' style='white-space:nowrap'>{(Q(l.discount_pct) + '%') if l.discount_pct else '-'}</td>"
                     f"<td align='center' style='white-space:nowrap'>{M(l.net)}</td><td align='center' style='white-space:nowrap'>{M(l.vat)}</td><td align='center' style='white-space:nowrap'>{M(l.total)}</td></tr>")
        c = inv.customer
        status_note = "<p style='color:#b91c1c' align='center'><b>فاتورة ملغاة</b></p>" if inv.status == "ملغاة" else (
            "<p style='color:#b45309' align='center'>مسودة — غير معتمدة</p>" if inv.status == "مسودة" else "")
        return f"""<html dir="rtl"><body style="font-family:Tahoma; font-size:10pt;">
<table width="100%"><tr><td width="75%"><h2 style="color:#312e81">{E(g('company_name_ar'))}</h2>
<div>{E(g('company_name_en'))}</div><div>الرقم الضريبي: {E(g('tax_id'))}</div><div>{E(g('address'))} {E(g('phone'))}</div></td>
<td align="left">{logo_tag}</td></tr></table>
<h2 align="center">{"مرتجع مبيعات (إشعار خصم)" if inv.kind == "return" else "فاتورة مبيعات"}</h2>{status_note}
<table width="100%" border="1" cellpadding="5" cellspacing="0" style="border-collapse:collapse">
<tr><td width="50%"><b>{"رقم المرتجع" if inv.kind == "return" else "رقم الفاتورة"}:</b> {E(inv.number)}{(" — عن الفاتورة " + E(inv.ref_invoice.number)) if inv.kind == "return" and inv.ref_invoice else ""}</td><td><b>التاريخ:</b> {inv.date:%Y-%m-%d}</td></tr>
<tr><td><b>العميل:</b> {E(c.name)}</td><td><b>الرقم الضريبي:</b> {E(c.tax_id)}</td></tr>
<tr><td><b>العنوان:</b> {E(c.governorate)} {E(c.address)}</td><td><b>الدفع:</b> {E(inv.payment)} &nbsp; <b>المخزن:</b> {E(inv.warehouse.name if inv.warehouse else '')}</td></tr></table><br>
<table width="100%" border="1" cellpadding="3" cellspacing="0" style="border-collapse:collapse; font-size:7.5pt">
<tr bgcolor="#312e81" style="color:white"><th width="3%">م</th><th width="13%">الكود</th><th width="17%">الصنف</th><th width="8%">المقاس</th><th width="6%">الفرز</th><th width="6%">كراتين</th><th width="7%">م²</th>
<th width="8%">سعر المتر</th><th width="6%">خصم</th><th width="9%">الصافي</th><th width="8%">الضريبة</th><th width="9%">الإجمالي</th></tr>{rows}</table><br>
<table align="left" border="1" cellpadding="5" cellspacing="0" style="border-collapse:collapse" width="40%">
<tr><td><b>الإجمالي قبل الخصم</b></td><td align="center">{M(inv.subtotal)}</td></tr>
<tr><td><b>الخصم</b></td><td align="center">{M(inv.discount)}</td></tr>
<tr><td><b>ضريبة القيمة المضافة</b></td><td align="center">{M(inv.vat)}</td></tr>
<tr bgcolor="#e0e7ff"><td><b>الإجمالي النهائي (ج.م)</b></td><td align="center"><b>{M(inv.total)}</b></td></tr></table>
<p>{E(inv.notes)}</p></body></html>"""


def save_pdf(inv_id, path):
    doc = QTextDocument(); doc.setDefaultFont(QFont("Tahoma", 10)); doc.setHtml(invoice_html(inv_id))
    w = QPdfWriter(path); w.setPageSize(QPageSize(QPageSize.A4)); w.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Millimeter)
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
