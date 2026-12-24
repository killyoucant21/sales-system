"""نقل/دمج بيانات قاعدة محلية (SQLite) على القاعدة المتصلة حاليًا (SQL Server أو غيره).

الفكرة: الجهاز اللي كان شغّال لوحده بيحفظ في ملف SQLite محلي. لما نركّب السيرفر،
بننقل بياناته على SQL Server — مع دمج ذكي:
  • الجداول المرجعية (أصناف/عملاء/موردين/موظفين/مستخدمين/مخازن/محطات/إعدادات):
    لو السطر موجود بنفس المفتاح الطبيعي (الكود/الاسم/اليوزر) → نعيد استخدامه (مانكررش).
  • الجداول الحركية (فواتير/تصاريح/إذون/حركات...): نضيفها كلها، ونعيد ربط المفاتيح
    الأجنبية على الأرقام الجديدة في السيرفر — فالقديم + الجديد + بتاع الويب يبقوا مع بعض.

آمن: بيشتغل كله داخل Transaction واحدة؛ أي خطأ → مفيش أي حاجة تتكتب (rollback).
"""
import os
from sqlalchemy import create_engine, select, MetaData, and_
from . import db
from .models import Base

# المفتاح الطبيعي اللي بنميّز بيه السطر المكرر في الجداول المرجعية (عشان مانكررش نفس الصنف/العميل)
NATURAL_KEYS = {
    "items": ["code"],
    "users": ["username"],
    "warehouses": ["name"],
    "stations": ["code"],
    "suppliers": ["code"],
    "employees": ["code"],
    "customers": ["name"],
    # settings مفتاحه الأساسي هو key نفسه — بيتعامل معاه خاص (upsert)
}


def inspect_source(source_path):
    """بيرجّع عدد السطور في كل جدول في الملف المحلي — للمعاينة قبل النقل"""
    if not os.path.exists(source_path):
        raise FileNotFoundError("ملف قاعدة البيانات المحلي مش موجود: " + source_path)
    eng = create_engine("sqlite:///" + source_path)
    meta = MetaData(); meta.reflect(bind=eng)
    out = {}
    with eng.connect() as c:
        for t in Base.metadata.sorted_tables:
            if t.name in meta.tables:
                try:
                    out[t.name] = c.execute(select(meta.tables[t.name])).rowcount if False else len(c.execute(select(meta.tables[t.name])).fetchall())
                except Exception:
                    out[t.name] = 0
    eng.dispose()
    return out


def merge_into_current(source_path, progress=None):
    """بينقل/يدمج بيانات SQLite المحلي على القاعدة المتصلة حاليًا. بيرجّع إحصائية لكل جدول.
    progress(table_name, i, total) دالة اختيارية لعرض التقدّم."""
    if db._engine is None:
        raise RuntimeError("مفيش قاعدة بيانات متصلة — افتح الاتصال بالسيرفر الأول.")
    if db._engine.url.get_backend_name() == "sqlite" and db._engine.url.database and os.path.abspath(str(db._engine.url.database)) == os.path.abspath(source_path):
        raise RuntimeError("مصدر البيانات هو نفسه القاعدة المتصلة — اختر ملف محلي مختلف.")
    if not os.path.exists(source_path):
        raise FileNotFoundError("ملف قاعدة البيانات المحلي مش موجود: " + source_path)

    src = create_engine("sqlite:///" + source_path)
    src_meta = MetaData(); src_meta.reflect(bind=src)
    idmap = {}        # اسم الجدول -> {الرقم القديم: الرقم الجديد}
    stats = {}
    tables = [t for t in Base.metadata.sorted_tables]
    try:
        with src.connect() as sc, db._engine.begin() as tc:
            for ti, table in enumerate(tables):
                idmap.setdefault(table.name, {})
                if table.name not in src_meta.tables:
                    stats[table.name] = dict(inserted=0, reused=0, total=0); continue
                src_t = src_meta.tables[table.name]
                src_cols = set(src_t.columns.keys())
                tgt_cols = set(table.columns.keys())
                common = src_cols & tgt_cols                       # نتعامل مع الأعمدة المشتركة بس (لو السكيمة اختلفت)
                pk = list(table.primary_key.columns)[0].name
                # أعمدة المفتاح الأجنبي: (العمود المحلي -> الجدول المرجعي) + مين منها يشير لنفس الجدول
                fkmap = {fk.parent.name: fk.column.table.name for fk in table.foreign_keys}
                self_fks = [col for col, ref in fkmap.items() if ref == table.name]

                rows = [dict(r._mapping) for r in sc.execute(select(src_t).order_by(src_t.c[pk]) if pk in src_cols else select(src_t))]
                inserted = reused = 0
                self_patch = []       # (new_id, {self_col: old_ref}) نصلّحها بعد ما نخلّص الجدول
                nk = NATURAL_KEYS.get(table.name)

                for ri, row in enumerate(rows):
                    row = {k: v for k, v in row.items() if k in common}
                    # 1) إعادة ربط المفاتيح الأجنبية (ماعدا اللي بتشير لنفس الجدول — دي بتتصلّح بعدين)
                    for col, ref in fkmap.items():
                        if col in self_fks or col not in row or row[col] is None:
                            continue
                        row[col] = idmap.get(ref, {}).get(row[col], row[col])

                    # 2) جدول الإعدادات: upsert بالمفتاح key
                    if table.name == "settings":
                        exists = tc.execute(select(table.c.key).where(table.c.key == row.get("key"))).first()
                        if exists: reused += 1
                        else:
                            tc.execute(table.insert().values(**row)); inserted += 1
                        continue

                    old_id = row.get(pk)

                    # 3) دمج المرجعيات بالمفتاح الطبيعي: لو موجود → نعيد استخدام رقمه
                    if nk and all(k in row for k in nk) and all(row.get(k) not in (None, "") for k in nk):
                        cond = and_(*[table.c[k] == row.get(k) for k in nk])
                        ex = tc.execute(select(table.c[pk]).where(cond)).first()
                        if ex:
                            idmap[table.name][old_id] = ex[0]; reused += 1; continue

                    # 4) إضافة سطر جديد — نشيل الـ id عشان السيرفر يدّي رقم جديد
                    ins = {k: v for k, v in row.items() if k != pk}
                    for col in self_fks:        # نأجّل المفتاح الذاتي
                        if col in ins: ins[col] = None
                    res = tc.execute(table.insert().values(**ins))
                    new_id = res.inserted_primary_key[0] if res.inserted_primary_key else None
                    if old_id is not None and new_id is not None:
                        idmap[table.name][old_id] = new_id
                    inserted += 1
                    for col in self_fks:        # نسجّل المرجع الذاتي عشان نصلّحه
                        orig = (rows[ri].get(col))
                        if orig is not None and new_id is not None:
                            self_patch.append((new_id, col, orig))

                # 5) تصليح المراجع الذاتية (زي فاتورة مرتبطة بفاتورة)
                for new_id, col, old_ref in self_patch:
                    mapped = idmap[table.name].get(old_ref)
                    if mapped is not None:
                        tc.execute(table.update().where(table.c[pk] == new_id).values(**{col: mapped}))

                stats[table.name] = dict(inserted=inserted, reused=reused, total=len(rows))
                if progress:
                    try: progress(table.name, ti + 1, len(tables))
                    except Exception: pass
    finally:
        src.dispose()
    return stats


def default_local_db():
    """أشهر مكان للقاعدة المحلية القديمة على الجهاز"""
    return db.db_path()
