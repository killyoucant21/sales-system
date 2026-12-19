import io, datetime
import xml.etree.ElementTree as ET
from decimal import Decimal
from dataclasses import dataclass

NS = {"s": "urn:schemas-microsoft-com:office:spreadsheet"}
SS = "{urn:schemas-microsoft-com:office:spreadsheet}"

def sv(v):
    if v is None: return ""
    if isinstance(v, float) and v == int(v): return str(int(v))
    if isinstance(v, (datetime.datetime, datetime.date)): return v.strftime("%Y-%m-%d")
    return str(v).strip()

def dv(v):
    t = sv(v).replace(",", "")
    try: return Decimal(t) if t else Decimal(0)
    except Exception: return Decimal(0)

@dataclass
class Table:
    name: str
    headers: list
    rows: list          # list of dict (+ "_row" = رقم الصف في الشيت)

def _build(name, matrix):
    if not matrix: return Table(name, [], [])
    headers = [sv(h) for h in matrix[0]]
    rows = []
    for i, r in enumerate(matrix[1:], start=2):
        d = {h: r[j] if j < len(r) else None for j, h in enumerate(headers) if h}
        if any(sv(v) for v in d.values()):
            d["_row"] = i; rows.append(d)
    return Table(name, [h for h in headers if h], rows)

def read_bytes(path):
    with open(path, "rb") as f: return f.read()        # بيشتغل حتى لو الملف مفتوح في الإكسيل

import os
XLSX_EXT = (".xlsx", ".xlsm")
SUPPORTED = "*.xlsx *.xlsm *.xltx *.xltm *.xls *.xlsb *.xml *.csv *.tsv *.txt"

def _read_xlsx(data):
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True)
    return [_build(ws.title, [list(r) for r in ws.iter_rows(values_only=True)]) for ws in wb.worksheets]

def _read_xls(data):
    """xls القديم (BIFF) — بمكتبة xlrd"""
    import xlrd
    wb = xlrd.open_workbook(file_contents=data)
    out = []
    for ws in wb.sheets():
        matrix = []
        for r in range(ws.nrows):
            row = []
            for c in range(ws.ncols):
                cell = ws.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE: row.append(xlrd.xldate.xldate_as_datetime(cell.value, wb.datemode))
                elif cell.ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK): row.append(None)
                elif cell.ctype == xlrd.XL_CELL_BOOLEAN: row.append(bool(cell.value))
                else: row.append(cell.value)
            matrix.append(row)
        out.append(_build(ws.name, matrix))
    return out

def _read_xlsb(data):
    try: from pyxlsb import open_workbook
    except ImportError: raise ValueError("ملف xlsb محتاج مكتبة pyxlsb — أو احفظه xlsx من الإكسيل")
    out = []
    with open_workbook(io.BytesIO(data)) as wb:
        for name in wb.sheets:
            with wb.get_sheet(name) as sh:
                out.append(_build(name, [[c.v for c in row] for row in sh.rows()]))
    return out

def _decode_text(data):
    for enc in ("utf-8-sig", "utf-16", "cp1256"):
        try: return data.decode(enc)
        except Exception: continue
    return data.decode("latin-1")

def _csv_matrix(text):
    import csv
    sample = text[:4096]
    try: dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except Exception: dialect = csv.excel
    return list(csv.reader(io.StringIO(text), dialect))

def _read_csv(path, data):
    """csv: ممكن يكون فيه جدولين (الفواتير ثم سطر فاضي ثم البنود)، أو ملف تاني جنبه للبنود
    (اسمه ..._items.csv أو ..._lines.csv أو ..._بنود.csv)"""
    rows = _csv_matrix(_decode_text(data))
    parts, cur = [], []
    for r in rows:
        if not any(str(x).strip() for x in r):
            if cur: parts.append(cur); cur = []
        else: cur.append(r)
    if cur: parts.append(cur)
    tables = [_build(f"table{i+1}", m) for i, m in enumerate(parts)]
    if len(tables) >= 2: return tables[:2]
    base, ext = os.path.splitext(path)
    for suf in ("_items", "_lines", "_بنود", "_البنود", "-items", "-lines"):
        sib = base + suf + ext
        if os.path.exists(sib):
            return tables + [_build("items", _csv_matrix(_decode_text(read_bytes(sib))))]
    return tables

def read_tables(path):
    data = read_bytes(path); low = path.lower()
    if data[:2] == b"PK":
        import zipfile
        names = zipfile.ZipFile(io.BytesIO(data)).namelist()
        if "xl/workbook.bin" in names: return _read_xlsb(data)
        if "xl/workbook.xml" in names: return _read_xlsx(data)
        raise ValueError("صيغة الملف مش مدعومة (ods مثلاً) — احفظه xlsx من الإكسيل")
    if data[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1": return _read_xls(data)
    if data.lstrip()[:5] == b"<?xml" or data.lstrip()[:12].lower() == b"<workbook xml":     # xls اللي بيطلع XML
        out = []
        for ws in ET.fromstring(data).findall("s:Worksheet", NS):
            matrix = []
            for r in ws.findall(".//s:Row", NS):
                cur = []
                for c in r.findall("s:Cell", NS):
                    if c.get(SS + "Index"): cur += [None] * (int(c.get(SS + "Index")) - 1 - len(cur))
                    d = c.find("s:Data", NS); cur.append(d.text if d is not None else None)
                matrix.append(cur)
            out.append(_build(ws.get(SS + "Name"), matrix))
        return out
    if low.endswith((".csv", ".tsv", ".txt")) or data[:3] == b"\xef\xbb\xbf" or b"," in data[:500] or b"\t" in data[:500]:
        return _read_csv(path, data)
    raise ValueError("صيغة الملف مش مدعومة")

def ensure_xlsx(path):
    """لو الملف مش xlsx/xlsm (xls أو csv أو ...) بنحوّله لنسخة xlsx جنبه (<الاسم>_converted.xlsx) ونشتغل عليها،
    عشان نقدر نكتب النتايج وأكواد GS1. لو النسخة موجودة وأحدث من الأصل بنستخدمها زي ما هي (فيها النتايج القديمة).
    بيرجّع (المسار المستخدم، رسالة أو None)"""
    if path.lower().endswith(XLSX_EXT) and read_bytes(path)[:2] == b"PK": return path, None
    base = os.path.splitext(path)[0]; out = base + "_converted.xlsx"
    if os.path.exists(out) and os.path.getmtime(out) >= os.path.getmtime(path):
        return out, f"بشتغل على النسخة المحوّلة اللي فيها النتايج: {os.path.basename(out)}"
    tables = read_tables(path)
    import openpyxl
    wb = openpyxl.Workbook(); wb.remove(wb.active)
    for i, t in enumerate(tables[:2]):
        ws = wb.create_sheet(t.name[:31] if t.name else f"sheet{i+1}")
        ws.append(t.headers)
        for r in t.rows:
            ws.append([_cell(r.get(h)) for h in t.headers])
    wb.save(out)
    return out, f"الملف مش xlsx، فاتحوّل لنسخة xlsx: {os.path.basename(out)} (النتايج بتتكتب فيها)"

def _cell(v):
    if isinstance(v, float) and v == int(v) and abs(v) < 1e15: return int(v)
    return v
