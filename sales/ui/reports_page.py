"""التقارير: كل تقرير بيتعرض في جدول، ويتصدّر Excel أو يتطبع."""
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QFont, QColor, QBrush
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QComboBox, QDateEdit, QLineEdit, QLabel, QTableWidget,
                               QTableWidgetItem, QAbstractItemView, QHeaderView)
from .. import services as sv
from . import theme, table_tools as tt
from .stock_page import warehouses_combo


class ReportsPage(QWidget):
    def __init__(self, user):
        from . import cycle_widgets as cw
        super().__init__(); v = QVBoxLayout(self); v.addWidget(cw.banner("التقارير", "اختار التقرير والفترة — وتقدر تصدّره Excel أو تطبعه", [], "#334155"))
        bar = QHBoxLayout()
        self.kind = QComboBox(); self.kind.addItems(sv.REPORTS); bar.addWidget(QLabel("التقرير")); bar.addWidget(self.kind)
        today = QDate.currentDate()
        self.d1 = QDateEdit(QDate(today.year(), today.month(), 1)); self.d2 = QDateEdit(today)
        for d in (self.d1, self.d2): d.setCalendarPopup(True); d.setDisplayFormat("yyyy-MM-dd")
        bar.addWidget(QLabel("من")); bar.addWidget(self.d1); bar.addWidget(QLabel("إلى")); bar.addWidget(self.d2)
        self.wh = warehouses_combo(); bar.addWidget(self.wh)
        if sv.single_warehouse(): self.wh.hide()
        self.code = QLineEdit(); self.code.setPlaceholderText("كود الصنف (لحركة صنف) — أو كود/اسم العميل (لكشف الحساب)"); bar.addWidget(self.code, 1)
        bar.addWidget(theme.btn("عرض التقرير", "primary", self.run)); v.addLayout(bar)
        bar2 = QHBoxLayout()
        self.t = QTableWidget(0, 0)
        bar2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, self.kind.currentText())))
        bar2.addWidget(theme.btn("طباعة", "", lambda: tt.print_view(self, self.t, self.kind.currentText(), self.subtitle())))
        bar2.addStretch(); self.info = QLabel(""); self.info.setObjectName("hint"); bar2.addWidget(self.info); v.addLayout(bar2)
        self.t.setAlternatingRowColors(True); self.t.setEditTriggers(QAbstractItemView.NoEditTriggers); self.t.verticalHeader().setVisible(False)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows); v.addWidget(self.t)
        self.kind.currentIndexChanged.connect(self.run)

    def subtitle(self):
        s = f"من {self.d1.date().toString('yyyy-MM-dd')} إلى {self.d2.date().toString('yyyy-MM-dd')}"
        if self.wh.currentData(): s += f" — {self.wh.currentText()}"
        if self.code.text().strip(): s += f" — صنف {self.code.text().strip()}"
        return s

    def run(self, *_):
        try:
            head, rows, tot = sv.report(self.kind.currentText(), self.d1.date().toPython(), self.d2.date().toPython(),
                                        self.wh.currentData(), self.code.text().strip())
        except ValueError as e:
            self.t.setRowCount(0); self.info.setText(str(e)); return
        allrows = rows + ([tot] if tot and rows else [])
        self.t.clear(); self.t.setColumnCount(len(head)); self.t.setHorizontalHeaderLabels(head); self.t.setRowCount(len(allrows))
        bold = QFont(); bold.setBold(True)
        for r, row in enumerate(allrows):
            for c, val in enumerate(row):
                txt = f"{val:,.2f}" if isinstance(val, float) else ("" if val is None else str(val))
                it = QTableWidgetItem(txt)
                if isinstance(val, (int, float)): it.setTextAlignment(Qt.AlignCenter)
                if tot and r == len(allrows) - 1: it.setFont(bold); it.setBackground(QBrush(QColor("#e0e7ff")))
                self.t.setItem(r, c, it)
        self.t.resizeColumnsToContents()
        if len(head) > 1: self.t.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)
        self.info.setText(f"{len(rows):,} صف — {self.subtitle()}")

    def reload(self): self.run()
