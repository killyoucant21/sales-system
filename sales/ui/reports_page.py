"""التقارير: كل تقرير بيتعرض في جدول، ويتصدّر Excel أو يتطبع."""
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QFont, QColor, QBrush, QShortcut, QKeySequence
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
        # تاريخ من/إلى بالشكل الجديد + أزرار (السابق/أمس/أول أمس/التالي) زي باقي الصفحات
        self.dr = cw.DateRange(days_back=today.day() - 1, on_change=self.run)
        self.d1 = self.dr.d1; self.d2 = self.dr.d2        # توافق مع باقي الكود
        bar.addWidget(self.dr)
        self.wh = warehouses_combo(); bar.addWidget(self.wh)
        if sv.single_warehouse(): self.wh.hide()
        self.code = QLineEdit(); self.code.setPlaceholderText("كود الصنف (لحركة صنف) — أو كود/اسم العميل (لكشف الحساب)"); bar.addWidget(self.code, 1)
        bar.addWidget(theme.btn("عرض التقرير", "primary", self.run)); v.addLayout(bar)
        bar2 = QHBoxLayout()
        self.t = QTableWidget(0, 0)
        bar2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, self.kind.currentText())))
        bar2.addWidget(theme.btn("طباعة", "", lambda: tt.print_view(self, self.t, self.kind.currentText(), self.subtitle())))
        self.b_chart = theme.btn("📊 رسم بياني", "blue", self.toggle_chart); bar2.addWidget(self.b_chart)
        # اختيار عمود القيمة للرسم
        self.chart_col_lbl = QLabel("عمود الرسم:"); self.chart_col_lbl.setStyleSheet("font-weight:600"); bar2.addWidget(self.chart_col_lbl)
        self.chart_col = QComboBox(); self.chart_col.setMinimumWidth(170)
        self.chart_col.setStyleSheet("QComboBox{border:1px solid #CBD5E1;border-radius:6px;padding:4px 8px;background:white}")
        self.chart_col.currentIndexChanged.connect(self._draw_chart); bar2.addWidget(self.chart_col)
        bar2.addStretch(); self.info = QLabel(""); self.info.setObjectName("hint"); bar2.addWidget(self.info); v.addLayout(bar2)
        self.t.setAlternatingRowColors(True); self.t.setEditTriggers(QAbstractItemView.NoEditTriggers); self.t.verticalHeader().setVisible(False)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows); v.addWidget(self.t, 1)
        self.chart = cw.BarChart(); self.chart.hide(); v.addWidget(self.chart)
        self._last_head = []; self._last_rows = []
        self.chart_col.hide(); self.chart_col_lbl.hide()
        self.kind.currentIndexChanged.connect(self.run)
        # F2 = تركيز خانة البحث (كود الصنف / العميل) وتحديد النص
        self.code.returnPressed.connect(self.run)
        sc = QShortcut(QKeySequence(Qt.Key_F2), self); sc.activated.connect(lambda: (self.code.setFocus(), self.code.selectAll()))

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
        self._last_head = head; self._last_rows = rows      # للرسم البياني (من غير صف الإجمالي)
        self._fill_chart_cols(head, rows)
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

    def _numeric_cols(self, head, rows):
        """الأعمدة اللي قيمها أرقام (تصلح للرسم)."""
        out = []
        for c in range(len(head)):
            if any(isinstance(r[c], (int, float)) for r in rows if c < len(r)): out.append(c)
        return out

    def _fill_chart_cols(self, head, rows):
        self.chart_col.blockSignals(True); self.chart_col.clear()
        for c in self._numeric_cols(head, rows): self.chart_col.addItem(head[c], c)
        self.chart_col.blockSignals(False)
        if self.chart.isVisible(): self._draw_chart()

    def toggle_chart(self):
        show = not self.chart.isVisible()
        if show and not self._last_rows:        # مفيش بيانات لسه → شغّل التقرير الأول عشان الرسم ميطلعش فاضي
            self.run()
        self.chart.setVisible(show); self.chart_col.setVisible(show); self.chart_col_lbl.setVisible(show)
        self.b_chart.setText("📊 إخفاء الرسم" if show else "📊 رسم بياني")
        if show: self._draw_chart()

    def _draw_chart(self, *_):
        if not self.chart.isVisible(): return
        head, rows = self._last_head, self._last_rows
        if not rows or self.chart_col.count() == 0:
            self.chart.set_data([], [], ""); return
        vcol = self.chart_col.currentData()
        if vcol is None: return
        lcol = next((c for c in range(len(head)) if c != vcol), 0)   # عمود العنوان = أول عمود مش رقمي غالباً
        rows2 = rows[:30]                                            # أول 30 عشان الرسم يفضل مقروء
        labels = [str(r[lcol]) if lcol < len(r) else "" for r in rows2]
        vals = [r[vcol] if vcol < len(r) and isinstance(r[vcol], (int, float)) else 0 for r in rows2]
        self.chart.set_data(labels, vals, f"{self.kind.currentText()} — {head[vcol]}")

    def reload(self): self.run()
