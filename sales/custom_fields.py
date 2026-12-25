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
    "item": "الأصناف (دليل الأصناف)",
    "item_price": "تعديل أسعار الأصناف (المحلي)",
    "item_export": "دليل أصناف التصدير",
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


def _norm_def(x) -> dict:
    """يوحّد تعريف الحقل: نص قديم = حقل نصي؛ dict = {label,type,choices}."""
    if isinstance(x, str):
        return {"label": x.strip(), "type": "text", "choices": []}
    if isinstance(x, dict):
        lbl = str(x.get("label", "")).strip()
        typ = x.get("type", "text")
        typ = typ if typ in ("text", "list") else "text"
        ch = x.get("choices", []) or []
        ch = [str(c).strip() for c in ch if str(c).strip()] if isinstance(ch, list) else []
        return {"label": lbl, "type": typ, "choices": ch}
    return {"label": "", "type": "text", "choices": []}


def field_defs(entity: str) -> list:
    """التعريفات الكاملة للحقول: [{label, type, choices}] — بتوافق مع التخزين القديم (قايمة أسماء)."""
    raw = sv.get_setting("cf_" + entity, "")
    if not raw:
        return []
    try:
        v = json.loads(raw)
        if not isinstance(v, list):
            return []
        out = [_norm_def(x) for x in v]
        return [d for d in out if d["label"]]
    except Exception:
        return []


def get_defs(entity: str) -> list:
    """أسماء الحقول الإضافية بس (للتوافق مع الجداول والإدخال)."""
    return [d["label"] for d in field_defs(entity)]


def field_type(entity: str, label: str) -> dict:
    """تعريف حقل واحد بالاسم (أو None)."""
    for d in field_defs(entity):
        if d["label"] == (label or "").strip():
            return d
    return None


def set_field_defs(entity: str, defs: list):
    """يخزّن التعريفات الكاملة (dicts) بعد تنظيفها."""
    clean, seen = [], set()
    for d in defs:
        d = _norm_def(d)
        if d["label"] and d["label"] not in seen:
            clean.append(d); seen.add(d["label"])
    sv.set_settings({"cf_" + entity: json.dumps(clean, ensure_ascii=False)})
    return clean


def set_defs(entity: str, labels: list):
    """للتوافق القديم: يخزّن قايمة أسماء كحقول نصية."""
    return set_field_defs(entity, [{"label": l, "type": "text"} for l in labels])


def add_field(entity: str, label: str, type: str = "text", choices=None):
    defs = field_defs(entity)
    defs.append({"label": label, "type": type, "choices": choices or []})
    return set_field_defs(entity, defs)


def remove_field(entity: str, label: str):
    defs = [d for d in field_defs(entity) if d["label"] != (label or "").strip()]
    return set_field_defs(entity, defs)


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
