import os, base64
from decimal import Decimal, ROUND_HALF_UP

def r5(x):
    return Decimal(x).quantize(Decimal("0.00001"), ROUND_HALF_UP)

def rounder(places):
    """دالة تقريب لعدد خانات (2 أو 5)"""
    q = Decimal(1).scaleb(-int(places))
    return lambda x: Decimal(x).quantize(q, ROUND_HALF_UP)

def num(d):
    """نص الرقم بدون أصفار زايدة (نفس النص بيتكتب في الـ JSON وفي التوقيع)"""
    s = format(Decimal(d).normalize(), "f")
    return "0" if s in ("-0", "") else s

def app_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    p = os.path.join(base, "EtaInvoicing"); os.makedirs(p, exist_ok=True); return p

# ---- حماية الـ Secret بـ Windows DPAPI (بتتفك بس على نفس المستخدم/الجهاز) ----
def protect(text):
    data = text.encode("utf-8")
    if os.name != "nt": return "b64:" + base64.b64encode(data).decode()
    import ctypes
    from ctypes import wintypes
    class BLOB(ctypes.Structure): _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data))
    bin_, bout = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(bin_), None, None, None, None, 0, ctypes.byref(bout)): raise OSError("DPAPI")
    out = ctypes.string_at(bout.pbData, bout.cbData); ctypes.windll.kernel32.LocalFree(bout.pbData)
    return "dpapi:" + base64.b64encode(out).decode()

def unprotect(s):
    if not s: return ""
    kind, _, b = s.partition(":"); raw = base64.b64decode(b)
    if kind == "b64": return raw.decode("utf-8")
    import ctypes
    from ctypes import wintypes
    class BLOB(ctypes.Structure): _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(raw, len(raw))
    bin_, bout = BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), BLOB()
    if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(bin_), None, None, None, None, 0, ctypes.byref(bout)): raise OSError("DPAPI")
    out = ctypes.string_at(bout.pbData, bout.cbData); ctypes.windll.kernel32.LocalFree(bout.pbData)
    return out.decode("utf-8")
