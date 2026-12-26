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


def _fmt_tax(t):
    t = "".join(ch for ch in str(t or "") if ch.isdigit())
    L = "\u200E"      # علامة LTR عشان الشرط ماتقلبش ترتيب الأرقام جنب الكلام العربي
    return f"{L}{t[:3]}{L}-{L}{t[3:6]}{L}-{L}{t[6:]}{L}" if len(t) == 9 else t      # LTR عشان الشرط ماتقلبش الترتيب


def _mirror_rows(html: str) -> str:
    """Qt بيرسم أعمدة الجداول من الشمال لليمين حتى مع dir=rtl — فبنقلب ترتيب الخلايا في كل صف"""
    import re
    out, i = [], 0
    def cells(chunk):
        # يقسم محتوى الـ<tr> لخلايا على المستوى الأول (مع مراعاة الجداول المتداخلة)
        res, depth, start, k = [], 0, None, 0
        for m in re.finditer(r"<(/?)(td|th|table)\b[^>]*>", chunk):
            close, tag = m.group(1), m.group(2)
            if tag == "table": depth += -1 if close else 1; continue
            if depth: continue
            if not close and start is None: start = m.start()
            elif close and start is not None: res.append(chunk[start:m.end()]); start = None
        return res
    def walk(h):
        r, pos = [], 0
        for m in re.finditer(r"<tr\b[^>]*>", h):
            if m.start() < pos: continue
            # نلاقي نهاية الـtr المطابقة
            depth, j = 0, m.end(); end = None
            for n in re.finditer(r"<(/?)(tr|table)\b[^>]*>", h[j:]):
                if n.group(2) == "table": depth += -1 if n.group(1) else 1; continue
                if depth: continue
                if n.group(1): end = j + n.start(); break
            if end is None: break
            inner = h[m.end():end]
            cs = cells(inner)
            r.append(h[pos:m.end()]); r.append("".join(walk(c) for c in reversed(cs)) if cs else inner)
            pos = end
        r.append(h[pos:]); return "".join(r)
    return walk(html)


def _kind(kind, size=""):
    k = (kind or "").strip()
    if "حائط" in k or "حوائط" in k or "wall" in k.lower(): return "حوائط"
    if "ديكور" in k or "decor" in k.lower(): return "ديكور"
    return "ارضيات" if k == "" or "ارض" in k or "أرض" in k or "floor" in k.lower() else k


def _export_block(d, inv, by_kind, boxes, meters, packing, NAVY, GREY, TEAL):
    """تحت جدول التصدير: F.O.B + بيانات الشحن والجمارك + الإجمالي حسب النوع (حوائط/ارضيات/ديكور) — زي فاتورة السيستم"""
    g = (lambda k: (getattr(d, k, "") or "").strip()) if d else (lambda k: "")
    B = "border-collapse:collapse; border-color:#94A3B8"
    tot = "" if packing else f"""
  <table dir="rtl" border="1" cellpadding="5" cellspacing="0" style="{B}" width="100%">
  <tr><td><b>الإجمالي قبل الخصم</b></td><td align="center">$ {M(inv.subtotal)}</td></tr>
  <tr><td><b>قيمة الخصم</b></td><td align="center">$ {M(inv.discount or 0)}</td></tr>
  <tr bgcolor="#CCFBF1"><td><b>صافي الفاتورة</b></td><td align="center"><b>$ {M(inv.total)}</b></td></tr>
  <tr><td>سعر الصرف</td><td align="center">{float(inv.rate or 1):,.2f} ج.م / $</td></tr>
  <tr><td>المعادل بالجنيه</td><td align="center">{M(inv.total * float(inv.rate or 1))} ج.م</td></tr></table>"""
    fob = f"""
  <table dir="rtl" border="1" cellpadding="5" cellspacing="0" style="{B}" width="100%">
  <tr bgcolor="#F1F5F9"><td colspan="3" align="center"><b>Total Price F.O.B</b></td></tr>
  <tr><td align="center"><b>{Q(boxes)}</b> ك</td><td align="center"><b>{M(meters)}</b> م²</td><td align="center">VAT 0%</td></tr></table>"""
    info = [("الحاوية", g("container")), ("ميناء الشحن", g("port_loading")), ("ميناء الوصول", g("port_discharge"))]
    info = "<br>".join(f"<b>{a}:</b> {E(b)}" for a, b in info if b)
    w = [("إجمالي الكمية بالبالتات", (g("pallets") + " بالتة") if g("pallets") else ""), ("الستاندات", g("stands")),
         ("الوزن القائم", (g("gross_weight") + " طن") if g("gross_weight") else ""), ("الوزن الصافي", (g("net_weight") + " طن") if g("net_weight") else "")]
    wt = "".join(f"<tr><td><b>{a}</b></td><td align='center'>{E(b) or '—'}</td></tr>" for a, b in w)
    kinds = ["حوائط", "ارضيات", "ديكور"] + [k for k in by_kind if k not in ("حوائط", "ارضيات", "ديكور")]
    kr = "".join(f"<tr><td><b>{k}</b></td><td align='center'>{M(by_kind.get(k, (0, 0))[0])} م²</td>"
                 + ("" if packing else f"<td align='center'>$ {M(by_kind.get(k, (0, 0))[1])}</td>") + "</tr>" for k in kinds)
    kh = "<tr bgcolor='#F1F5F9'><th>النوع</th><th>الكمية</th>" + ("" if packing else "<th>القيمة</th>") + "</tr>"
    return f"""<table dir="rtl" width="100%" cellpadding="0" cellspacing="0"><tr>
<td width="48%" valign="top">{tot if not packing else fob}</td><td width="4%"></td>
<td width="48%" valign="top">{fob if not packing else ""}</td></tr></table><br>
<table dir="rtl" width="100%" cellpadding="0" cellspacing="0"><tr>
<td width="48%" valign="top"><table dir="rtl" border="1" cellpadding="5" cellspacing="0" style="{B}" width="100%">{wt}</table></td>
<td width="4%"></td>
<td width="48%" valign="top" style="font-size:9pt">{info}{'<br>' if info else ''}<b style="color:{TEAL}">البضاعة صناعة مصرية — Made in Egypt</b><br>
<span style="color:#065F46;font-size:8pt">معفاة من ضريبة القيمة المضافة (تصدير) — الأسعار F.O.B</span></td></tr></table><br>
<table dir="rtl" border="1" cellpadding="5" cellspacing="0" style="{B}" width="60%">{kh}{kr}</table>"""


def invoice_html(inv_id, packing=False) -> str:
    """شكل فاتورة الشركة (زي البرنامج القديم): بيانات الشركة يمين — العنوان والرقم في النص — اللوجو والتاريخ شمال"""
    from ..models import Delivery
    with db.session() as s:
        inv = s.scalar(select(Invoice).options(joinedload(Invoice.customer), joinedload(Invoice.warehouse), joinedload(Invoice.lines), joinedload(Invoice.ref_invoice)).where(Invoice.id == inv_id))
        d = s.get(Delivery, inv.delivery_id) if getattr(inv, "delivery_id", None) else None
        g = lambda k, dflt="": sv.get_setting(k, dflt) or dflt
        logo = db.resource("assets", "logo.png")
        logo_tag = f'<img src="{logo}" width="110">' if os.path.exists(logo) else ""
        v = db.resource("assets", "logo_v.png")
        v_tag = f'<img src="{v}" width="58">' if os.path.exists(v) else ""
        export = (getattr(inv, "currency", "EGP") or "EGP") == "USD"
        rate = float(getattr(inv, "rate", 1) or 1)
        cur = "$" if export else "ج.م"
        RED, NAVY, GREY, TEAL = "#B91C1C", "#0B1B2B", "#475569", "#0F766E"
        name_ar = g("company_name_ar", "شركة سيراميكا فينيسيا (ش.م.م)")
        if "شركة" not in name_ar: name_ar = f"شركة {name_ar}"
        if "ش.م.م" not in name_ar: name_ar += " (ش.م.م)"
        c = inv.customer
        from ..models import Item
        ids = [l.item_id for l in inv.lines if l.item_id]
        kinds = {i.id: (i.kind or "") for i in s.scalars(select(Item).where(Item.id.in_(ids)))} if ids else {}
        kind_of = lambda l: _kind(kinds.get(l.item_id, ""), l.size)
        packing = packing and export
        if packing: title = "بيان التعبئة"
        elif inv.kind == "return": title = "إشعار خصم (مرتجع مبيعات)"
        elif export: title = "فاتورة تصدير"
        else: title = f"فاتورة مبيعات {E(inv.payment or 'آجل')}"
        rows = ""; boxes = meters = 0.0; by_kind = {}
        has_disc = any(x.discount_pct for x in inv.lines) and not export
        for k, l in enumerate(inv.lines):
            bg = "#F8FAFC" if k % 2 else "#FFFFFF"
            boxes += float(l.boxes or 0); meters += float(l.qty or 0)
            kd = kind_of(l); bk = by_kind.setdefault(kd, [0.0, 0.0]); bk[0] += float(l.qty or 0); bk[1] += float(l.net or 0)
            code = E(l.gs1 or l.code)
            sub = f"<br><span style='color:#94A3B8;font-size:6.5pt'>{E(l.code)}</span>" if l.gs1 and l.code and l.gs1 != l.code else ""
            tone = getattr(l, "tone", "") or ""
            cells = [f"<td align='center' style='white-space:nowrap'>{code}{sub}</td>",
                     f"<td>{E(l.description)}{('<br><span style=\'color:#64748B;font-size:6.5pt\'>تون ' + E(tone) + '</span>') if tone else ''}</td>"]
            if export: cells.append(f"<td align='center'>{E(l.color)}</td>")
            cells += [f"<td align='center' style='white-space:nowrap'>{E(l.size)}</td>", f"<td align='center'>{E(l.sorting)}</td>"]
            if export: cells.append(f"<td align='center'>{E(kd)}</td>")
            cells += [f"<td align='center'>{Q(l.boxes)}</td>", f"<td align='center'>{M(l.qty)}</td>"]
            if not packing:
                cells.append(f"<td align='center' style='white-space:nowrap'>{'$' if export else ''}{M(l.unit_price)}</td>")
                if has_disc: cells.append(f"<td align='center'>{Q(l.discount_pct)}%</td>")
                cells.append(f"<td align='center' style='white-space:nowrap'><b>{'$' if export else ''}{M(l.net)}</b></td>")
            rows += f"<tr bgcolor='{bg}'>" + "".join(cells) + "</tr>"
        if export:
            heads = ([("16%", "كود الصنف"), ("26%", "اسم الصنف"), ("12%", "اللون"), ("10%", "المقاس"), ("8%", "الفرز"), ("10%", "النوع"),
                      ("8%", "كمية ك"), ("10%", "كمية م²")] if packing else
                     [("14%", "كود الصنف"), ("20%", "اسم الصنف"), ("8%", "اللون"), ("8%", "المقاس"), ("6%", "الفرز"), ("8%", "النوع"),
                      ("8%", "كمية ك"), ("10%", "كمية م²"), ("8%", "سعر المتر $"), ("12%", "إجمالي الفاتورة $")])
        else:
            heads = [("16%", "كود الصنف"), ("26%", "اسم الصنف"), ("9%", "المقاس"), ("7%", "الفرز"), ("8%", "كمية ك"), ("10%", "كمية م²"),
                     ("10%", f"سعر المتر {cur}")] + ([("6%", "خصم")] if has_disc else []) + [("14%", "الإجمالي")]
        head_html = "".join(f"<th width='{w}'>{h}</th>" for w, h in heads)
        status_note = ""
        if inv.status == "ملغاة": status_note = f"<p align='center' style='color:{RED};font-size:12pt'><b>— فاتورة ملغاة —</b></p>"
        elif inv.status == "مسودة":
            status_note = ("<p align='center' style='color:#B45309'>مسودة — " + ("بتبقى نهائية بعد «تم التصريح» من الأمن" if export
                           else "بتبقى نهائية بعد المراجعة في المالية") + "</p>")
        # بيانات العميل
        if export:
            cust = (f"<b>المطلوب من:</b> {E(c.name)}<br><b>الدولة:</b> {E(getattr(c, 'country', '') or '')} ({E(getattr(c, 'country_code', '') or '')})"
                    f" &nbsp; <b>كود الوكيل:</b> {E(c.old_code)}<br><b>العنوان / ميناء الاستلام:</b> {E(c.address)}")
        else:
            cust = (f"<b>المطلوب من:</b> {E(c.name)}<br><b>العنوان:</b> {E(c.address or '')} {('- ' + E(c.governorate)) if c.governorate else ''}"
                    f"<br><b>رقم التسجيل الضريبي:</b> {E(_fmt_tax(c.tax_id))}")
        refs = []
        if d: refs.append(f"إذن مخزن {E(d.cp_number)}")
        if inv.notes and "تصريح" in inv.notes: refs.append(E(inv.notes.split("/")[-1].strip()))
        if inv.kind == "return" and inv.ref_invoice: refs.append(f"عن الفاتورة {E(inv.ref_invoice.number)}")
        # الإجماليات
        net = float(inv.subtotal or 0) - float(inv.discount or 0)
        tot = [("إجمالي السعر", f"{M(inv.subtotal)} {cur}")]
        if inv.discount: tot += [("الخصم", f"{M(inv.discount)} {cur}"), ("الصافي", f"{M(net)} {cur}")]
        if export:
            tot += [("إجمالي قيمة الفاتورة", f"$ {M(inv.total)}"), ("سعر الصرف", f"{rate:,.2f} ج.م / $"), ("المعادل بالجنيه", f"{M(inv.total * rate)} ج.م")]
        else:
            tot += [("القيمة المضافة 14%", f"{M(inv.vat)} ج.م"), ("إجمالي قيمة الفاتورة", f"{M(inv.total)} ج.م")]
        tot_rows = "".join(
            f"<tr{' bgcolor=\'#CCFBF1\'' if lbl == 'إجمالي قيمة الفاتورة' else ''}><td style='padding:5px'><b>{lbl}</b></td>"
            f"<td align='center' style='padding:5px'>{'<b>' if lbl == 'إجمالي قيمة الفاتورة' else ''}{val}{'</b>' if lbl == 'إجمالي قيمة الفاتورة' else ''}</td></tr>"
            for lbl, val in tot)
        eta = (f"<p style='color:{GREY};font-size:7.5pt'>كود الفاتورة الإلكترونية (UUID): <b>{E(inv.eta_uuid)}</b></p>"
               if getattr(inv, "eta_uuid", "") else "")
        ship_html = _export_block(d, inv, by_kind, boxes, meters, packing, NAVY, GREY, TEAL) if export else ""
        export_note = ("<p style='color:#065F46;font-size:8pt'>الشحنة معفاة من ضريبة القيمة المضافة (تصدير) — الأسعار تسليم أرض المصنع.</p>" if export else "")
        try:
            from ..tafqeet import tafqeet as _tfq
            _words = _tfq(float(inv.total or 0), "USD" if export else "EGP")
        except Exception:
            _words = ""
        tafqeet_html = (f"<table dir='rtl' width='100%' cellpadding='6' cellspacing='0' style='border-collapse:collapse;border:1px solid #94A3B8;margin-top:4px'>"
                        f"<tr bgcolor='#F1F5F9'><td style='font-size:8.5pt'><b>فقط وقدره:</b> {E(_words)}</td></tr></table>" if _words else "")
        _local_totals = f"""<table dir="rtl" width="100%" cellpadding="0" cellspacing="0"><tr>
<td width="48%" valign="top">
  <table dir="rtl" border="1" cellpadding="5" cellspacing="0" style="border-collapse:collapse; border-color:#94A3B8" width="100%">
  <tr><td><b>إجمالي الكمية بالمتر</b></td><td align="center"><b>{M(meters)}</b> م²</td></tr>
  <tr><td><b>إجمالي الكراتين</b></td><td align="center"><b>{Q(boxes)}</b></td></tr></table>
  {export_note}{eta}</td>
<td width="4%"></td>
<td width="48%" valign="top">
  <table dir="rtl" border="1" cellpadding="5" cellspacing="0" style="border-collapse:collapse; border-color:#94A3B8" width="100%">{tot_rows}</table></td>
</tr></table>
{tafqeet_html}
"""
        return _mirror_rows(f"""<html dir="rtl"><body style="font-family:Tahoma; font-size:9pt; color:#0F172A">
<table dir="rtl" width="100%" cellpadding="0" cellspacing="0"><tr>
<td width="100%" align="center"><table dir="rtl" cellpadding="0" cellspacing="0"><tr>
<td valign="middle" align="right"><span style="font-size:19pt;font-weight:bold;color:{NAVY}">{E(g('company_name_ar', 'سيراميكا فينيسيا').replace('شركة ', '').replace(' (ش.م.م)', ''))}</span><br>
<span style="font-size:11pt;font-weight:bold;color:{TEAL}">{E(g('company_name_en', 'Ceramica Venezia'))}</span></td>
<td width="10"></td><td valign="middle">{logo_tag}</td></tr></table></td></tr></table>
<hr style="color:{TEAL}">
<table dir="rtl" width="100%" cellpadding="0" cellspacing="0"><tr>
<td width="34%" valign="top">
  <table dir="rtl" width="100%" border="1" cellpadding="6" cellspacing="0" style="border-collapse:collapse; border-color:{NAVY}"><tr><td align="center">
  <b style="font-size:10.5pt">{E(name_ar)}</b><br>
  <span style="color:{GREY}">رقم تسجيل ضريبة المبيعات</span><br>
  <b style="font-size:12pt;color:{NAVY}">{E(_fmt_tax(g('tax_id', '200315234')))}</b><br>
  <span style="color:{GREY}">{E(g('tax_office', 'مأمورية ضرائب كبار الممولين'))}</span></td></tr></table></td>
<td width="36%" align="center" valign="top">
  <span style="font-size:17pt;font-weight:bold;color:{NAVY}">{title}</span><br>
  <span style="font-size:7.5pt;color:{GREY}">{'Packing List' if packing else 'Export Invoice' if export else ('Credit Note' if inv.kind == 'return' else 'Tax Invoice')}</span><br><br>
  <span style="color:{GREY}">{'رقم الإشعار' if inv.kind == 'return' else 'رقم الفاتورة'}</span> &nbsp;<b style="font-size:13pt;color:{TEAL}">{E(inv.number)}</b><br>
  {(f"<span style='color:{GREY}'>تسليم مبيعات رقم</span> &nbsp;<b style='font-size:11pt'>{E(d.number)}</b>") if d else ""}</td>
<td width="30%" align="left" valign="top">
  <table dir="rtl" cellpadding="0" cellspacing="0"><tr><td align="center">{v_tag}<br>
  <b style="font-size:10pt">Ceramica</b><br><b style="font-size:11pt;letter-spacing:2px">VENEZIA</b><br>
  <span style="font-size:7pt;color:{GREY}">{E(name_ar)}</span><br>
  <b style="font-size:10pt">{inv.date:%Y/%m/%d}</b><br>
  <span style="font-size:8pt;color:{GREY}">{'الدفع: ' + E(inv.payment) if not export else 'العملة: دولار أمريكي'}</span></td></tr></table></td>
</tr></table>
<hr style="color:{TEAL}">{status_note}
<table dir="rtl" width="100%" cellpadding="2" cellspacing="0"><tr>
<td width="72%" valign="top" align="right" style="font-size:9.5pt">{cust}</td>
<td width="28%" valign="top" align="left" style="color:{GREY}; font-size:8pt">{('<br>'.join(refs))}</td>
</tr></table><br>
<table dir="rtl" width="100%" border="1" cellpadding="4" cellspacing="0" style="border-collapse:collapse; border-color:#94A3B8; font-size:8pt">
<tr bgcolor="{NAVY}" style="color:white">{head_html}</tr>{rows}</table><br>
{ship_html}{eta if export else ""}{"" if export else _local_totals}<br><br>
<table dir="rtl" width="100%" cellpadding="4"><tr>
<td align="center" style="color:{GREY}">المبيعات<br><br>.....................</td>
<td align="center" style="color:{GREY}">المراجعة<br><br>.....................</td>
<td align="center" style="color:{GREY}">المستلم<br><br>.....................</td></tr></table>
</body></html>""")


def save_pdf(inv_id, path, packing=False):
    from PySide6.QtCore import QSizeF
    w = QPdfWriter(path); w.setPageSize(QPageSize(QPageSize.A4)); w.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Millimeter)
    w.setResolution(96)
    from PySide6.QtGui import QTextOption
    from PySide6.QtCore import Qt
    doc = QTextDocument(); doc.setDefaultFont(QFont("Tahoma", 9)); doc.setDocumentMargin(0)
    o = QTextOption(); o.setTextDirection(Qt.RightToLeft); doc.setDefaultTextOption(o)      # الجداول تبدأ من اليمين
    r = w.pageLayout().paintRectPixels(96); doc.setPageSize(QSizeF(r.width(), r.height()))      # عشان الجداول تاخد عرض الصفحة كله
    from . import table_tools as _tt
    with db.session() as s:
        _inv = s.get(Invoice, inv_id); _num = _inv.number if _inv else ""
    _html = invoice_html(inv_id, packing)
    _stamp = _tt.print_stamp_html(("تغليف " if packing else "فاتورة ") + str(_num))
    _html = _html.replace("</body></html>", _stamp + "</body></html>")
    doc.setHtml(_html)
    doc.print_(w)
    return path


def default_pdf_path(inv_id, packing=False):
    with db.session() as s:
        inv = s.get(Invoice, inv_id); num = inv.number; day = inv.date
    d = os.path.join(os.path.expanduser("~"), "Documents", "VeneziaSales_PDF", f"{day:%Y-%m-%d}")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, (f"{num}-Packing" if packing else num).replace("/", "-") + ".pdf")


def print_invoice(inv_id, open_after=True, packing=False):
    p = save_pdf(inv_id, default_pdf_path(inv_id, packing), packing)
    if open_after: QDesktopServices.openUrl(QUrl.fromLocalFile(p))
    return p
