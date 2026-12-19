"""صور البرنامج: لوجو كل شركة + صورة المطوّر. بتتحفظ في %APPDATA%\\EtaInvoicing\\images وتفضل بعد التحديث."""
import os, json, hashlib
from .util import app_dir

def _dir():
    p = os.path.join(app_dir(), "images"); os.makedirs(p, exist_ok=True); return p

def _map_file(): return os.path.join(_dir(), "map.json")

def _load():
    try: return json.load(open(_map_file(), encoding="utf-8"))
    except Exception: return {}

def _save(m): json.dump(m, open(_map_file(), "w", encoding="utf-8"), ensure_ascii=False)

def _fit(src, dst, height):
    """بيفتح أي صورة (jpg/png/bmp/gif/webp) وبيصغّرها/يكبّرها لارتفاع ثابت ويحفظها PNG (Tk بيقرا PNG بس)"""
    from PIL import Image
    im = Image.open(src).convert("RGB")
    im = im.resize((max(1, int(im.width * height / im.height)), height), Image.LANCZOS); im.save(dst, "PNG")

def _base(key): return os.path.join(_dir(), hashlib.md5(key.encode("utf-8")).hexdigest()[:10])

def get(key):
    """مسار الصورة المحفوظة للمفتاح (اسم شركة أو '__me__') أو None"""
    p = _load().get(key)
    return p if p and os.path.exists(p) else None

def sized(key, height, default=None):
    """مسار الصورة بارتفاع معين. بتتولّد من النسخة الأصلية (بدقتها) وتتخزن. لو مفيش صورة محفوظة بيرجع default"""
    src = _base(key) + "_src.png"
    if os.path.exists(src):
        dst = f"{_base(key)}_{height}.png"
        if not os.path.exists(dst): _fit(src, dst, height)
        return dst
    return get(key) or default

def set_image(key, src, height=None):
    """بيحفظ نسخة أصلية بدقة عالية (لحد 1000 بكسل) وبيمسح المقاسات القديمة"""
    from PIL import Image
    import glob
    for f in glob.glob(_base(key) + "_*.png"): os.remove(f)
    im = Image.open(src).convert("RGB"); im.thumbnail((1000, 1000), Image.LANCZOS); im.save(_base(key) + "_src.png", "PNG")
    m = _load(); m[key] = _base(key) + "_src.png"; _save(m); return m[key]

def reset(key):
    import glob
    m = _load(); m.pop(key, None); _save(m)
    for f in glob.glob(_base(key) + "*.png"): os.remove(f)

LOGO_H, ME_H, ME_LOGIN_H = 150, 190, 300

def asset(name):
    import sys
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "assets", name)

def my_photo_path(height=ME_H):
    return sized("__me__", height, asset("me_photo_big.png" if height > 220 else "me_photo.png"))
