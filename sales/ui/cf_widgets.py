"""مساعد مشترك للحقول الإضافية (الأعمدة الزيادة) في نوافذ البرنامج (Qt).
نفس تعريفات الحقول المشتركة مع الويب (sales.custom_fields)."""
from PySide6.QtWidgets import QLineEdit
from .. import custom_fields as cf


def inputs(entity):
    """يرجّع dict: اسم الحقل -> QLineEdit لكل حقل إضافي معرّف للكيان."""
    return {lbl: QLineEdit() for lbl in cf.get_defs(entity)}


def add_to_form(form_layout, widgets):
    """يضيف صفوف الحقول الإضافية لـ QFormLayout."""
    for lbl, w in widgets.items():
        form_layout.addRow(lbl, w)


def add_to_bar(hbox, widgets):
    """يضيف الحقول الإضافية لشريط أفقي (QHBoxLayout) مع placeholder باسم الحقل."""
    for lbl, w in widgets.items():
        w.setPlaceholderText(lbl)
        hbox.addWidget(w)


def load(widgets, obj):
    """يملأ الحقول من سجل موجود."""
    ex = cf.read(obj)
    for lbl, w in widgets.items():
        w.setText(str(ex.get(lbl, "")))


def dump(widgets):
    """يرجّع JSON للحفظ في عمود extra."""
    return cf.dump({lbl: w.text().strip() for lbl, w in widgets.items()})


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
                table.setItem(r, act + j, QTableWidgetItem(str(d.get(lbl, ""))))
    else:
        table.setHorizontalHeaderLabels(hdrs + defs)
        for r, rid in enumerate(ids):
            d = vals_by_id.get(rid, {})
            for j, lbl in enumerate(defs):
                table.setItem(r, base_cols + j, QTableWidgetItem(str(d.get(lbl, ""))))
