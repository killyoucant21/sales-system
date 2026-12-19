"""شاشة «GS1»: الأصناف اللي من غير كود (أو اللي عايز تعدله) — تكتبه أو تلصقه أو تختار من الاقتراحات، وتنسخه."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, QLineEdit, QComboBox, QLabel,
                               QHeaderView, QApplication, QCheckBox, QAbstractItemView)
from .. import services as sv
from . import theme
from .icons import icon


class Gs1Dialog(QDialog):
    """rows: [(كود الصنف, الوصف, GS1 الحالي)] — بعد «حفظ»: self.result = {كود: GS1}"""
    def __init__(self, rows, parent=None, title="أكواد GS1", extra_check=None):
        super().__init__(parent); self.setWindowTitle(title); self.resize(1100, 560); self.result = {}
        v = QVBoxLayout(self); v.setContentsMargins(22, 18, 22, 18); v.setSpacing(10)
        v.addWidget(theme.title(title))
        v.addWidget(theme.hint("اكتب أو الصق كود GS1 لكل صنف، أو اختار من «اقتراحات» (أصناف قريبة في الكتالوج). "
                               "العلامة ✓ معناها رقم التحقق سليم. الكود اللي تكتبه بيتحفظ ويتفتكر بعد كده."))
        self.t = QTableWidget(len(rows), 6)
        self.t.setHorizontalHeaderLabels(["كود الصنف", "الصنف", "GS1", "", "اقتراحات", "نسخ"])
        self.t.verticalHeader().setVisible(False); self.t.verticalHeader().setDefaultSectionSize(46); self.t.setSelectionMode(QAbstractItemView.NoSelection)
        self.t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        for i, w in enumerate((140, 0, 190, 34, 300, 70)):
            if w: self.t.setColumnWidth(i, w)
        self.edits = []
        for r, (code, desc, cur) in enumerate(rows):
            self.t.setItem(r, 0, QTableWidgetItem(code)); self.t.setItem(r, 1, QTableWidgetItem(desc or ""))
            for c in (0, 1): self.t.item(r, c).setFlags(Qt.ItemIsEnabled)
            e = QLineEdit(cur or ""); e.setLayoutDirection(Qt.LeftToRight); e.setPlaceholderText("اكتب أو الصق GS1"); self.t.setCellWidget(r, 2, e)
            ok = QLabel(""); ok.setAlignment(Qt.AlignCenter); self.t.setCellWidget(r, 3, ok)
            cb = QComboBox(); cb.addItem("— اختار —", "")
            for k, g, nm in sv.gs1_suggest(code): cb.addItem(f"{g}  ←  {k}  ({nm})", g)
            if cb.count() == 1: cb.setItemText(0, "مفيش اقتراحات")
            cb.currentIndexChanged.connect(lambda _i, cb=cb, e=e: cb.currentData() and e.setText(cb.currentData()))
            self.t.setCellWidget(r, 4, cb)
            cp = theme.btn("نسخ", "", lambda _=False, e=e: QApplication.clipboard().setText(e.text().strip())); self.t.setCellWidget(r, 5, cp)
            e.textChanged.connect(lambda txt, ok=ok: self.mark(ok, txt)); self.mark(ok, e.text())
            self.edits.append((code, e))
        v.addWidget(self.t, 1)
        self.extra = None
        if extra_check: self.extra = QCheckBox(extra_check); self.extra.setChecked(True); v.addWidget(self.extra)
        h = QHBoxLayout()
        h.addWidget(theme.btn("لصق في كل الخانات الفاضية", "", self.paste_empty))
        h.addWidget(theme.btn("نسخ كل الأكواد", "", self.copy_all)); h.addStretch()
        sb = theme.btn("حفظ", "primary", self.save); sb.setIcon(icon("check", "white")); h.addWidget(sb); h.addWidget(theme.btn("إلغاء", "", self.reject))
        v.addLayout(h)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED}"); v.addWidget(self.err)

    def mark(self, lbl, txt):
        t = txt.strip()
        if not t: lbl.setText(""); return
        good = sv.gs1_ok(t); lbl.setText("✓" if good else "✗")
        lbl.setStyleSheet(f"color:{theme.GREEN if good else theme.RED};font-weight:bold;font-size:13pt")

    def paste_empty(self):
        clip = QApplication.clipboard().text().strip()
        if not clip: return
        for _, e in self.edits:
            if not e.text().strip(): e.setText(clip)

    def copy_all(self):
        QApplication.clipboard().setText("\n".join(f"{c}\t{e.text().strip()}" for c, e in self.edits))

    def save(self):
        res = {c: "".join(ch for ch in e.text() if ch.isdigit()) for c, e in self.edits if e.text().strip()}
        bad = [c for c, g in res.items() if not sv.gs1_ok(g)]
        if bad and not theme.ask(self, "الأكواد دي رقم التحقق بتاعها مش سليم:\n" + "، ".join(bad[:10]) + "\n\nتحفظها برضه؟"): return
        self.result = res; self.extra_checked = bool(self.extra and self.extra.isChecked()); self.accept()
