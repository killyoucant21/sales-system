"""أدوات مشتركة لكل الأقسام: تصدير الجدول اللي ظاهر لـ Excel، وطباعته (معاينة قبل الطباعة + حفظ PDF)."""
import os, datetime as dt, html
from PySide6.QtCore import Qt, QRectF, QSizeF
from PySide6.QtGui import QTextDocument, QPageLayout, QPageSize, QPixmap, QPainter
from PySide6.QtWidgets import QFileDialog
from PySide6.QtPrintSupport import QPrinter, QPrintPreviewDialog
from .. import db, services as sv
from . import theme

_WM = None
_PRINT_USER = ""


def set_print_user(name):
    """بيتسجّل وقت تسجيل الدخول — بيظهر في ختم «طُبع بواسطة» أسفل كل ورقة مطبوعة."""
    global _PRINT_USER
    _PRINT_USER = (name or "").strip()


def print_user():
    return _PRINT_USER


def print_stamp_html(docname=""):
    """سطر ختم الطباعة (اسم المستند + المستخدم + التاريخ) — يتحط في آخر مستندات الـ PDF اللي ليها HTML خاص (زي الفاتورة)."""
    return (f'<div style="text-align:center;color:#666;font-size:7pt;margin-top:6px;border-top:1px solid #ccc;padding-top:3px">'
            f'طُبع: {html.escape(str(docname))}   —   بواسطة: {html.escape(_PRINT_USER or "—")}   —   {dt.datetime.now():%Y-%m-%d %H:%M}</div>')


def _watermark():
    """علامة الـ V بتاعة فينيسيا للطباعة (بتتحمّل مرة واحدة)"""
    global _WM
    if _WM is None:
        _WM = QPixmap(db.resource("assets", "logo_v.png"))
    return _WM


def _print_doc_wm(printer, body_html):
    """بيطبع المستند وبيحط علامة فينيسيا باهتة خلف كل صفحة.
    بيرتّب المستند على 96 نقطة/بوصة (زي فاتورة PDF) ويكبّر الرسام لدقة الطابعة — عشان النص ميطلعش متناهي الصغر."""
    doc = QTextDocument(); doc.setHtml(body_html); doc.setDocumentMargin(18)
    painter = QPainter(printer)
    res = printer.resolution() or 96
    scale = res / 96.0
    try:
        pr = printer.pageLayout().paintRectPixels(96)          # مستطيل الصفحة بمقياس 96 نقطة/بوصة
        pw, ph = pr.width(), pr.height()
    except Exception:
        pr = printer.pageRect(QPrinter.DevicePixel); pw, ph = pr.width() / scale, pr.height() / scale
    doc.setPageSize(QSizeF(pw, ph))
    painter.scale(scale, scale)                                # التكبير عشان الخطوط (px) تاخد حجمها الصح على الصفحة
    wm = _watermark(); pages = max(1, doc.pageCount())
    for i in range(pages):
        if i > 0: printer.newPage()
        if wm and not wm.isNull():
            pm = wm.scaledToWidth(int(pw * 0.5), Qt.SmoothTransformation)
            painter.setOpacity(0.06)
            painter.drawPixmap(int((pw - pm.width()) / 2), int((ph - pm.height()) / 2), pm)
            painter.setOpacity(1.0)
        painter.save(); painter.translate(0, -i * ph)
        doc.drawContents(painter, QRectF(0, i * ph, pw, ph)); painter.restore()
        # ختم الطباعة أسفل كل صفحة: اسم المستند + المستخدم اللي طبع + تاريخ ووقت الطباعة
        try:
            from PySide6.QtGui import QFont, QColor
            stamp = f"طُبع: {printer.docName() or ''}   —   بواسطة: {_PRINT_USER or '—'}   —   {dt.datetime.now():%Y-%m-%d %H:%M}   —   صفحة {i + 1}/{pages}"
            painter.setOpacity(1.0); fnt = QFont('Tahoma'); fnt.setPointSizeF(7.5); painter.setFont(fnt); painter.setPen(QColor('#666'))
            painter.drawText(QRectF(6, ph - 15, pw - 12, 13), int(Qt.AlignHCenter | Qt.AlignVCenter), stamp)
        except Exception:
            pass
    painter.end()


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


def guard_preview_export(parent) -> bool:
    """لو فيه باسورد مستقل للمعاينة/التصدير متفعّل: يسأل عنه. فاضي = عدّي من غير باسورد."""
    from .. import import_guard as ig
    if not ig.preview_export_password_set(): return True
    from PySide6.QtWidgets import QInputDialog, QLineEdit
    pw, ok = QInputDialog.getText(parent, "باسورد المعاينة والتصدير", "اكتب باسورد المعاينة والتصدير:", QLineEdit.Password)
    if not ok: return False
    if not ig.check_preview_export(pw):
        theme.warn(parent, "الباسورد غلط."); return False
    return True


def export_view(parent, view, title):
    """زرار «تصدير Excel» في أي قسم"""
    if not guard_preview_export(parent): return
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    p, flt = QFileDialog.getSaveFileName(parent, "تصدير Excel", f"{title}_{stamp}.xlsx", EXPORT_FILTER)
    if not p: return
    p = _with_ext(p, flt)
    head, rows = _grid(view)
    try:
        write_any(p, title, head, [[_num(v) for v in r] for r in rows])
    except PermissionError:
        theme.warn(parent, "الملف مفتوح في Excel — اقفله وجرّب تاني"); return
    theme.info(parent, f"اتصدّر {len(rows):,} صف في:\n{p}", "تم التصدير")


EXPORT_FILTER = ("Excel (*.xlsx);;Excel 97-2003 (*.xls);;CSV — UTF-8 (*.csv);;CSV — عربي Windows (*.csv);;"
                 "LibreOffice / OpenOffice (*.ods);;صفحة ويب HTML (*.html);;XML Spreadsheet 2003 (*.xml);;نص مفصول بـ Tab (*.txt)")


def save_template(parent, default_name, headers, example_rows=None, validations=None, note=""):
    """يحفظ قالب Excel فاضي: رؤوس ملوّنة + صف مثال + قوائم منسدلة (data validation)."""
    p, _flt = QFileDialog.getSaveFileName(parent, "حفظ قالب فاضي", default_name, "Excel (*.xlsx)")
    if not p:
        return None
    if not p.lower().endswith(".xlsx"):
        p += ".xlsx"
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.worksheet.datavalidation import DataValidation
    from openpyxl.utils import get_column_letter
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "القالب"; ws.sheet_view.rightToLeft = True
    start = 1
    if note:
        ws.append([note]); ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(headers))
        ws["A1"].font = Font(bold=True, color="7A1026"); ws["A1"].alignment = Alignment(horizontal="right")
        start = 2
    ws.append(headers)
    hrow = start
    for c in ws[hrow]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="7A1026"); c.alignment = Alignment(horizontal="center")
    for ex in (example_rows or []):
        ws.append(list(ex))
    exrow = hrow + 1
    if example_rows:
        for c in ws[exrow]:
            c.fill = PatternFill("solid", fgColor="FFF7ED"); c.font = Font(italic=True, color="9A3412")
    for i, h in enumerate(headers, 1):
        ws.column_dimensions[get_column_letter(i)].width = min(max(12, len(str(h)) + 4), 40)
    if validations:
        for i, h in enumerate(headers, 1):
            if h in validations:
                opts = [str(o) for o in validations[h]]
                formula = '"' + ",".join(opts) + '"'
                if len(formula) <= 255:
                    dv = DataValidation(type="list", formula1=formula, allow_blank=True, showErrorMessage=True)
                    dv.error = "اختر قيمة من القائمة"; dv.prompt = "اختر من القائمة"
                    col = get_column_letter(i)
                    dv.add(f"{col}{exrow}:{col}2000")
                    ws.add_data_validation(dv)
    ws.freeze_panes = f"A{exrow}"
    try:
        wb.save(p)
    except PermissionError:
        theme.warn(parent, "الملف مفتوح في Excel — اقفله وجرّب تاني"); return None
    theme.info(parent, f"اتحفظ القالب في:\n{p}\n\nاملاه وارفعه من زرار «استيراد Excel».", "تم حفظ القالب")
    return p


def _with_ext(p, flt):
    import os, re
    m = re.search(r"\*(\.\w+)", flt or "")
    ext = m.group(1) if m else ".xlsx"
    root, e = os.path.splitext(p)
    if e.lower() != ext: p = root + ext
    if "عربي" in (flt or ""): p = p[:-4] + ".ar.csv"
    return p


def write_any(path, title, head, rows):
    """تصدير بأي صيغة حسب الامتداد: xlsx / xls / csv (UTF-8 أو عربي Windows .ar.csv) / ods / html / xml / txt"""
    import os, csv
    low = path.lower(); rows = [list(r) for r in rows]
    if low.endswith(".xlsx") or low.endswith(".xlsm"): return write_xlsx(path, title, head, rows)
    if low.endswith(".xls"):
        import xlwt
        wb = xlwt.Workbook(encoding="utf-8"); ws = wb.add_sheet(title[:31] or "Sheet"); ws.cols_right_to_left = True
        hs = xlwt.easyxf("font: bold on, colour white; pattern: pattern solid, fore_colour dark_blue; align: horiz center")
        for c, h in enumerate(head): ws.write(0, c, str(h), hs); ws.col(c).width = 256 * 18
        for r, row in enumerate(rows[:65534], 1):
            for c, v in enumerate(row): ws.write(r, c, v if isinstance(v, (int, float)) or v is None else str(v))
        wb.save(path); return
    if low.endswith(".csv") or low.endswith(".txt"):
        enc = "cp1256" if low.endswith(".ar.csv") else "utf-8-sig"
        with open(path, "w", newline="", encoding=enc, errors="replace") as f:
            w = csv.writer(f, delimiter="\t" if low.endswith(".txt") else ","); w.writerow(head); w.writerows(rows)
        return
    if low.endswith(".html") or low.endswith(".htm"):
        with open(path, "w", encoding="utf-8") as f: f.write(table_html(title, head, rows))
        return
    if low.endswith(".xml"):
        from xml.sax.saxutils import escape as X
        def cell(v):
            if isinstance(v, (int, float)): return f'<Cell><Data ss:Type="Number">{v}</Data></Cell>'
            return f'<Cell><Data ss:Type="String">{X("" if v is None else str(v))}</Data></Cell>'
        body = "".join("<Row>" + "".join(cell(v) for v in r) + "</Row>" for r in [head] + rows)
        with open(path, "w", encoding="utf-8") as f:
            f.write('<?xml version="1.0" encoding="UTF-8"?>\n<?mso-application progid="Excel.Sheet"?>\n'
                    '<Workbook xmlns="urn:schemas-microsoft-com:office:spreadsheet" xmlns:ss="urn:schemas-microsoft-com:office:spreadsheet">'
                    f'<Worksheet ss:Name="{X(title[:31] or "Sheet")}"><Table>{body}</Table>'
                    '<WorksheetOptions xmlns="urn:schemas-microsoft-com:office:excel"><DisplayRightToLeft/></WorksheetOptions></Worksheet></Workbook>')
        return
    if low.endswith(".ods"): return write_ods(path, title, head, rows)
    return write_xlsx(os.path.splitext(path)[0] + ".xlsx", title, head, rows)


def save_export(parent, default_name, title, head, rows, sheets=None):
    """حوار الحفظ بكل الصيغ — sheets: أكتر من جدول (في xlsx بيبقوا شيتات، وفي باقي الصيغ ملف لكل جدول)"""
    import os
    p, flt = QFileDialog.getSaveFileName(parent, "تصدير Excel", default_name, EXPORT_FILTER)
    if not p: return None
    p = _with_ext(p, flt)
    try:
        if sheets and p.lower().endswith(".xlsx"): write_xlsx(p, title, None, None, sheets=sheets)
        elif sheets:
            root, ext = os.path.splitext(p)
            for k, (nm, h, rs) in enumerate(sheets):
                write_any(p if k == 0 else f"{root}_{nm}{ext}", nm, h, rs)
        else: write_any(p, title, head, rows)
    except PermissionError:
        theme.warn(parent, "الملف مفتوح في Excel — اقفله وجرّب تاني"); return None
    theme.info(parent, f"اتصدّر في:\n{p}", "تم التصدير"); return p


def write_ods(path, title, head, rows):
    """ODS بسيط (من غير مكتبات) — بيفتح في LibreOffice وExcel"""
    import zipfile
    from xml.sax.saxutils import escape as X
    def cell(v):
        if isinstance(v, (int, float)): return f'<table:table-cell office:value-type="float" office:value="{v}"><text:p>{v}</text:p></table:table-cell>'
        return f'<table:table-cell office:value-type="string"><text:p>{X("" if v is None else str(v))}</text:p></table:table-cell>'
    body = "".join("<table:table-row>" + "".join(cell(v) for v in r) + "</table:table-row>" for r in [head] + rows)
    content = ('<?xml version="1.0" encoding="UTF-8"?><office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
               'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0" office:version="1.2">'
               f'<office:body><office:spreadsheet><table:table table:name="{X(title[:31] or "Sheet")}">{body}</table:table></office:spreadsheet></office:body></office:document-content>')
    manifest = ('<?xml version="1.0" encoding="UTF-8"?><manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">'
                '<manifest:file-entry manifest:full-path="/" manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>'
                '<manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/></manifest:manifest>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/vnd.oasis.opendocument.spreadsheet")
        z.writestr("content.xml", content, zipfile.ZIP_DEFLATED); z.writestr("META-INF/manifest.xml", manifest, zipfile.ZIP_DEFLATED)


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
    try: company = html.escape(sv.get_setting("company_name_ar") or "")
    except Exception: company = ""
    th = "".join(f"<th>{html.escape(str(h))}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{html.escape('' if v is None else str(v))}</td>" for v in r) + "</tr>" for r in rows)
    return f"""<html dir="rtl"><body style="font-family:'Segoe UI',Tahoma;font-size:9pt">
<table width="100%"><tr><td><b style="font-size:13pt">{company}</b></td>
<td align="left" style="color:#555">{dt.datetime.now():%Y-%m-%d %H:%M}</td></tr></table>
<h2 style="color:#312e81;margin:4px 0">{html.escape(title)}</h2>
<div style="color:#555">{html.escape(subtitle)} — عدد الصفوف: {len(rows):,}</div><br>
<table width="100%" cellspacing="0" cellpadding="4" border="1" style="border-collapse:collapse;border-color:#999">
<thead><tr style="background:#312e81;color:white">{th}</tr></thead><tbody>{tr}</tbody></table></body></html>"""


def _open_with_os(path):
    import sys as _sys, subprocess as _sp
    try:
        if _sys.platform.startswith("win"): os.startfile(path)                       # noqa
        elif _sys.platform == "darwin": _sp.Popen(["open", path])
        else: _sp.Popen(["xdg-open", path])
    except Exception:
        pass


def save_pdf_and_open(parent, title, body_html, landscape=False):
    """بيحفظ المستند PDF ويفتحه في عارض الـ PDF (صفحة منفصلة زي الويب)"""
    import tempfile
    safe = "".join(ch for ch in str(title) if ch.isalnum() or ch in " _-()").strip() or "document"
    path = os.path.join(tempfile.gettempdir(), safe + ".pdf")
    pr = QPrinter(QPrinter.HighResolution); pr.setPageSize(QPageSize(QPageSize.A4))
    pr.setPageOrientation(QPageLayout.Landscape if landscape else QPageLayout.Portrait)
    pr.setOutputFormat(QPrinter.PdfFormat); pr.setOutputFileName(path); pr.setDocName(str(title))
    _print_doc_wm(pr, body_html)
    _open_with_os(path)
    return path


def print_html(parent, title, body_html, landscape=False):
    """معاينة قبل الطباعة + زرار «حفظ PDF وفتحه» (يفتح في عارض PDF منفصل زي الويب)"""
    pr = QPrinter(QPrinter.HighResolution); pr.setPageSize(QPageSize(QPageSize.A4))
    pr.setPageOrientation(QPageLayout.Landscape if landscape else QPageLayout.Portrait); pr.setDocName(title)
    dlg = QPrintPreviewDialog(pr, parent); dlg.setWindowTitle(f"طباعة — {title}"); dlg.resize(1100, 800)
    dlg.setLayoutDirection(Qt.LeftToRight)
    dlg.paintRequested.connect(lambda p: _print_doc_wm(p, body_html))
    # زرار PDF واضح تحت الحوار (مش بس في شريط الأدوات — عشان يبان ويشتغل عند الكل)
    def _save_pdf():
        try:
            save_pdf_and_open(parent, title, body_html, landscape)
        except Exception as e:
            theme.warn(parent, f"تعذّر حفظ الـ PDF:\n{e}")
    try:
        from PySide6.QtWidgets import QToolBar
        tb = dlg.findChild(QToolBar)
        if tb:
            tb.addSeparator()
            act = tb.addAction("📄 حفظ PDF وفتحه"); act.setToolTip("يحفظ المستند PDF ويفتحه في عارض PDF منفصل")
            act.triggered.connect(_save_pdf)
    except Exception:
        pass
    try:
        lay = dlg.layout()
        if lay is not None:
            btn = theme.btn("📄 حفظ PDF وفتحه", "primary", _save_pdf); btn.setMinimumHeight(40)
            lay.addWidget(btn)
    except Exception:
        pass
    dlg.exec()


def print_view(parent, view, title, subtitle=""):
    """زرار «طباعة» في أي قسم: بيطبع الجدول زي ما هو ظاهر"""
    head, rows = _grid(view)
    if not rows: theme.info(parent, "مفيش بيانات تتطبع"); return
    print_html(parent, title, table_html(title, head, rows, subtitle), landscape=False)


def bar_buttons(bar, parent, view, title, import_slot=None, can_import=True, print_slot=None):
    """بيضيف الأزرار التلاتة الموحّدة: استيراد Excel / تصدير Excel / طباعة.
    print_slot: دالة طباعة مخصّصة (لو مفيش بيطبع الجدول الظاهر زي ما هو)."""
    if import_slot and can_import:
        bar.addWidget(theme.btn("استيراد Excel", "excel", import_slot))
    bar.addWidget(theme.btn("تصدير Excel", "excel", lambda: export_view(parent, view, title)))
    bar.addWidget(theme.btn("طباعة", "", print_slot or (lambda: print_view(parent, view, title))))
