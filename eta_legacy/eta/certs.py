"""شهادات مصر للتوثيق (Egypt Trust) / ITIDA: فحص وجودها في مخزن شهادات ويندوز (المستخدم الحالي) وتسطيب الناقص أوتوماتيك.
الشهادات الوسيطة بتتسطّب بدون أي سؤال. شهادات الجذر (Root) ويندوز بيطلّع رسالة تأكيد مرة واحدة — دوس 'Yes'."""
import datetime, glob, hashlib, os, sys
from cryptography import x509

def certs_dir():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "certs")

def bundled():
    """[(اسم الملف، DER، 'ROOT'/'CA'، تاريخ الانتهاء، SHA1 hex)]"""
    out = []
    for f in sorted(glob.glob(os.path.join(certs_dir(), "*.cer"))):
        d = open(f, "rb").read()
        c = x509.load_pem_x509_certificate(d) if d.startswith(b"-----") else x509.load_der_x509_certificate(d)
        from cryptography.hazmat.primitives import serialization
        der = c.public_bytes(serialization.Encoding.DER)
        out.append((os.path.basename(f), der, "ROOT" if c.issuer == c.subject else "CA", c.not_valid_after_utc, hashlib.sha1(der).hexdigest().upper()))
    return out

def _store_hashes(store_name):
    """بصمات الشهادات الموجودة فعلاً في مخزن المستخدم الحالي (Windows فقط)"""
    import ctypes
    from ctypes import wintypes
    class CERT_CONTEXT(ctypes.Structure):
        _fields_ = [("dwCertEncodingType", wintypes.DWORD), ("pbCertEncoded", ctypes.POINTER(ctypes.c_ubyte)), ("cbCertEncoded", wintypes.DWORD),
                    ("pCertInfo", ctypes.c_void_p), ("hCertStore", ctypes.c_void_p)]
    cr = ctypes.windll.crypt32
    cr.CertOpenSystemStoreW.restype = ctypes.c_void_p; cr.CertOpenSystemStoreW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    cr.CertEnumCertificatesInStore.restype = ctypes.POINTER(CERT_CONTEXT); cr.CertEnumCertificatesInStore.argtypes = [ctypes.c_void_p, ctypes.POINTER(CERT_CONTEXT)]
    cr.CertCloseStore.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    h = cr.CertOpenSystemStoreW(None, store_name); res = set()
    if not h: return res
    p = cr.CertEnumCertificatesInStore(h, None)
    while p:
        c = p.contents; res.add(hashlib.sha1(bytes(c.pbCertEncoded[:c.cbCertEncoded])).hexdigest().upper())
        p = cr.CertEnumCertificatesInStore(h, p)
    cr.CertCloseStore(h, 0); return res

def _add(store_name, der):
    import ctypes
    from ctypes import wintypes
    cr = ctypes.windll.crypt32
    cr.CertOpenSystemStoreW.restype = ctypes.c_void_p; cr.CertOpenSystemStoreW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    cr.CertAddEncodedCertificateToStore.argtypes = [ctypes.c_void_p, wintypes.DWORD, ctypes.c_char_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
    cr.CertCloseStore.argtypes = [ctypes.c_void_p, wintypes.DWORD]
    h = cr.CertOpenSystemStoreW(None, store_name)
    if not h: return False
    ok = cr.CertAddEncodedCertificateToStore(h, 1, der, len(der), 4, None)      # X509_ASN_ENCODING, REPLACE_EXISTING
    cr.CertCloseStore(h, 0); return bool(ok)

def status():
    """[(اسم الملف، النوع، متسطّبة؟، منتهية؟)] — على غير ويندوز بيرجّع متسطّبة=None"""
    now = datetime.datetime.now(datetime.timezone.utc); out = []
    have = {}
    if sys.platform == "win32":
        have = {"ROOT": _store_hashes("ROOT"), "CA": _store_hashes("CA")}
    for name, der, kind, exp, sha in bundled():
        out.append((name, kind, (sha in have[kind]) if have else None, exp < now))
    return out

def install_missing(log=print):
    """بيسطّب الناقص (غير المنتهي). بيرجّع (عدد اللي اتسطّب، عدد اللي فشل)"""
    if sys.platform != "win32": log("تسطيب الشهادات بيشتغل على ويندوز بس"); return 0, 0
    done = fail = 0
    have = {"ROOT": _store_hashes("ROOT"), "CA": _store_hashes("CA")}
    now = datetime.datetime.now(datetime.timezone.utc)
    for name, der, kind, exp, sha in bundled():
        if exp < now or sha in have[kind]: continue
        if _add(kind, der): done += 1; log(f"اتسطّبت الشهادة: {name}")
        else: fail += 1; log(f"فشل تسطيب الشهادة: {name}")
    return done, fail

def check_and_install(log=print):
    """فحص + تسطيب أوتوماتيك. بيكتب النتيجة في السجل"""
    try:
        st = [x for x in status() if not x[3]]
        if st and st[0][2] is None: log(f"الشهادات: {len(st)} شهادة جوه البرنامج (الفحص بيشتغل على ويندوز)"); return
        missing = [x for x in st if not x[2]]
        if not missing: log(f"الشهادات: كاملة ✓ ({len(st)} شهادة متسطّبة)"); return
        log(f"الشهادات: ناقص {len(missing)} من {len(st)} — بسطّبهم...")
        d, f = install_missing(log)
        log("الشهادات: تمام ✓" if not f else f"الشهادات: اتسطّب {d} وفشل {f} — شغّل البرنامج كمسؤول (Run as administrator) أو وافق على رسالة ويندوز")
    except Exception as e:
        log("فحص الشهادات: " + str(e))
