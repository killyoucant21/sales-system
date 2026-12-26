"""إعدادات الاتصال بقاعدة البيانات (SQLite محلي أو SQL Server).

الملف بيتحفظ في %APPDATA%\\VeneziaSales\\connection.json
الباسورد (لو اخترت دخول باسم وباسورد) بيتحفظ مشفّر بـ Windows DPAPI — بيتفك بس على نفس الجهاز ونفس مستخدم الويندوز.
"""
from __future__ import annotations
import os, json, base64
from urllib.parse import quote_plus

DEFAULT = {
    "backend": "",              # "sqlite" أو "mssql" — فاضي = لسه ماتحددش (أول تشغيل)
    "server": "",
    "database": "CeramicaVenezia",
    "auth": "windows",          # "windows" أو "sql"
    "username": "",
    "password_enc": "",
    "encrypt": "trust",         # "trust" (تشفير + ثقة في شهادة السيرفر) / "strict" / "off"
}


def _dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "VeneziaSales" if os.environ.get("APPDATA") else ".venezia_sales")
    os.makedirs(d, exist_ok=True)
    return d


def path():
    return os.path.join(_dir(), "connection.json")


def install_role() -> str:
    """دور الجهاز اللي اتحدد وقت التسطيب: 'server' (سيرفر رئيسي/أدمن) أو 'client' (عميل) أو '' لو مش محدّد.
    بيتقرا من ملف install_role.txt اللي المثبّت بيكتبه جنب البرنامج."""
    import sys
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.dirname(__file__))
    for p in (os.path.join(base, "install_role.txt"), os.path.join(_dir(), "install_role.txt")):
        try:
            with open(p, encoding="utf-8") as f:
                v = f.read().strip().lower()
                if v in ("server", "client"): return v
        except OSError:
            pass
    return ""


def exists() -> bool:
    return os.path.exists(path())


def load() -> dict:
    cfg = dict(DEFAULT)
    try:
        with open(path(), encoding="utf-8") as f:
            cfg.update(json.load(f))
    except FileNotFoundError:
        pass
    return cfg


def save(cfg: dict):
    clean = {k: cfg.get(k, v) for k, v in DEFAULT.items()}
    with open(path(), "w", encoding="utf-8") as f:
        json.dump(clean, f, ensure_ascii=False, indent=2)


# ------------------------------------------------------------------ تشفير الباسورد (DPAPI)
def protect(text: str) -> str:
    if not text: return ""
    data = text.encode("utf-8")
    if os.name != "nt": return "b64:" + base64.b64encode(data).decode()
    import ctypes
    from ctypes import wintypes
    class BLOB(ctypes.Structure): _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    bin_, bout = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(bin_), None, None, None, None, 0, ctypes.byref(bout)):
        raise OSError("DPAPI")
    out = ctypes.string_at(bout.pbData, bout.cbData); ctypes.windll.kernel32.LocalFree(bout.pbData)
    return "dpapi:" + base64.b64encode(out).decode()


def unprotect(s: str) -> str:
    if not s: return ""
    kind, _, b = s.partition(":"); raw = base64.b64decode(b)
    if kind == "b64": return raw.decode("utf-8")
    import ctypes
    from ctypes import wintypes
    class BLOB(ctypes.Structure): _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(raw, len(raw))
    bin_, bout = BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(bin_), None, None, None, None, 0, ctypes.byref(bout)):
        raise OSError("مقدرتش أفك باسورد قاعدة البيانات — اكتبه تاني من شاشة الاتصال")
    out = ctypes.string_at(bout.pbData, bout.cbData); ctypes.windll.kernel32.LocalFree(bout.pbData)
    return out.decode("utf-8")


# ------------------------------------------------------------------ SQL Server
DRIVERS = ("ODBC Driver 18 for SQL Server", "ODBC Driver 17 for SQL Server", "ODBC Driver 13 for SQL Server",
           "SQL Server Native Client 11.0", "SQL Server")


def pick_driver() -> str:
    """أحدث تعريف ODBC متسطّب على الجهاز. «SQL Server» القديم موجود في أي ويندوز كحل أخير."""
    try:
        import pyodbc
        have = set(pyodbc.drivers())
    except Exception:
        have = set()
    for d in DRIVERS:
        if d in have: return d
    return "SQL Server"


def odbc_string(cfg: dict, database: str | None = None) -> str:
    drv = pick_driver()
    parts = [f"DRIVER={{{drv}}}", f"SERVER={cfg['server'].strip()}", f"DATABASE={database or cfg['database'].strip()}"]
    if cfg.get("auth") == "sql":
        parts += [f"UID={cfg['username']}", f"PWD={{{unprotect(cfg.get('password_enc', '')).replace('}', '}}')}}}"]
    else:
        parts.append("Trusted_Connection=yes")
    modern = drv.startswith("ODBC Driver")
    enc = cfg.get("encrypt", "trust")
    if enc == "off":
        parts.append("Encrypt=no")
    else:
        parts.append("Encrypt=yes")
        if enc == "trust": parts.append("TrustServerCertificate=yes")
    if modern: parts.append("APP=VeneziaSales")
    return ";".join(parts) + ";"


def url(cfg: dict, local_sqlite_path: str) -> str:
    if cfg.get("backend") == "mssql":
        return "mssql+pyodbc:///?odbc_connect=" + quote_plus(odbc_string(cfg))
    return f"sqlite:///{local_sqlite_path}"


def describe(cfg: dict, local_sqlite_path: str) -> str:
    if cfg.get("backend") == "mssql":
        how = "دخول ويندوز" if cfg.get("auth") != "sql" else f"المستخدم {cfg.get('username')}"
        return f"SQL Server: {cfg.get('server')} ← {cfg.get('database')} ({how})"
    return f"قاعدة محلية على الجهاز ده: {local_sqlite_path}"


def ensure_database(cfg: dict):
    """لو قاعدة البيانات مش موجودة على السيرفر، بيحاول يعملها (محتاج صلاحية). لو مفيش صلاحية بيرجّع رسالة واضحة."""
    import pyodbc
    name = cfg["database"].strip()
    if not name.replace("_", "").isalnum():
        raise ValueError("اسم قاعدة البيانات لازم يكون حروف إنجليزي وأرقام بس (مثلاً SalesDB)")
    con = pyodbc.connect(odbc_string(cfg, database="master"), autocommit=True, timeout=10)
    try:
        cur = con.cursor()
        if cur.execute("SELECT DB_ID(?)", name).fetchone()[0] is None:
            try:
                cur.execute(f"CREATE DATABASE [{name}] COLLATE Arabic_CI_AS")
            except pyodbc.Error as e:
                raise RuntimeError(f"قاعدة البيانات «{name}» مش موجودة على السيرفر، ومفيش صلاحية إني أعملها.\n"
                                   f"اطلب من قسم IT يعملها (الأوامر في دليل التركيب، قسم ٤-١).\n\n{e}")
    finally:
        con.close()


def test(cfg: dict) -> tuple[bool, str]:
    """اختبار الاتصال. بيرجّع (نجح؟, رسالة بالعربي)"""
    if cfg.get("backend") != "mssql":
        return True, "القاعدة المحلية مش محتاجة اختبار."
    if not cfg.get("server", "").strip():
        return False, "اكتب اسم السيرفر"
    try:
        import pyodbc
    except ImportError:
        return False, "مكتبة الاتصال بـ SQL Server (pyodbc) مش موجودة في البرنامج"
    try:
        ensure_database(cfg)
        con = pyodbc.connect(odbc_string(cfg), timeout=10)
        ver = con.cursor().execute("SELECT CAST(SERVERPROPERTY('ProductVersion') AS nvarchar(40)), DB_NAME()").fetchone()
        con.close()
        return True, f"الاتصال نجح ✓\nإصدار السيرفر: {ver[0]}\nقاعدة البيانات: {ver[1]}\nتعريف الاتصال: {pick_driver()}"
    except Exception as e:
        return False, explain(e)


def explain(e: Exception) -> str:
    m = str(e)
    tips = []
    if "18456" in m: tips.append("اسم المستخدم أو الباسورد غلط، أو الدخول بالباسورد مش مفعّل على السيرفر.")
    if any(c in m for c in ("08001", "53]", "(26)", "(40)", "Named Pipes", "TCP Provider", "not found or not accessible")):
        tips.append("مش قادر يوصل للسيرفر: اتأكد من اسم السيرفر، وإن TCP/IP مفعّل، والبورت 1433 مفتوح في الـ Firewall.")
    if "certificate" in m.lower(): tips.append("مشكلة في شهادة السيرفر: اختار «تشفير مع الثقة في شهادة السيرفر».")
    if "4060" in m: tips.append("قاعدة البيانات مش موجودة أو المستخدم مالوش صلاحية عليها.")
    if "IM002" in m: tips.append("تعريف ODBC مش متسطب. نزّل «ODBC Driver 18 for SQL Server» من موقع مايكروسوفت.")
    return ("\n".join(tips) + "\n\n" if tips else "") + "التفاصيل: " + m
