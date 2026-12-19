import os, hashlib

DLL_CANDIDATES = ["eps2003csp11.dll", "eps2003csp1164.dll", "ShuttleCsp11_3003.dll", "eTPKCS11.dll", "ngp11v211.dll"]
DIGESTINFO_SHA256 = bytes.fromhex("3031300d060960864801650304020105000420")

def find_dll(configured=""):
    import struct
    if configured and os.path.exists(configured):
        # برنامج 64-bit مش بيقدر يفتح DLL بتاع 32-bit من SysWOW64 → نستخدم نسخة System32 لو موجودة
        if struct.calcsize("P") == 8 and "syswow64" in configured.lower():
            alt = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", os.path.basename(configured))
            if os.path.exists(alt): return alt
        return configured
    roots = [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), d) for d in ("System32", "SysWOW64")]
    for r in roots:
        for n in DLL_CANDIDATES:
            p = os.path.join(r, n)
            if os.path.exists(p): return p
    raise FileNotFoundError("مش لاقي ملف التوكين (PKCS#11 DLL). دوّر على eps2003csp11.dll في C:\\Windows\\System32 وحطه في الإعدادات.")

class PinError(RuntimeError):
    """الباسورد غلط أو التوكين مقفول"""

class TokenSigner:
    """بيفتح التوكين بالـ PIN ويوقّع. الاستخدام: with TokenSigner(...) as sg: sg.cert_der, sg.sign(data)"""
    def __init__(self, dll_path, pin, thumbprint=""):
        self.dll, self.pin, self.thumb = find_dll(dll_path), pin, (thumbprint or "").replace(" ", "").upper()
    def __enter__(self):
        import PyKCS11
        from PyKCS11 import PyKCS11 as K
        self.K = PyKCS11; self.lib = K.PyKCS11Lib(); self.lib.load(self.dll)
        slots = self.lib.getSlotList(tokenPresent=True)
        if not slots: raise RuntimeError("مفيش توكين متوصّل")
        self.session = self.lib.openSession(slots[0])
        try: self.session.login(self.pin)
        except Exception as e:
            msg = str(e)
            try: self.session.closeSession()
            except Exception: pass
            if "PIN" in msg.upper(): raise PinError(f"باسورد التوكين غلط أو التوكين مقفول ({msg}). متجرّبش تاني قبل ما تتأكد من الباسورد.")
            raise
        P = PyKCS11
        certs = self.session.findObjects([(P.CKA_CLASS, P.CKO_CERTIFICATE)])
        for c in certs:
            val, cid = self.session.getAttributeValue(c, [P.CKA_VALUE, P.CKA_ID])
            der = bytes(val)
            if self.thumb and hashlib.sha1(der).hexdigest().upper() != self.thumb: continue
            keys = self.session.findObjects([(P.CKA_CLASS, P.CKO_PRIVATE_KEY), (P.CKA_ID, tuple(cid))])
            if keys: self.cert_der, self.key = der, keys[0]; return self
        raise RuntimeError("مش لاقي شهادة عليها مفتاح خاص في التوكين")
    def __exit__(self, *a):
        try: self.session.logout(); self.session.closeSession()
        except Exception: pass
    def sign(self, data: bytes) -> bytes:
        P = self.K
        try:
            return bytes(self.session.sign(self.key, data, P.Mechanism(P.CKM_SHA256_RSA_PKCS, None)))
        except Exception:                       # لو التوكين مش بيدعم الهاش جواه: نعمل الهاش هنا
            di = DIGESTINFO_SHA256 + hashlib.sha256(data).digest()
            return bytes(self.session.sign(self.key, di, P.Mechanism(P.CKM_RSA_PKCS, None)))


from contextlib import contextmanager

@contextmanager
def signer_for(s, ask_pin):
    """بيفتح التوكين بالباسورد المحفوظ لو موجود، وإلا بيسأل. لو الباسورد المحفوظ طلع غلط بيمسحه فوراً
    (عشان محاولات الباسورد الغلط ما تتكررش وتقفل التوكين)."""
    saved = s.pin
    pin = saved or ask_pin()
    if not pin: raise RuntimeError("اتلغى — مفيش باسورد")
    try:
        with TokenSigner(s.pkcs11_dll, pin, s.cert_thumbprint) as sg:
            yield sg
    except PinError:
        if saved: s.pin = ""; s.save()
        raise


def check_token(dll_path=""):
    """فحص التوكين من غير باسورد (آمن — مش بيحاول يسجّل دخول فمش ممكن يقفل التوكين). بيرجّع نص بالنتيجة."""
    dll = find_dll(dll_path)
    import PyKCS11
    from PyKCS11 import PyKCS11 as K
    lib = K.PyKCS11Lib(); lib.load(dll)
    slots = lib.getSlotList(tokenPresent=True)
    if not slots: return f"ملف التوكين موجود ({os.path.basename(dll)}) لكن مفيش توكين متوصّل."
    info = lib.getTokenInfo(slots[0])
    return f"التوكين متوصّل ✓  الاسم: {info.label.strip()}  — الشركة المصنّعة: {info.manufacturerID.strip()}  — ({os.path.basename(dll)})"
