# -*- coding: utf-8 -*-
"""شاشات شؤون العاملين (HR) — تبدأ بدليل شؤون الموظفين."""
from __future__ import annotations
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
                               QTableWidgetItem, QFileDialog)
from . import theme
from . import cycle_widgets as cw
from . import table_tools as tt
from .. import hr

COLOR = "#0E7490"   # سماوي غامق لقسم الشؤون الإدارية

ST_LABEL = {"active": "على رأس العمل", "suspended_temp": "موقوف مؤقتًا", "suspended_final": "موقوف نهائي"}
ST_COLOR = {"active": theme.GREEN, "suspended_temp": "#D97706", "suspended_final": "#DC2626"}


class EmployeeDirectoryPage(QWidget):
    TITLE = "دليل شؤون الموظفين"
    SUB = "الدليل المركزي الشامل لجميع العاملين بالشركة (التسكين) — بيانات، تصنيف بالحالة، بحث واستيراد"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner(self.TITLE, self.SUB,
                              [theme.btn("⤓ استيراد التسكين (Excel)", "primary", self.import_file)], color=COLOR))
        self.k = cw.Kpis(4); v.addWidget(self.k)

        b = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("ابحث بالاسم، الكود، الرقم القومي، التليفون أو القسم…")
        self.q.returnPressed.connect(self.reload)
        self.fac = cw.combo(["كل المصانع"], first=None); self.fac.currentIndexChanged.connect(self.reload)
        self.st = cw.combo(["كل الحالات", "على رأس العمل", "موقوف مؤقتًا", "موقوف نهائي"], first=None)
        self.st.currentIndexChanged.connect(self.reload)
        b.addWidget(self.q, 1)
        b.addWidget(QLabel("المصنع")); b.addWidget(self.fac)
        b.addWidget(QLabel("الحالة")); b.addWidget(self.st)
        b.addWidget(theme.btn("🔎 تصفية", "primary", self.reload))
        v.addLayout(b)

        b2 = QHBoxLayout()
        b2.addWidget(theme.btn("⏸ إيقاف مؤقت", "", lambda: self._set("suspended_temp")))
        b2.addWidget(theme.btn("🛑 موقوف نهائي", "", lambda: self._set("suspended_final")))
        b2.addWidget(theme.btn("▶ إعادة للعمل", "green", lambda: self._set("active")))
        b2.addStretch()
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "دليل_الموظفين")))
        v.addLayout(b2)

        self.t = cw.table(["الكود", "اسم الموظف", "المصنع", "القسم / المجموعة", "الوظيفة",
                           "تاريخ التعيين", "الرقم القومي", "الرقم التأميني", "عقد", "الحالة"],
                          (70, 230, 90, 190, 110, 100, 130, 110, 60, 110), multi=False)
        v.addWidget(self.t, 1)
        self._load_factories(); self.reload()

    def _load_factories(self):
        cur = self.fac.currentText()
        self.fac.blockSignals(True)
        self.fac.clear(); self.fac.addItems(["كل المصانع"] + hr.factories())
        i = self.fac.findText(cur)
        if i >= 0: self.fac.setCurrentIndex(i)
        self.fac.blockSignals(False)

    def reload(self, *_):
        st_map = {"على رأس العمل": "active", "موقوف مؤقتًا": "suspended_temp", "موقوف نهائي": "suspended_final"}
        status = st_map.get(self.st.currentText(), "all")
        factory = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        self.rows = hr.directory(status=status, factory=factory, search=self.q.text().strip())
        s = hr.stats()
        self.k.set([("إجمالي الموظفين", s["total"], COLOR), ("على رأس العمل", s["active"], theme.GREEN),
                    ("موقوف مؤقتًا", s["temp"], "#D97706"), ("موقوف نهائي", s["final"], "#DC2626")])
        self.t.setRowCount(0)
        for e in self.rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            vals = [e.code, e.name, e.factory, e.sub_form_emp, e.job,
                    e.hire_date.strftime("%Y-%m-%d") if e.hire_date else "",
                    e.national_id, e.insurance_no, e.contract, ST_LABEL.get(e.status, e.status)]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val)); it.setTextAlignment(Qt.AlignCenter)
                if c == 0: it.setData(Qt.UserRole, e.id)
                if c == 9:
                    it.setForeground(QColor(ST_COLOR.get(e.status, "#334155")))
                self.t.setItem(i, c, it)

    def _sel(self):
        r = self.t.currentRow()
        return self.rows[r] if 0 <= r < len(self.rows) else None

    def _set(self, status):
        e = self._sel()
        if not e:
            theme.info(self, "اختار موظف الأول."); return
        hr.set_status(e.id, status)
        self.reload()

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "اختر ملف التسكين (Excel)", "", "Excel (*.xlsx *.xlsm)")
        if not path:
            return
        try:
            added, updated = hr.import_tasqeen(path)
            self._load_factories()
            self.reload()
            theme.info(self, f"تم الاستيراد بنجاح.\nمضاف: {added}  —  محدَّث: {updated}", "تم")
        except Exception as ex:
            theme.info(self, f"تعذّر الاستيراد:\n{ex}", "خطأ")

    def refresh(self): self.reload()
