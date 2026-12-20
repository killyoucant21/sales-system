import os, hashlib

DLL_CANDIDATES = ["eps2003csp11.dll", "eps2003csp1164.dll", "eps2003csp11v2.dll", "ShuttleCsp11_3003.dll", "eTPKCS11.dll",
                  "ngp11v211.dll", "SignatureP11.dll", "WDPKCS.dll", "bit4xpki.dll", "asepkcs.dll", "aetpkss1.dll", "cmP11.dll"]
DIGESTINFO_SHA256 = bytes.fromhex("3031300d060960864801650304020105000420")
VENDOR_DIRS = ["EnterSafe", "ePass2003", "Egypt Trust", "MCDR", "Feitian", "SafeNet", "Longmai", "Gemalto", "Watchdata", "Bit4id", "Athena"]


def process_bits() -> int:
    import struct
    return struct.calcsize("P") * 8


def pe_bits(path) -> int:
    """32 أو 64 حسب نوع ملف الـ DLL (من هيدر الـ PE) — 0 لو مش عارف"""
    try:
        with open(path, "rb") as f:
            d = f.read(4096)
        off = int.from_bytes(d[0x3C:0x40], "little")
        if d[:2] != b"MZ" or d[off:off + 4] != b"PE\0\0":
            with open(path, "rb") as f: f.seek(off); hdr = f.read(6)
            if hdr[:4] != b"PE\0\0": return 0
            m = int.from_bytes(hdr[4:6], "little")
        else:
            m = int.from_bytes(d[off + 4:off + 6], "little")
        return {0x14C: 32, 0x8664: 64, 0xAA64: 64}.get(m, 0)
    except Exception:
        return 0


def _system_dirs():
    win = os.environ.get("WINDIR", r"C:\Windows")
    dirs = []
    if process_bits() == 32 and os.path.isdir(os.path.join(win, "Sysnative")):
        dirs.append(os.path.join(win, "Sysnative"))          # System32 الحقيقي (64-bit) من برنامج 32-bit
    dirs += [os.path.join(win, "System32"), os.path.join(win, "SysWOW64")]
    for env in ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"):
        base = os.environ.get(env)
        if not base or not os.path.isdir(base): continue
        for v in VENDOR_DIRS:
            root = os.path.join(base, v)
            if not os.path.isdir(root): continue
            for cur, subs, _ in os.walk(root):
                dirs.append(cur)
                if cur.count(os.sep) - root.count(os.sep) >= 3: subs[:] = []
    return dirs


def all_dlls(configured=""):
    """كل ملفات التوكين اللي على الجهاز: [(المسار, 32/64)] — بلا تكرار"""
    out, seen = [], set()
    def add(p):
        if p and os.path.isfile(p):
            k = os.path.normcase(os.path.realpath(p))
            if k in seen: return
            seen.add(k); out.append((p, pe_bits(p)))
    add(configured)
    names = list(DLL_CANDIDATES)
    if configured: names.insert(0, os.path.basename(configured))
    for d in _system_dirs():
        for n in names: add(os.path.join(d, n))
    return out


class ArchMismatch(RuntimeError):
    """ملف التوكين معمول لنسخة ويندوز تانية (32 / 64) غير البرنامج"""


def resolve_dll(configured=""):
    """بيرجّع (مسار الـ DLL, عدد البتات). بيفضّل الملف اللي على نفس نوع البرنامج (32/64)."""
    found = all_dlls(configured)
    if not found:
        raise FileNotFoundError("مش لاقي ملف التوكين (PKCS#11 DLL) على الجهاز ده.\n"
                                "اتأكد إن برنامج التوكن (ePass2003 / Egypt Trust) متسطّب، وبعدين جرّب تاني.")
    me = process_bits()
    for p, b in found:
        if b == me: return p, b
    for p, b in found:
        if b == 0: return p, me
    return found[0]


def find_dll(configured=""):
    return resolve_dll(configured)[0]


# ------------------------------------------------------------------ مساعد التوقيع للنسخة التانية (32 ↔ 64)
def helper_exe(bits):
    """VeneziaSigner32.exe / VeneziaSigner64.exe جنب البرنامج"""
    import sys
    here = os.path.dirname(sys.executable if getattr(sys, "frozen", False) else os.path.abspath(__file__))
    for d in (here, os.path.dirname(here)):
        p = os.path.join(d, f"VeneziaSigner{bits}.exe")
        if os.path.isfile(p): return p
    return None


class _Remote:
    """بيكلّم مساعد التوقيع (عملية منفصلة بالنسخة المناسبة للتوكن) سطر JSON بسطر"""
    def __init__(self, bits):
        import subprocess
        exe = helper_exe(bits)
        if not exe:
            raise ArchMismatch(f"ملف التوكين على الجهاز ده {bits}-bit والبرنامج {process_bits()}-bit، "
                               f"ومساعد التوقيع VeneziaSigner{bits}.exe مش موجود.\nسطّب آخر نسخة من البرنامج (فيها المساعد) وجرّب تاني.")
        flags = 0x08000000 if os.name == "nt" else 0          # CREATE_NO_WINDOW
        self.p = subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  creationflags=flags, text=True, encoding="utf-8", bufsize=1)

    def call(self, **req):
        import json
        self.p.stdin.write(json.dumps(req) + "\n"); self.p.stdin.flush()
        line = self.p.stdout.readline()
        if not line: raise RuntimeError("مساعد التوقيع قفل فجأة")
        r = json.loads(line)
        if not r.get("ok"):
            if r.get("pin"): raise PinError(r.get("err", "باسورد التوكين غلط"))
            raise RuntimeError(r.get("err", "خطأ في مساعد التوقيع"))
        return r

    def close(self):
        try: self.call(op="close")
        except Exception: pass
        try: self.p.kill()
        except Exception: pass


def _use_remote(bits):
    return bits and bits != process_bits() and not os.environ.get("VENEZIA_SIGNER_LOCAL")


class PinError(RuntimeError):
    """الباسورد غلط أو التوكين مقفول"""

class TokenSigner:
    """بيفتح التوكين بالـ PIN ويوقّع. الاستخدام: with TokenSigner(...) as sg: sg.cert_der, sg.sign(data)"""
    def __init__(self, dll_path, pin, thumbprint=""):
        (self.dll, self.bits), self.pin, self.thumb = resolve_dll(dll_path), pin, (thumbprint or "").replace(" ", "").upper()
        self.remote = None
    def __enter__(self):
        if _use_remote(self.bits):                       # التوكن 32-bit والبرنامج 64-bit (أو العكس) → المساعد
            self.remote = _Remote(self.bits)
            try: self.cert_der = bytes.fromhex(self.remote.call(op="open", dll=self.dll, pin=self.pin, thumb=self.thumb)["cert"])
            except Exception: self.remote.close(); raise
            return self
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
        if self.remote: self.remote.close(); return
        try: self.session.logout(); self.session.closeSession()
        except Exception: pass
    def sign(self, data: bytes) -> bytes:
        if self.remote: return bytes.fromhex(self.remote.call(op="sign", data=data.hex())["sig"])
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
    dll, bits = resolve_dll(dll_path)
    if _use_remote(bits):
        r = _Remote(bits)
        try: return r.call(op="check", dll=dll)["text"] + f"  [توكن {bits}-bit عن طريق المساعد]"
        finally: r.close()
    import PyKCS11
    from PyKCS11 import PyKCS11 as K
    lib = K.PyKCS11Lib(); lib.load(dll)
    slots = lib.getSlotList(tokenPresent=True)
    if not slots: return f"ملف التوكين موجود ({os.path.basename(dll)}) لكن مفيش توكين متوصّل."
    info = lib.getTokenInfo(slots[0])
    return (f"التوكين متوصّل ✓  الاسم: {info.label.strip()}  — الشركة المصنّعة: {info.manufacturerID.strip()}  — "
            f"({os.path.basename(dll)} · {pe_bits(dll) or '?'}-bit)")
