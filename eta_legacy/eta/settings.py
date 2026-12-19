import json, os
from dataclasses import dataclass, asdict
from .util import app_dir, protect, unprotect

# بيانات المُصدر الجاهزة (من صفحة Taxpayer Profile لكل منظومة)
REAL_ISSUER = dict(issuer_rin="200315234", issuer_name="شركة سيراميكا فينيسيا", activity_code="2393", issuer_governate="Giza",
                   issuer_city="6 October", issuer_street="قطعة 69 المنطقة الصناعية 4", issuer_building="1")
TEST_ISSUER = dict(issuer_rin="244536392", issuer_name="فاروق مصطفى محمد", activity_code="5510", issuer_governate="Cairo",
                   issuer_city="Azbakeya", issuer_street="9 ش عمادالدين الاريكيه", issuer_building="9")
TEST_CLIENT_ID = "9cea815f-ce62-4285-9296-063c2f92856f"
BLANK_ISSUER = dict(issuer_rin="", issuer_name="", activity_code="", issuer_governate="", issuer_city="", issuer_street="", issuer_building="")
# الحسابات الأربعة الثابتة (الاسم ← البيئة، بيانات المُصدر). اللي بياناته فاضية بتكتبها إنت مرة واحدة وتتحفظ.
N_CV_REAL, N_CV_TEST = "سيراميكا فينيسيا — فعلي", "سيراميكا فينيسيا — تجريبي"
N_FM_REAL, N_FM_TEST = "فاروق مصطفى محمد — فعلي", "فاروق مصطفى محمد — تجريبي"
OLD_NAMES = {"حساب التجريبي": N_FM_TEST, "سيراميكا فينيسيا (فعلي)": N_CV_REAL}


@dataclass
class Settings:
    """إعدادات حساب واحد (شركة). كل حساب بيتحفظ باسمه، والبرنامج بيفتكر آخر حساب اتفتح."""
    name: str = "حساب التجريبي"
    env: str = "preprod"                 # preprod | prod
    client_id: str = ""
    secret_enc: str = ""                 # Client Secret مشفّر بحساب الويندوز
    pin_enc: str = ""                    # باسورد التوكين المحفوظ (اختياري) مشفّر بحساب الويندوز
    products_path: str = ""              # products-with-glns.xlsx
    pdf_dir: str = ""                    # فولدر حفظ ملفات PDF (فاضي = فولدر PDF جنب ملف الفواتير)
    last_xlsx: str = ""                  # آخر ملف فواتير اتفتح
    pkcs11_dll: str = ""                 # فاضي = بحث تلقائي عن ملف التوكين
    cert_thumbprint: str = ""            # فاضي = أول شهادة عليها مفتاح
    date_mode: str = "today"             # today = تاريخ ووقت الإرسال | file = تاريخ الفاتورة من الملف
    sig_profile: str = "F"               # شكل التوقيع الأساسي (F = شكلنا، G = شكل البرنامج القديم)
    sig_fallback: bool = True            # لو المصلحة رفضت التوقيع بيجرّب الشكل التاني لوحده
    unit_type: str = "MTK"               # MTK متر مربع (الصح للبلاط) | M متر طولي
    decimals: int = 5                    # تقريب المبالغ: 5 خانات أو 2
    issuer_rin: str = "200315234"
    issuer_name: str = "شركة سيراميكا فينيسيا"
    activity_code: str = "2393"
    issuer_governate: str = "Giza"
    issuer_city: str = "6 October"
    issuer_street: str = "قطعة 69 المنطقة الصناعية 4"
    issuer_building: str = "1"
    # عنوان افتراضي للعميل المحلي لو مش موجود في الإكسيل
    def_governate: str = "Giza"
    def_city: str = "6 October"
    def_street: str = "Industrial Zone"

    @property
    def secret(self): return unprotect(self.secret_enc)
    @secret.setter
    def secret(self, v): self.secret_enc = protect(v) if v else ""
    @property
    def pin(self): return unprotect(self.pin_enc)
    @pin.setter
    def pin(self, v): self.pin_enc = protect(v) if v else ""
    @property
    def id_url(self): return "https://id.eta.gov.eg" if self.env == "prod" else "https://id.preprod.eta.gov.eg"
    @property
    def api_url(self): return "https://api.invoicing.eta.gov.eg" if self.env == "prod" else "https://api.preprod.invoicing.eta.gov.eg"

    # ---------- التخزين: ملف واحد فيه كل الحسابات ----------
    @classmethod
    def load(cls):
        a, p = _load_store(); return p[a]
    @classmethod
    def get(cls, name):
        a, p = _load_store()
        if name not in p: raise KeyError(f"الحساب '{name}' مش موجود. الحسابات المحفوظة: {', '.join(p)}")
        return p[name]
    @classmethod
    def names(cls): return list(_load_store()[1])
    @classmethod
    def set_active(cls, name):
        a, p = _load_store()
        if name in p: _save_store(name, p)
    @classmethod
    def delete(cls, name):
        a, p = _load_store()
        if len(p) <= 1: raise RuntimeError("لازم يفضل حساب واحد على الأقل")
        p.pop(name, None); _save_store(next(iter(p)) if a == name or a not in p else a, p)
    def save(self):
        a, p = _load_store(); p[self.name] = self; _save_store(self.name, p)


SUF_REAL, SUF_TEST = " — فعلي", " — تجريبي"

def companies():
    """أسماء الشركات (الحساب = شركة + فعلي/تجريبي)"""
    out = []
    for n in Settings.names():
        base = n[:-len(SUF_REAL)] if n.endswith(SUF_REAL) else n[:-len(SUF_TEST)] if n.endswith(SUF_TEST) else n
        if base not in out: out.append(base)
    return out

def profile_of(company, env):
    """حساب الشركة للبيئة (prod/preprod) — لو مش موجود بيتعمل من نسخة التاني"""
    name = company + (SUF_REAL if env == "prod" else SUF_TEST)
    if name in Settings.names(): return Settings.get(name)
    from dataclasses import replace
    other = company + (SUF_TEST if env == "prod" else SUF_REAL)
    src = Settings.get(other) if other in Settings.names() else Settings.load()
    p = replace(src, name=name, env=env, client_id="", secret_enc="", pin_enc="")
    p.save(); return p

def _store_path(): return os.path.join(app_dir(), "profiles_py.json")
def _old_path(): return os.path.join(app_dir(), "settings_py.json")

def _from_dict(d):
    return Settings(**{k: v for k, v in dict(d).items() if k in Settings.__dataclass_fields__})

def _defaults():
    return {
        N_CV_REAL: Settings(name=N_CV_REAL, env="prod", **BLANK_ISSUER),
        N_CV_TEST: Settings(name=N_CV_TEST, env="preprod", **BLANK_ISSUER),
        N_FM_REAL: Settings(name=N_FM_REAL, env="prod", **BLANK_ISSUER),
        N_FM_TEST: Settings(name=N_FM_TEST, env="preprod", client_id=TEST_CLIENT_ID, **TEST_ISSUER),
    }

def _bootstrap():
    """أول تشغيل: بيعمل الـ 4 حسابات، وبيرحّل الإعدادات القديمة (settings_py.json) لحساب فاروق التجريبي لو موجودة"""
    profs = _defaults(); active = N_FM_TEST
    try:
        old = _from_dict(json.load(open(_old_path(), encoding="utf-8")))
        shared = dict(products_path=old.products_path, pkcs11_dll=old.pkcs11_dll, cert_thumbprint=old.cert_thumbprint, sig_profile=old.sig_profile)
        from dataclasses import replace
        for k in profs: profs[k] = replace(profs[k], **shared)
        if old.env != "prod": old.name = N_FM_TEST; profs[N_FM_TEST] = old
    except Exception: pass
    return active, profs

def _load_store():
    try:
        j = json.load(open(_store_path(), encoding="utf-8"))
        profs = {}
        for n, v in j["profiles"].items():
            n2 = OLD_NAMES.get(n, n)
            if n2 in profs: continue
            pr = _from_dict({**v, "name": n2})
            profs[n2] = pr
        if profs:
            for k, d in _defaults().items():           # كمّل أي حساب من الأربعة ناقص
                profs.setdefault(k, d)
            a = OLD_NAMES.get(j.get("active"), j.get("active"))
            return (a if a in profs else next(iter(profs))), profs
    except Exception: pass
    return _bootstrap()

def _save_store(active, profs):
    data = {"active": active, "profiles": {n: {k: v for k, v in asdict(p).items() if k != "name"} for n, p in profs.items()}}
    tmp = _store_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f: json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, _store_path())
