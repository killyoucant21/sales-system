"""لوحة المدير — ملخص بالأرقام والرسوم البيانية: المبيعات، صافي الأرباح، توزيع القنوات، الأكثر مبيعًا."""
import datetime as dt
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QScrollArea, QSpinBox
from .. import services as sv
from . import theme, cycle_widgets as cw
from .charts import LineChart, ProfitBars, DonutChart, HBars


def _kpi(title, value, sub, color):
    f, l = theme.card()
    t = QLabel(title); t.setStyleSheet("color:#475569;font-size:10.5pt;background:transparent"); l.addWidget(t)
    v = QLabel(value); v.setStyleSheet(f"font-size:20pt;font-weight:bold;color:{color};background:transparent"); l.addWidget(v)
    s = QLabel(sub); s.setStyleSheet("color:#64748B;background:transparent"); l.addWidget(s)
    return f


class ManagerPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setStyleSheet("background:transparent;border:none"); outer.addWidget(sc)
        body = QWidget(); sc.setWidget(body); v = QVBoxLayout(body); v.setContentsMargins(22, 20, 22, 20); v.setSpacing(16)

        head = QHBoxLayout(); head.addWidget(theme.title("لوحة المدير"))
        head.addWidget(theme.hint("نظرة شاملة على الأداء والأرباح")); head.addStretch()
        head.addWidget(QLabel("السنة")); self.year = QSpinBox(); self.year.setRange(2020, 2100); self.year.setValue(dt.date.today().year)
        self.year.valueChanged.connect(self.reload); head.addWidget(self.year); v.addLayout(head)

        self.kpi = QGridLayout(); self.kpi.setSpacing(14); v.addLayout(self.kpi)

        # صف الرسوم 1: صافي الأرباح + القنوات
        r1 = QHBoxLayout(); r1.setSpacing(16)
        c1, l1 = theme.card(); l1.addWidget(theme.h2("الإيراد وصافي الربح شهريًا")); l1.addWidget(theme.hint("بعد المرتجعات (مبيعات محلية) — بالجنيه"))
        self.profit = ProfitBars(); l1.addWidget(self.profit); r1.addWidget(c1, 2)
        c2, l2 = theme.card(); l2.addWidget(theme.h2("توزيع المبيعات على القنوات")); self.donut = DonutChart(); l2.addWidget(self.donut); r1.addWidget(c2, 1)
        v.addLayout(r1)

        # صف الرسوم 2: اتجاه المبيعات + الأكثر مبيعًا
        r2 = QHBoxLayout(); r2.setSpacing(16)
        c3, l3 = theme.card(); l3.addWidget(theme.h2("اتجاه المبيعات على مدار السنة")); self.line = LineChart(); l3.addWidget(self.line); r2.addWidget(c3, 2)
        c4, l4 = theme.card(); l4.addWidget(theme.h2("الأصناف الأكثر مبيعًا (م²)")); self.hbars = HBars(); l4.addWidget(self.hbars); r2.addWidget(c4, 1)
        v.addLayout(r2)
        self.reload()

    def reload(self, *_):
        y = self.year.value()
        t = sv.profit_totals(y)
        for i in reversed(range(self.kpi.count())):
            wdg = self.kpi.itemAt(i).widget()
            if wdg: wdg.setParent(None)
        cards = [("إجمالي الإيراد", f"{t['revenue']:,.0f}", "مبيعات محلية بعد المرتجعات", theme.PRIMARY),
                 ("إجمالي التكلفة", f"{t['cost']:,.0f}", "تكلفة البضاعة المباعة", "#DC2626"),
                 ("صافي الربح", f"{t['profit']:,.0f}", f"هامش ربح {t['margin']:g}%", theme.GREEN),
                 ("هامش الربح", f"{t['margin']:g}%", "صافي الربح ÷ الإيراد", "#7C3AED")]
        for i, (ti, val, sub, col) in enumerate(cards):
            self.kpi.addWidget(_kpi(ti, val, sub, col), 0, i)

        ps = sv.profit_series(y); self.profit.set_data(ps)
        self.line.set_data([p[0][:3] for p in ps], [("الإيراد", "#1D4ED8", [p[1] for p in ps]),
                                                     ("صافي الربح", "#16A34A", [p[3] for p in ps])])
        self.donut.set_data(sv.channel_breakdown(y))
        self.hbars.set_data([(f"{d[0]} {d[1] or ''}".strip(), d[3]) for d in sv.top_items(6, dt.date(y, 1, 1))])

    def refresh(self): self.reload()
