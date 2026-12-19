"""تصدير/استيراد إعدادات كل الحسابات في ملف واحد مشفّر بباسورد من اختيارك (AES-256-GCM + PBKDF2).
الملف بيحتوي Client ID / Secret / باسورد التوكين المحفوظ / بيانات المُصدر / أكواد GS1 اللي كتبتها."""
import base64, json, os
from dataclasses import asdict
from .settings import _load_store, _save_store, _from_dict
from . import gs1, auth

MAGIC = "ETACFG1"
ITER = 600_000

def _key(password, salt):
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    from cryptography.hazmat.primitives import hashes
    return PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(password.encode("utf-8"))

def export_settings(path, password):
    if len(password) < 6: raise ValueError("الباسورد لازم يكون 6 حروف على الأقل")
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    active, profs = _load_store()
    data = {"active": active, "gs1": gs1.load_overrides(), "profiles": {}}
    for n, p in profs.items():
        d = {k: v for k, v in asdict(p).items() if k not in ("secret_enc", "pin_enc", "name")}
        d["secret"], d["pin"] = p.secret, p.pin           # بتتفك من حماية الويندوز وتتشفر بباسوردك
        data["profiles"][n] = d
    try: data["users"] = auth.load() or {}
    except ValueError: data["users"] = {}
    salt, nonce = os.urandom(16), os.urandom(12)
    ct = AESGCM(_key(password, salt)).encrypt(nonce, json.dumps(data, ensure_ascii=False).encode("utf-8"), MAGIC.encode())
    b = lambda x: base64.b64encode(x).decode()
    with open(path, "w", encoding="utf-8") as f: json.dump({"format": MAGIC, "iter": ITER, "salt": b(salt), "nonce": b(nonce), "data": b(ct)}, f)
    return len(profs)

def import_settings(path, password):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    try: j = json.load(open(path, encoding="utf-8")); assert j["format"] == MAGIC
    except Exception: raise ValueError("ده مش ملف إعدادات صالح")
    d = lambda k: base64.b64decode(j[k])
    try: raw = AESGCM(_key(password, d("salt"))).decrypt(d("nonce"), d("data"), MAGIC.encode())
    except Exception: raise ValueError("الباسورد غلط أو الملف اتعدّل")
    data = json.loads(raw.decode("utf-8"))
    active, profs = _load_store()
    for n, v in data["profiles"].items():
        v = dict(v); sec, pin = v.pop("secret", ""), v.pop("pin", "")
        new = _from_dict({**v, "name": n}); old = profs.get(n)
        if old is None: p = new; p.secret_enc = ""; p.pin_enc = ""
        else:       # الموجود عندك بيتحدّث بس: أي خانة فاضية في الملف ما بتمسحش اللي عندك
            p = old
            for k, val in v.items():
                if val not in ("", None) and k in p.__dataclass_fields__: setattr(p, k, getattr(new, k))
        if sec: p.secret = sec
        if pin: p.pin = pin
        profs[n] = p
    _save_store(data.get("active") if data.get("active") in profs else active, profs)
    for c, g in data.get("gs1", {}).items(): gs1.save_override(c, g)
    added = auth.merge_in(data.get("users", {}))
    if added: print(f"اتضاف {added} مستخدم")
    return len(data["profiles"])
