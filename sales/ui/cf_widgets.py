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
