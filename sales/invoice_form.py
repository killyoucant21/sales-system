"""نموذج «فاتورة Excel» فاضي بنفس شكل الفاتورة — بيتنزّل على الجهاز، الموظف يكتب فيه، ويرجع يستورده.
كل شيت = فاتورة. والاستيراد بيقبل كمان جدول عادي (كل سطر صنف ومعاه رقم الفاتورة) لو حد عامل الفواتير بالشكل ده."""
from __future__ import annotations
from .table_reader import sheets, norm, to_number

# الحقول اللي فوق (label ← key)
HEAD = {"export": [("رقم الفاتورة", "number"), ("التاريخ", "date"), ("كود الوكيل", "code"), ("اسم الوكيل", "name"),
                   ("سعر الصرف", "rate"), ("رقم إذن التسليم", "de"), ("ملاحظات", "notes")],
        "local": [("رقم الفاتورة", "number"), ("التاريخ", "date"), ("كود العميل", "code"), ("اسم العميل", "name"),
                  ("الرقم الضريبي", "tax"), ("طريقة الدفع", "payment"), ("رقم إذن التسليم", "de"), ("ملاحظات", "notes")]}
LINE_HEAD = {"export": ["م", "كود الصنف", "اسم الصنف", "اللون", "المقاس", "الفرز", "الكراتين", "الكمية م2", "سعر المتر $", "الإجمالي $"],
             "local": ["م", "كود الصنف", "اسم الصنف", "المقاس", "الفرز", "الكراتين", "الكمية م2", "سعر المتر", "خصم %", "الإجمالي قبل الضريبة"]}
LINES = 25
KEYS = {"number": ["رقم الفاتورة"], "date": ["التاريخ", "تاريخ الفاتورة"], "code": ["كود الوكيل", "كود العميل", "الكود"],
        "name": ["اسم الوكيل", "اسم العميل", "العميل", "المطلوب من"], "rate": ["سعر الصرف"], "de": ["رقم إذن التسليم", "إذن التسليم"],
        "notes": ["ملاحظات"], "tax": ["الرقم الضريبي"], "payment": ["طريقة الدفع", "الدفع"]}
LKEYS = {"code": ["كود الصنف", "الكود"], "boxes": ["الكراتين", "كمية ك"], "qty": ["الكمية م2", "كمية م", "الامتار"],
         "price": ["سعر المتر $", "سعر المتر", "السعر"], "disc": ["خصم %", "الخصم"]}


def save_template(path, kind="export", company="سيراميكا فينيسيا"):
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.worksheet.datavalidation import DataValidation
    wb = openpyxl.Workbook(); NAVY, TEAL = "0B1B2B", "0F766E"
    thin = Side(style="thin", color="94A3B8"); box = Border(left=thin, right=thin, top=thin, bottom=thin)
    for n in range(1, 4):                               # 3 فواتير فاضية جاهزة (تقدر تنسخ الشيت لأكتر)
        ws = wb.active if n == 1 else wb.create_sheet()
        ws.title = f"فاتورة {n}"; ws.sheet_view.rightToLeft = True; ws.sheet_view.showGridLines = False
        lh = LINE_HEAD[kind]
        for i, w in enumerate([5, 18, 30, 12, 10, 9, 11, 12, 13, 16][:len(lh)], 1): ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = w
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=len(lh))
        ws.cell(1, 1, f"{company} — Ceramica Venezia").font = Font(bold=True, size=18, color=NAVY)
        ws.cell(1, 1).alignment = Alignment(horizontal="center")
        ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=len(lh))
        ws.cell(2, 1, "فاتورة تصدير — Export Invoice (بالدولار، ضريبة 0%)" if kind == "export" else "فاتورة مبيعات (ضريبة 14%)")
        ws.cell(2, 1).font = Font(bold=True, size=13, color=TEAL); ws.cell(2, 1).alignment = Alignment(horizontal="center")
        r = 4
        for lbl, key in HEAD[kind]:
            ws.cell(r, 2, lbl).font = Font(bold=True, color="FFFFFF"); ws.cell(r, 2).fill = PatternFill("solid", fgColor=TEAL)
            ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=5)
            c = ws.cell(r, 3); c.fill = PatternFill("solid", fgColor="FFFBEB"); c.border = box
            for cc in range(3, 6): ws.cell(r, cc).border = box
            if key == "date": c.number_format = "yyyy-mm-dd"
            r += 1
        if kind == "local":
            dv = DataValidation(type="list", formula1='"آجل,نقدي"', allow_blank=True); ws.add_data_validation(dv)
            dv.add(f"C{4 + [k for _, k in HEAD[kind]].index('payment')}")
        r += 1; hr = r
        for i, h in enumerate(lh, 1):
            c = ws.cell(r, i, h); c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor=NAVY)
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True); c.border = box
        L = lambda name: openpyxl.utils.get_column_letter(lh.index(name) + 1)
        for k in range(1, LINES + 1):
            rr = hr + k; ws.cell(rr, 1, k).alignment = Alignment(horizontal="center")
            for i in range(1, len(lh) + 1): ws.cell(rr, i).border = box
            if kind == "export":
                ws.cell(rr, len(lh), f'=IF({L("الكمية م2")}{rr}="","",{L("الكمية م2")}{rr}*{L("سعر المتر $")}{rr})')
            else:
                ws.cell(rr, len(lh), f'=IF({L("الكمية م2")}{rr}="","",{L("الكمية م2")}{rr}*{L("سعر المتر")}{rr}*(1-N({L("خصم %")}{rr})/100))')
            ws.cell(rr, len(lh)).number_format = "#,##0.00"
        last = hr + LINES; t = last + 2
        def tot(lbl, formula, bold=False, fill=None):
            nonlocal t
            ws.merge_cells(start_row=t, start_column=len(lh) - 2, end_row=t, end_column=len(lh) - 1)
            a = ws.cell(t, len(lh) - 2, lbl); a.font = Font(bold=True); a.alignment = Alignment(horizontal="right")
            b = ws.cell(t, len(lh), formula); b.number_format = "#,##0.00"; b.font = Font(bold=bold); b.border = box
            if fill: b.fill = PatternFill("solid", fgColor=fill)
            t += 1
        ws.cell(t, 2, "إجمالي الكراتين").font = Font(bold=True); ws.cell(t, 3, f'=SUM({L("الكراتين")}{hr + 1}:{L("الكراتين")}{last})')
        ws.cell(t + 1, 2, "إجمالي الأمتار").font = Font(bold=True); ws.cell(t + 1, 3, f'=SUM({L("الكمية م2")}{hr + 1}:{L("الكمية م2")}{last})')
        if kind == "export":
            tot("الإجمالي $", f"=SUM({L('الإجمالي $')}{hr + 1}:{L('الإجمالي $')}{last})", True, "CCFBF1")
            rate_row = 4 + [k for _, k in HEAD[kind]].index("rate")
            tot("المعادل بالجنيه", f"=IF(C{rate_row}=\"\",\"\",{L('الإجمالي $')}{t - 1}*C{rate_row})")
        else:
            col = L("الإجمالي قبل الضريبة")
            tot("الإجمالي قبل الضريبة", f"=SUM({col}{hr + 1}:{col}{last})")
            tot("القيمة المضافة 14%", f"={col}{t - 1}*0.14")
            tot("الإجمالي النهائي", f"={col}{t - 2}+{col}{t - 1}", True, "CCFBF1")
        ws.freeze_panes = ws.cell(hr + 1, 1)
        ws.sheet_properties.pageSetUpPr.fitToPage = True; ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 1
        ws.page_setup.paperSize = ws.PAPERSIZE_A4; ws.page_setup.orientation = "portrait"; ws.print_options.horizontalCentered = True
    ins = wb.create_sheet("تعليمات"); ins.sheet_view.rightToLeft = True; ins.column_dimensions["A"].width = 110
    lines = ["نموذج فاتورة Excel — " + ("تصدير" if kind == "export" else "مبيعات محلي"), "",
             "• كل شيت = فاتورة واحدة. عندك 3 شيتات فاضية — ولو محتاج أكتر: كليك يمين على الشيت ← Move or Copy ← Create a copy.",
             "• اكتب في الخانات الصفرا فوق: رقم الفاتورة، التاريخ، " + ("كود الوكيل (أو اسمه)، سعر الصرف" if kind == "export" else "كود العميل (أو اسمه)، طريقة الدفع") + ".",
             "• في الجدول: كود الصنف + الكراتين (والأمتار بتتحسب لوحدها لو سبتها فاضية) + سعر المتر"
             + (" (لو فاضي بياخد سعر قائمة التصدير)" if kind == "export" else " (لو فاضي بياخد سعر الصنف)") + ".",
             "• اسم الصنف والمقاس والفرز مش لازم — البرنامج بياخدهم من دليل الأصناف بالكود.",
             ("• التصدير فرز أول وتاني بس، ضريبة 0%، وسعر الصرف لو فاضي بياخد سعر الشهر." if kind == "export"
              else "• الضريبة 14% بتتحسب لوحدها."),
             "• رقم فاتورة موجود قبل كده في البرنامج مش هيتكرر (البرنامج بيرفضه).",
             "• الاستيراد محتاج صلاحية + باسورد المستخدم + باسورد الاستيراد، وبيتسجل باسمك ومن جهازك، وبيوريك معاينة قبل الحفظ.",
             "• الفواتير المستوردة بتبقى نهائية وتظهر في «الفواتير الإلكترونية» للإرسال، وبتخصم من المخزن."]
    for i, l in enumerate(lines, 1):
        ins.cell(i, 1, l)
        if i == 1: ins.cell(i, 1).font = Font(bold=True, size=14, color=TEAL)
    wb.active = 0; wb.save(path); return path


def _find(rows, labels):
    want = {norm(x) for x in labels}
    for ri, r in enumerate(rows[:30]):
        for ci, v in enumerate(r):
            if isinstance(v, str) and norm(v) in want:
                for cj in range(ci + 1, min(ci + 6, len(r))):            # القيمة: أول خانة مش فاضية بعد العنوان
                    x = r[cj]
                    if x is not None and not (isinstance(x, str) and not x.strip()): return x
                return None
    return None


def _form_header_row(rows):
    for ri, r in enumerate(rows[:60]):
        ns = {norm(v) for v in r if isinstance(v, str)}
        if norm("كود الصنف") in ns and (norm("الكراتين") in ns or norm("الكمية م2") in ns): return ri
    return None


def parse(path) -> list[dict]:
    """بيرجّع فواتير: [{number, date, code, name, rate, de, notes, tax, payment, lines:[{code, boxes, qty, price, disc, row}], sheet}]"""
    out = []
    for name, rows in sheets(path):
        if norm(name) in {norm("تعليمات"), norm("مثال"), norm("قوائم")}: continue
        rows = [list(r) for r in rows]
        hi = _form_header_row(rows)
        if hi is None: continue
        hdr = [norm(v) if isinstance(v, str) else "" for v in rows[hi]]
        col = {k: next((hdr.index(norm(a)) for a in al if norm(a) in hdr), None) for k, al in LKEYS.items()}
        num = _find(rows[:hi], KEYS["number"])
        if num is None or str(num).strip() == "":
            if any(norm(v) == norm("رقم الفاتورة") for v in rows[hi] if isinstance(v, str)):
                continue                                       # جدول عادي (مش شكل الفاتورة) — بيتقري بالطريقة التانية
            continue
        inv = {k: _find(rows[:hi], al) for k, al in KEYS.items()}; inv["sheet"] = name; inv["lines"] = []
        for k, r in enumerate(rows[hi + 1:], start=hi + 2):
            g = lambda key: (r[col[key]] if col.get(key) is not None and col[key] < len(r) else None)
            code = g("code")
            if any(isinstance(v, str) and ("إجمالي" in v or "الاجمالي" in v) for v in r): break      # وصلنا للإجماليات
            if code is None or (isinstance(code, str) and not code.strip()):
                if isinstance(r[0] if r else None, str) and "إجمالي" in (r[0] or ""): break
                continue
            if isinstance(code, float) and code.is_integer(): code = int(code)
            inv["lines"].append(dict(code=str(code).strip(), boxes=to_number(g("boxes")) or 0, qty=to_number(g("qty")) or 0,
                                     price=to_number(g("price")) or 0, disc=to_number(g("disc")) or 0, row=k))
        out.append(inv)
    return out
