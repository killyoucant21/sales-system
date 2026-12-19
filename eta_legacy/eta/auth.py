"""مستخدمين وصلاحيات. الملف users.etausers بيتحفظ تلقائي في AppData وبيتنقل جوه ملف التصدير .etacfg.
الباسوردات متخزنة Hash (PBKDF2) ومفيش طريقة تتفك، والملف عليه توقيع (HMAC) يكشف أي تعديل يدوي.
تنبيه: ده بيمنع الاستخدام العادي مش المخترق المتمكن اللي عنده وصول كامل للجهاز."""
import os, sys, json, hmac, hashlib, base64
from .util import app_dir

FILE = "users.etausers"
ITER = 300_000
_MAC_KEY = b"eta-invoicing/users/v1/" + b"MHN-Ceramica"
# كل صلاحية: (المفتاح، الوصف، الافتراضي للمستخدم الجديد). الأدمن عنده كل حاجة دايمًا. المستخدمين نفسهم (إضافة/حذف/صلاحيات) وتعديل العبارة للأدمن بس دايمًا.
# تغيير باسورده بنفسه وفتح الملف وفحص وتطابق متاحين لأي مستخدم دايمًا.
PERMS = (
    ("live", "🚀 الفعلي: رفع فعلي + فحص حالة فعلي + تنزيل PDF فعلي", True),
    ("test", "🧪 التجريبي: تبويب التجريبي + رفع تجريبي + فحص حالة + PDF + معاينة JSON", False),
    ("gs1", "✎ إكمال / تعديل GS1", True),
    ("export", "📤 تصدير الفواتير", True),
    ("notes", "🧾 إشعارات الخصم/الإضافة + 🔎 البحث عن فاتورة قديمة", True),
    ("received", "📥 تنزيل الفواتير المستلمة", True),
    ("token", "🔑 فحص الختم (Token)", False),
    ("newco", "＋ إضافة شركة جديدة", False),
    ("settings", "⚙ إعدادات الحساب (Client ID / Secret / PIN ...)", False),
    ("cfg", "⬇⬆ استيراد وتصدير الإعدادات", False),
    ("brand", "🖼 لوجو الشركة وصورتي", False),
)
DEFAULT_PERMS = tuple(k for k, _, d in PERMS if d)
ALL_PERMS = tuple(k for k, _, _ in PERMS)


def _legacy():
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, FILE)


def _path():
    """الملف بيتحفظ تلقائي في %APPDATA%\\EtaInvoicing (بيفضل بعد أي تحديث/مسح لفولدر البرنامج).
    لو لقى ملف قديم جنب البرنامج بينسخه هناك مرة واحدة."""
    p = os.path.join(app_dir(), FILE); old = _legacy()
    if not os.path.exists(p) and os.path.exists(old):
        try: import shutil; shutil.copyfile(old, p)
        except Exception: pass
    return p


def _hash(pw, salt): return base64.b64encode(hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, ITER)).decode()
def _mac(users): return hmac.new(_MAC_KEY, json.dumps(users, sort_keys=True, ensure_ascii=False).encode("utf-8"), hashlib.sha256).hexdigest()


def load():
    """بيرجع dict المستخدمين، أو None لو الملف مش موجود، أو بيرمي ValueError لو اتعدّل"""
    p = _path()
    if not os.path.exists(p): return None
    d = json.load(open(p, encoding="utf-8"))
    if not hmac.compare_digest(d.get("mac", ""), _mac(d.get("users", {}))): raise ValueError("ملف المستخدمين اتعدّل أو بايظ")
    return d["users"]


def save(users):
    json.dump({"v": 1, "users": users, "mac": _mac(users)}, open(_path(), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def make_user(pw, role="user", perms=None, companies="*"):
    if perms is None: perms = DEFAULT_PERMS
    if len(pw) < 6: raise ValueError("الباسورد لازم يكون 6 حروف على الأقل")
    salt = os.urandom(16)
    return {"salt": base64.b64encode(salt).decode(), "hash": _hash(pw, salt), "role": role, "perms": list(perms), "pv": 2, "companies": companies}


def verify(users, name, pw):
    u = users.get(name)
    if not u: return None
    ok = hmac.compare_digest(u["hash"], _hash(pw, base64.b64decode(u["salt"])))
    return u if ok else None


def set_password(users, name, pw): users[name].update({k: v for k, v in make_user(pw).items() if k in ("salt", "hash")})
def is_admin(u): return u.get("role") == "admin"
def perms_of(u):
    """صلاحيات المستخدم. مستخدم قديم (قبل نظام الصلاحيات التفصيلي) بياخد الافتراضي"""
    if is_admin(u): return set(ALL_PERMS)
    if u.get("pv") != 2: return set(DEFAULT_PERMS)
    return set(u.get("perms", ()))
def can(u, perm): return perm in perms_of(u)
def can_company(u, company): return is_admin(u) or u.get("companies", "*") == "*" or company in u.get("companies", ())
def admins(users): return [n for n, u in users.items() if is_admin(u)]


def merge_in(incoming):
    """دمج مستخدمين جايين من ملف استيراد: الموجود عندنا ما بيتغيرش، والجديد بيتضاف. بيرجع عدد المضاف."""
    try: cur = load()
    except ValueError: cur = None
    cur = cur or {}; n = 0
    for k, v in incoming.items():
        if k not in cur and all(x in v for x in ("salt", "hash", "role")): cur[k] = v; n += 1
    if n: save(cur)
    return n
