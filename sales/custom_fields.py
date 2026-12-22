# -*- coding: utf-8 -*-
"""الحقول الإضافية: المستخدم (الأدمن) يعرّف أعمدة/حقول زيادة لكل كيان،
وتتخزّن قيمها في عمود extra (JSON) على السجل، وتظهر في الإدخال والجداول —
في البرنامج والويب."""
import json
from . import services as sv

# الكيانات اللي بتدعم حقول إضافية
ENTITIES = {
    "customer": "العملاء والوكلاء",
    "permit": "فواتير/تصاريح المبيعات (محلي/نقدي/تصدير)",
    "effect": "مؤثرات الموظفين",
    "item": "الأصناف",
    "supplier": "الموردين",
    "purchase": "المشتريات",
    "expense": "المصروفات (صادر الصندوق)",
    "cashmove": "حركة الصندوق (وارد)",
    "payment": "المقبوضات والشيكات والتحصيل",
    "employee": "بيانات الموظفين",
    "warning": "الإنذارات والجزاءات",
    "certificate": "الشهادات والمستخرجات",
    "custody": "عهد تكنولوجيا المعلومات",
    "clinic": "زيارات العيادة",
    "letter": "مراسلات الموظفين",
    "exit": "إذن خروج وعودة",
}


def get_defs(entity: str) -> list:
    """أسماء الحقول الإضافية المعرّفة للكيان."""
    raw = sv.get_setting("cf_" + entity, "")
    if not raw:
        return []
    try:
        v = json.loads(raw)
        return [str(x) for x in v] if isinstance(v, list) else []
    except Exception:
        return []


def set_defs(entity: str, labels: list):
    clean, seen = [], set()
    for l in labels:
        l = (l or "").strip()
        if l and l not in seen:
            clean.append(l); seen.add(l)
    sv.set_settings({"cf_" + entity: json.dumps(clean, ensure_ascii=False)})
    return clean


def add_field(entity: str, label: str):
    labels = get_defs(entity)
    labels.append(label)
    return set_defs(entity, labels)


def remove_field(entity: str, label: str):
    labels = [l for l in get_defs(entity) if l != (label or "").strip()]
    return set_defs(entity, labels)


def read(obj) -> dict:
    """قيم الحقول الإضافية المخزّنة على سجل."""
    raw = getattr(obj, "extra", None)
    if not raw:
        return {}
    try:
        v = json.loads(raw)
        return v if isinstance(v, dict) else {}
    except Exception:
        return {}


def dump(data: dict) -> str:
    return json.dumps({k: v for k, v in (data or {}).items() if v not in (None, "")}, ensure_ascii=False)
