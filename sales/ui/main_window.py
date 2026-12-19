import datetime as dt
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFrame, QLabel, QPushButton, QStackedWidget, QButtonGroup, QGridLayout)
from sqlalchemy import select, func
from .. import db, services as sv, APP_NAME, APP_VERSION
from ..models import Invoice, Customer, Item
from . import theme
from .items_page import ItemsPage
from .customers_page import CustomersPage
from .invoices_page import InvoicesPage
from .admin_pages import WarehousesPage, UsersPage, SettingsPage
from .returns_page import ReturnsPage
from .stock_page import StockPage
from .reports_page import ReportsPage


class Dashboard(QWidget):
    def __init__(self, user):
        super().__init__(); v = QVBoxLayout(self)
        v.addWidget(theme.title(f"أهلاً {user.full_name or user.username}"))
        self.g = QGridLayout(); v.addLayout(self.g); v.addStretch(); self.refresh()

    def card(self, r, c, label, value):
        f = QFrame(); f.setObjectName("card"); l = QVBoxLayout(f)
        a = QLabel(value); a.setStyleSheet("font-size:20pt;font-weight:bold;color:#312e81"); a.setAlignment(Qt.AlignCenter)
        b = QLabel(label); b.setAlignment(Qt.AlignCenter); b.setObjectName("hint"); l.addWidget(a); l.addWidget(b); self.g.addWidget(f, r, c)

    def refresh(self):
        while self.g.count(): self.g.takeAt(0).widget().deleteLater()
        today = dt.date.today(); month = today.replace(day=1)
        with db.session() as s:
            def tot(since):
                return s.scalar(select(func.coalesce(func.sum(Invoice.total), 0)).where(Invoice.date >= since, Invoice.status != "ملغاة", Invoice.kind == "sale")) or 0
            n_today = s.scalar(select(func.count(Invoice.id)).where(Invoice.date == today, Invoice.status != "ملغاة", Invoice.kind == "sale"))
            vals = [("مبيعات النهارده", f"{tot(today):,.2f}"), ("فواتير النهارده", str(n_today)), ("مبيعات الشهر", f"{tot(month):,.2f}"),
                    ("مسودات مفتوحة", str(s.scalar(select(func.count(Invoice.id)).where(Invoice.status == "مسودة")))),
                    ("العملاء", f"{s.scalar(select(func.count(Customer.id))):,}"), ("الأصناف النشطة", f"{s.scalar(select(func.count(Item.id)).where(Item.active == True)):,}")]  # noqa
        for i, (a, b) in enumerate(vals): self.card(i // 3, i % 3, a, b)


class MainWindow(QMainWindow):
    def __init__(self, user):
        super().__init__(); self.user = user; self.setWindowTitle(f"{APP_NAME} {APP_VERSION} — {sv.get_setting('company_name_ar')}"); self.resize(1380, 800)
        root = QWidget(); self.setCentralWidget(root); h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        side = QFrame(); side.setObjectName("side"); side.setFixedWidth(210); sv_ = QVBoxLayout(side); sv_.setContentsMargins(0, 10, 0, 10); sv_.setSpacing(0); h.addWidget(side)
        self.stack = QStackedWidget(); h.addWidget(self.stack, 1)
        pm = QPixmap(db.resource("assets", "logo.png"))
        if not pm.isNull():
            lg = QLabel(); lg.setPixmap(pm.scaledToHeight(90, Qt.SmoothTransformation)); lg.setAlignment(Qt.AlignCenter)
            lg.setStyleSheet("background:white;border-radius:8px;margin:6px 28px 10px 28px;padding:4px"); sv_.addWidget(lg)
        self.group = QButtonGroup(self); self.group.setExclusive(True)
        inv_ok = sv.can(user, "inv_view") or sv.can(user, "inv_edit")
        pages = [("الرئيسية", Dashboard, True), ("فواتير المبيعات", InvoicesPage, inv_ok), ("المرتجعات", ReturnsPage, inv_ok),
                 ("العملاء", CustomersPage, True), ("الأصناف", ItemsPage, True), ("أرصدة المخزون", StockPage, True),
                 ("المخازن", WarehousesPage, True), ("التقارير", ReportsPage, sv.can(user, "reports") or inv_ok),
                 ("المستخدمين", UsersPage, sv.can(user, "users")), ("الإعدادات", SettingsPage, sv.can(user, "settings"))]
        self.pages = {}
        for name, cls, ok in pages:
            if not ok: continue
            w = cls(user); self.stack.addWidget(w)
            b = QPushButton(name); b.setCheckable(True); sv_.addWidget(b); self.group.addButton(b); self.pages[name] = w
            b.clicked.connect(lambda _=False, w=w: self.show_page(w))
        sv_.addStretch(); who = QLabel(f"المستخدم: {user.username}"); who.setAlignment(Qt.AlignCenter); sv_.addWidget(who)
        self.group.buttons()[0].setChecked(True)

    def show_page(self, w):
        self.stack.setCurrentWidget(w)
        if hasattr(w, "refresh"): w.refresh()
        elif hasattr(w, "reload"): w.reload()
