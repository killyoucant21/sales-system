"""تصدير جدول الفواتير (بعد الإرسال) بصيغ متعددة. الصيغة بتتحدد من امتداد الملف:
xlsx (إكسيل منسّق وملوّن) / xlsm / csv / tsv / txt / json / html (قابل للطباعة أو الحفظ PDF من المتصفح) / xml."""
import os, csv, json, html, datetime

FORMATS = [("Excel (xlsx)", "*.xlsx"), ("CSV (يفتح في إكسيل)", "*.csv"), ("JSON", "*.json"), ("صفحة HTML للطباعة / PDF", "*.html"),
           ("نص بتبويب TSV", "*.tsv"), ("XML", "*.xml")]
GOOD, WAIT, BAD = "Valid", "Submitted", ("Invalid", "Rejected", "Error")
FILL = {"Valid": "C6F6D5", "Submitted": "FEF3C7", "Invalid": "FECACA", "Rejected": "FECACA", "Error": "FECACA"}


def _clean(rows): return [["" if v is None else str(v) for v in r] for r in rows]


def export_rows(path, headers, rows, title=""):
    ext = os.path.splitext(path)[1].lower(); rows = _clean(rows); headers = list(headers)
    if ext in (".xlsx", ".xlsm"): _xlsx(path, headers, rows, title, ext == ".xlsm")
    elif ext == ".csv": _csv(path, headers, rows, ",")
    elif ext in (".tsv", ".txt"): _csv(path, headers, rows, "\t")
    elif ext == ".json": json.dump([dict(zip(headers, r)) for r in rows], open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    elif ext in (".html", ".htm"): _html(path, headers, rows, title)
    elif ext == ".xml": _xml(path, headers, rows)
    else: raise ValueError("صيغة مش مدعومة: " + ext)
    return len(rows)


def _csv(path, headers, rows, d):
    with open(path, "w", encoding="utf-8-sig", newline="") as f:      # utf-8-sig عشان إكسيل يقرا العربي صح
        w = csv.writer(f, delimiter=d); w.writerow(headers); w.writerows(rows)


def _xlsx(path, headers, rows, title, macro):
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "الفواتير"; ws.sheet_view.rightToLeft = True
    ws.append(headers)
    thin = Side(style="thin", color="D9DCEE")
    for c in ws[1]: c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="312E81"); c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    st_cols = [i for i, h in enumerate(headers) if "حالة" in h]; money = [i for i, h in enumerate(headers) if "الإجمالي" in h or "إجمالي" in h]
    for r in rows:
        vals = []
        for i, v in enumerate(r):
            if i in money:
                try: v = float(v.replace(",", ""))
                except Exception: pass
            vals.append(v)
        ws.append(vals)
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.border = Border(top=thin, bottom=thin, left=thin, right=thin); c.alignment = Alignment(horizontal="center", vertical="center")
            if c.column - 1 in money and isinstance(c.value, float): c.number_format = "#,##0.00"
            if c.column - 1 in st_cols and c.value in FILL: c.fill = PatternFill("solid", fgColor=FILL[c.value])
    for i, h in enumerate(headers, 1):
        w = max([len(str(h))] + [len(str(r[i - 1])) for r in rows] + [8]); ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = min(w + 3, 48)
    ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
    if macro: wb.save(path.replace(".xlsm", ".xlsx")); os.replace(path.replace(".xlsm", ".xlsx"), path)
    else: wb.save(path)


def _html(path, headers, rows, title):
    cls = lambda v: {"Valid": "ok", "Submitted": "wait"}.get(v, "bad" if v in BAD else "")
    h = [f"<!doctype html><html dir='rtl' lang='ar'><meta charset='utf-8'><title>{html.escape(title or 'الفواتير')}</title>",
         "<style>body{font-family:Segoe UI,Tahoma,sans-serif;margin:24px}h2{color:#312e81}table{border-collapse:collapse;width:100%;font-size:13px}"
         "th{background:#312e81;color:#fff;padding:8px}td{border:1px solid #d9dcee;padding:6px;text-align:center}.ok{background:#c6f6d5}.wait{background:#fef3c7}.bad{background:#fecaca}"
         "@media print{body{margin:6px}}</style>", f"<h2>{html.escape(title or 'الفواتير')}</h2><p>تاريخ التصدير: {datetime.datetime.now():%Y-%m-%d %H:%M}</p><table><tr>"]
    h += [f"<th>{html.escape(x)}</th>" for x in headers] + ["</tr>"]
    for r in rows: h.append("<tr>" + "".join(f"<td class='{cls(v)}'>{html.escape(v)}</td>" for v in r) + "</tr>")
    h.append("</table></html>"); open(path, "w", encoding="utf-8").write("".join(h))


def _xml(path, headers, rows):
    from xml.sax.saxutils import escape
    out = ['<?xml version="1.0" encoding="utf-8"?>', "<invoices>"]
    for r in rows:
        out.append("<invoice>" + "".join(f'<field name="{escape(h)}">{escape(v)}</field>' for h, v in zip(headers, r)) + "</invoice>")
    out.append("</invoices>"); open(path, "w", encoding="utf-8").write("\n".join(out))


# ====================== التصدير الكامل: كل بيانات الفاتورة + كل البنود وأكواد GS1 + الحالة ======================
INV_H = ["م", "رقم الفاتورة", "النوع", "التاريخ", "اسم العميل", "رقم العميل الضريبي/القومي", "الدولة", "إذن التسليم", "الإجمالي قبل الضريبة", "الضريبة",
         "الإجمالي الشامل", "عدد البنود", "بنود ناقصة GS1", "حالة التجريبي", "UUID تجريبي", "حالة الفعلي", "UUID فعلي", "ملاحظات / مشاكل"]
LINE_H = ["رقم الفاتورة", "اسم العميل", "كود الصنف الداخلي", "كود GS1", "نوع الكود", "بيان الصنف", "الوحدة", "الكمية", "سعر الوحدة",
          "الإجمالي قبل الضريبة", "نسبة الضريبة %", "مبلغ الضريبة", "الإجمالي الشامل", "حالة GS1", "حالة التجريبي", "حالة الفعلي"]


def _f(x):
    try: return float(x)
    except Exception: return x


def build_full(invs, prod_by_id, selected=None):
    """بيحوّل فواتير البرنامج لقايمة dicts كاملة (فاتورة + بنودها). prod_by_id: نتايج الفعلي بالـ internal_id"""
    out = []
    for n, i in enumerate(invs, 1):
        if selected is not None and i.internal_id not in selected: continue
        d, r = i.doc, prod_by_id.get(i.internal_id)
        tax = sum(_f(t.get("amount", 0)) for t in d.get("taxTotals", []))
        lines, have = [], set()
        for l in d.get("invoiceLines", []):
            t = l.get("taxableItems") or [{}]; code = l.get("itemCode") or ""; have.add(l.get("internalCode"))
            lines.append({"كود الصنف الداخلي": l.get("internalCode", ""), "كود GS1": code, "نوع الكود": l.get("itemType", ""), "بيان الصنف": l.get("description", ""),
                          "الوحدة": l.get("unitType", ""), "الكمية": _f(l.get("quantity")), "سعر الوحدة": _f((l.get("unitValue") or {}).get("amountEGP")),
                          "الإجمالي قبل الضريبة": _f(l.get("salesTotal")), "نسبة الضريبة %": t[0].get("rate", ""), "مبلغ الضريبة": _f(t[0].get("amount")),
                          "الإجمالي الشامل": _f(l.get("total")), "حالة GS1": "موجود" if code else "ناقص"})
        for code, name in i.missing:
            if code not in have: lines.append({"كود الصنف الداخلي": code, "كود GS1": "", "نوع الكود": "", "بيان الصنف": name, "الوحدة": "", "الكمية": "", "سعر الوحدة": "",
                                               "الإجمالي قبل الضريبة": "", "نسبة الضريبة %": "", "مبلغ الضريبة": "", "الإجمالي الشامل": "", "حالة GS1": "ناقص"})
        rc = d.get("receiver", {})
        out.append({"م": n, "رقم الفاتورة": i.internal_id, "النوع": "تصدير" if i.kind == "export" else "محلي", "التاريخ": d.get("dateTimeIssued", "")[:10], "اسم العميل": i.customer,
                    "رقم العميل الضريبي/القومي": rc.get("id", ""), "الدولة": (rc.get("address") or {}).get("country", ""), "إذن التسليم": d.get("purchaseOrderReference", ""),
                    "الإجمالي قبل الضريبة": _f(d.get("totalSalesAmount")), "الضريبة": tax, "الإجمالي الشامل": _f(d.get("totalAmount")),
                    "عدد البنود": len(lines), "بنود ناقصة GS1": sum(1 for x in lines if x["حالة GS1"] == "ناقص"),
                    "حالة التجريبي": i.status or "", "UUID تجريبي": i.uuid or "", "حالة الفعلي": (r.status if r else "") or "", "UUID فعلي": (r.uuid if r else "") or "",
                    "ملاحظات / مشاكل": " | ".join(i.problems + i.warnings), "_lines": lines})
    return out


def _flat(data):
    rows = []
    for inv in data:
        for l in inv["_lines"] or [{}]:
            rows.append([inv["رقم الفاتورة"], inv["اسم العميل"], inv["التاريخ"], inv["النوع"], inv["رقم العميل الضريبي/القومي"], inv["إذن التسليم"]] +
                        [l.get(h, "") for h in LINE_H[2:13]] + [l.get("حالة GS1", ""), inv["حالة التجريبي"], inv["UUID تجريبي"], inv["حالة الفعلي"], inv["UUID فعلي"],
                                                           inv["الإجمالي الشامل"], inv["ملاحظات / مشاكل"]])
    return ["رقم الفاتورة", "اسم العميل", "التاريخ", "النوع", "رقم العميل الضريبي/القومي", "إذن التسليم"] + LINE_H[2:13] + ["حالة GS1", "حالة التجريبي", "UUID تجريبي", "حالة الفعلي", "UUID فعلي", "إجمالي الفاتورة", "ملاحظات / مشاكل"], rows


def export_full(path, data, title=""):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".xlsx": _xlsx_full(path, data, False)
    elif ext == ".json":
        out = [{**{k: v for k, v in inv.items() if k != "_lines"}, "البنود": inv["_lines"]} for inv in data]
        json.dump(out, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
    elif ext in (".html", ".htm"):
        h, r = _flat(data); _html(path, h, _clean(r), title)
    elif ext == ".xml":
        from xml.sax.saxutils import escape
        o = ['<?xml version="1.0" encoding="utf-8"?>', "<invoices>"]
        for inv in data:
            o.append("<invoice>" + "".join(f'<field name="{escape(k)}">{escape(str(v))}</field>' for k, v in inv.items() if k != "_lines") + "<lines>")
            o += ["<line>" + "".join(f'<field name="{escape(k)}">{escape(str(v))}</field>' for k, v in l.items()) + "</line>" for l in inv["_lines"]]
            o.append("</lines></invoice>")
        o.append("</invoices>"); open(path, "w", encoding="utf-8").write("\n".join(o))
    elif ext in (".csv", ".tsv", ".txt"):
        h, r = _flat(data); _csv(path, h, _clean(r), "," if ext == ".csv" else "\t")
    else: raise ValueError("صيغة مش مدعومة: " + ext)
    return len(data), sum(len(i["_lines"]) for i in data)


def _xlsx_full(path, data, macro):
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    wb = openpyxl.Workbook(); thin = Side(style="thin", color="D9DCEE")

    def sheet(ws, heads, rows, money, status_cols, gs1_col=None):
        ws.sheet_view.rightToLeft = True; ws.append(heads)
        for c in ws[1]: c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="312E81"); c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        for r in rows: ws.append(r)
        for row in ws.iter_rows(min_row=2):
            for c in row:
                c.border = Border(top=thin, bottom=thin, left=thin, right=thin); c.alignment = Alignment(horizontal="center", vertical="center")
                if heads[c.column - 1] in money and isinstance(c.value, (int, float)): c.number_format = "#,##0.00"
                if heads[c.column - 1] in status_cols and c.value in FILL: c.fill = PatternFill("solid", fgColor=FILL[c.value])
                if heads[c.column - 1] == gs1_col and c.value == "ناقص": c.fill = PatternFill("solid", fgColor="B91C1C"); c.font = Font(bold=True, color="FFFFFF")
                if heads[c.column - 1] == "بنود ناقصة GS1" and isinstance(c.value, int) and c.value > 0: c.fill = PatternFill("solid", fgColor="B91C1C"); c.font = Font(bold=True, color="FFFFFF")
        for i, h in enumerate(heads, 1):
            w = max([len(str(h))] + [len(str(r[i - 1])) for r in rows] + [8]); ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = min(w + 3, 50)
        ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
    ws = wb.active; ws.title = "الفواتير"
    sheet(ws, INV_H, [[inv[h] for h in INV_H] for inv in data], {"الإجمالي قبل الضريبة", "الضريبة", "الإجمالي الشامل"}, {"حالة التجريبي", "حالة الفعلي"})
    lines = [[inv["رقم الفاتورة"], inv["اسم العميل"]] + [l.get(h, "") for h in LINE_H[2:14]] + [inv["حالة التجريبي"], inv["حالة الفعلي"]] for inv in data for l in inv["_lines"]]
    sheet(wb.create_sheet("البنود و GS1"), LINE_H, lines, {"سعر الوحدة", "الإجمالي قبل الضريبة", "مبلغ الضريبة", "الإجمالي الشامل", "الكمية"}, {"حالة التجريبي", "حالة الفعلي"}, "حالة GS1")
    wb.save(path)
