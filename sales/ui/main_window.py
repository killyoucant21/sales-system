"""الشاشة الرئيسية: قائمة جانبية كحلي + لوحة التحكم (نفس تصميم نسخة الويب)."""
import datetime as dt
from PySide6.QtCore import Qt, QRectF, QSize, QTimer, Signal
from PySide6.QtGui import QPixmap, QPainter, QColor, QFont, QPen, QShortcut, QKeySequence
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QFrame, QLabel, QPushButton, QStackedWidget,
                               QButtonGroup, QGridLayout, QLineEdit, QTableWidget, QTableWidgetItem, QAbstractItemView,
                               QHeaderView, QProgressBar, QScrollArea, QSizePolicy, QFileDialog, QMenu, QWidgetAction, QLayout)
from .. import db, services as sv, APP_NAME, APP_VERSION
from . import theme, table_tools as tt
from .icons import icon, pixmap
from .items_page import ItemsPage, ItemsGs1Page, ExportItemsPage
from .customers_page import CustomersPage
from .invoices_page import InvoicesPage, InvoiceEditor
from .collections_page import CollectionsPage
from .finance_pages import (ChecksPage, ExpensesPage, CashboxPage, CashInPage, CashOutPage, BankReceiptsPage,
                            CreditCashPage, CustomerStatementPage, CustomerWithdrawalsPage, PurchasesJournalPage, AccountTreePage,
                            ItemCostProfitPage, BankDepositsPage)
from .manager_page import ManagerPage
from .chat_page import ChatPage
from .profile_page import ProfilePage
from .purchases_pages import (SuppliersRegisterPage, SuppliersAccountsPage, RawPurchasesPage, SparePurchasesPage,
                              OilPurchasesPage, PackPurchasesPage, MaintenancePurchasesPage, WritingPurchasesPage,
                              MonthlyPurchasesPage, Form41Page)
from .admin_pages import WarehousesPage, UsersPage, SettingsPage, AuditPage, CustomFieldsPage
from .hr_pages import (EmployeeDirectoryPage, CardRegistrationPage, AttendanceKioskPage, EmployeeEffectsPage,
                       EffectsRegisterPage, EffectsStatsPage, EffectsInquiryPage, DelaysPage, CheckoutPage,
                       ExitReturnPage, LeaveBalancesPage, ShiftsPage, ComprehensiveReportPage, PostalQRPage,
                       ITCustodyPage, ClinicPage, EntitlementsPage, MovementAbsencePage,
                       LivePresencePage, AuditLogPage, LeaveSheetPage, TasqeenDashboardPage, AlertsPage, WarningsPage,
                   CertificatesPage, SheetsBadgesPage, GateAttendancePage, GateMachinePage, SecurityDispatchPage, ExportCarsPage)
from .returns_page import ReturnsPage
from .wh_pages import (FinishedWarehousePage, SpareWarehousePage, CartonWarehousePage,
                       PackagingWarehousePage, RawWarehousePage, OilsWarehousePage, AllWarehousesPage)
from .reports_page import ReportsPage
from .eta_accounts_page import EtaAccountsPage
from .eta_page import EtaPage
from .permits_page import PermitsPage, ApprovalPage, CashPermitsPage
from .deliveries_page import WarehousePage, SecurityPage, ReviewPage, CashReviewPage, SalesIssuePage, CashSalesIssuePage, ExportReviewPage, SalesDirectPage, CashSalesDirectPage
from .extra_pages import InquiryPage, PricesPage, ArchivePage, CashSalesPage, ExportSalesPage, SalesStatementPage
from .export_pages import ExportAgentsPage, ExportPermitsPage, ExchangeRatePage, ExportWarehousePage, ExportInvoicesPage, ExportPriceListPage

DEV_NAME = "محمد حازم نوار"


def greeting():
    h = dt.datetime.now().hour
    return "صباح الخير" if h < 12 else "مساء الخير"


# ------------------------------------------------------------------ رسم المبيعات
class BarChart(QWidget):
    def __init__(self):
        super().__init__(); self.data = []; self.setFixedHeight(270); self.setStyleSheet("background:transparent")

    def set_data(self, data):
        self.data = data; self.update()

    def paintEvent(self, _):
        if not self.data: return
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height(); bottom = h - 28; top = 18
        mx = max([v for _, v in self.data] + [1])
        n = len(self.data); gap = 10 if n <= 12 else 3
        bw = max(4.0, (w - gap * (n + 1)) / n); bw_draw = min(bw, 38)
        hi = max(range(n), key=lambda i: (self.data[i][1] != 0, i)) if self.data else -1
        today = dt.date.today()
        cur = today.month - 1 if n == 12 else (today.month - 1) // 3 if n == 4 else today.day - 1
        p.setPen(QPen(QColor(theme.BORDER), 1)); p.drawLine(0, bottom, w, bottom)
        f = QFont(); f.setPointSizeF(8.5 if n <= 12 else 7); p.setFont(f)
        for i, (lbl, v) in enumerate(self.data):
            x = w - gap - (i + 1) * (bw + gap) + (bw - bw_draw) / 2          # يمين لشمال
            bh = 0 if mx <= 0 else max(0.0, v) / mx * (bottom - top)
            col = QColor(theme.PRIMARY) if i == cur else QColor("#CBD5E1")
            p.setPen(Qt.NoPen); p.setBrush(col); p.drawRoundedRect(QRectF(x, bottom - bh, bw_draw, bh), 6, 6)
            if n <= 12 or (i + 1) % 5 == 0 or i == 0:
                p.setPen(QColor(theme.MUTED)); p.drawText(QRectF(x - 20, bottom + 4, bw_draw + 40, 20), Qt.AlignCenter, lbl)
            if i == cur and v:
                p.setPen(QColor(theme.PRIMARY_L)); p.drawText(QRectF(x - 40, bottom - bh - 18, bw_draw + 80, 16), Qt.AlignCenter, f"{v:,.0f}")
        p.end()


# ------------------------------------------------------------------ لوحة التحكم
class Dashboard(QWidget):
    SALES_DASH_PERMS = ("inv_view", "inv_edit", "permits", "permit_approve", "cash_sales", "export_sales",
                        "invoice_issue", "delivery_review", "reports", "warehouse_issue", "price_bulk")

    def __init__(self, user, main=None):
        super().__init__(); self.user = user; self.main = main
        # أرقام المبيعات والرسوم في الرئيسية تظهر للمديرين وبتوع المبيعات بس
        self.show_sales = user.is_admin or any(sv.has_perm(user, p) for p in self.SALES_DASH_PERMS)
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0)
        sc = QScrollArea(); sc.setWidgetResizable(True); outer.addWidget(sc)
        body = QWidget(); sc.setWidget(body); v = QVBoxLayout(body); v.setContentsMargins(28, 22, 28, 28); v.setSpacing(18)

        # ---- الهيدر
        hd = QHBoxLayout(); tcol = QVBoxLayout(); tcol.setSpacing(2)
        tcol.addWidget(theme.title("لوحة التحكم"))
        name = (user.full_name or user.username).split()[0] if (user.full_name or user.username) else ""
        self.hello = QLabel(f"{greeting()} يا {name}، دي نظرة سريعة على مبيعات النهارده"); self.hello.setStyleSheet(f"color:{theme.MUTED};background:transparent"); tcol.addWidget(self.hello)
        hd.addLayout(tcol); hd.addStretch()
        # ---- كارت المستخدم الداخل: صورته + اسمه + قسمه (بدل البحث وزرار الفاتورة الجديدة)
        name_full = (user.full_name or user.username) or ""
        dept = (getattr(user, "job_title", "") or "").strip() or ("مدير النظام" if user.is_admin else "مستخدم")
        av = QLabel(); av.setFixedSize(50, 50); av.setAlignment(Qt.AlignCenter)
        pm = None
        try:
            from .profile_page import photo_pixmap
            pm = photo_pixmap(getattr(user, "photo", "") or "", 50)
        except Exception:
            pm = None
        if pm:
            from PySide6.QtGui import QPainter, QPainterPath
            rounded = QPixmap(50, 50); rounded.fill(Qt.transparent)
            _p = QPainter(rounded); _p.setRenderHint(QPainter.Antialiasing)
            _path = QPainterPath(); _path.addEllipse(0, 0, 50, 50); _p.setClipPath(_path)
            _p.drawPixmap(0, 0, pm.scaled(50, 50, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)); _p.end()
            av.setPixmap(rounded)
        else:
            av.setText("".join(x[0] for x in name_full.split()[:2]))
            av.setStyleSheet("background:#CCFBF1;color:#115E59;border-radius:25px;font-weight:bold;font-size:13pt")
        uinfo = QVBoxLayout(); uinfo.setSpacing(0)
        _nm = QLabel(name_full); _nm.setStyleSheet("font-weight:bold;font-size:12pt;color:#0F172A;background:transparent")
        _dp = QLabel(dept); _dp.setStyleSheet("color:#64748B;background:transparent;font-size:9.5pt")
        uinfo.addWidget(_nm); uinfo.addWidget(_dp)
        hd.addWidget(av); hd.addSpacing(8); hd.addLayout(uinfo); v.addLayout(hd)

        # ---- الشغل المستني (من التنبيهات)
        self.todo_card, tl0 = theme.card(); th0 = QHBoxLayout(); th0.addWidget(theme.h2("🔔 الشغل اللي مستنيك")); th0.addStretch()
        self.todo_hint = theme.hint(""); self.todo_hint.setWordWrap(False); th0.addWidget(self.todo_hint); tl0.addLayout(th0)
        self.todo = QGridLayout(); self.todo.setSpacing(10); tl0.addLayout(self.todo); v.addWidget(self.todo_card)

        self.kpi = self.chart = self.top_box = self.recent = self.segs = None
        if not self.show_sales:
            self._build_personal(v); v.addStretch()
            return

        # ---- الكروت
        self.kpi = QGridLayout(); self.kpi.setSpacing(16); v.addLayout(self.kpi)

        # ---- الرسم + الأصناف
        mid = QHBoxLayout(); mid.setSpacing(16)
        cf, cl = theme.card(); ch = QHBoxLayout(); c1 = QVBoxLayout(); c1.setSpacing(0)
        c1.addWidget(theme.h2("المبيعات الشهرية")); c1.addWidget(theme.hint(f"بالجنيه المصري · {dt.date.today().year} (بعد المرتجعات)")); ch.addLayout(c1); ch.addStretch()
        ch.addWidget(theme.btn("تصدير Excel", "excel", self.export_chart))
        seg = QFrame(); seg.setObjectName("segbox"); sl = QHBoxLayout(seg); sl.setContentsMargins(4, 4, 4, 4); sl.setSpacing(4)
        self.segs = QButtonGroup(self)
        for i, m in enumerate(("سنوي", "ربع سنوي", "شهري")):
            b = QPushButton(m); b.setObjectName("seg"); b.setCheckable(True); b.setChecked(i == 0); self.segs.addButton(b); sl.addWidget(b)
            b.clicked.connect(lambda _=False, m=m: self.load_chart(m))
        ch.addWidget(seg); cl.addLayout(ch)
        self.chart = BarChart(); cl.addWidget(self.chart); mid.addWidget(cf, 2)

        tf, tl = theme.card(); th = QHBoxLayout(); th.addWidget(theme.h2("الأصناف الأكثر مبيعًا")); th.addStretch()
        th.addWidget(theme.btn("تصدير Excel", "excel", self.export_top)); tl.addLayout(th)
        self.top_box = QVBoxLayout(); self.top_box.setSpacing(10); tl.addLayout(self.top_box); tl.addStretch()
        mid.addWidget(tf, 1); v.addLayout(mid)

        # ---- آخر الفواتير
        rf, rl = theme.card(); rh = QHBoxLayout(); rh.addWidget(theme.h2("آخر الفواتير")); rh.addStretch()
        rh.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.recent, "آخر الفواتير"))); rl.addLayout(rh)
        self.recent = QTableWidget(0, 7)
        self.recent.setHorizontalHeaderLabels(["رقم الفاتورة", "العميل", "التاريخ", "النوع", "الدفع", "الإجمالي", "حالة الضرائب"])
        self.recent.verticalHeader().setVisible(False); self.recent.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.recent.setSelectionBehavior(QAbstractItemView.SelectRows); self.recent.setShowGrid(False)
        self.recent.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch); self.recent.verticalHeader().setDefaultSectionSize(46)
        for i, w in enumerate((120, 0, 120, 80, 70, 150, 170)):
            if w: self.recent.setColumnWidth(i, w)
        self.recent.setMinimumHeight(330); self.recent.doubleClicked.connect(self.open_recent); rl.addWidget(self.recent); v.addWidget(rf)
        self.refresh()

    # ---------- الشغل المستني
    def set_alerts(self, al):
        while self.todo.count():
            it = self.todo.takeAt(0); wd = it.widget()
            if wd: wd.hide(); wd.setParent(None); wd.deleteLater()
        self.todo_hint.setText("دوس على أي كارت يفتحلك الصفحة بتاعته" if al else "")
        if not al:
            ok = QLabel("✓ مفيش حاجة مستنياك دلوقتي — كل الشغل ماشي"); ok.setStyleSheet(f"color:{theme.GREEN};font-weight:600;padding:6px")
            self.todo.addWidget(ok, 0, 0); return
        for i, a in enumerate(al):
            b = QPushButton(); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(64)
            rgb = ",".join(str(int(a["color"][k:k + 2], 16)) for k in (1, 3, 5))
            b.setStyleSheet(f"QPushButton{{background:rgba({rgb},0.08);border:1px solid rgba({rgb},0.35);border-right:5px solid {a['color']};"
                            f"border-radius:10px;text-align:right;padding:8px 12px}} QPushButton:hover{{background:rgba({rgb},0.18)}}")
            lay = QHBoxLayout(b); lay.setContentsMargins(12, 6, 12, 6)
            ic = QLabel(); ic.setPixmap(pixmap(a["icon"], a["color"], 22)); ic.setStyleSheet("background:transparent"); lay.addWidget(ic)
            t = QLabel(a["title"]); t.setStyleSheet("background:transparent;color:#1E293B;font-weight:600"); t.setWordWrap(True); lay.addWidget(t, 1)
            n = QLabel(str(a["count"])); n.setStyleSheet(f"background:transparent;color:{a['color']};font-size:18pt;font-weight:bold"); lay.addWidget(n)
            b.clicked.connect(lambda _=False, pg=a["page"]: self.main and self.main.go(pg))
            self.todo.addWidget(b, i // 3, i % 3)

    # ---------- بيانات
    def kpi_card(self, col, title, value, sub, sub_color, tint, color, ic):
        f, l = theme.card(); top = QHBoxLayout(); t = QLabel(title); t.setStyleSheet(f"color:#475569;font-size:10.5pt"); top.addWidget(t); top.addStretch()
        b = QLabel(); b.setFixedSize(40, 40); b.setAlignment(Qt.AlignCenter); b.setPixmap(pixmap(ic, color, 22))
        b.setStyleSheet(f"background:{tint};border-radius:11px"); top.addWidget(b); l.addLayout(top)
        val = QLabel(value); val.setStyleSheet("font-size:21pt;font-weight:bold;color:#0F172A"); l.addWidget(val)
        s = QLabel(sub); s.setStyleSheet(f"color:{sub_color};font-weight:600"); l.addWidget(s)
        self.kpi.addWidget(f, 0, col)

    def _build_personal(self, v):
        """لوحة شخصية لغير المصرّح لهم بأرقام المبيعات: لوجو + اسم + تاريخ + رمضان + رسم نشاطه."""
        from .charts import ProfitBars  # غير مستخدم
        from .charts import HBars
        from .topbar import G_MONTHS
        from .. import islamic as isl
        card, cl = theme.card(); row = QHBoxLayout(); row.setSpacing(18)
        # لوجو فينيسيا كبير
        lg = QLabel(); pm = QPixmap(db.resource("assets", "logo_v.png"))
        if not pm.isNull(): lg.setPixmap(pm.scaledToWidth(120, Qt.SmoothTransformation))
        row.addWidget(lg, 0, Qt.AlignVCenter)
        # صورة/حروف المستخدم + اسمه
        info = QVBoxLayout(); info.setSpacing(4)
        nm = self.user.full_name or self.user.username
        ini = QLabel("".join(x[0] for x in nm.split()[:2])); ini.setFixedSize(64, 64); ini.setAlignment(Qt.AlignCenter)
        ini.setStyleSheet(f"background:{theme.PRIMARY};color:white;border-radius:32px;font-size:20pt;font-weight:bold")
        hello = QLabel(f"{greeting()} يا {nm} 👋"); hello.setStyleSheet("font-size:17pt;font-weight:bold;color:#0F172A;background:transparent")
        role = QLabel("مدير" if self.user.is_admin else (self.user.job_title or "موظف")); role.setStyleSheet(f"color:{theme.PRIMARY};font-weight:bold;background:transparent")
        now = dt.datetime.now()
        dline = QLabel(f"📅 {isl.AR_DAYS[now.weekday()]} {now.day} {G_MONTHS[now.month]} {now.year}   ·   🌙 {isl.hijri_str()}")
        dline.setStyleSheet("color:#475569;background:transparent")
        dr = isl.days_to_ramadan()
        ram = QLabel("🕌 " + ("نحن في رمضان المبارك" if isl.in_ramadan() else f"باقي على رمضان {dr} يوم")); ram.setStyleSheet("color:#B45309;font-weight:bold;background:transparent")
        toprow = QHBoxLayout(); toprow.addWidget(ini); tt2 = QVBoxLayout(); tt2.addWidget(hello); tt2.addWidget(role); toprow.addLayout(tt2); toprow.addStretch()
        info.addLayout(toprow); info.addWidget(dline); info.addWidget(ram)
        row.addLayout(info, 1); cl.addLayout(row)
        v.addWidget(card)
        # رسم نشاطه الشخصي
        ca, cla = theme.card(); cla.addWidget(theme.h2("نشاطك آخر ١٤ يوم")); cla.addWidget(theme.hint("عدد العمليات اللي سجّلتها في البرنامج"))
        self.act = HBars(h=240); cla.addWidget(self.act); v.addWidget(ca)

    def refresh(self):
        if not self.show_sales:
            if hasattr(self, "act"):
                data = sv.user_activity_series(self.user.username, 14)
                self.act.set_data([(d, n) for d, n in data if n] or [("مفيش نشاط", 0)])
            return
        while self.kpi.count():
            wd = self.kpi.takeAt(0).widget()
            if wd: wd.hide(); wd.setParent(None); wd.deleteLater()
        st = sv.dashboard_stats()
        pct = st["pct"]
        trend = ("—" if pct is None else (f"▲ {pct:.0f}% عن امبارح" if pct >= 0 else f"▼ {abs(pct):.0f}% عن امبارح"))
        self.kpi_card(0, "مبيعات النهارده", f"{st['sales_today']:,.0f} ج.م", trend, theme.GREEN if (pct or 0) >= 0 else theme.RED, "#CCFBF1", theme.PRIMARY, "invoice")
        self.kpi_card(1, "فواتير النهارده", f"{st['inv_today']} فاتورة", f"{st['sent_today']} مرسلة للضرائب" + (f" · {st['pending_eta']} في الانتظار" if st["pending_eta"] else ""),
                      "#475569", "#DBEAFE", "#2563EB", "tax")
        d = st["customers_diff"]
        self.kpi_card(2, "عملاء اتعاملوا الشهر ده", f"{st['customers_month']} عميل", (f"▲ {d} عن الشهر اللي فات" if d >= 0 else f"▼ {-d} عن الشهر اللي فات"),
                      theme.GREEN if d >= 0 else theme.RED, "#EDE9FE", "#7C3AED", "users2")
        self.kpi_card(3, "أصناف قاربت على النفاد", f"{st['low_items']} صنف", f"رصيد أقل من {st['low_limit']} م2", theme.AMBER, "#FFEDD5", "#C2410C", "box")
        self.load_chart(next((b.text() for b in self.segs.buttons() if b.isChecked()), "سنوي"))
        while self.top_box.count():
            wd = self.top_box.takeAt(0).widget()
            if wd: wd.hide(); wd.setParent(None); wd.deleteLater()
        tops = sv.top_items(5); mx = max([t[3] for t in tops] + [1])
        if not tops: self.top_box.addWidget(theme.hint("لسه مفيش مبيعات السنة دي"))
        for code, desc, size, qty in tops:
            w = QWidget(); w.setStyleSheet("background:transparent"); wl = QVBoxLayout(w); wl.setContentsMargins(0, 0, 0, 0); wl.setSpacing(4)
            r = QHBoxLayout(); a = QLabel(f"{desc} {size}".strip() or code); a.setStyleSheet("font-weight:600"); r.addWidget(a); r.addStretch()
            q = QLabel(f"{qty:,.0f} م2"); q.setStyleSheet(f"color:{theme.MUTED}"); r.addWidget(q); wl.addLayout(r)
            pb = QProgressBar(); pb.setTextVisible(False); pb.setRange(0, 1000); pb.setValue(int(max(0, qty) / mx * 1000)); pb.setLayoutDirection(Qt.RightToLeft); wl.addWidget(pb)
            self.top_box.addWidget(w)
        rows = sv.recent_invoices(6); self.recent.setRowCount(len(rows))
        for r, i in enumerate(rows):
            vals = (i["number"], i["customer"], f"{i['date']:%Y-%m-%d}", "مرتجع" if i["kind"] == "return" else "محلية", i["payment"], f"{i['total']:,.2f} ج.م")
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val)
                if c == 0 or c == 5: f = it.font(); f.setBold(True); it.setFont(f)
                self.recent.setItem(r, c, it)
            self.recent.item(r, 0).setData(Qt.UserRole, i["id"])
            pi = QTableWidgetItem(theme.PILL.get(i["eta"], (i["eta"],))[0]); pi.setForeground(Qt.transparent); self.recent.setItem(r, 6, pi)
            self.recent.setCellWidget(r, 6, theme.pill(i["status"] if i["status"] == "ملغاة" else i["eta"]))

    def load_chart(self, mode):
        self.chart_mode = mode; self.chart.set_data(sv.sales_series(mode))

    def export_chart(self):
        tt.save_export(self, f"المبيعات_{self.chart_mode}.xlsx", "المبيعات", ["الفترة", "صافي المبيعات (ج.م)"], self.chart.data)

    def export_top(self):
        tt.save_export(self, "الأصناف_الأكثر_مبيعا.xlsx", "الأصناف", ["الكود", "الصنف", "المقاس", "الكمية م2"], sv.top_items(50))

    def new_invoice(self):
        InvoiceEditor(self.user, None, self).exec(); self.refresh()

    def open_recent(self, idx):
        iid = self.recent.item(idx.row(), 0).data(Qt.UserRole)
        InvoiceEditor(self.user, iid, self).exec(); self.refresh()

    def do_search(self):
        if self.main: self.main.go("فواتير المبيعات", self.search.text().strip())


# ------------------------------------------------------------------ النافذة الرئيسية
# (العنوان, [(اسم الصفحة, الأيقونة) أو (اسم الزرار, الأيقونة, اسم الصفحة الأصلية/أمر)])
NAV = [
    (None, [("الرئيسية", "home")]),
    ("المبيعات المحلية", [("دليل أصناف المبيعات", "box"), ("تعديل أسعار الأصناف", "tag"), ("دليل أصناف المبيعات (GS1)", "box"),
                          ("الوكلاء محلي (العملاء)", "users2"), ("تصاريح مبيعات آجل", "permit"), ("إنشاء تصريح آجل", "plus", "@new_permit"),
                          ("اعتماد تصاريح البيع المحلي", "approve"), ("توجيه إذن الصرف للمخزن", "truck"),
                          ("إذون تسليم مبيعات محلي", "truck"), ("إصدار إذن التسليم والفاتورة", "invoice"),
                          ("إذون تسليم محلي (الأرشيف)", "archive"),
                          ("استعلام منصرف الأصناف بإذون", "search"), ("مراجعة إذون تسليم المبيعات آجل", "review"),
                          ("فواتير المبيعات المحلية", "invoice"), ("بيان المبيعات", "report"), ("المرتجعات", "return")]),
    ("المبيعات النقدية", [("تصاريح مبيعات نقدي", "cash"), ("إنشاء تصريح نقدي", "plus", "@new_cash_permit"),
                          ("توجيه إذن الصرف للمخزن (نقدي)", "truck"),
                          ("إصدار إذن التسليم والفاتورة نقدي", "invoice"), ("مراجعة وفوترة النقدي", "review")]),
    ("مبيعات التصدير", [("الوكلاء تصدير (العملاء)", "globe"), ("دليل أصناف التصدير", "box"), ("تصاريح مبيعات التصدير", "permit"), ("إنشاء تصريح تصدير", "plus", "@new_export_permit"),
                        ("إذون مخزن التصدير (CPS)", "truck"), ("مراجعة وفوترة التصدير", "invoice"), ("مراجعة التصدير (المالية)", "review"), ("سعر صرف العملة (الدولار)", "tag"), ("قائمة أسعار التصدير", "cash")]),
    ("المخازن", [("صرف وتسليم المبيعات", "truck", "إذون تسليم مبيعات محلي"),
                 ("المخازن (كل المخازن)", "box")]),
    ("الإدارة المالية والحسابات", [("شجرة التوجيه الحسابي", "report"), ("وارد الصندوق", "coins"), ("صادر الصندوق", "coins"), ("يومية حركة الخزينة", "wallet"),
                                   ("وارد الشيكات (أوراق القبض)", "wallet"), ("المقبوضات البنكية", "cash"), ("الإيداعات البنكية (خزنة ← بنك)", "cash"), ("كشف حساب العملاء", "report"),
                                   ("حساب مسحوبات العملاء", "users2"), ("وارد الصندوق - عملاء آجل", "coins"),
                                   ("::sub", "يومية المشتريات والموردين", "report", [
                                       ("سجل الموردين الموحّد", "users2"), ("دليل وحسابات الموردين", "report"),
                                       ("مشتريات المواد الخام", "box"), ("مشتريات قطع الغيار", "settings"),
                                       ("مشتريات الزيوت والمحروقات", "truck"), ("مشتريات التعبئة والتغليف", "box"),
                                       ("مشتريات الصيانة والإصلاح", "settings"), ("مشتريات الكتابة والطباعة", "box"),
                                       ("اليومية الشهرية للمشتريات", "report"), ("إقرار الخصم (نموذج 41)", "tax")])]),
    ("الشؤون الإدارية", [("دليل شؤون الموظفين", "users2"), ("لوحة التنبيهات", "report"), ("تحليل التسكين (داش بورد)", "report"), ("تسجيل كروت الموظفين", "barcode"), ("محطة الحضور (الكارت)", "tag"),
                        ("من بالداخل الآن", "users2"), ("مراسلات الموظفين (QR)", "send"), ("التقرير الشامل", "report"),
                        ("مؤثرات الموظفين", "report"), ("تسجيل المؤثرات والجزاءات", "edit"), ("إحصائيات المؤثرات", "report"),
                        ("حركة الموظفين والغياب", "users2"), ("تسجيل التأخيرات", "hourglass"), ("استعلام المؤثرات", "eye"),
                        ("تسجيل الانصراف والخروج", "gate"), ("إذن خروج وعودة", "logout"), ("أرصدة إجازات الموظفين", "plane"),
                        ("صحيفة الإجازات ومطابقة الرصيد", "report"), ("سجل الإنذارات والجزاءات", "report"), ("الشهادات والمستخرجات", "report"), ("كشوف وبطاقات", "report"), ("ورديات الموظفين", "settings"),
                        ("سجل التدقيق", "report"), ("الاستحقاقات", "coins")]),
    ("عهد تكنولوجيا المعلومات", [("عهد تكنولوجيا المعلومات", "box")]),
    ("العيادة والخدمات الطبية", [("العيادة والخدمات الطبية", "plus")]),
    ("مكتب الأمن", [("بيان دخول الموظفين (حضور)", "users2"), ("ضبط ماكينة الحضور والانصراف", "settings"), ("اعتماد خروج الشحنات", "gate"), ("بيان منصرف مكتب أمن البوابة", "truck"), ("سيارات التصدير بالدول (خروج)", "globe")]),
    ("الضرائب", [("الفواتير الإلكترونية", "send"), ("حسابات الضرائب", "tax")]),
    ("الإدارة", [("لوحة المدير", "report"), ("الرسائل والمحادثات", "bell"), ("الملف الشخصي", "user"), ("التقارير", "report"), ("المستخدمين والصلاحيات", "user"), ("الحقول الإضافية", "settings"), ("سجل الحركات", "archive"), ("الإعدادات", "settings")]),
]


class WatermarkStack(QStackedWidget):
    """خلفية الصفحات: علامة الـ V بتاعة فينيسيا باهتة جدًا بدل الأبيض — هوية خاصة بالشركة."""
    def __init__(self):
        super().__init__()
        self._wm = QPixmap(db.resource("assets", "logo_v.png"))

    def paintEvent(self, e):
        p = QPainter(self); p.fillRect(self.rect(), QColor(theme.BG))
        if not self._wm.isNull():
            w = int(min(self.width(), self.height()) * 0.52)
            pm = self._wm.scaledToWidth(max(120, w), Qt.SmoothTransformation)
            x = (self.width() - pm.width()) // 2; y = (self.height() - pm.height()) // 2
            p.setOpacity(0.05); p.drawPixmap(x, y, pm)      # باهتة جدًا
        p.end(); super().paintEvent(e)


class MainWindow(QMainWindow):
    logged_out = Signal(str)

    def __init__(self, user):
        super().__init__(); self.user = user
        from .. import audit, hr as _hr
        audit.CURRENT = user.username; _hr.CURRENT_USER = user.username
        from . import table_tools as _tt
        _tt.set_print_user(getattr(user, "full_name", None) or getattr(user, "name", None) or user.username)
        try:
            _hr.normalize_all_mobiles()   # يرجّع الصفر الأول للأرقام القديمة (استيراد إكسل بيشيله)
        except Exception:
            pass
        self.setWindowTitle(f"{APP_NAME} {APP_VERSION} — {sv.get_setting('company_name_ar')} — {user.full_name or user.username}"); self.resize(1440, 860)
        root = QWidget(); self.setCentralWidget(root); h = QHBoxLayout(root); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)
        side = QFrame(); side.setObjectName("side"); side.setFixedWidth(330); sl = QVBoxLayout(side); sl.setContentsMargins(16, 22, 16, 16); sl.setSpacing(4)
        h.addWidget(side)
        from .topbar import TopBar
        content = QWidget(); cv = QVBoxLayout(content); cv.setContentsMargins(0, 0, 0, 0); cv.setSpacing(0)
        self.topbar = TopBar(); cv.addWidget(self.topbar)
        self.stack = WatermarkStack(); cv.addWidget(self.stack, 1)
        QShortcut(QKeySequence("F2"), self, self._focus_search)     # F2 = بحث سريع في أي صفحة
        QShortcut(QKeySequence("F3"), self, self._add_column)        # F3 = إضافة عمود/حقل إضافي للصفحة الحالية
        h.addWidget(content, 1)

        brand = QVBoxLayout(); brand.setSpacing(2)
        lg = QLabel(); pm = QPixmap(db.resource("assets", "logo_white.png"))
        if not pm.isNull(): lg.setPixmap(pm.scaledToWidth(200, Qt.SmoothTransformation))
        lg.setAlignment(Qt.AlignCenter); brand.addWidget(lg)
        nm = QLabel("سيراميكا فينيسيا"); nm.setAlignment(Qt.AlignCenter)
        nm.setStyleSheet("color:white;font-size:15pt;font-weight:bold;background:transparent;letter-spacing:1px")
        sub = QLabel("نظام إدارة الموارد المتكامل — ERP"); sub.setAlignment(Qt.AlignCenter)
        sub.setStyleSheet(f"color:{theme.GOLD};font-size:9pt;background:transparent")
        brand.addWidget(nm); brand.addWidget(sub)
        top = QHBoxLayout(); top.setContentsMargins(0, 0, 0, 0); top.addLayout(brand, 1)
        # ---- جرس التنبيهات
        self.bell = QPushButton(); self.bell.setIcon(icon("bell", "#E2E8F0", 22)); self.bell.setIconSize(QSize(22, 22)); self.bell.setFixedSize(44, 44)
        self.bell.setCursor(Qt.PointingHandCursor); self.bell.setToolTip("التنبيهات — الشغل اللي مستنيك")
        self.bell.setStyleSheet("QPushButton{background:#1E293B;border:1px solid #334155;border-radius:22px} QPushButton:hover{background:#334155}")
        self.badge = QLabel(self.bell); self.badge.setAlignment(Qt.AlignCenter); self.badge.move(24, 0); self.badge.hide()
        self.badge.setStyleSheet("background:#EF4444;color:white;border-radius:9px;font-weight:bold;font-size:8pt;padding:0 4px")
        self.bell.clicked.connect(self.show_alerts); top.addWidget(self.bell, 0, Qt.AlignTop)
        sl.addLayout(top); sl.addSpacing(16)

        inv_ok = sv.can(user, "inv_view") or sv.can(user, "inv_edit")
        c = lambda *p: any(sv.has_perm(user, x) for x in p)
        # يشوف قسم المبيعات: المدير أو أي حد عنده صلاحية مبيعات (عشان العزل بين الأقسام)
        sview = user.is_admin or c("inv_view", "inv_edit", "permits", "permit_approve", "cash_sales", "export_sales",
                                   "invoice_issue", "delivery_review", "warehouse_issue", "price_bulk", "reports")
        allowed = {"الرئيسية": True, "دليل أصناف المبيعات": sview, "تعديل أسعار الأصناف": c("price_bulk"), "دليل أصناف المبيعات (GS1)": sview,
                   "الوكلاء محلي (العملاء)": sview, "تصاريح مبيعات آجل": c("permits", "permit_approve", "warehouse_issue", "inv_view"),
                   "إنشاء تصريح آجل": c("permits"), "اعتماد تصاريح البيع المحلي": c("permit_approve"),
                   "توجيه إذن الصرف للمخزن": c("permits", "warehouse_issue"), "توجيه إذن الصرف للمخزن (نقدي)": c("cash_sales", "warehouse_issue"),
                   "إذون تسليم مبيعات محلي": c("warehouse_issue"), "إذون تسليم محلي (الأرشيف)": c("inv_view", "reports"),
                   "استعلام منصرف الأصناف بإذون": c("inquiry", "reports", "warehouse_issue"),
                   "مراجعة إذون تسليم المبيعات آجل": c("delivery_review", "invoice_issue"), "فواتير المبيعات المحلية": inv_ok, "بيان المبيعات": True, "المرتجعات": inv_ok, "التحصيل من العملاء": c("collections", "collections_cancel", "reports"),
                   "شجرة التوجيه الحسابي": c("cashbox", "expenses", "settings"), "وارد الصندوق": c("collections", "collections_cancel", "reports"), "صادر الصندوق": c("expenses", "reports"), "يومية حركة الخزينة": c("cashbox", "reports"),
                   "وارد الشيكات (أوراق القبض)": c("checks", "collections", "reports"), "المقبوضات البنكية": c("collections", "reports"),
                   "الإيداعات البنكية (خزنة ← بنك)": c("finance", "collections", "reports"),
                   "كشف حساب العملاء": c("collections", "reports", "inv_view"), "حساب مسحوبات العملاء": c("collections", "reports"),
                   "وارد الصندوق - عملاء آجل": c("cashbox", "collections", "reports"),
                   "سجل الموردين الموحّد": c("reports", "settings"), "دليل وحسابات الموردين": c("reports", "settings"),
                   "مشتريات المواد الخام": c("reports", "settings"), "مشتريات قطع الغيار": c("reports", "settings"),
                   "مشتريات الزيوت والمحروقات": c("reports", "settings"), "مشتريات التعبئة والتغليف": c("reports", "settings"),
                   "مشتريات الصيانة والإصلاح": c("reports", "settings"), "مشتريات الكتابة والطباعة": c("reports", "settings"),
                   "اليومية الشهرية للمشتريات": c("reports", "settings"), "إقرار الخصم (نموذج 41)": c("reports", "settings"),
                   "تصاريح مبيعات نقدي": c("cash_sales"), "إنشاء تصريح نقدي": c("cash_sales"),
                   "مراجعة وفوترة النقدي": c("cash_sales", "delivery_review", "invoice_issue"),
                   "إصدار إذن التسليم والفاتورة": c("permits", "invoice_issue"), "إصدار إذن التسليم والفاتورة نقدي": c("cash_sales", "invoice_issue"), "الوكلاء تصدير (العملاء)": c("export_sales", "customers"), "دليل أصناف التصدير": c("export_sales", "items"),
                   "إذون مخزن التصدير (CPS)": c("export_sales", "warehouse_issue"), "مراجعة وفوترة التصدير": c("export_sales", "invoice_issue"), "مراجعة التصدير (المالية)": c("delivery_review"), "تصاريح مبيعات التصدير": c("export_sales"),
                   "إنشاء تصريح تصدير": c("export_sales"), "سعر صرف العملة (الدولار)": c("export_sales", "exchange_rate"), "قائمة أسعار التصدير": c("export_sales", "exchange_rate"), "صرف وتسليم المبيعات": c("warehouse_issue"), "المخازن (كل المخازن)": True,
                   "اعتماد خروج الشحنات": c("security_gate"), "بيان دخول الموظفين (حضور)": c("security_gate", "hr", "reports", "settings"), "ضبط ماكينة الحضور والانصراف": c("security_gate", "settings"), "بيان منصرف مكتب أمن البوابة": c("security_gate", "reports", "settings"), "سيارات التصدير بالدول (خروج)": c("security_gate", "reports", "settings"),
                   "دليل شؤون الموظفين": c("hr", "reports", "settings"),
                   "تحليل التسكين (داش بورد)": c("hr", "reports", "settings"), "لوحة التنبيهات": c("hr", "reports", "settings"),
                   "سجل الإنذارات والجزاءات": c("hr", "settings"), "الشهادات والمستخرجات": c("hr", "settings"), "كشوف وبطاقات": c("hr", "settings"),
                   "تسجيل كروت الموظفين": c("hr", "settings"), "محطة الحضور (الكارت)": c("hr", "security_gate", "settings"),
                   "من بالداخل الآن": c("hr", "security_gate", "reports", "settings"), "سجل التدقيق": c("hr", "reports", "settings"),
                   "مؤثرات الموظفين": c("hr", "reports", "settings"), "تسجيل المؤثرات والجزاءات": c("hr", "settings"),
                   "إحصائيات المؤثرات": c("hr", "reports", "settings"), "استعلام المؤثرات": c("hr", "reports", "settings"), "حركة الموظفين والغياب": c("hr", "settings"),
                   "تسجيل التأخيرات": c("hr", "settings"), "تسجيل الانصراف والخروج": c("hr", "security_gate", "settings"),
                   "إذن خروج وعودة": c("hr", "settings"), "أرصدة إجازات الموظفين": c("hr", "reports", "settings"),
                   "صحيفة الإجازات ومطابقة الرصيد": c("hr", "reports", "settings"),
                   "ورديات الموظفين": c("hr", "settings"), "التقرير الشامل": c("hr", "reports", "settings"),
                   "مراسلات الموظفين (QR)": c("hr", "settings"), "عهد تكنولوجيا المعلومات": c("hr", "settings"),
                   "العيادة والخدمات الطبية": c("hr", "settings"), "الاستحقاقات": c("settings"),
                   "الفواتير الإلكترونية": inv_ok, "لوحة المدير": sv.can(user, "reports") or user.is_admin, "الرسائل والمحادثات": True, "الملف الشخصي": True, "التقارير": sv.can(user, "reports") or inv_ok, "حسابات الضرائب": sv.can(user, "settings"),
                   "المستخدمين والصلاحيات": sv.can(user, "users"), "الحقول الإضافية": sv.can(user, "settings"), "سجل الحركات": user.is_admin, "الإعدادات": sv.can(user, "settings")}
        classes = {"الرئيسية": lambda u: Dashboard(u, self), "دليل أصناف المبيعات": ItemsPage, "تعديل أسعار الأصناف": PricesPage,
                   "دليل أصناف المبيعات (GS1)": ItemsGs1Page, "الوكلاء محلي (العملاء)": CustomersPage, "تصاريح مبيعات آجل": PermitsPage,
                   "اعتماد تصاريح البيع المحلي": ApprovalPage, "توجيه إذن الصرف للمخزن": SalesDirectPage, "توجيه إذن الصرف للمخزن (نقدي)": CashSalesDirectPage, "إذون تسليم مبيعات محلي": WarehousePage, "إذون تسليم محلي (الأرشيف)": ArchivePage,
                   "استعلام منصرف الأصناف بإذون": InquiryPage, "بيان المبيعات": SalesStatementPage, "مراجعة إذون تسليم المبيعات آجل": ReviewPage,
                   "فواتير المبيعات المحلية": InvoicesPage, "المرتجعات": ReturnsPage, "التحصيل من العملاء": CollectionsPage, "وارد الصندوق": CollectionsPage, "صادر الصندوق": ExpensesPage, "يومية حركة الخزينة": CashboxPage, "شجرة التوجيه الحسابي": AccountTreePage,
                   "وارد الشيكات (أوراق القبض)": ChecksPage, "المقبوضات البنكية": BankReceiptsPage, "الإيداعات البنكية (خزنة ← بنك)": BankDepositsPage, "كشف حساب العملاء": CustomerStatementPage,
                   "حساب مسحوبات العملاء": CustomerWithdrawalsPage, "وارد الصندوق - عملاء آجل": CreditCashPage,
                   "سجل الموردين الموحّد": SuppliersRegisterPage, "دليل وحسابات الموردين": SuppliersAccountsPage,
                   "مشتريات المواد الخام": RawPurchasesPage, "مشتريات قطع الغيار": SparePurchasesPage,
                   "مشتريات الزيوت والمحروقات": OilPurchasesPage, "مشتريات التعبئة والتغليف": PackPurchasesPage,
                   "مشتريات الصيانة والإصلاح": MaintenancePurchasesPage, "مشتريات الكتابة والطباعة": WritingPurchasesPage,
                   "اليومية الشهرية للمشتريات": MonthlyPurchasesPage, "إقرار الخصم (نموذج 41)": Form41Page,
                   "تصاريح مبيعات نقدي": CashPermitsPage, "مراجعة وفوترة النقدي": CashReviewPage,
                   "إصدار إذن التسليم والفاتورة": SalesIssuePage, "إصدار إذن التسليم والفاتورة نقدي": CashSalesIssuePage,
                   "الوكلاء تصدير (العملاء)": ExportAgentsPage, "دليل أصناف التصدير": ExportItemsPage, "تصاريح مبيعات التصدير": ExportPermitsPage, "سعر صرف العملة (الدولار)": ExchangeRatePage, "قائمة أسعار التصدير": ExportPriceListPage, "إذون مخزن التصدير (CPS)": ExportWarehousePage, "مراجعة وفوترة التصدير": ExportInvoicesPage, "مراجعة التصدير (المالية)": ExportReviewPage, "المخازن (كل المخازن)": AllWarehousesPage,
                   "اعتماد خروج الشحنات": SecurityPage, "بيان دخول الموظفين (حضور)": GateAttendancePage, "ضبط ماكينة الحضور والانصراف": GateMachinePage, "بيان منصرف مكتب أمن البوابة": SecurityDispatchPage, "سيارات التصدير بالدول (خروج)": ExportCarsPage, "الفواتير الإلكترونية": EtaPage, "التقارير": ReportsPage,
                   "لوحة المدير": ManagerPage, "الرسائل والمحادثات": ChatPage, "الملف الشخصي": ProfilePage, "حسابات الضرائب": EtaAccountsPage, "المستخدمين والصلاحيات": UsersPage, "الحقول الإضافية": CustomFieldsPage, "سجل الحركات": AuditPage, "الإعدادات": SettingsPage,
                   "دليل شؤون الموظفين": EmployeeDirectoryPage, "لوحة التنبيهات": AlertsPage, "سجل الإنذارات والجزاءات": WarningsPage, "الشهادات والمستخرجات": CertificatesPage, "كشوف وبطاقات": SheetsBadgesPage, "تحليل التسكين (داش بورد)": TasqeenDashboardPage,
                   "تسجيل كروت الموظفين": CardRegistrationPage,
                   "محطة الحضور (الكارت)": AttendanceKioskPage, "من بالداخل الآن": LivePresencePage,
                   "سجل التدقيق": AuditLogPage, "مؤثرات الموظفين": EmployeeEffectsPage,
                   "تسجيل المؤثرات والجزاءات": EffectsRegisterPage, "إحصائيات المؤثرات": EffectsStatsPage,
                   "استعلام المؤثرات": EffectsInquiryPage, "حركة الموظفين والغياب": MovementAbsencePage, "تسجيل التأخيرات": DelaysPage,
                   "تسجيل الانصراف والخروج": CheckoutPage, "إذن خروج وعودة": ExitReturnPage,
                   "أرصدة إجازات الموظفين": LeaveBalancesPage, "صحيفة الإجازات ومطابقة الرصيد": LeaveSheetPage,
                   "ورديات الموظفين": ShiftsPage,
                   "التقرير الشامل": ComprehensiveReportPage, "مراسلات الموظفين (QR)": PostalQRPage,
                   "عهد تكنولوجيا المعلومات": ITCustodyPage, "العيادة والخدمات الطبية": ClinicPage,
                   "الاستحقاقات": EntitlementsPage}
        self.group = QButtonGroup(self); self.group.setExclusive(True); self.pages = {}; self.buttons = {}
        self._factory = {}; self._alias = {}   # تحميل كسول: الشاشة تتبني أول ما تتفتح، مش كلها وقت الفتح (تسريع بدء التشغيل)
        navw = QWidget(); navw.setStyleSheet("background:transparent"); nl = QVBoxLayout(navw); nl.setContentsMargins(0, 0, 0, 0); nl.setSpacing(2)
        sc = QScrollArea(); sc.setWidget(navw); sc.setWidgetResizable(True); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setStyleSheet("QScrollArea{background:transparent;border:none} QScrollBar:vertical{width:6px;background:transparent} "
                         "QScrollBar::handle:vertical{background:#1E3A5F;border-radius:3px}")
        sl.addWidget(sc, 1)
        aliases = []; self.groups = {}; self.page_group = {}
        HEAD_COLOR = {"المبيعات المحلية": ("#2563EB", "#93C5FD"), "المبيعات النقدية": ("#059669", "#6EE7B7"), "مبيعات التصدير": ("#0891B2", "#67E8F9"),
                      "المخازن": ("#D97706", "#FCD34D"), "مكتب الأمن": ("#DC2626", "#FCA5A5"),
                      "الإدارة المالية والحسابات": ("#CA8A04", "#FDE68A"), "الضرائب": ("#DB2777", "#F9A8D4"),
                      "الإدارة": ("#7C3AED", "#C4B5FD"), "الشؤون الإدارية": ("#0E7490", "#67E8F9")}
        HEAD_ICON = {"المبيعات المحلية": "invoice", "المبيعات النقدية": "cash", "مبيعات التصدير": "globe", "المخازن": "box",
                     "مكتب الأمن": "gate", "الإدارة المالية والحسابات": "coins", "الضرائب": "tax", "الإدارة": "settings", "الشؤون الإدارية": "users2"}
        for head, entries in NAV:
            def _ent_shown(e):
                if e[0] == "::sub":
                    return any(_ent_shown(c) for c in e[3])
                return allowed.get(e[0]) and (len(e) == 2 or e[2].startswith("@") or allowed.get(e[2]))
            shown = [e for e in entries if _ent_shown(e)]
            if not shown: continue
            box = nl
            if head:
                hb = QPushButton("  ‹  " + head); hb.setObjectName("navhead"); hb.setCheckable(True); hb.setLayoutDirection(Qt.RightToLeft)
                hb._base = head
                col, light = HEAD_COLOR.get(head, ("#7C3AED", "#C4B5FD"))
                hb.setIcon(icon(HEAD_ICON.get(head, "box"), light)); hb.setIconSize(QSize(18, 18)); hb.setCursor(Qt.PointingHandCursor)
                # لون التاب واضح وهو مقفول (تينت خفيف) + مليان بلونه وهو مفتوح — زي نظام الشركة
                hb.setStyleSheet(
                    f"QPushButton#navhead{{background:rgba(255,255,255,0.05);border:1px solid rgba(255,255,255,0.08);"
                    f"border-right:5px solid {col};color:{light}}}"
                    f"QPushButton#navhead:hover{{background:rgba(255,255,255,0.12);border-right:5px solid {light}}}"
                    f"QPushButton#navhead:checked{{background:{col};border:1px solid {light};border-right:5px solid {light};color:white}}")
                nl.addWidget(hb)
                body = QFrame(); body.setObjectName("navbody"); body.setStyleSheet(f"QFrame#navbody{{border-right:2px solid {col}}}"); box = QVBoxLayout(body); box.setContentsMargins(10, 2, 0, 6); box.setSpacing(1)
                nl.addWidget(body); body.setVisible(False); self.groups[head] = (hb, body)
                hb.toggled.connect(lambda on, h=head: self.open_group(h, on))
            def add_item(e, into_box):
                name, ic = e[0], e[1]; target = e[2] if len(e) > 2 else None
                b = QPushButton("  " + name); b.setIcon(icon(ic, "#CBD5E1")); b.setIconSize(QSize(17, 17)); b.setLayoutDirection(Qt.RightToLeft)
                if head:
                    b.setObjectName("navsub")
                    rgb = ",".join(str(int(col[i:i + 2], 16)) for i in (1, 3, 5))
                    b.setStyleSheet(f"QPushButton#navsub:checked{{background:rgba({rgb},0.30);color:{light};border-right:3px solid {light};font-weight:bold}}"
                                    f"QPushButton#navsub:hover{{background:rgba({rgb},0.15)}}")
                into_box.addWidget(b)
                if head: self.page_group[name] = head
                if target and target.startswith("@"):                 # زرار أمر (مش صفحة)
                    b.clicked.connect(lambda _=False, t=target: self.command(t)); return
                b.setCheckable(True); self.group.addButton(b); self.buttons[name] = b
                if target: aliases.append((name, target)); b.clicked.connect(lambda _=False, n=target, me=name: self.go(n, alias=me)); return
                self._factory[name] = classes[name]      # تحميل كسول: نخزّن الكلاس بس، الشاشة تتبني أول ما تتفتح
                self.pages.setdefault(name, None)
                b.clicked.connect(lambda _=False, n=name: self.go(n))

            for e in shown:
                if e[0] == "::sub":                                   # قسم فرعي قابل للطي
                    sub_label, sub_icon, sub_items = e[1], e[2], e[3]
                    sh = QPushButton("  ‹  " + sub_label); sh.setObjectName("navsubhead"); sh.setCheckable(True); sh.setLayoutDirection(Qt.RightToLeft)
                    sh.setIcon(icon(sub_icon, light)); sh.setIconSize(QSize(15, 15)); sh.setCursor(Qt.PointingHandCursor)
                    rgb = ",".join(str(int(col[i:i + 2], 16)) for i in (1, 3, 5))
                    sh.setStyleSheet(f"QPushButton#navsubhead{{background:rgba({rgb},0.12);border-right:3px solid {light};color:{light};font-weight:bold;text-align:right;padding:6px 8px}}"
                                     f"QPushButton#navsubhead:hover{{background:rgba({rgb},0.22)}}")
                    box.addWidget(sh)
                    sbody = QFrame(); sbox = QVBoxLayout(sbody); sbox.setContentsMargins(12, 2, 0, 4); sbox.setSpacing(1)
                    box.addWidget(sbody); sbody.setVisible(False)
                    sh.toggled.connect(lambda on, f=sbody: f.setVisible(on))
                    for c in sub_items:
                        if _ent_shown(c): add_item(c, sbox)
                    continue
                add_item(e, box)
        nl.addStretch()
        # أسماء قديمة (البحث من الرئيسية وغيره)
        for old_name, new_name in (("العملاء", "الوكلاء محلي (العملاء)"), ("الأصناف", "دليل أصناف المبيعات"), ("الوكلاء والعملاء", "الوكلاء محلي (العملاء)"),
                                   ("دليل الأصناف", "دليل أصناف المبيعات"), ("فواتير المبيعات", "فواتير المبيعات المحلية"), ("تصاريح البيع", "تصاريح مبيعات آجل"),
                                   ("بوابة الأمن", "اعتماد خروج الشحنات"), ("المبيعات النقدية", "تصاريح مبيعات نقدي"), ("فواتير مبيعات التصدير", "مراجعة وفوترة التصدير")):
            if new_name in self._factory: self._alias[old_name] = new_name; self.pages.setdefault(old_name, None); self.buttons.setdefault(old_name, self.buttons.get(new_name))
        if "المخازن (كل المخازن)" in self._factory:   # اختصار «المخازن» يفتح صفحة كل المخازن
            self._alias["المخازن"] = "المخازن (كل المخازن)"; self.pages.setdefault("المخازن", None)
            self.buttons.setdefault("المخازن", self.buttons.get("المخازن (كل المخازن)"))

        # ---- كارت الضرائب
        ec = QFrame(); ec.setObjectName("sidecard"); el = QVBoxLayout(ec); el.setContentsMargins(14, 12, 14, 12); el.setSpacing(4)
        a = QLabel("الربط مع مصلحة الضرائب"); a.setStyleSheet("color:white;font-weight:bold"); el.addWidget(a)
        self.eta_lbl = QLabel(""); self.eta_lbl.setStyleSheet("color:#94A3B8;font-size:9pt"); el.addWidget(self.eta_lbl)
        self.eta_dot = QLabel(""); self.eta_dot.setStyleSheet("color:#5EEAD4;font-size:9pt"); el.addWidget(self.eta_dot)
        sl.addWidget(ec); sl.addSpacing(10)

        # ---- المستخدم الحالي
        uc = QHBoxLayout(); ini = QLabel("".join(x[0] for x in (user.full_name or user.username).split()[:2])); ini.setFixedSize(38, 38); ini.setAlignment(Qt.AlignCenter)
        ini.setStyleSheet("background:#CCFBF1;color:#115E59;border-radius:19px;font-weight:bold")
        un = QVBoxLayout(); un.setSpacing(0); n1 = QLabel(user.full_name or user.username); n1.setStyleSheet("color:white;font-weight:bold")
        n2 = QLabel(("مدير" if user.is_admin else "مستخدم") + f" · {user.username}"); n2.setStyleSheet("color:#94A3B8;font-size:9pt")
        un.addWidget(n1); un.addWidget(n2); uc.addWidget(ini); uc.addLayout(un, 1)
        lo = QPushButton(); lo.setIcon(icon("logout", "#E2E8F0", 18)); lo.setFixedSize(36, 36); lo.setToolTip("تسجيل خروج"); lo.setCursor(Qt.PointingHandCursor)
        lo.setStyleSheet("QPushButton{background:#1E293B;border:1px solid #334155;border-radius:18px} QPushButton:hover{background:#7F1D1D}")
        lo.clicked.connect(lambda: self.logout("خروج")); uc.addWidget(lo)
        sl.addLayout(uc); sl.addSpacing(8)

        # ---- اتعمل بواسطة
        line = QFrame(); line.setFixedHeight(1); line.setStyleSheet("background:#1E3A5F"); sl.addWidget(line); sl.addSpacing(6)
        dv = QHBoxLayout(); ph = QLabel(); ph.setPixmap(theme.round_pixmap(db.resource("assets", "me_round.png"), 34)); dv.addWidget(ph)
        dl = QVBoxLayout(); dl.setSpacing(0); d1 = QLabel("تطوير وملكية"); d1.setStyleSheet("color:#64748B;font-size:8.5pt")
        d2 = QLabel(DEV_NAME); d2.setStyleSheet("color:#E2E8F0;font-weight:bold;font-size:9.5pt"); dl.addWidget(d1); dl.addWidget(d2)
        dv.addLayout(dl, 1); ver = QLabel(f"v{APP_VERSION}"); ver.setStyleSheet("color:#475569;font-size:8.5pt"); dv.addWidget(ver); sl.addLayout(dv)
        from .. import COPYRIGHT
        cp = QLabel(COPYRIGHT); cp.setAlignment(Qt.AlignCenter); cp.setWordWrap(True)
        cp.setStyleSheet("color:#475569;font-size:8pt;margin-top:4px"); sl.addWidget(cp)

        self._alert_total = None
        self.go("الرئيسية")   # يبني ويعرض أول شاشة (الرئيسية) — باقي الشاشات تتبني أول ما تتفتح (تحميل كسول)
        self.alert_timer = QTimer(self); self.alert_timer.timeout.connect(self.refresh_alerts); self.alert_timer.start(60_000)   # كل دقيقة
        self._chat_base = self.buttons.get("الرسائل والمحادثات").text() if self.buttons.get("الرسائل والمحادثات") else ""
        self.refresh_chat_badge()
        self.chat_timer = QTimer(self); self.chat_timer.timeout.connect(self.refresh_chat_badge); self.chat_timer.start(8_000)   # عدد غير المقروء
        # ---- نسخة احتياطية أوتوماتيك: بعد الفتح بشوية وبعدين كل ساعة (أول جهاز في اليوم هو اللي بيعملها)
        from .. import autobackup as _ab
        self._bk = lambda: _ab.tick(self.user.username)
        QTimer.singleShot(8_000, self._bk)
        self.bk_timer = QTimer(self); self.bk_timer.timeout.connect(self._bk); self.bk_timer.start(3_600_000)
        # ---- خروج أوتوماتيك لو الجهاز ساب من غير شغل (من الإعدادات — 0 = مقفول)
        import time as _time
        self._last_act = _time.monotonic(); self._time = _time
        QApplication.instance().installEventFilter(self)
        self.idle_timer = QTimer(self); self.idle_timer.timeout.connect(self._check_idle); self.idle_timer.start(20_000)

    # ---------- التنبيهات
    def my_alerts(self):
        from .. import cycle as cy
        try: return cy.alerts(set(self.pages))
        except Exception: return []

    def closeEvent(self, e):
        if not getattr(self, "_out", False):           # قفل البرنامج من الـ X
            try:
                from .. import audit; audit.log(self.user.username, "قفل البرنامج")
            except Exception: pass
            QApplication.instance().quit()
        super().closeEvent(e)

    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        if ev.type() in (QEvent.MouseButtonPress, QEvent.KeyPress, QEvent.Wheel, QEvent.MouseMove):
            self._last_act = self._time.monotonic()
        return False

    def _check_idle(self):
        try: mins = int(sv.get_setting("idle_logout_min", "15") or 15)
        except ValueError: mins = 15
        if mins > 0 and self._time.monotonic() - self._last_act > mins * 60:
            self.logout(f"خروج أوتوماتيك بعد {mins} دقيقة من غير شغل")

    def logout(self, why="خروج"):
        from .. import audit
        if getattr(self, "_out", False): return
        self._out = True
        audit.log(self.user.username, "تسجيل خروج", details=why)
        for t in ("alert_timer", "bk_timer", "idle_timer", "chat_timer"):
            if hasattr(self, t): getattr(self, t).stop()
        QApplication.instance().removeEventFilter(self)
        for wdg in QApplication.topLevelWidgets():                 # اقفل أي شاشة مفتوحة
            if wdg is not self and wdg.isVisible() and hasattr(wdg, "reject"):
                try: wdg.reject()
                except Exception: pass
        self.logged_out.emit(why); self.close()

    def refresh_chat_badge(self):
        b = self.buttons.get("الرسائل والمحادثات")
        if not b: return
        try:
            from .. import chat as _chat
            n = _chat.unread_total(self.user.id)
        except Exception: return
        b.setText(self._chat_base + (f"   🔴 {n}" if n else ""))

    def refresh_alerts(self):
        al = self.my_alerts(); total = sum(a["count"] for a in al)
        if total:
            self.badge.setText(str(total) if total < 100 else "99+"); self.badge.adjustSize()
            self.badge.setFixedSize(max(18, self.badge.sizeHint().width()), 18); self.badge.move(44 - self.badge.width(), 0); self.badge.show()
        else: self.badge.hide()
        self.bell.setToolTip("\n".join(f"{a['count']}  {a['title']}" for a in al) or "مفيش شغل مستنيك دلوقتي ✓")
        if self._alert_total is not None and total > self._alert_total:
            self.statusBar().showMessage(f"🔔 فيه شغل جديد مستنيك ({total})", 8000)
        self._alert_total = total
        home = self.pages.get("الرئيسية")
        if home is not None and hasattr(home, "set_alerts"): home.set_alerts(al)

    def show_alerts(self):
        al = self.my_alerts(); m = QMenu(self); m.setLayoutDirection(Qt.RightToLeft)
        m.setStyleSheet("QMenu{background:white;border:1px solid #CBD5E1;border-radius:10px;padding:6px} QMenu::item{padding:9px 14px;border-radius:6px}"
                        "QMenu::item:selected{background:#F1F5F9;color:#0F172A}")
        hdr = QLabel("  🔔 الشغل اللي مستنيك"); hdr.setStyleSheet("font-weight:bold;font-size:11pt;padding:6px 8px;color:#0F172A")
        wa = QWidgetAction(m); wa.setDefaultWidget(hdr); m.addAction(wa); m.addSeparator()
        if not al:
            a = m.addAction("مفيش حاجة مستنياك دلوقتي ✓"); a.setEnabled(False)
        for x in al:
            a = m.addAction(icon(x["icon"], x["color"], 18), f"{x['count']}   {x['title']}")
            a.triggered.connect(lambda _=False, pg=x["page"]: self.go(pg))
        m.exec(self.bell.mapToGlobal(self.bell.rect().bottomLeft())); self.refresh_alerts()

    def update_eta(self):
        try:
            c = sv.eta_counts(); q = c.get("في الانتظار", 0) + c.get("جاري الإرسال", 0)
            self.eta_lbl.setText(f"مقبولة: {c.get('Valid', 0)} · مستلمة: {c.get('Submitted', 0)} · مرفوضة: {c.get('Invalid', 0) + c.get('Rejected', 0)}")
            self.eta_dot.setText(f"● {q} في انتظار وسيط التوقيع" if q else "● كل الفواتير المطلوبة اتبعتت")
            self.eta_dot.setStyleSheet(f"color:{'#FCD34D' if q else '#5EEAD4'};font-size:9pt")
        except Exception:
            pass

    def open_group(self, head, on=True):
        """قائمة أكورديون: لما تفتح مجموعة الباقي يتقفل"""
        for h, (hb, body) in self.groups.items():
            show = (h == head and on)
            body.setVisible(show)
            hb.setText(("  ⌄  " if show else "  ‹  ") + getattr(hb, "_base", h))   # سهم: نازل = مفتوح / جنب = مقفول
            if hb.isChecked() != show: hb.blockSignals(True); hb.setChecked(show); hb.blockSignals(False)

    def command(self, cmd):
        page = {"@new_permit": "تصاريح مبيعات آجل", "@new_cash_permit": "تصاريح مبيعات نقدي", "@new_export_permit": "تصاريح مبيعات التصدير"}.get(cmd)
        if page:
            self.go(page); w = self.pages.get(page)
            if w and hasattr(w, "new"): w.new()

    # خريطة الصفحة → كيان الحقول الإضافية (عشان زرار «➕ عمود» يشتغل من أي شاشة)
    PAGE_CF_ENTITY = {
        "الوكلاء محلي (العملاء)": "customer", "الوكلاء تصدير (العملاء)": "customer",
        "فواتير المبيعات المحلية": "permit", "تصاريح مبيعات آجل": "permit", "تصاريح مبيعات نقدي": "permit",
        "تصاريح مبيعات التصدير": "permit", "المرتجعات": "permit",
        "مؤثرات الموظفين": "effect", "تسجيل المؤثرات والجزاءات": "effect", "استعلام المؤثرات": "effect",
        "دليل أصناف المبيعات": "item", "دليل أصناف المبيعات (GS1)": "item", "تعديل أسعار الأصناف": "item_price",
        "دليل أصناف التصدير": "item_export",
        "سجل الموردين الموحّد": "supplier", "دليل وحسابات الموردين": "supplier",
        "مشتريات المواد الخام": "purchase", "مشتريات قطع الغيار": "purchase", "مشتريات الزيوت والمحروقات": "purchase",
        "مشتريات التعبئة والتغليف": "purchase", "مشتريات الصيانة والإصلاح": "purchase", "مشتريات الكتابة والطباعة": "purchase", "اليومية الشهرية للمشتريات": "purchase",
        "صادر الصندوق": "expense", "وارد الصندوق": "cashmove", "يومية حركة الخزينة": "cashmove",
        "وارد الشيكات (أوراق القبض)": "payment", "المقبوضات البنكية": "payment", "كشف حساب العملاء": "payment",
        "وارد الصندوق - عملاء آجل": "payment",
        "دليل شؤون الموظفين": "employee", "سجل الإنذارات والجزاءات": "warning", "الشهادات والمستخرجات": "certificate",
        "عهد تكنولوجيا المعلومات": "custody", "العيادة والخدمات الطبية": "clinic", "مراسلات الموظفين (QR)": "letter",
        "إذن خروج وعودة": "exit",
    }

    def _add_column(self):
        """F3: إضافة عمود/حقل إضافي للشاشة الحالية (أي شاشة ليها كيان حقول إضافية)."""
        from . import theme
        cur = None
        for name, w in self.pages.items():
            if w is self.stack.currentWidget(): cur = name; break
        entity = self.PAGE_CF_ENTITY.get(cur)
        if not entity:
            theme.info(self, "الشاشة دي مالهاش حقول إضافية. افتح شاشة فيها بيانات (عملاء/أصناف/موظفين/مالية…) واضغط F3، أو استخدم «الحقول الإضافية» في الإدارة.")
            return
        from . import cf_widgets as _cfw
        if _cfw.quick_add_column(entity, self):
            w = self.stack.currentWidget()
            for m in ("reload", "refresh"):
                fn = getattr(w, m, None)
                if callable(fn):
                    try: fn()
                    except Exception: pass
                    break

    def _focus_search(self):
        """F2: بيفتح نافذة اختيار كاملة (بحث + تشيك بوكس + Enter) لسجلات الصفحة المفتوحة،
        وإلا بيوقّف على أول خانة بحث في الصفحة — بيدوّر في كل عناصر الصفحة (مش بس المستوى الأول)."""
        from PySide6.QtWidgets import QLineEdit, QTableWidget
        w = self.stack.currentWidget()
        if w is None: return
        # دليل الأصناف (view بموديل)
        if hasattr(w, "model") and hasattr(w, "proxy") and hasattr(w, "table"):
            try:
                from .items_page import open_items_picker; open_items_picker(w); return
            except Exception: pass
        # صفحات cw.table — على المستوى الأول أو جوه أي عنصر فرعي
        t = getattr(w, "t", None)
        if not (t is not None and hasattr(t, "_orig_headers")):
            t = next((x for x in w.findChildren(QTableWidget) if hasattr(x, "_orig_headers") and x.isVisible()), None)
        if t is not None and hasattr(t, "_orig_headers") and hasattr(t, "rowCount"):
            try:
                from .cycle_widgets import open_table_picker; open_table_picker(t); return
            except Exception: pass
        # غير كده: وقّف على خانة بحث معروفة بالاسم
        for attr in ("q", "item", "search", "lq", "q2", "search_box"):
            s = getattr(w, attr, None)
            if s is not None and hasattr(s, "setFocus") and s.isVisible():
                s.setFocus()
                if hasattr(s, "selectAll"): s.selectAll()
                return
        # أو دوّر على أول خانة بحث ظاهرة في كل عناصر الصفحة (placeholder فيه «بحث»)
        for le in w.findChildren(QLineEdit):
            if not le.isVisible(): continue
            ph = (le.placeholderText() or "")
            if "بحث" in ph or "ابحث" in ph or le.isClearButtonEnabled():
                le.setFocus(); le.selectAll(); return
        # آخر حاجة: أول QLineEdit ظاهر خالص
        for le in w.findChildren(QLineEdit):
            if le.isVisible() and le.isEnabled():
                le.setFocus(); le.selectAll(); return

    def go(self, name, search=None, alias=None):
        if getattr(self, "_navigating", False): return     # منع إعادة الدخول لو دوست بسرعة (كان بيهنّج)
        self._navigating = True
        try:
            self._go(name, search, alias)
        finally:
            self._navigating = False

    def _ensure_page(self, name):
        """تحميل كسول: بيبني الشاشة أول مرة تتفتح بس (مش كلها وقت بدء التشغيل)."""
        w = self.pages.get(name)
        if w is not None: return w
        tgt = self._alias.get(name)
        if tgt:
            w = self._ensure_page(tgt)
            if w is not None: self.pages[name] = w
            return w
        cls = self._factory.get(name)
        if cls is None: return None
        w = cls(self.user); w.setStyleSheet("background:transparent"); self.stack.addWidget(w)
        if name not in ("الرئيسية", "حسابات الضرائب", "الفواتير الإلكترونية") and w.layout():
            w.layout().setContentsMargins(28, 22, 28, 22); w.layout().setSpacing(12)
        self.pages[name] = w
        return w

    def _go(self, name, search=None, alias=None):
        w = self.pages.get(name) or self._ensure_page(name)
        if not w: return
        b = self.buttons.get(alias or name)
        if b: b.setChecked(True)
        g = self.page_group.get(alias or name)
        if g and not self.groups[g][1].isVisible(): self.open_group(g, True)
        self.stack.setCurrentWidget(w)
        if search is not None and hasattr(w, "q"): w.q.setText(search)
        if hasattr(w, "refresh"): w.refresh()
        elif hasattr(w, "reload"): w.reload()
        self._relayout(w)                                 # إجبار إعادة ترتيب الصفحة عشان الأزرار تبان من غير ما نكبّر/نصغّر
        self.update_eta()
        if hasattr(self, "badge"): self.refresh_alerts()

    def _relayout(self, w):
        """بعض الصفحات بتتبني وهي مخفية فالأزرار/الحقول مبتظهرش غير بعد تكبير/تصغير النافذة — ده بيجبر إعادة الترتيب فوراً.
        بيتعامل كمان مع الصفحات اللي جواها QScrollArea (زي الإعدادات) عشان المحتوى الداخلي يتحسب ويظهر كامل."""
        try:
            from PySide6.QtWidgets import QScrollArea
            for lay in w.findChildren(QLayout):
                lay.invalidate(); lay.activate()
            # الصفحات اللي فيها Scroll: فعّل layout الـwidget الداخلي واظبط حجمه
            for sc in w.findChildren(QScrollArea):
                inner = sc.widget()
                if inner is not None:
                    il = inner.layout()
                    if il: il.invalidate(); il.activate()
                    inner.updateGeometry(); inner.adjustSize()
            if w.layout(): w.layout().activate()
            w.updateGeometry(); w.adjustSize()
        except Exception:
            pass

    def show_page(self, w):
        for n, p in self.pages.items():
            if p is w: return self.go(n)
