"""قارئ موحّد لملفات الجداول: بيقرا أي ملف إكسل أو CSV ويرجّع صفوف بأسماء الأعمدة.

الصيغ المدعومة:
  xlsx / xlsm / xltx / xltm  (Excel الجديد)
  xls                        (Excel 97-2003) — ولو الملف «xls» وهو في الحقيقة HTML أو نص (زي تصدير أنظمة الويب) بيتقري برضه
  xlsb                       (Excel Binary)
  ods                        (LibreOffice / OpenOffice)
  csv / tsv / txt            (أي فاصل: , ; Tab | — وأي ترميز: UTF-8 / UTF-16 / Windows-1256 العربي)
  html / htm                 (جدول محفوظ من المتصفح)

وكمان:
  - بيدوّر على شيت البيانات (اسمه «البيانات» أو أول شيت فيه داتا) ويتخطّى شيت التعليمات.
  - بيلاقي صف العناوين حتى لو فوقه سطور عنوان أو لوجو.
  - أسماء الأعمدة بتتطابق من غير حساسية للهمزات والتاء المربوطة والمسافات (أ/إ/آ = ا، ة = ه، ى = ي).
"""
import csv, html.parser, io, os, re, zipfile
import xml.etree.ElementTree as ET

FILE_FILTER = ("كل ملفات الجداول (*.xlsx *.xlsm *.xltx *.xltm *.xls *.xlsb *.ods *.fods *.csv *.tsv *.txt *.prn *.dat *.html *.htm *.xml *.pdf);;"
               "PDF (*.pdf);;"
               "Excel (*.xlsx *.xlsm *.xls *.xlsb *.xml);;CSV / نص (*.csv *.tsv *.txt *.prn *.dat);;LibreOffice (*.ods);;HTML (*.html *.htm);;كل الملفات (*)")

_AR = str.maketrans({"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ة": "ه", "ى": "ي", "ـ": "", "\u200f": "", "\u200e": "", "\ufeff": ""})


def norm(name) -> str:
    """توحيد اسم العمود عشان المطابقة"""
    s = str(name or "").translate(_AR)
    s = re.sub(r"[\u064B-\u0652]", "", s)                 # التشكيل
    s = re.sub(r"[*:：]+", " ", s)
    return re.sub(r"\s+", " ", s).strip().lower()


class Row(dict):
    """صف بيتقري باسم العمود الأصلي أو أي شكل قريب منه"""
    def __init__(self, data):
        super().__init__(data); self._n = {norm(k): k for k in data}

    def _key(self, k):
        return k if dict.__contains__(self, k) else self._n.get(norm(k))

    def __contains__(self, k):
        return self._key(k) is not None

    def __getitem__(self, k):
        kk = self._key(k)
        if kk is None: raise KeyError(k)
        return dict.__getitem__(self, kk)

    def get(self, k, default=None):
        kk = self._key(k)
        return default if kk is None else dict.__getitem__(self, kk)


# ------------------------------------------------------------------ قراية الشيتات (كل شيت = (اسم, صفوف))
def _sheets_openpyxl(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            if getattr(ws, "sheet_state", "visible") != "visible": continue
            yield ws.title, [list(r) for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def _sheets_xls(path):
    import xlrd
    book = xlrd.open_workbook(path)
    for sh in book.sheets():
        if getattr(sh, "visibility", 0): continue
        rows = []
        for r in range(sh.nrows):
            row = []
            for c in range(sh.ncols):
                cell = sh.cell(r, c)
                if cell.ctype == xlrd.XL_CELL_DATE:
                    try: row.append(xlrd.xldate.xldate_as_datetime(cell.value, book.datemode))
                    except Exception: row.append(cell.value)
                else: row.append(cell.value)
            rows.append(row)
        yield sh.name, rows


def _sheets_xlsb(path):
    from pyxlsb import open_workbook, convert_date  # noqa: F401
    with open_workbook(path) as wb:
        for name in wb.sheets:
            with wb.get_sheet(name) as sh:
                yield name, [[c.v for c in r] for r in sh.rows()]


def _sheets_ods(path):
    ns = {"table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0", "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
          "office": "urn:oasis:names:tc:opendocument:xmlns:office:1.0"}
    T = "{%s}" % ns["table"]; O = "{%s}" % ns["office"]
    with zipfile.ZipFile(path) as z: root = ET.fromstring(z.read("content.xml"))
    for tb in root.iter(T + "table"):
        rows = []
        for tr in tb.iter(T + "table-row"):
            rep_r = min(int(tr.get(T + "number-rows-repeated", "1")), 1000)
            row = []
            for tc in tr:
                if tc.tag not in (T + "table-cell", T + "covered-table-cell"): continue
                rep = min(int(tc.get(T + "number-columns-repeated", "1")), 200)
                vt = tc.get(O + "value-type")
                if vt in ("float", "percentage", "currency"): v = float(tc.get(O + "value"))
                elif vt == "date": v = tc.get(O + "date-value")
                else: v = "\n".join("".join(p.itertext()) for p in tc.iter("{%s}p" % ns["text"])) or None
                row.extend([v] * rep)
            while row and row[-1] in (None, ""): row.pop()
            rows.extend([row] * rep_r if row else [[]] * min(rep_r, 1))
        yield tb.get(T + "name", "Sheet"), rows


def _decode(raw: bytes) -> str:
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"): return raw.decode("utf-16")
    if raw[:200].count(b"\x00") > 20:                      # UTF-16 من غير BOM
        try: return raw.decode("utf-16-le")
        except UnicodeDecodeError: pass
    for enc in ("utf-8-sig", "cp1256", "cp1252"):
        try: return raw.decode(enc)
        except UnicodeDecodeError: continue
    return raw.decode("utf-8", errors="replace")


def _sheets_text(path):
    txt = _decode(open(path, "rb").read())
    sample = "\n".join(txt.splitlines()[:30])
    try: delim = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        delim = max(",;\t|", key=lambda d: sample.count(d))
    yield os.path.basename(path), [r for r in csv.reader(io.StringIO(txt), delimiter=delim)]


class _HtmlTables(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(); self.tables = []; self.row = None; self.cell = None

    def handle_starttag(self, tag, attrs):
        if tag == "table": self.tables.append([])
        elif tag == "tr" and self.tables: self.row = []
        elif tag in ("td", "th") and self.row is not None: self.cell = []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None and self.row is not None:
            self.row.append(" ".join("".join(self.cell).split())); self.cell = None
        elif tag == "tr" and self.row is not None and self.tables:
            self.tables[-1].append(self.row); self.row = None

    def handle_data(self, data):
        if self.cell is not None: self.cell.append(data)


def _sheets_html(path):
    p = _HtmlTables(); p.feed(_decode(open(path, "rb").read()))
    for i, t in enumerate(p.tables, 1): yield f"جدول {i}", t


def _sheets_xml2003(path):
    """«XML Spreadsheet 2003» — صيغة بتطلعها أنظمة ERP كتير (أحياناً بامتداد .xls)"""
    import xml.etree.ElementTree as ET
    root = ET.fromstring(_decode(open(path, "rb").read()).encode("utf-8"))
    N = "{urn:schemas-microsoft-com:office:spreadsheet}"
    for ws in root.iter(N + "Worksheet"):
        rows = []
        for tr in ws.iter(N + "Row"):
            row = []
            for c in tr.findall(N + "Cell"):
                idx = c.get(N + "Index")
                if idx:
                    while len(row) < int(idx) - 1: row.append(None)
                d = c.find(N + "Data"); v = None
                if d is not None:
                    v = "".join(d.itertext())
                    if d.get(N + "Type") == "Number":
                        try: v = float(v)
                        except ValueError: pass
                row.append(v)
            rows.append(row)
        yield ws.get(N + "Name") or "Sheet", rows


# ------------------------------------------------------------------ PDF
def _clean_ar(t):
    import unicodedata
    if not t: return t
    if any("\uFB50" <= ch <= "\uFEFF" for ch in t): t = unicodedata.normalize("NFKC", t)     # أشكال الحروف المتصلة ← حروف عادية
    return "".join(ch for ch in t if not ("\ue000" <= ch <= "\uf8ff"))                     # رموز خاصة بالخط


def _is_ar(t): return bool(t) and any("\u0600" <= ch <= "\u06FF" for ch in t)


def _visual(texts) -> bool:
    """الـ PDF بيطلّع العربي بالترتيب البصري (معكوس) في أغلب البرامج — بنقرر للملف كله من كلمات «ال»"""
    words = [w for t in texts if _is_ar(t) for w in t.split() if _is_ar(w)]
    fwd = sum(w.startswith("ال") for w in words); back = sum(w.endswith("لا") for w in words)
    return back > fwd


def _merge_cols(tb):
    """الخلايا المدموجة بتخلّي الأعمدة تتزحلق — بندمج كل عمودين جنب بعض مفيش صف فيه قيمة في الاتنين، ونشيل الأعمدة الفاضية"""
    if not tb: return tb
    n = max(len(r) for r in tb); rows = [list(r) + [None] * (n - len(r)) for r in tb]
    full = lambda v: v not in (None, "")
    cols = [[r[c] for r in rows] for c in range(n)]
    out = []
    for col in cols:
        if not any(full(v) for v in col): continue
        if out and not any(full(a) and full(b) for a, b in zip(out[-1], col)):
            out[-1] = [a if full(a) else b for a, b in zip(out[-1], col)]
        else:
            out.append(col)
    return [[out[c][r] if full(out[c][r]) else None for c in range(len(out))] for r in range(len(rows))]


def _sheets_pdf(path):
    """جداول من PDF (اللي فيه نص — مش صورة متصورة سكانر). كل صفحة = شيت. لو مفيش جدول مرسوم بخطوط بنقسم السطور بالمسافات."""
    import pdfplumber, re
    pages = []
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            rows = []
            for tb in page.extract_tables() or []:
                tb = [[_clean_ar(" ".join(str(c).split())) if c not in (None, "") else c for c in r] for r in tb]
                rows += _merge_cols(tb); rows.append([])
            if not rows:
                for line in (page.extract_text(layout=True) or "").splitlines():
                    parts = [_clean_ar(p) for p in re.split(r"\s{2,}", line.strip()) if p]
                    if parts: rows.append(parts)
            pages.append(rows)
    texts = [c for rows in pages for r in rows for c in r if isinstance(c, str)]
    if not any(t.strip() for t in texts):
        raise ValueError("الـ PDF ده صورة (سكانر) ومفيهوش نص يتقري — محتاج ملف PDF طالع من برنامج، أو Excel")
    if _visual(texts):
        from bidi.algorithm import get_display
        flip = lambda c: get_display(c) if isinstance(c, str) and _is_ar(c) else c
        pages = [[[flip(c) for c in r] for r in rows] for rows in pages]
    for n, rows in enumerate(pages, 1): yield f"صفحة {n}", rows


# ------------------------------------------------------------------ ملفات Excel متقفلة بباسورد
class EncryptedFile(Exception):
    """الملف متقفل بباسورد فتح"""


def is_encrypted(path) -> bool:
    try:
        import msoffcrypto
        with open(path, "rb") as f:
            if f.read(4) != b"\xd0\xcf\x11\xe0": return False
            f.seek(0)
            return bool(msoffcrypto.OfficeFile(f).is_encrypted())
    except Exception:
        return False


def decrypt_to_temp(path, password) -> str:
    """بيفك الملف لنسخة مؤقتة (بتتمسح بعد الاستيراد) — الباسورد مش بيتحفظ في أي حتة"""
    import msoffcrypto, tempfile
    ext = os.path.splitext(path)[1] or ".xlsx"
    fd, out = tempfile.mkstemp(prefix="vz_imp_", suffix=ext); os.close(fd)
    try:
        with open(path, "rb") as f, open(out, "wb") as o:
            of = msoffcrypto.OfficeFile(f); of.load_key(password=password, verify_password=True); of.decrypt(o)
    except Exception as e:
        try: os.remove(out)
        except OSError: pass
        raise ValueError("باسورد الملف غلط") from e
    return out


def _sniff(path):
    """نوع الملف الحقيقي من أول بايتات (مش من الامتداد بس)"""
    with open(path, "rb") as f: head = f.read(2048)
    if head.lstrip()[:5] == b"%PDF-": return "pdf"
    if head.startswith(b"PK"):
        try:
            with zipfile.ZipFile(path) as z: names = z.namelist()
        except zipfile.BadZipFile: return "text"
        if "content.xml" in names and "mimetype" in names: return "ods"
        if any(n.endswith(".bin") and n.startswith("xl/") for n in names): return "xlsb"
        return "xlsx"
    if head.startswith(b"\xd0\xcf\x11\xe0"): return "xls"
    low = head.lower().lstrip()
    for bom in (b"\xef\xbb\xbf",):
        if low.startswith(bom): low = low[len(bom):]
    if b"urn:schemas-microsoft-com:office:spreadsheet" in head and b"<html" not in low: return "xml2003"
    if b"<table" in low or low.startswith(b"<html") or low.startswith(b"<!doctype") or b"<?xml" in low[:10] and b"html" in low:
        return "html"
    return "text"


READERS = {"xlsx": _sheets_openpyxl, "xls": _sheets_xls, "xlsb": _sheets_xlsb, "ods": _sheets_ods, "text": _sheets_text, "html": _sheets_html, "xml2003": _sheets_xml2003, "pdf": _sheets_pdf}


def sheets(path):
    if is_encrypted(path):
        try:                                   # «للقراءة فقط» بالباسورد الافتراضي بتاع Excel
            tmp = decrypt_to_temp(path, "VelvetSweatshop")
        except ValueError:
            raise EncryptedFile("الملف متقفل بباسورد — اكتب باسورد الملف عشان أفتحه")
        try: return sheets(tmp)
        finally:
            try: os.remove(tmp)
            except OSError: pass
    kind = _sniff(path)
    try:
        return list(READERS[kind](path))
    except ImportError as e:
        raise RuntimeError(f"قراية ملفات «{kind}» محتاجة مكتبة مش متسطبة: {e.name}") from e


# ------------------------------------------------------------------ اختيار الشيت وصف العناوين
def _blank(v):
    return v is None or (isinstance(v, str) and not v.strip())


def _header_index(rows, expected=()):
    """أول صف عناوين: أكتر صف في أول 15 سطر فيه نصوص (ولو فيه أسماء أعمدة متوقعة يبقى هو)"""
    exp = {norm(e) for e in expected}
    best, best_score = None, 0
    for i, r in enumerate(rows[:15]):
        texts = [norm(v) for v in r if isinstance(v, str) and v.strip()]
        if len(texts) < 2 and not (exp and set(texts) & exp): continue
        score = len(texts) + 10 * len(set(texts) & exp)
        if score > best_score: best, best_score = i, score
    if best is None:                                            # ملف بعمود واحد: أول سطر فيه حاجة
        best = next((i for i, r in enumerate(rows) if any(not _blank(v) for v in r)), None)
    return best


def pick_sheet(all_sheets, expected=()):
    """الشيت اللي فيه الداتا: «البيانات» لو موجود، وإلا اللي عناوينه بتطابق أكتر"""
    skip = {norm(x) for x in ("تعليمات", "قوائم", "مثال", "instructions", "lists")}
    cands = [(n, r) for n, r in all_sheets if norm(n) not in skip and any(not _blank(v) for row in r for v in row)]
    if not cands: return None, []
    for n, r in cands:
        if norm(n) == norm("البيانات"): return n, r
    if expected:
        exp = {norm(e) for e in expected}
        def score(item):
            i = _header_index(item[1], expected)
            return 0 if i is None else len({norm(v) for v in item[1][i] if v} & exp)
        best = max(cands, key=score)
        if score(best): return best
    return cands[0]


def read_rows(path, expected=()):
    """بيرجّع صفوف (Row) بأسماء الأعمدة — expected: أسماء أعمدة متوقعة بتساعد في اختيار الشيت وصف العناوين"""
    _, rows = pick_sheet(sheets(path), expected)
    hi = _header_index(rows, expected)
    if hi is None: return []
    hdr = [str(h).strip() if not _blank(h) else "" for h in rows[hi]]
    out = []
    for r in rows[hi + 1:]:
        if all(_blank(v) for v in r): continue
        vals = [v.strip() if isinstance(v, str) else v for v in r]
        out.append(Row({hdr[i]: vals[i] for i in range(min(len(hdr), len(vals))) if hdr[i]}))
    return out


_DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹٫٬", "01234567890123456789.,")


def to_number(v):
    """رقم من أي شكل: 1,250.50 / ١٢٥٠٫٥ / «250 ج.م» / $ 6.5 / (100) سالب"""
    if v is None or v == "": return 0.0
    if isinstance(v, bool): return float(v)
    if isinstance(v, (int, float)): return float(v)
    s = str(v).translate(_DIG).strip()
    neg = s.startswith("(") and s.endswith(")")
    s = re.sub(r"[^\d.,\-]", "", s)
    if s.count(",") and s.count("."): s = s.replace(",", "")
    elif s.count(",") == 1 and len(s.split(",")[1]) != 3: s = s.replace(",", ".")
    else: s = s.replace(",", "")
    try: n = float(s)
    except ValueError: return 0.0
    return -abs(n) if neg else n
