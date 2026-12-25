"""استعلام منصرف الأصناف — تعديل أسعار الأصناف (جماعي + سجل) — أرشيف النظام القديم — تابات المبيعات النقدية والتصدير."""
import datetime as dt
from ..table_reader import FILE_FILTER
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QDoubleSpinBox, QTabWidget, QFileDialog,
                               QDateEdit, QCheckBox, QGridLayout, QInputDialog)
from .. import services as sv, cycle as cy
from . import theme, table_tools as tt
from . import cycle_widgets as cw


def _tabpage():
    w = QWidget(); w.setObjectName("tabpage"); w.setStyleSheet("QWidget#tabpage{background:white}"); return w, QVBoxLayout(w)


# ====================================================================== استعلام منصرف الأصناف
class InquiryPage(QWidget):
    CHANNEL = "local"; TITLE = "استعلام وتتبع منصرف الأصناف بإذون التسليم"

    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        v.addWidget(cw.banner(self.TITLE, "البحث اللحظي عن كل إذون التسليم والعملاء اللي اتصرف لهم صنف معين النهارده أو في أي فترة",
                              [theme.btn("طباعة التقرير", "", self.print_report), theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "منصرف الأصناف"))]))
        self.k = cw.Kpis(5); v.addWidget(self.k)
        g = QGridLayout(); g.setHorizontalSpacing(10)
        self.item = cw.search_box("اكتب اسم الصنف أو كوده (مثال: 6071 أو 1/669)"); self.item.returnPressed.connect(self.run)
        self.period = QComboBox(); self.period.addItems(["يوم محدد", "فترة", "كل الفترات"])
        self.d1 = QDateEdit(); self.d2 = QDateEdit()
        for d in (self.d1, self.d2): d.setCalendarPopup(True); d.setDisplayFormat("yyyy-MM-dd"); d.setDate(dt.date.today())
        self.sort = QComboBox(); self.sort.addItem("جميع الفروز", "")
        for s in cy.item_filter_values()["sortings"]: self.sort.addItem(s, s)
        self.st = cw.combo([cy.D_WAIT, cy.D_OUT, cy.D_APPROVED, cy.D_INVOICED], "الكل")
        self.extra = cw.search_box("بحث شامل (F2): العميل، إذن التسليم De، إذن المخزن CP، التصريح Pe، العربية…"); self.extra.returnPressed.connect(self.run)
        lab = lambda t: (lambda l: (l.setStyleSheet("font-weight:600"), l)[1])(QLabel(t))
        for c, (a, w) in enumerate((("الصنف المستعلم عنه (اسم أو كود)", self.item), ("نوع الفترة", self.period), ("التاريخ / من", self.d1),
                                    ("إلى", self.d2), ("الفرز", self.sort), ("حالة إذن التسليم", self.st))):
            g.addWidget(lab(a), 0, c); g.addWidget(w, 1, c)
        g.setColumnStretch(0, 3); v.addLayout(g)
        b = QHBoxLayout(); b.addWidget(self.extra, 1); run = theme.btn("استعلام وبحث", "primary", self.run); run.setMinimumHeight(40); b.addWidget(run)
        b.addWidget(theme.btn("↻ تحديث", "", self.run)); b.addWidget(theme.btn("🗑 مسح", "", self.reset)); v.addLayout(b)
        self.period.currentIndexChanged.connect(self._sync); self._sync()
        self.t = cw.table(["#", "إذن التسليم (De)", "إذن المخزن (CP)", "التصريح (Pe)", "الوكيل / العميل", "اسم الصنف", "كود الصنف", "المقاس", "الفرز",
                           "اللون / التون", "م/كرتونة", "الكراتين", "إجمالي الأمتار", "الحالة", "بيانات الاعتماد والتوقيت"],
                          (40, 90, 85, 85, 200, 120, 140, 75, 55, 125, 65, 65, 90, 150, 200))
        v.addWidget(self.t, 1)
        from PySide6.QtGui import QShortcut, QKeySequence       # F2 = يركّز على البحث
        QShortcut(QKeySequence("F2"), self, activated=lambda: (self.item.setFocus(), self.item.selectAll()))
        self.run()

    def _sync(self, *_):
        i = self.period.currentIndex(); self.d1.setEnabled(i < 2); self.d2.setEnabled(i == 1)

    def reset(self):
        self.item.clear(); self.extra.clear(); self.period.setCurrentIndex(0); self.d1.setDate(dt.date.today()); self.sort.setCurrentIndex(0)
        self.st.setCurrentIndex(0); self.run()

    def run(self):
        i = self.period.currentIndex()
        d1 = self.d1.date().toPython() if i < 2 else None
        d2 = (self.d2.date().toPython() if i == 1 else d1) if i < 2 else None
        rows, st = cy.items_inquiry(self.item.text(), d1, d2, self.extra.text(), self.sort.currentData(), self.st.currentData(), self.CHANNEL)
        for n, r in enumerate(rows, 1): r["n"] = n; r["id"] = n
        cw.fill(self.t, rows, [("n", ""), ("de", "b"), ("cp", ""), ("pe", ""), ("customer", "r"), ("name", "b"), ("code", ""), ("size", ""), ("sorting", ""),
                               (lambda r: " / ".join(x for x in (r["color"], r["tone"] and "Tone: " + r["tone"]) if x), ""), ("m_per_box", "n"),
                               ("boxes", "n"), ("qty", "n"), ("status", "s"), (lambda r: f"{r['at']:%Y-%m-%d - %H:%M}  {r['by']}" if r["at"] else "", "")])
        self.k.set([("إجمالي الأمتار المنصرفة", st["meters"], "#1D4ED8"), ("إجمالي الكراتين المنصرفة", st["boxes"], theme.GREEN),
                    ("عدد إذون التسليم", st["deliveries"], "#0E7490"), ("عدد الوكلاء / العملاء", st["customers"], "#4F46E5"),
                    ("عدد البنود / السجلات", st["lines"], "#0F172A")])
        self.stats = st

    def print_report(self):
        sub = f"الصنف: {self.item.text() or 'الكل'} — أمتار {self.stats['meters']:,.2f} — كراتين {self.stats['boxes']:,.0f}"
        tt.print_view(self, self.t, "منصرف الأصناف بإذون التسليم", sub)

    def refresh(self): self.run()


# ====================================================================== تعديل أسعار الأصناف
class PricesPage(QWidget):
    TITLE = "تعديل أسعار الأصناف"

    def __init__(self, user):
        super().__init__(); self.user = user; self.preview = []; v = cw.page_layout(self)
        v.addWidget(cw.banner(self.TITLE, "فلتر الأصناف، اختار طريقة التعديل، اعمل معاينة، وبعدين احفظ واعتمد — وكل تغيير بيتسجل في السجل", color="#713F12"))
        self.tabs = QTabWidget(); v.addWidget(self.tabs, 1)
        w, l = _tabpage(); self.tabs.addTab(w, "تعديل الأسعار")
        fv = cy.item_filter_values()
        g = QGridLayout(); g.setHorizontalSpacing(10)
        self.kind = cw.combo(fv["kinds"], "كل الأنواع"); self.size = cw.combo(fv["sizes"], "كل المقاسات"); self.sort = cw.combo(fv["sortings"], "كل الفروز")
        self.color = cw.combo(fv.get("colors", []), "كل الألوان")
        self.spec = cw.combo(fv.get("specs", []), "كل مواصفات التسعير")
        self.q = cw.search_box("بحث بالكود / الاسم / المواصفات / الكرتونة / سعر المتر…")
        self.method = QComboBox()
        for k, t in cy.METHODS.items(): self.method.addItem(t, k)
        self.value = QDoubleSpinBox(); self.value.setRange(0, 1e7); self.value.setDecimals(2)
        lab = lambda t: (lambda x: (x.setStyleSheet("font-weight:600"), x)[1])(QLabel(t))
        for c, (a, wd) in enumerate((("النوع", self.kind), ("المقاس", self.size), ("الفرز", self.sort), ("اللون", self.color),
                                     ("مواصفات التسعير", self.spec), ("بحث", self.q), ("طريقة التعديل", self.method), ("القيمة", self.value))):
            g.addWidget(lab(a), 0, c); g.addWidget(wd, 1, c)
        g.setColumnStretch(5, 2); l.addLayout(g)
        b = QHBoxLayout()
        b.addWidget(theme.btn("🔍 اختيار من الكتالوج", "", self.pick_items))
        b.addWidget(theme.btn("الكل", "", self.clear_pick))
        self._clear_btn_bar = b   # نضيف زرار إلغاء التصفية بعد إنشاء الجدول (محتاج self.t)
        b.addWidget(theme.btn("معاينة التعديل", "primary", self.do_preview))
        self.b_apply = theme.btn("حفظ واعتماد الأسعار", "green", self.apply); self.b_apply.setEnabled(False); b.addWidget(self.b_apply)
        b.addWidget(theme.btn("تصدير المعاينة Excel", "excel", lambda: tt.export_view(self, self.t, "معاينة_الأسعار")))
        b.addWidget(theme.btn("⤒ قالب استيراد", "", self.price_template))
        b.addWidget(theme.btn("⤓ استيراد أسعار Excel", "green", self.import_prices))
        b.addStretch(); self.sum = theme.hint("الأصناف بتظهر تحت على طول — اعمل معاينة لتغيير جماعي، أو دوس مرتين على صنف لتعديل سعره مباشرة."); b.addWidget(self.sum); l.addLayout(b)
        self.t = cw.table(["الكود", "الصنف", "النوع", "المقاس", "الفرز", "مواصفات التسعير", "السعر الحالي", "السعر الجديد", "الفرق"], (150, 240, 95, 85, 65, 170, 105, 105)); l.addWidget(self.t, 1)
        self._clear_btn_bar.insertWidget(2, cw.clear_filters_btn(self.t, self._reset_filters))   # جنب «اختيار من الكتالوج»
        self._picked_ids = None
        self.t.doubleClicked.connect(lambda *_: self.edit_price())     # تعديل السعر مباشرة من الجدول
        for _w in (self.kind, self.size, self.sort, self.color, self.spec): _w.currentIndexChanged.connect(self.show_items)
        self._t_timer = QTimer(self); self._t_timer.setSingleShot(True); self._t_timer.setInterval(300)
        self._t_timer.timeout.connect(self.show_items); self.q.textChanged.connect(lambda *_: self._t_timer.start())
        self.show_items()
        # ---- السجل
        w2, l2 = _tabpage(); self.tabs.addTab(w2, "سجل تغيير الأسعار")
        b = QHBoxLayout(); self.lq = cw.search_box("بحث بالكود / الاسم / المستخدم…", self.load_log); b.addWidget(self.lq, 1)
        self.ldr = cw.DateRange(30, all_dates=True, on_change=self.load_log); b.addWidget(self.ldr)
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.lt, "سجل_الأسعار")))
        b.addWidget(theme.btn("طباعة", "", lambda: tt.print_view(self, self.lt, "سجل تغيير الأسعار", self.ldr.text()))); l2.addLayout(b)
        self.lt = cw.table(["الوقت", "الكود", "الصنف", "السعر القديم", "السعر الجديد", "الفرق", "طريقة التعديل", "المستخدم"], (140, 140, 240, 100, 100, 90, 160)); l2.addWidget(self.lt, 1)
        self.load_log()

    def _filters(self):
        return dict(kind=self.kind.currentData(), size=self.size.currentData(), sorting=self.sort.currentData(),
                    color=self.color.currentData(), spec=self.spec.currentData(), q=self.q.text())

    def show_items(self, *_):
        """عرض حي لأصناف الفلتر بأسعارها الحالية (قبل المعاينة)."""
        rows = cy.pricing_rows(**self._filters())
        if self._picked_ids is not None: rows = [r for r in rows if r["id"] in self._picked_ids]
        self._live = rows; self.preview = []
        cw.fill(self.t, rows, [("code", "b"), ("name", "r"), ("kind", ""), ("size", ""), ("sorting", ""), ("pricing_spec", ""), ("old", "m"), ("new", "m"), ("diff", "m")])
        self.b_apply.setEnabled(False)
        tag = f" — محدّد {len(self._picked_ids)}" if self._picked_ids is not None else ""
        self.sum.setText(f"{len(rows):,} صنف{tag} — دوس مرتين على صنف لتعديل سعره مباشرة، أو اعمل معاينة لتغيير جماعي.")

    def pick_items(self):
        from .items_page import ItemPicker
        d = ItemPicker(self, "")
        if not d.exec(): return
        ids = d.picked_ids or ([d.picked] if d.picked else [])
        self._picked_ids = set(ids) if ids else None
        self.show_items()

    def clear_pick(self):
        self._picked_ids = None; self.show_items()

    def _reset_filters(self):
        """يرجّع قوايم الفلتر والبحث والاختيار لأصلها ويعرض كل الأصناف تاني."""
        for c in (self.kind, self.size, self.sort, self.color, self.spec): c.setCurrentIndex(0)
        self.q.clear(); self._picked_ids = None; self.show_items()

    def edit_price(self):
        r = self.t.currentRow()
        if r < 0: return
        it0 = self.t.item(r, 0); iid = it0.data(Qt.UserRole) if it0 else None
        if iid is None: return
        cur = next((x["old"] for x in getattr(self, "_live", []) if x["id"] == iid), 0.0)
        val, ok = QInputDialog.getDouble(self, "تعديل السعر", f"السعر الجديد للصنف {it0.text()} (الحالي {cur:,.2f}):", float(cur), 0, 1e7, 2)
        if not ok: return
        if cy.set_item_price(iid, val, self.user.username):
            self.show_items(); self.load_log(); theme.info(self, "اتعدّل السعر واتسجّل في السجل.", "تم")

    def do_preview(self):
        try: self.preview = cy.price_preview(self.method.currentData(), self.value.value(), **self._filters())
        except ValueError as e: theme.warn(self, str(e)); return
        if self._picked_ids is not None: self.preview = [r for r in self.preview if r["id"] in self._picked_ids]
        for r in self.preview: r["diff"] = round(r["new"] - r["old"], 2)
        cw.fill(self.t, self.preview, [("code", "b"), ("name", "r"), ("kind", ""), ("size", ""), ("sorting", ""), ("pricing_spec", ""), ("old", "m"), ("new", "m"), ("diff", "m")])
        changed = sum(1 for r in self.preview if r["diff"])
        self.sum.setText(f"{len(self.preview):,} صنف في الفلتر — {changed:,} سعرهم هيتغير")
        self.b_apply.setEnabled(changed > 0)

    def apply(self):
        changed = [r for r in self.preview if r["diff"]]
        if not changed or not theme.ask(self, f"اعتماد الأسعار الجديدة لـ {len(changed):,} صنف؟\n({self.method.currentText()} {self.value.value():g})"): return
        n, _ = cy.price_apply(changed, self.method.currentData(), self.value.value(), self.user.username)
        theme.info(self, f"اتعدّل سعر {n:,} صنف واتسجل في السجل.", "تم"); self.preview = []; self.t.setRowCount(0); self.b_apply.setEnabled(False)
        self.load_log()

    def price_template(self):
        tt.save_export(self, "قالب_استيراد_الأسعار.xlsx", "قالب أسعار", ["كود الصنف", "السعر الجديد"], [["", ""]])

    def import_prices(self):
        from PySide6.QtWidgets import QFileDialog
        p, _ = QFileDialog.getOpenFileName(self, "اختار ملف الأسعار", "", "ملفات الجداول (*.xlsx *.xls *.csv *.ods *.xml *.html *.txt)")
        if not p: return
        try:
            prev = cy.import_prices(p, apply=False, user_name=self.user.username)
        except Exception as e:
            theme.warn(self, f"تعذّر قراءة الملف:\n{e}"); return
        n = len(prev["preview"]); miss = len(prev["missing"])
        if n == 0:
            theme.info(self, f"مفيش أسعار هتتغيّر.\nمتطابق بالفعل: {prev['same']} — أكواد مش موجودة: {miss}"); return
        msg = f"هيتغيّر سعر {n:,} صنف."
        if miss: msg += f"\n{miss} كود مش موجود في الأصناف (هيتساب)."
        if not theme.ask(self, msg + "\nتعتمد الاستيراد؟"): return
        res = cy.import_prices(p, apply=True, user_name=self.user.username)
        theme.info(self, f"تم استيراد وتحديث {res['changed']:,} سعر واتسجّلوا في السجل.", "تم")
        self.load_log()

    def load_log(self, *_):
        d1, d2 = self.ldr.range(); rows = cy.price_log(self.lq.text(), d1, d2)
        cw.fill(self.lt, rows, [("at", "t"), ("code", "b"), ("name", "r"), ("old", "m"), ("new", "m"), ("diff", "m"), ("method", ""), ("user", "")])
        self.tabs.setTabText(1, f"سجل تغيير الأسعار ({cy.price_log_count():,})")

    def refresh(self): self.load_log()


# ====================================================================== أرشيف النظام القديم
class ArchivePage(QWidget):
    TITLE = "إذون تسليم مبيعات محلي آجل — النظام القديم (أرشيف)"

    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        can = sv.can(user, "settings")
        v.addWidget(cw.banner(self.TITLE, "استعراض وطباعة إذون التسليم القديمة — 🔒 أرشيف للعرض والطباعة بس",
                              [theme.btn("استيراد من Excel", "excel", self.imp) if can else None,
                               theme.btn("نموذج الملف", "", self.template) if can else None,
                               theme.btn("طباعة الإذون (A4)", "", lambda: tt.print_view(self, self.t, "أرشيف إذون التسليم", self.dr.text())),
                               theme.btn("تحديث", "", self.reload)], color="#064E3B"))
        self.k = cw.Kpis(5); v.addWidget(self.k)
        b = QHBoxLayout(); self.q = cw.search_box("بحث برقم الإذن / التصريح / CPF / العميل…", self.reload); b.addWidget(self.q, 1)
        self.dr = cw.DateRange(0, all_dates=True, on_change=self.reload); b.addWidget(self.dr)
        self.cust = QComboBox(); self.cust.setEditable(True); self.cust.setMinimumWidth(200); self.gov = QComboBox()
        b.addWidget(QLabel("العميل")); b.addWidget(self.cust); b.addWidget(QLabel("المحافظة")); b.addWidget(self.gov)
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "أرشيف_إذون_التسليم"))); v.addLayout(b)
        self.t = cw.table(["الإذن", "CPF / التصريح", "العميل", "المحافظة", "تاريخ التسليم", "الكراتين", "الأمتار م2", "قبل الضريبة", "القيمة الإجمالية",
                           "حالة الخروج", "المسؤول"], (110, 110, 240, 100, 110, 80, 90, 120, 130, 100))
        v.addWidget(self.t, 1); self.load_filters()
        self.cust.currentIndexChanged.connect(self.reload); self.gov.currentIndexChanged.connect(self.reload); self.reload()

    def load_filters(self):
        fv = cy.archive_filter_values()
        for c, items, first in ((self.cust, fv["customers"], f"جميع العملاء ({len(fv['customers'])})"), (self.gov, fv["governorates"], "كل المحافظات")):
            c.blockSignals(True); c.clear(); c.addItem(first, "")
            for x in items: c.addItem(x, x)
            c.blockSignals(False)

    def reload(self, *_):
        d1, d2 = self.dr.range()
        rows, st = cy.archive_list(self.q.text(), d1, d2, self.cust.currentData() or "", self.gov.currentData() or "")
        for i, r in enumerate(rows): r["id"] = i
        cw.fill(self.t, rows, [("number", "b"), ("ref", ""), ("customer", "r"), ("governorate", ""), ("date", "d"), ("boxes", "n"), ("meters", "n"),
                               ("before_tax", "m"), ("total", "m"), ("exit_status", ""), ("responsible", "")])
        self.k.set([("إجمالي المعاملات المعروضة", st["count"], "#0F172A"), ("أذون خرجت من المصنع", st["out"], theme.GREEN),
                    ("إجمالي الكراتين المنصرفة", st["boxes"], theme.AMBER), ("إجمالي الأمتار المنصرفة م2", st["meters"], "#1D4ED8"),
                    ("الإجمالي شامل الضريبة ج.م", st["total"], "#0F172A")])

    def template(self):
        p, _ = QFileDialog.getSaveFileName(self, "نموذج", "نموذج_أرشيف_إذون_التسليم.xlsx", "Excel (*.xlsx)")
        if p: tt.write_xlsx(p, "الأرشيف", cy.archive_template()[0], []); theme.info(self, "اتحفظ النموذج:\n" + p, "تم")

    def imp(self):
        p, _ = QFileDialog.getOpenFileName(self, "ملف الأرشيف", "", FILE_FILTER)
        if not p: return
        rep = theme.ask(self, "تمسح الأرشيف الحالي وتحط الملف ده مكانه؟\n(«لا» = يتضاف على الموجود)")
        try: n = cy.import_archive(p, replace=rep)
        except ValueError as e: theme.warn(self, str(e)); return
        theme.info(self, f"اتستورد {n:,} إذن في الأرشيف.", "تم"); self.load_filters(); self.reload()

    def refresh(self): self.reload()


# ====================================================================== المبيعات النقدية والتصدير (التابات جاهزة)
class ChannelPage(QWidget):
    TITLE = ""; SUB = ""; SECTIONS = (); COLOR = None

    def __init__(self, user):
        super().__init__(); v = cw.page_layout(self)
        v.addWidget(cw.banner(self.TITLE, self.SUB, color=self.COLOR))
        f, l = theme.card("warnnote")
        lb = QLabel("القسم ده مكانه جاهز في البرنامج، ومستني البيانات والصور الخاصة بيه عشان يتكمّل بنفس طريقة المبيعات المحلية.")
        lb.setWordWrap(True); lb.setStyleSheet("font-size:11.5pt;font-weight:600"); l.addWidget(lb); v.addWidget(f)
        tabs = QTabWidget(); v.addWidget(tabs, 1)
        for name, desc in self.SECTIONS:
            w, tl = _tabpage(); h = theme.hint(desc); h.setStyleSheet("font-size:11pt;padding:16px"); tl.addWidget(h); tl.addStretch()
            tabs.addTab(w, name)


class CashSalesPage(ChannelPage):
    TITLE = "المبيعات النقدية"; COLOR = "#065F46"
    SUB = "بيع نقدي: تصريح ← تحصيل ← صرف وتسليم ← فاتورة"
    SECTIONS = (("تصاريح البيع النقدي", "هنا هتتعمل تصاريح البيع النقدي."), ("التحصيل والخزينة", "استلام الفلوس وإيصالات التحصيل."),
                ("إذون التسليم النقدي", "صرف البضاعة بعد التحصيل."), ("فواتير المبيعات النقدية", "الفواتير وإرسالها للضرائب."))


class ExportSalesPage(ChannelPage):
    TITLE = "مبيعات التصدير"; COLOR = "#1E3A8A"
    SUB = "عملاء التصدير ومستنداتهم — هيتكمّل بعد ما توصل بيانات وأسامي فريق التصدير"
    SECTIONS = (("عملاء التصدير", "دليل عملاء التصدير (الدولة، العملة، الميناء)."), ("أوامر التصدير", "أوامر البيع والـ Proforma."),
                ("الشحن والحاويات", "إذون التحميل والكونتينرات."), ("فواتير التصدير", "فواتير التصدير وإرسالها للضرائب."))
