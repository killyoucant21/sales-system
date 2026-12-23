# -*- coding: utf-8 -*-
"""دايلوج بسيط للعمليات الجماعية في البرنامج المكتبي (أسعار/نقل/حالة/حد ائتمان…)."""
from PySide6.QtWidgets import (QDialog, QFormLayout, QComboBox, QLineEdit, QDialogButtonBox,
                               QVBoxLayout, QLabel)
from PySide6.QtGui import QDoubleValidator


def ask_bulk(parent, title, fields, hint=""):
    """fields: list of (key, label, kind, options).
    kind: 'text' | 'num' | 'select' (options للـ select فقط).
    بيرجّع dict بالقيم أو None لو اتلغى."""
    d = QDialog(parent)
    d.setWindowTitle(title)
    d.setMinimumWidth(420)
    d.setLayoutDirection(d.layoutDirection())
    lay = QVBoxLayout(d)
    if hint:
        h = QLabel(hint); h.setWordWrap(True); h.setStyleSheet("color:#64748B;font-size:12px")
        lay.addWidget(h)
    form = QFormLayout()
    widgets = {}
    for key, label, kind, options in fields:
        if kind == "select":
            w = QComboBox(); w.addItems(options or [])
        else:
            w = QLineEdit()
            if kind == "num":
                w.setValidator(QDoubleValidator())
        widgets[key] = w
        form.addRow(label, w)
    lay.addLayout(form)
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Ok).setText("تطبيق")
    bb.button(QDialogButtonBox.Cancel).setText("إلغاء")
    lay.addWidget(bb)
    bb.accepted.connect(d.accept); bb.rejected.connect(d.reject)
    if d.exec() != QDialog.Accepted:
        return None
    out = {}
    for key, label, kind, options in fields:
        w = widgets[key]
        out[key] = w.currentText() if kind == "select" else w.text().strip()
    return out
