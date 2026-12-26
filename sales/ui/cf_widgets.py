"""مساعد مشترك للحقول الإضافية (الأعمدة الزيادة) في نوافذ البرنامج (Qt).
نفس تعريفات الحقول المشتركة مع الويب (sales.custom_fields)."""
from PySide6.QtWidgets import QLineEdit, QComboBox
from PySide6.QtCore import Qt
from .. import custom_fields as cf


class _CF(dict):
    """dict للحقول (label -> widget) بيحمل معاه اسم الشاشة/الكيان (entity) عشان القيم تتخزّن منفصلة لكل شاشة."""
    entity = ""


def inputs(entity):
    """يرجّع dict: اسم الحقل -> widget (QLineEdit للنص، QComboBox لقايمة الاختيار)."""
    out = _CF(); out.entity = entity
    for d in cf.field_defs(entity):
        if d["type"] == "list":
            c = QComboBox(); c.addItem("")                     # اختيار فاضي ممكن
            for ch in d["choices"]: c.addItem(ch)
            c.setMaxVisibleItems(16)
            # شريط تمرير واضح جنب القايمة (زي الإكسل)
            from .cycle_widgets import _COMBO_POPUP_QSS
            c.setStyleSheet((c.styleSheet() or "") + _COMBO_POPUP_QSS)
            c.view().setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            out[d["label"]] = c
        else:
            out[d["label"]] = QLineEdit()
    return out


def _val(w):
    return w.currentText().strip() if isinstance(w, QComboBox) else w.text().strip()


def _set(w, v):
    if isinstance(w, QComboBox):
        i = w.findText(str(v))
        if i < 0 and v: w.addItem(str(v)); i = w.count() - 1
        w.setCurrentIndex(max(i, 0))
    else:
        w.setText(str(v))


def add_to_form(form_layout, widgets):
    """يضيف صفوف الحقول الإضافية لـ QFormLayout."""
    for lbl, w in widgets.items():
        form_layout.addRow(lbl, w)


def add_to_bar(hbox, widgets):
    """يضيف الحقول الإضافية لشريط أفقي (QHBoxLayout) مع placeholder باسم الحقل."""
    for lbl, w in widgets.items():
        if isinstance(w, QLineEdit): w.setPlaceholderText(lbl)
        hbox.addWidget(w)


def load(widgets, obj):
    """يملأ الحقول من سجل موجود — بيقرا القيمة المنفصلة لكل شاشة (entity:label)، ولو مش موجودة يقرا القديمة المسطّحة."""
    ent = getattr(widgets, "entity", "")
    ex = cf.read(obj)
    for lbl, w in widgets.items():
        _set(w, ex.get(f"{ent}:{lbl}" if ent else lbl, ex.get(lbl, "")))


def save(obj, widgets):
    """يحفظ قيم هذه الشاشة في extra بدون ما يمسح حقول الشاشات التانية لنفس السجل (merge namespaced)."""
    ent = getattr(widgets, "entity", "")
    ex = cf.read(obj)
    for lbl, w in widgets.items():
        key = f"{ent}:{lbl}" if ent else lbl
        v = _val(w)
        if v: ex[key] = v
        else: ex.pop(key, None)
    obj.extra = cf.dump(ex)
    return obj.extra


def dump(widgets):
    """يرجّع JSON للحفظ في عمود extra (منفصل لكل شاشة). للتوافق — يفضّل استخدام save() اللي بيعمل merge."""
    ent = getattr(widgets, "entity", "")
    return cf.dump({(f"{ent}:{lbl}" if ent else lbl): _val(w) for lbl, w in widgets.items()})


def fill_grid(table, entity, model, ids, base_cols, has_actions=False):
    """يمدّد QTableWidget بأعمدة الحقول الإضافية ويملأها.
    ids: قائمة أكواد السجلات بترتيب صفوف الجدول (None للصف اللي ملوش سجل).
    base_cols: عدد الأعمدة الأصلية.
    has_actions: لو True، آخر عمود في base_cols هو عمود الإجراءات، والأعمدة الإضافية بتتحط قبله."""
    from PySide6.QtWidgets import QTableWidgetItem
    from .. import db as _db
    defs = cf.get_defs(entity)
    if not defs:
        return
    n = len(defs)
    # عناوين الأعمدة الأصلية
    hdrs = []
    for i in range(base_cols):
        it = table.horizontalHeaderItem(i)
        hdrs.append(it.text() if it else "")
    total = base_cols + n
    table.setColumnCount(total)
    # قيم الحقول لكل سجل
    valid = [i for i in ids if i is not None]
    vals_by_id = {}
    if valid:
        with _db.session() as s:
            for o in s.query(model).filter(model.id.in_(valid)).all():
                vals_by_id[o.id] = cf.read(o)
    if has_actions:
        # عمود الإجراءات هو آخر عمود أصلي (base_cols-1) — نقله لآخر الجدول والأعمدة الإضافية قبله
        act = base_cols - 1
        new_act = total - 1
        # العناوين: data | defs | إجراءات
        table.setHorizontalHeaderLabels(hdrs[:act] + defs + [hdrs[act]])
        for r, rid in enumerate(ids):
            w = table.cellWidget(r, act)
            if w is not None:
                table.setCellWidget(r, new_act, w)   # بينقل الـwidget (reparent)
            d = vals_by_id.get(rid, {})
            for j, lbl in enumerate(defs):
                table.setItem(r, act + j, QTableWidgetItem(str(d.get(f"{entity}:{lbl}", d.get(lbl, "")))))
    else:
        table.setHorizontalHeaderLabels(hdrs + defs)
        for r, rid in enumerate(ids):
            d = vals_by_id.get(rid, {})
            for j, lbl in enumerate(defs):
                table.setItem(r, base_cols + j, QTableWidgetItem(str(d.get(f"{entity}:{lbl}", d.get(lbl, "")))))


# ===================================================================== إضافة عمود سريع من أي شاشة
ENTITY_LABELS = cf.ENTITIES


def quick_add_column(entity, parent=None):
    """نافذة سريعة لإضافة حقل إضافي (عمود) للشاشة الحالية. بترجّع True لو اتضاف."""
    from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QComboBox, QLabel)
    from . import theme
    d = QDialog(parent); d.setWindowTitle("➕ عمود / حقل إضافي"); d.setLayoutDirection(Qt.RightToLeft); d.setMinimumWidth(440)
    v = QVBoxLayout(d); v.addWidget(theme.h2("إضافة عمود إضافي"))
    v.addWidget(theme.hint(f"الحقل ده هيتضاف لشاشة: {ENTITY_LABELS.get(entity, entity)}"))
    f = QFormLayout()
    name = QLineEdit(); name.setPlaceholderText("اسم العمود (مثلاً: ملاحظة، رقم العقد…)"); f.addRow("اسم العمود", name)
    typ = QComboBox(); typ.addItem("نص حر", "text"); typ.addItem("قائمة اختيار", "list"); f.addRow("النوع", typ)
    choices = QLineEdit(); choices.setPlaceholderText("اختيارات القائمة مفصولة بفاصلة (لو النوع قائمة)"); f.addRow("الاختيارات", choices)
    choices.setEnabled(False); typ.currentIndexChanged.connect(lambda i: choices.setEnabled(typ.currentData() == "list"))
    v.addLayout(f)
    err = QLabel(""); err.setStyleSheet(f"color:{theme.RED}"); v.addWidget(err)
    # عرض الأعمدة الحالية
    cur = [dd["label"] for dd in cf.field_defs(entity)]
    if cur: v.addWidget(theme.hint("الأعمدة الحالية: " + "، ".join(cur)))
    h = QHBoxLayout(); h.addStretch()
    res = {"ok": False}
    def save():
        lbl = name.text().strip()
        if not lbl: err.setText("اكتب اسم العمود"); return
        ch = [c.strip() for c in choices.text().split(",") if c.strip()] if typ.currentData() == "list" else None
        try:
            cf.add_field(entity, lbl, typ.currentData(), ch)
        except Exception as e:
            err.setText(str(e)[:80]); return
        res["ok"] = True; d.accept()
    h.addWidget(theme.btn("حفظ العمود", "primary", save)); h.addWidget(theme.btn("إلغاء", "", d.reject)); v.addLayout(h)
    d.exec()
    return res["ok"]
