"""عبارة الترحيب: سطر ثابت + سطر تاني بيتغيّر من الأدمن (بيتحفظ في AppData)"""
import os, json
from .util import app_dir

LINE1 = "الحمد لله رب العالمين وهذا من فضل ربي"
DEFAULT2 = "هنفضل ابطالها لحد ما نبطلها"   # مؤقتة: بتتغير من زرار "العبارة"

def _f(): return os.path.join(app_dir(), "greeting.json")

def line2():
    try: return json.load(open(_f(), encoding="utf-8")).get("line2", "")
    except Exception: return DEFAULT2

def set_line2(text):
    json.dump({"line2": text.strip()}, open(_f(), "w", encoding="utf-8"), ensure_ascii=False)

def text(sep="   —   "):
    return LINE1 + (sep + line2() if line2() else "")
