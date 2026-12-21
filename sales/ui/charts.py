"""رسوم بيانية خفيفة بـ QPainter — من غير أي مكتبة خارجية (تشتغل أوفلاين على جهاز العميل)."""
import math
from PySide6.QtCore import Qt, QRectF, QPointF
from PySide6.QtGui import QPainter, QColor, QFont, QPen, QBrush, QPainterPath, QLinearGradient
from PySide6.QtWidgets import QWidget
from . import theme

PALETTE = ["#1D4ED8", "#0E7490", "#16A34A", "#D97706", "#DC2626", "#7C3AED", "#DB2777", "#0F766E"]


def _fmt(v):
    v = float(v)
    if abs(v) >= 1_000_000: return f"{v/1_000_000:.1f}م"
    if abs(v) >= 1_000: return f"{v/1_000:.0f}ألف"
    return f"{v:,.0f}"


class LineChart(QWidget):
    """خط/خطين على محور شهور — مثلاً الإيراد مقابل صافي الربح."""
    def __init__(self, h=260):
        super().__init__(); self.series = []; self.labels = []; self.setMinimumHeight(h); self.setStyleSheet("background:transparent")

    def set_data(self, labels, series):
        """labels: [str], series: [(اسم, لون, [قيم])]"""
        self.labels = labels; self.series = series; self.update()

    def paintEvent(self, _):
        if not self.series: return
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height(); L, R, T, B = 48, 12, 28, 40
        x0, x1, y0, y1 = L, w - R, T, h - B
        allv = [v for _, _, vals in self.series for v in vals] or [0]
        mx = max(allv + [1]); mn = min(allv + [0]); rng = (mx - mn) or 1
        n = len(self.labels)
        def X(i): return x1 - (x1 - x0) * (i / max(1, n - 1))      # يمين → شمال
        def Y(v): return y1 - (y1 - y0) * ((v - mn) / rng)
        p.setPen(QPen(QColor(theme.BORDER), 1))
        for g in range(5):
            yy = y0 + (y1 - y0) * g / 4; p.setPen(QPen(QColor("#EEF2F7"), 1)); p.drawLine(int(x0), int(yy), int(x1), int(yy))
            p.setPen(QColor(theme.MUTED)); f = QFont(); f.setPointSizeF(7.5); p.setFont(f)
            p.drawText(QRectF(0, yy - 8, L - 6, 16), Qt.AlignRight | Qt.AlignVCenter, _fmt(mx - rng * g / 4))
        f = QFont(); f.setPointSizeF(7.5); p.setFont(f); p.setPen(QColor(theme.MUTED))
        for i, lb in enumerate(self.labels):
            if n <= 12 or i % 3 == 0: p.drawText(QRectF(X(i) - 24, y1 + 4, 48, 18), Qt.AlignCenter, lb)
        for name, col, vals in self.series:
            c = QColor(col); path = QPainterPath()
            for i, v in enumerate(vals):
                pt = QPointF(X(i), Y(v))
                path.moveTo(pt) if i == 0 else path.lineTo(pt)
            p.setPen(QPen(c, 2.4)); p.setBrush(Qt.NoBrush); p.drawPath(path)
            p.setBrush(c); p.setPen(Qt.NoPen)
            for i, v in enumerate(vals): p.drawEllipse(QPointF(X(i), Y(v)), 2.6, 2.6)
        # ليجند
        lx = x0 + 6; f.setPointSizeF(8); p.setFont(f)
        for name, col, _v in self.series:
            p.setBrush(QColor(col)); p.setPen(Qt.NoPen); p.drawRoundedRect(QRectF(lx, 6, 12, 12), 3, 3)
            p.setPen(QColor("#334155")); tw = p.fontMetrics().horizontalAdvance(name)
            p.drawText(QRectF(lx + 16, 4, tw + 8, 16), Qt.AlignVCenter, name); lx += tw + 36
        p.end()


class ProfitBars(QWidget):
    """أعمدة الإيراد + صافي الربح جنب بعض لكل شهر."""
    def __init__(self, h=260):
        super().__init__(); self.rows = []; self.setMinimumHeight(h); self.setStyleSheet("background:transparent")

    def set_data(self, rows):
        """rows: [(شهر, إيراد, تكلفة, ربح)]"""
        self.rows = rows; self.update()

    def paintEvent(self, _):
        if not self.rows: return
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height(); L, T, B = 20, 24, 36
        bottom = h - B; top = T; n = len(self.rows)
        mx = max([r[1] for r in self.rows] + [r[3] for r in self.rows] + [1])
        gap = 14; group = (w - gap * (n + 1)) / n; bw = min(group / 2 - 2, 16)
        p.setPen(QPen(QColor(theme.BORDER), 1)); p.drawLine(0, bottom, w, bottom)
        f = QFont(); f.setPointSizeF(7.5); p.setFont(f)
        for i, (lb, rev, cost, prof) in enumerate(self.rows):
            gx = w - gap - (i + 1) * (group + gap)
            for j, (v, col) in enumerate([(rev, "#1D4ED8"), (prof, "#16A34A")]):
                bh = max(0.0, v) / mx * (bottom - top)
                x = gx + j * (bw + 2)
                p.setPen(Qt.NoPen); p.setBrush(QColor(col)); p.drawRoundedRect(QRectF(x, bottom - bh, bw, bh), 3, 3)
            p.setPen(QColor(theme.MUTED)); p.drawText(QRectF(gx - 10, bottom + 3, group + 20, 16), Qt.AlignCenter, lb[:3])
        # ليجند
        lx = 10
        for name, col in [("الإيراد", "#1D4ED8"), ("صافي الربح", "#16A34A")]:
            p.setBrush(QColor(col)); p.setPen(Qt.NoPen); p.drawRoundedRect(QRectF(lx, 4, 12, 12), 3, 3)
            p.setPen(QColor("#334155")); tw = p.fontMetrics().horizontalAdvance(name)
            p.drawText(QRectF(lx + 16, 2, tw + 8, 16), Qt.AlignVCenter, name); lx += tw + 34
        p.end()


class DonutChart(QWidget):
    """دائري مجوّف لتوزيع القنوات/التصنيفات."""
    def __init__(self, h=240):
        super().__init__(); self.data = []; self.setMinimumHeight(h); self.setStyleSheet("background:transparent")

    def set_data(self, data):
        """data: [(اسم, قيمة)]"""
        self.data = [(k, abs(v)) for k, v in data if abs(v) > 0]; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height(); total = sum(v for _, v in self.data)
        cx, cy = w * 0.32, h / 2; R = min(w * 0.3, h * 0.4); r = R * 0.58
        if total <= 0:
            p.setPen(QColor(theme.MUTED)); p.drawText(self.rect(), Qt.AlignCenter, "لا توجد بيانات"); p.end(); return
        start = 90 * 16; rect = QRectF(cx - R, cy - R, 2 * R, 2 * R)
        for i, (name, v) in enumerate(self.data):
            span = -int(v / total * 360 * 16)
            p.setBrush(QColor(PALETTE[i % len(PALETTE)])); p.setPen(QPen(QColor("white"), 2))
            p.drawPie(rect, start, span); start += span
        p.setBrush(QColor("white")); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(cx, cy), r, r)
        p.setPen(QColor("#0F172A")); f = QFont(); f.setBold(True); f.setPointSizeF(11); p.setFont(f)
        p.drawText(QRectF(cx - r, cy - 16, 2 * r, 20), Qt.AlignCenter, _fmt(total))
        f.setBold(False); f.setPointSizeF(7.5); p.setFont(f); p.setPen(QColor(theme.MUTED))
        p.drawText(QRectF(cx - r, cy + 4, 2 * r, 16), Qt.AlignCenter, "الإجمالي")
        # ليجند يمين
        f.setPointSizeF(8.5); p.setFont(f); ly = cy - len(self.data) * 13
        lx = w * 0.62
        for i, (name, v) in enumerate(self.data):
            p.setBrush(QColor(PALETTE[i % len(PALETTE)])); p.setPen(Qt.NoPen); p.drawRoundedRect(QRectF(lx, ly, 12, 12), 3, 3)
            pct = v / total * 100; p.setPen(QColor("#334155"))
            p.drawText(QRectF(lx + 16, ly - 3, w - lx - 16, 18), Qt.AlignVCenter, f"{name}  ({pct:.0f}%)")
            ly += 26
        p.end()


class HBars(QWidget):
    """أعمدة أفقية — الأصناف الأكثر مبيعًا مثلاً."""
    def __init__(self, h=240):
        super().__init__(); self.rows = []; self.setMinimumHeight(h); self.setStyleSheet("background:transparent")

    def set_data(self, rows):
        """rows: [(اسم, قيمة)]"""
        self.rows = rows; self.update()

    def paintEvent(self, _):
        if not self.rows: return
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height(); n = len(self.rows)
        mx = max([abs(v) for _, v in self.rows] + [1]); pad = 8
        bh = (h - pad * (n + 1)) / n; lblw = w * 0.42
        f = QFont(); f.setPointSizeF(8.5); p.setFont(f)
        for i, (name, v) in enumerate(self.rows):
            y = pad + i * (bh + pad)
            bw = abs(v) / mx * (w - lblw - 60)
            p.setPen(QColor("#334155")); p.drawText(QRectF(w - lblw, y, lblw - 6, bh), Qt.AlignRight | Qt.AlignVCenter, name)
            p.setPen(Qt.NoPen); grad = QLinearGradient(w - lblw - bw, 0, w - lblw, 0)
            grad.setColorAt(0, QColor("#60A5FA")); grad.setColorAt(1, QColor(PALETTE[i % len(PALETTE)]))
            p.setBrush(QBrush(grad)); p.drawRoundedRect(QRectF(w - lblw - 8 - bw, y + bh * 0.15, bw, bh * 0.7), 4, 4)
            p.setPen(QColor(theme.MUTED)); p.drawText(QRectF(0, y, w - lblw - bw - 14, bh), Qt.AlignRight | Qt.AlignVCenter, _fmt(v))
        p.end()
