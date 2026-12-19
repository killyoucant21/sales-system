"""أدوات مشتركة لكل الأقسام: تصدير الجدول اللي ظاهر لـ Excel، وطباعته (معاينة قبل الطباعة + حفظ PDF)."""
import datetime as dt, html
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextDocument, QPageLayout, QPageSize
from PySide6.QtWidgets import QFileDialog
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
from .. import services as sv
from . import theme


def _grid(view):
    """بيقرا الجدول زي ما هو ظاهر (بعد البحث والفلترة والترتيب)"""
    m = view.model(); cols = [c for c in range(m.columnCount()) if not view.isColumnHidden(c)]
    head = [str(m.headerData(c, Qt.Horizontal) or "") for c in cols]
    rows = [[m.index(r, c).data(Qt.DisplayRole) for c in cols] for r in range(m.rowCount())]
    return head, rows


def _num(v):
    if isinstance(v, (int, float)): return v
    t = str(v or "").replace(",", "").strip()
    try: return float(t) if t and t.replace(".", "", 1).lstrip("-").isdigit() else v
    except ValueError: return v


def export_view(parent, view, title):
    """زرار «تصدير Excel» في أي قسم"""
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    p, _ = QFileDialog.getSaveFileName(parent, "تصدير Excel", f"{title}_{stamp}.xlsx", "Excel (*.xlsx)")
    if not p: return
    head, rows = _grid(view)
    try:
        write_xlsx(p, title, head, [[_num(v) for v in r] for r in rows])
    except PermissionError:
        theme.warn(parent, "الملف مفتوح في Excel — اقفله وجرّب تاني"); return
    theme.info(parent, f"اتصدّر {len(rows):,} صف في:\n{p}", "تم التصدير")


def write_xlsx(path, title, head, rows, sheets=None):
    """sheets: لو عايز أكتر من شيت: [(اسم, head, rows), ...]"""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = openpyxl.Workbook(); wb.remove(wb.active)
    for name, h, rs in (sheets or [(title, head, rows)]):
        ws = wb.create_sheet(name[:31]); ws.sheet_view.rightToLeft = True
        ws.append(h)
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="312E81"); c.alignment = Alignment(horizontal="center")
        for r in rs: ws.append(list(r))
        for i, col in enumerate(ws.columns, 1):
            w = max((len(str(c.value)) for c in col if c.value is not None), default=8)
            ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = min(max(10, w + 2), 50)
        ws.freeze_panes = "A2"
    wb.save(path)


def table_html(title, head, rows, subtitle=""):
    company = html.escape(sv.get_setting("company_name_ar"))
    th = "".join(f"<th>{html.escape(str(h))}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{html.escape('' if v is None else str(v))}</td>" for v in r) + "</tr>" for r in rows)
    return f"""<html dir="rtl"><body style="font-family:'Segoe UI',Tahoma;font-size:9pt">
<table width="100%"><tr><td><b style="font-size:13pt">{company}</b></td>
<td align="left" style="color:#555">{dt.datetime.now():%Y-%m-%d %H:%M}</td></tr></table>
<h2 style="color:#312e81;margin:4px 0">{html.escape(title)}</h2>
<div style="color:#555">{html.escape(subtitle)} — عدد الصفوف: {len(rows):,}</div><br>
<table width="100%" cellspacing="0" cellpadding="4" border="1" style="border-collapse:collapse;border-color:#999">
<thead><tr style="background:#312e81;color:white">{th}</tr></thead><tbody>{tr}</tbody></table></body></html>"""


def print_html(parent, title, body_html, landscape=True):
    """معاينة قبل الطباعة — ومن نفس الشاشة تقدر تختار «Microsoft Print to PDF»"""
    doc = QTextDocument(); doc.setHtml(body_html); doc.setDocumentMargin(18)
    pr = QPrinter(QPrinter.HighResolution); pr.setPageSize(QPageSize(QPageSize.A4))
    pr.setPageOrientation(QPageLayout.Landscape if landscape else QPageLayout.Portrait); pr.setDocName(title)
    dlg = QPrintPreviewDialog(pr, parent); dlg.setWindowTitle(f"طباعة — {title}"); dlg.resize(1100, 800)
    dlg.paintRequested.connect(doc.print_); dlg.exec()


def print_view(parent, view, title, subtitle=""):
    """زرار «طباعة» في أي قسم: بيطبع الجدول زي ما هو ظاهر"""
    head, rows = _grid(view)
    if not rows: theme.info(parent, "مفيش بيانات تتطبع"); return
    print_html(parent, title, table_html(title, head, rows, subtitle), landscape=len(head) > 5)


def bar_buttons(bar, parent, view, title, import_slot=None, can_import=True):
    """بيضيف الأزرار التلاتة الموحّدة: استيراد Excel / تصدير Excel / طباعة"""
    if import_slot and can_import:
        bar.addWidget(theme.btn("استيراد Excel", "excel", import_slot))
    bar.addWidget(theme.btn("تصدير Excel", "excel", lambda: export_view(parent, view, title)))
    bar.addWidget(theme.btn("طباعة", "", lambda: print_view(parent, view, title)))
