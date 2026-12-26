"""مبيعات التصدير — دليل الوكلاء والعملاء الدوليين."""
import datetime as dt
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QDialog, QFormLayout, QLineEdit, QComboBox, QCheckBox, QLabel, QPushButton,
                               QTableWidgetItem, QDoubleSpinBox, QDateEdit, QFrame, QTabWidget)
from PySide6.QtGui import QColor, QBrush
from PySide6.QtCore import QDate
from .. import cycle as cy
from .. import services as sv, export_sales as ex
from . import theme, table_tools as tt, cycle_widgets as cw, import_dialog as imp
from .icons import icon

EXPORT_COLOR = "#134E4A"


class AgentDialog(QDialog):
    def __init__(self, parent, aid=None, readonly=False):
        super().__init__(parent); self.aid = aid
        self.setWindowTitle("بيانات وكيل التصدير" if aid else "إضافة وكيل تصدير جديد"); self.setMinimumWidth(560)
        f = QFormLayout(self); self.w = {}
        for k, lbl in (("code", "الكود"), ("name", "اسم العميل / الشركة *"), ("nickname", "اسم الشهرة"), ("city", "المدينة / المقاطعة"),
                       ("tax_id", "الرقم الضريبي الدولي"), ("address", "العنوان وميناء الاستلام"), ("phone", "التليفون"), ("notes", "ملاحظات")):
            e = QLineEdit(); self.w[k] = e
            if k == "country": continue
            f.addRow(lbl, e)
            if k == "nickname":
                self.country = QComboBox(); self.country.setEditable(True); self.country.addItems(ex.countries())
                self.country.setCurrentText(""); f.addRow("الدولة *", self.country)
                self.cc = QLineEdit(); self.cc.setMaxLength(3); self.cc.setFixedWidth(80); f.addRow("كود الدولة", self.cc)
                self.country.currentTextChanged.connect(lambda t: self.cc.setText(ex.COUNTRY_CODES.get(t, self.cc.text())))
        self.w["code"].setPlaceholderText("فاضي = كود جديد تلقائي (" + ex.next_code() + ")")
        self.active = QCheckBox("نشط (متاح لإصدار المعاملات)"); self.active.setChecked(True); f.addRow("", self.active)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED}"); f.addRow(self.err)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("إغلاق" if readonly else "إلغاء", "", self.reject))
        if not readonly: h.addWidget(theme.btn("حفظ", "primary", self.save))
        f.addRow(h)
        if aid:
            a = ex.get_agent(aid)
            for k in self.w: self.w[k].setText(str(a.get(k) or ""))
            self.country.setCurrentText(a["country"]); self.cc.setText(a["cc"]); self.active.setChecked(a["active"])
        if readonly:
            for e in list(self.w.values()) + [self.cc]: e.setReadOnly(True)
            self.country.setEnabled(False); self.active.setEnabled(False)

    def save(self):
        data = {k: e.text() for k, e in self.w.items()}
        data.update(country=self.country.currentText(), cc=self.cc.text(), active=self.active.isChecked())
        try: ex.save_agent(data, self.aid)
        except ValueError as e: self.err.setText(str(e)); return
        self.accept()


class ExportAgentsPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        self.can_edit = sv.can(user, "export_sales") or sv.can(user, "customers")
        btns = [theme.btn("طباعة الدليل", "", self.print_list)]
        if self.can_edit: btns.append(theme.btn("+ إضافة وكيل تصدير جديد", "primary", self.new))
        v.addWidget(cw.banner("دليل الوكلاء والعملاء الدوليين",
                              "إدارة شاملة ومتابعة دقيقة لشبكة التوزيع الدولية والعملاء المعتمدين للتصدير حول العالم", btns, EXPORT_COLOR))
        self.k = cw.Kpis(5); v.addWidget(self.k)
        bar = QHBoxLayout()
        self.q = cw.search_box("بحث سريع باسم العميل الدولي، الكود، الدولة، المدينة، العنوان…", self.reload); bar.addWidget(self.q, 3)
        self.cn = QComboBox(); self.cn.setMinimumHeight(38); bar.addWidget(self.cn, 1)
        self.st = cw.combo(["نشط", "معطل"], "كل الحالات"); self.st.setMinimumHeight(38); bar.addWidget(self.st)
        bar.addWidget(theme.btn("↻ إعادة ضبط", "", self.reset))
        v.addLayout(bar)
        tb = QHBoxLayout(); tb.addWidget(theme.hint("دبل كليك على أي وكيل يفتح بياناته")); tb.addStretch()
        if self.can_edit:
            tb.addWidget(theme.btn("تعطيل العميل", "", lambda: self.toggle(False)))
            tb.addWidget(theme.btn("تنشيط العميل", "", lambda: self.toggle(True)))
            tb.addWidget(theme.btn("تحميل نموذج الاستيراد", "", self.template))
            tb.addWidget(theme.btn("استيراد Excel", "excel", self.imp))
        tb.addWidget(theme.btn("تصدير Excel", "excel", self.export))
        v.addLayout(tb)
        self.t = cw.table(["الكود", "اسم العميل / الشركة", "اسم الشهرة", "الدولة", "كود", "العنوان وميناء الاستلام", "التليفون", "الحالة", "ملاحظات", "إجراءات"],
                          (85, 300, 220, 120, 55, 330, 110, 80, 170, 130))
        self.t.doubleClicked.connect(lambda *_: self.view(cw.current_id(self.t)))
        v.addWidget(self.t, 1)
        self.fill_countries(); self.cn.currentIndexChanged.connect(self.reload); self.st.currentIndexChanged.connect(self.reload)
        self.reload()

    def fill_countries(self):
        cur = self.cn.currentData() if self.cn.count() else ""
        self.cn.blockSignals(True); self.cn.clear(); self.cn.addItem("🌍 جميع الدول والوجهات", "")
        for c in sorted({r["country"] for r in ex.agents_list() if r["country"]}): self.cn.addItem(c, c)
        self.cn.setCurrentIndex(max(0, self.cn.findData(cur))); self.cn.blockSignals(False)

    def reset(self):
        self.q.clear(); self.cn.setCurrentIndex(0); self.st.setCurrentIndex(0); self.reload()

    def refresh(self):
        self.fill_countries(); self.reload()

    def reload(self, *_):
        s = ex.agent_stats()
        self.k.set([("إجمالي وكلاء التصدير", f"{s['total']:,}", theme.PRIMARY), ("الوكلاء النشطين", f"{s['active']:,}", theme.GREEN),
                    ("الوكلاء غير النشطين", f"{s['inactive']:,}", theme.RED), ("الدول المتعامل معها", f"{s['countries']:,}", "#2563EB"),
                    ("أسماء محتاجة مراجعة", f"{s['review']:,}", theme.AMBER)])
        self.rows = ex.agents_list(self.q.text(), self.cn.currentData() or "", self.st.currentData() or "")
        cw.fill(self.t, self.rows, [("code", "b"), ("name", "r"), ("nickname", "r"), ("country", ""), ("cc", ""), ("address", "r"),
                                    ("phone", ""), ("status", "s"), ("notes", "r"), (lambda r: "", "")])
        for r, row in enumerate(self.rows):
            if not row["active"]:
                for c in range(self.t.columnCount() - 1):
                    it = self.t.item(r, c)
                    if it: it.setForeground(Qt.gray)
            if "مراجعة" in (row["notes"] or ""):
                self.t.item(r, 8).setBackground(Qt.yellow)
            self.t.setCellWidget(r, 9, self._actions(row["id"]))

    def _actions(self, aid):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(4, 2, 4, 2); h.setSpacing(4)
        for ic, col, tip, fn in (("eye", "#0284C7", "معاينة", lambda: self.view(aid)), ("edit", "#D97706", "تعديل", lambda: self.edit(aid))):
            if ic == "edit" and not self.can_edit: continue
            b = QPushButton(); b.setIcon(icon(ic, col, 18)); b.setToolTip(tip); b.setFixedSize(34, 28); b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet(f"QPushButton{{background:white;border:1px solid {col};border-radius:7px}} QPushButton:hover{{background:#F1F5F9}}")
            b.clicked.connect(fn); h.addWidget(b)
        h.addStretch(); return w

    # ---------- أفعال
    def view(self, aid):
        if aid: AgentDialog(self, aid, readonly=True).exec()

    def new(self):
        if AgentDialog(self).exec(): self.refresh()

    def edit(self, aid):
        if aid and AgentDialog(self, aid).exec(): self.refresh()

    def toggle(self, active):
        ids = cw.selected_ids(self.t)
        if not ids: theme.info(self, "اختار وكيل أو أكتر من الجدول الأول"); return
        if not active and not theme.ask(self, f"تعطيل {len(ids)} وكيل؟ مش هيظهروا في تصاريح التصدير الجديدة."): return
        ex.set_active(ids, active); self.reload()

    def export(self):
        tt.save_export(self, "دليل وكلاء التصدير.xlsx", "الوكلاء الدوليين", ex.AGENT_COLS, ex.agents_export_rows(self.rows))

    def template(self):
        imp.save_template(self, "دليل وكلاء التصدير", ex.AGENT_COLS, ex.agents_template_rows(),
                          notes=["لو الكود موجود قبل كده البيانات هتتحدّث، ولو جديد أو فاضي هيتضاف وكيل جديد.",
                                 "الاسم والدولة مطلوبين في كل سطر.", "الحالة: نشط أو معطل."],
                          choices={"الدولة": ex.countries(), "الحالة": ["نشط", "معطل"]})

    def imp(self):
        if imp.run(self, self.user, "دليل وكلاء التصدير", ex.import_agents): self.refresh()

    def print_list(self):
        head = ["الكود", "اسم العميل / الشركة", "اسم الشهرة", "الدولة", "العنوان وميناء الاستلام", "الحالة"]
        rows = [[r["code"], r["name"], r["nickname"], r["country"], r["address"], r["status"]] for r in self.rows]
        tt.print_html(self, "دليل الوكلاء والعملاء الدوليين", tt.table_html("دليل الوكلاء والعملاء الدوليين", head, rows), landscape=False)



# ====================================================================== سعر صرف العملة (الدولار)
class ExchangeRatePage(QWidget):
    """سعر الدولار: سعر الفواتير شهري ويتكتب يدوي + سعر السوق النهارده للعلم"""
    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        self.can_edit = sv.can(user, "exchange_rate")          # صلاحية لوحدها (الأدمن عنده كل الصلاحيات) — باقي الناس بيشوفوا بس
        top = QFrame(); top.setObjectName("banner"); top.setStyleSheet("QFrame#banner{background:#1E293B}")
        th = QHBoxLayout(top); th.setContentsMargins(28, 18, 28, 18); th.setSpacing(30)
        # سعر الفواتير (الشهر)
        tv = QVBoxLayout(); self.inv_t = QLabel(""); self.inv_t.setStyleSheet("color:#CBD5E1;font-size:12pt;background:transparent"); tv.addWidget(self.inv_t)
        self.big = QLabel(""); self.big.setStyleSheet("color:#38BDF8;font-size:38pt;font-weight:bold;background:transparent"); tv.addWidget(self.big)
        self.meta = QLabel(""); self.meta.setStyleSheet("color:#CBD5E1;background:transparent"); tv.addWidget(self.meta)
        th.addLayout(tv, 1)
        sep = QFrame(); sep.setFixedWidth(1); sep.setStyleSheet("background:#334155"); th.addWidget(sep)
        # سعر السوق النهارده
        mv = QVBoxLayout(); a = QLabel("🌐 سعر الدولار في السوق النهارده (للعلم)"); a.setStyleSheet("color:#CBD5E1;font-size:11pt;background:transparent"); mv.addWidget(a)
        self.mk = QLabel("—"); self.mk.setStyleSheet("color:#FBBF24;font-size:26pt;font-weight:bold;background:transparent"); mv.addWidget(self.mk)
        self.mk_meta = QLabel(""); self.mk_meta.setStyleSheet("color:#94A3B8;background:transparent"); mv.addWidget(self.mk_meta)
        if self.can_edit:
            fb = theme.btn("↻ جلب سعر السوق من الإنترنت", "", self.fetch); fb.setMinimumHeight(40); mv.addWidget(fb)
        th.addLayout(mv, 1); v.addWidget(top)
        self.warn = QLabel(""); self.warn.setWordWrap(True); self.warn.hide()
        self.warn.setStyleSheet("background:#FEF3C7;color:#92400E;border:1px solid #F59E0B;border-radius:10px;padding:10px 14px;font-weight:600")
        v.addWidget(self.warn)
        row = QHBoxLayout(); row.setSpacing(16)
        ff, fl = theme.card(); fl.addWidget(theme.h2("✎ سعر الفواتير للشهر (يدوي)"))
        f = QFormLayout(); self.new = QDoubleSpinBox(); self.new.setRange(0, 1000); self.new.setDecimals(2); self.new.setSuffix(" ج.م"); self.new.setMinimumHeight(40)
        self.d = QDateEdit(QDate.currentDate()); self.d.setCalendarPopup(True); self.d.setDisplayFormat("MM-yyyy"); self.d.setMinimumHeight(40)
        f.addRow("الشهر *", self.d); f.addRow("سعر الدولار *", self.new); fl.addLayout(f)
        if self.can_edit:
            cb = theme.btn("استخدم سعر السوق", "", self.use_market); fl.addWidget(cb)
        sb = theme.btn("💾 حفظ سعر الشهر", "primary", self.save); sb.setMinimumHeight(44); sb.setEnabled(self.can_edit); fl.addWidget(sb)
        if not self.can_edit:
            self.new.setEnabled(False); self.d.setEnabled(False)
            fl.addWidget(theme.hint("🔒 تسجيل سعر الشهر محتاج صلاحية «تسجيل سعر الدولار الشهري» — اسأل مدير النظام."))
        fl.addWidget(theme.hint("سعر الشهر ده بيتحط تلقائي في كل تصريح تصدير بتاريخ في الشهر ده، ومحدش يقدر يغيّره من جوه التصريح. "
                                "التصريح بيحفظ السعر بتاعه، فتغيير سعر الشهر بعدين مش بيغيّر التصاريح اللي اتعملت.")); fl.addStretch()
        row.addWidget(ff, 1)
        hf, hl = theme.card(); hh = QHBoxLayout(); hh.addWidget(theme.h2("⟲ سجل أسعار الفواتير الشهرية")); hh.addStretch()
        self.cnt = QLabel(""); self.cnt.setStyleSheet("background:#2563EB;color:white;border-radius:8px;padding:2px 10px;font-weight:bold"); hh.addWidget(self.cnt)
        hh.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "سجل سعر الدولار"))); hl.addLayout(hh)
        self.t = cw.table(["الشهر", "السعر", "التغيير", "وقت التسجيل", "المستخدم"], (130, 110, 90, 150, 120)); hl.addWidget(self.t)
        row.addWidget(hf, 2); v.addLayout(row, 1); self.reload()

    def refresh(self): self.reload()

    def reload(self, *_):
        r = ex.current_rate(); mon = ex.month_label(r["month"])
        self.inv_t.setText(f"$ سعر الدولار في الفواتير — شهر {mon}")
        self.big.setText(f"{r['rate']:,.2f}"); self.new.setValue(r["rate"])
        if r["date"] is None:
            self.meta.setText("لسه متسجلش سعر — اكتب سعر الشهر واحفظه")
        else:
            self.meta.setText(f"📅 سعر شهر {ex.month_label(r['date'])}    👤 {r['by']}")
        if not r["month_ok"]:
            self.warn.setText(f"⚠ لسه متسجلش سعر دولار لشهر {mon}. التصاريح الجديدة هتاخد آخر سعر متسجل ({r['rate']:,.2f}) لحد ما تكتب سعر الشهر.")
            self.warn.show()
        else: self.warn.hide()
        m = ex.market_rate()
        self.mk.setText(f"{m['rate']:,.2f}" if m else "—")
        self.mk_meta.setText(f"آخر جلب: {m['at']:%Y-%m-%d %H:%M}" if m and m["at"] else "اضغط «جلب سعر السوق» لو فيه إنترنت")
        rows = ex.rate_history(); self.cnt.setText(str(len(rows)))
        cw.fill(self.t, rows, [("month", "b"), ("rate", "b"),
                               (lambda x: "" if x["change"] is None else (f"▲ {x['change']:,.2f}" if x["change"] > 0 else f"▼ {abs(x['change']):,.2f}" if x["change"] < 0 else "—"), ""),
                               ("at", "t"), ("by", "")])
        for i, x in enumerate(rows):
            if x["change"]: self.t.item(i, 2).setForeground(Qt.red if x["change"] > 0 else Qt.darkGreen)

    def save(self):
        if not sv.can(self.user, "exchange_rate"): theme.warn(self, "مالكش صلاحية تسجيل سعر الدولار."); return
        d = self.d.date().toPython()
        if not theme.ask(self, f"تحفظ سعر الدولار لشهر {ex.month_label(d)} = {self.new.value():,.2f} ج.م؟"): return
        try: ex.set_rate(self.new.value(), d, self.user.username)
        except ValueError as e: theme.warn(self, str(e)); return
        theme.info(self, f"اتحفظ سعر شهر {ex.month_label(d)}: {self.new.value():,.2f} ج.م", "تم"); self.reload()

    def use_market(self):
        m = ex.market_rate()
        if not m: theme.info(self, "لسه مفيش سعر سوق — اضغط «جلب سعر السوق من الإنترنت» الأول"); return
        self.new.setValue(m["rate"])

    def fetch(self):
        if not self.can_edit: return
        try: r = ex.fetch_rate_online()
        except RuntimeError as e: theme.warn(self, str(e)); return
        ex.set_rate(r, None, self.user.username, ex.MARKET); self.reload()
        theme.info(self, f"سعر السوق دلوقتي: {r:,.2f} ج.م للدولار\n(للعلم بس — سعر الفواتير بيفضل زي ما انت كاتبه)", "سعر السوق")


# ====================================================================== تصاريح مبيعات التصدير
from .permits_page import PermitsPage   # noqa: E402

EXPORT_HEAD = ["رقم التصريح", "التاريخ", "كود الوكيل", "العميل الدولي", "الدولة", "نوع التصريح", "الكراتين", "الأمتار م2",
               "الإجمالي ($)", "سعر الصرف", "المعادل (ج.م)", "الحالة", "المسؤول", "وقت الاعتماد", "إجراءات"]
EXPORT_COLS = [("number", "b"), ("date", "d"), ("agent_code", ""), ("customer", "r"), ("country", ""), ("sale_type", ""), ("boxes", "n"),
               ("meters", "n"), (lambda r: f"$ {r['total']:,.2f}", ""), ("rate", "n"), ("total_egp", "m"), ("status", "s"), ("created_by", ""), ("approved_at", "t")]


class ExportPermitsPage(PermitsPage):
    CHANNEL = "export"; TITLE = "تصاريح البيع للتصدير"; COLOR = EXPORT_COLOR
    SUB = "تصريح التصدير بالدولار على دليل الوكلاء الدوليين ← إذن مخزن تصدير (CPS) ← مكتب الأمن ← فواتير التصدير"

    def __init__(self, user):
        super().__init__(user)
        if self.b_new: self.b_new.setText("+ تصريح تصدير جديد")
        for b in self.findChildren(QPushButton):
            if b.text() == "إرسال للاعتماد": b.setText("اعتماد تصريح العميل"); b.clicked.disconnect(); b.clicked.connect(self.approve_now)
        self.t.setColumnCount(len(EXPORT_HEAD)); self.t.setHorizontalHeaderLabels(EXPORT_HEAD)
        for i, w in enumerate((90, 92, 78, 200, 75, 118, 68, 78, 105, 62, 112, 125, 92, 130)): self.t.setColumnWidth(i, w)
        self.reload()

    def reload(self, *_):
        if not hasattr(self, "t") or self.t.columnCount() != len(EXPORT_HEAD): return super().reload()
        d1, d2 = self.dr.range()
        rows = cy.permits_list(d1, d2, self.st.currentData(), self.q.text(), self.CHANNEL)
        cw.fill(self.t, rows, EXPORT_COLS); cw.add_actions(self.t, rows, self.row_actions)
        allr = cy.permits_list(None, None, "", "", self.CHANNEL)
        live = [r for r in allr if r["status"] != cy.P_CANCEL]
        self.k.set([("إجمالي التصاريح", len(allr), "#0F172A"), ("مسودة", sum(r["status"] == cy.P_DRAFT for r in allr), "#475569"),
                    ("معتمدة", sum(r["status"] in (cy.P_APPROVED, cy.P_PARTIAL) for r in allr), theme.GREEN),
                    ("تم التسليم", sum(r["status"] == cy.P_DONE for r in allr), "#1D4ED8"),
                    ("إجمالي ($)", f"{sum(r['total'] for r in live):,.0f}", "#2563EB"), ("سعر الشهر", f"{ex.current_rate()['rate']:,.2f}", theme.AMBER)])
        self.sum.setText(f"{len(rows)} تصريح — $ {sum(r['total'] for r in rows if r['status'] != cy.P_CANCEL):,.2f}")

    def approve_now(self):
        ids = cw.selected_ids(self.t)
        if not ids: theme.info(self, "اختار تصريح أو أكتر"); return
        n = 0
        for i in ids:
            try: cy.instant_approve(i, self.user.username); n += 1
            except ValueError: pass
        theme.info(self, f"اتعتمد {n} تصريح — جاهزين للصرف في مخزن التصدير.", "تم"); self.reload()


# ====================================================================== مخزن التصدير: إذون CPS
class CpsDialog(QDialog):
    def __init__(self, parent, permits):
        super().__init__(parent); self.setWindowTitle("إنشاء إذن مخزن تصدير موحد (CPS)"); self.setMinimumWidth(620)
        v = QVBoxLayout(self)
        t = QLabel(f"دمج {len(permits)} تصريح في إذن CPS واحد"); t.setStyleSheet("font-size:13pt;font-weight:bold"); v.addWidget(t)
        tb = sum(p["boxes"] for p in permits); tm = sum(p["meters"] for p in permits); tv = sum(p["total"] for p in permits)
        v.addWidget(theme.hint(" / ".join(p["number"] for p in permits) + f"\nالإجمالي: {tb:,.0f} كرتونة — {tm:,.2f} م2 — $ {tv:,.2f}"))
        f = QFormLayout(); v.addLayout(f); self.w = {}
        countries = sorted({p.get("country") for p in permits if p.get("country")})
        for k, lbl in (("car", "رقم العربية (الجرار) *"), ("trailer", "رقم المقطورة"), ("driver", "اسم السائق *"), ("phone", "تليفون السائق"),
                       ("rep", "المندوب"), ("country", "الدولة / الوجهة"), ("notes", "ملاحظات (الميناء، رقم الكونتينر…)")):
            e = QLineEdit(); self.w[k] = e; f.addRow(lbl, e)
        self.w["country"].setText(" / ".join(countries))
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED}"); v.addWidget(self.err)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("إلغاء", "", self.reject)); h.addWidget(theme.btn("إنشاء إذن CPS وصرف", "primary", self.ok)); v.addLayout(h)

    def ok(self):
        if not self.w["car"].text().strip() or not self.w["driver"].text().strip(): self.err.setText("رقم العربية واسم السائق مطلوبين"); return
        self.accept()

    def data(self):
        return {k: e.text().strip() for k, e in self.w.items()}


def print_cps(parent, g):
    rows = []
    for did in g["delivery_ids"]:
        d = cy.get_delivery(did)
        for l in d.lines:
            rows.append((d.permit.number if d.permit else "", d.customer.name if d.customer else "", l.code, l.description, l.size, l.sorting,
                         l.tone, f"{l.boxes:,.0f}", f"{l.qty:,.2f}"))
    meta = [("الدولة / الوجهة", g["country"]), ("العربية / المقطورة", f"{g['car']}  /  {g['trailer']}"), ("السائق", g["driver"]),
            ("المندوب", g["rep"]), ("التصاريح", g["permits_txt"]), ("إذون التسليم", " / ".join(g["deliveries"])), ("التاريخ", f"{g['date']:%Y-%m-%d}")]
    h = cw.document_html("إذن مخزن تصدير موحد", g["cps"], meta, ["التصريح", "العميل", "الكود", "الصنف", "المقاس", "الفرز", "التون", "كراتين", "م2"],
                         rows, [("إجمالي الكراتين", f"{g['boxes']:,.0f}"), ("إجمالي الأمتار", f"{g['meters']:,.2f}")],
                         ("أمين مخزن التصدير", "السائق", "مكتب الأمن"))
    tt.print_html(parent, f"إذن {g['cps']}", h, landscape=False)


class ExportWarehousePage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        self.can_issue = sv.can(user, "warehouse_issue") or sv.can(user, "export_sales")
        v.addWidget(cw.banner("إذون مخزن مبيعات التصدير (CPS)", "اختار تصريح أو أكتر من التصاريح المعتمدة وادمجهم في إذن مخزن موحد للعربية — والإذن بيروح لمكتب الأمن",
                              [theme.btn("تحديث", "", self.reload)], EXPORT_COLOR))
        self.k = cw.Kpis(4); v.addWidget(self.k)
        note = QLabel("ⓘ يمكنك تحديد أكثر من تصريح لدمجهم في إذن مخزن موحد (CPS)")
        note.setStyleSheet("background:#E0F2FE;color:#075985;border-radius:8px;padding:8px 12px;font-weight:600"); v.addWidget(note)
        b = QHBoxLayout(); self.q = cw.search_box("بحث: تصريح / CPS / عميل / سائق / عربية / دولة…", self.reload); b.addWidget(self.q, 1)
        self.view = QComboBox(); self.view.addItems(["تصاريح جاهزة للصرف", "إذون CPS (داخل المصنع)", "إذون CPS (خرجت)", "كل إذون CPS"]); self.view.setMinimumHeight(38)
        self.view.currentIndexChanged.connect(self.reload); b.addWidget(self.view); v.addLayout(b)
        b = QHBoxLayout()
        self.b_cps = theme.btn("إنشاء إذن CPS للعميل", "primary", self.make_cps); self.b_cps.setEnabled(self.can_issue); b.addWidget(self.b_cps)
        b.addWidget(theme.btn("🖨 طباعة إذن CPS", "", self.print_one)); b.addStretch(); self.sum = theme.hint(""); b.addWidget(self.sum)
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "مخزن التصدير"))); v.addLayout(b)
        self.t = cw.table([], ()); v.addWidget(self.t, 1); self.reload()

    def refresh(self): self.reload()

    def reload(self, *_):
        i = self.view.currentIndex(); self.b_cps.setVisible(i == 0)
        if i == 0:
            rows = [r for r in cy.permits_list(None, None, "", self.q.text(), "export", statuses=[cy.P_APPROVED, cy.P_PARTIAL])]
            head = ["رقم التصريح", "التاريخ", "كود", "العميل الدولي", "الدولة", "نوع التصريح", "الكراتين", "الأمتار م2", "القيمة ($)", "الحالة", "اعتمده", "إجراءات"]
            cols = [("number", "b"), ("date", "d"), ("agent_code", ""), ("customer", "r"), ("country", ""), ("sale_type", ""), ("boxes", "n"),
                    ("meters", "n"), (lambda r: f"$ {r['total']:,.2f}", ""), ("status", "s"), ("approved_by", "")]
            widths = (100, 95, 80, 260, 90, 140, 80, 90, 110, 130)
        else:
            st = [None, cy.D_WAIT, cy.D_OUT, ""][i]
            rows = cy.cps_list(q=self.q.text(), status=st or "")
            if i == 2: rows = [r for r in cy.cps_list(q=self.q.text()) if r["status"] in (cy.D_OUT, cy.D_INVOICED)]
            head = ["إذن المخزن (CPS)", "التاريخ", "التصاريح", "إذون التسليم", "العملاء", "الدولة", "العربية / المقطورة", "السائق والمندوب",
                    "الكراتين", "الأمتار م2", "القيمة ($)", "الحالة", "خروج", "الفواتير", "إجراءات"]
            cols = [("cps", "b"), ("date", "d"), ("permits_txt", ""), (lambda r: " / ".join(r["deliveries"]), ""), ("customers_txt", "r"), ("country", ""),
                    (lambda r: f"{r['car']} / {r['trailer']}" if r["trailer"] else r["car"], ""), (lambda r: " — ".join(x for x in (r["driver"], r["rep"]) if x), ""),
                    ("boxes", "n"), ("meters", "n"), (lambda r: f"$ {r['total']:,.2f}", ""), ("status", "s"), ("exit_at", "t"), (lambda r: " / ".join(r["invoices"]), "")]
            widths = (110, 95, 140, 140, 220, 90, 140, 160, 75, 85, 110, 130, 130)
        self.rows = rows
        self.t.clear(); self.t.setRowCount(0); self.t.setColumnCount(len(head)); self.t.setHorizontalHeaderLabels(head)
        for k, w in enumerate(widths): self.t.setColumnWidth(k, w)
        cw.fill(self.t, rows, cols)
        if i == 0:
            from .permits_page import PermitEditor, print_permit
            cw.add_actions(self.t, rows, lambda r: [("view", lambda: PermitEditor(self.user, r["id"], self, "export", readonly=True).exec()),
                                                    ("print", lambda: print_permit(self, r["id"]))])
        else:
            cw.add_actions(self.t, rows, lambda r: [("print", lambda: print_cps(self, r))])
        allc = cy.cps_list(); ready = cy.permits_list(None, None, "", "", "export", statuses=[cy.P_APPROVED, cy.P_PARTIAL])
        today = [g for g in allc if g["date"] == dt.date.today()]
        self.k.set([("تصاريح تصدير جاهزة للصرف", len(ready), theme.AMBER), ("إذون CPS النهارده", len(today), "#2563EB"),
                    ("داخل المصنع (بانتظار الخروج)", sum(g["status"] == cy.D_WAIT for g in allc), theme.RED),
                    ("كراتين النهارده", f"{sum(g['boxes'] for g in today):,.0f}", theme.PRIMARY)])
        self.sum.setText(f"{len(rows)} سطر")

    def make_cps(self):
        ids = cw.selected_ids(self.t)
        if not ids: theme.info(self, "اختار تصريح أو أكتر (Ctrl + كليك)"); return
        sel = [r for r in self.rows if r["id"] in ids]
        d = CpsDialog(self, sel)
        if not d.exec(): return
        x = d.data()
        try: cps, _ = cy.create_cps(ids, self.user.username, x["car"], x["trailer"], x["driver"], x["phone"], x["rep"], x["country"], x["notes"])
        except ValueError as e: theme.warn(self, str(e)); return
        theme.info(self, f"اتعمل إذن مخزن التصدير {cps} لـ {len(ids)} تصريح — وراح لمكتب الأمن.", "تم")
        self.view.setCurrentIndex(1); self.reload()

    def print_one(self):
        if self.view.currentIndex() == 0: theme.info(self, "اختار إذن CPS من «إذون CPS» الأول"); return
        cid = cw.current_id(self.t)
        g = next((r for r in self.rows if r["id"] == cid), None)
        if g: print_cps(self, g)


# ====================================================================== فواتير مبيعات التصدير
class ExportInvoicesPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        self.can_inv = sv.can(user, "invoice_issue") or sv.can(user, "export_sales")
        v.addWidget(cw.banner("مراجعة وفوترة التصدير", "بعد إذن مخزن التصدير (CPS): موظف التصدير بيراجع ويطبع إذن التسليم + الفاتورة (بالدولار) للجمارك — والأمن بيراجعها ويعمل «تم التصريح» وبكده تخلص ومبتروحش مراجعة",
                              [theme.btn("تحديث", "", self.reload)], EXPORT_COLOR))
        self.k = cw.Kpis(4); v.addWidget(self.k)
        b = QHBoxLayout(); self.q = cw.search_box("بحث برقم التصريح / CPS / العميل…", self.reload); b.addWidget(self.q, 1)
        self.view = QComboBox(); self.view.addItems(["مستنية إذن التسليم والفاتورة", "اتطبعت — بانتظار الخروج", "تم التصريح ✓ (خرجت)"]); self.view.setMinimumHeight(38)
        self.view.currentIndexChanged.connect(self.reload); b.addWidget(self.view)
        self.dr = cw.DateRange(0, all_dates=True, on_change=self.reload); b.addWidget(self.dr); v.addLayout(b)
        b = QHBoxLayout()
        self.b_issue = theme.btn("🖨 طباعة إذن التسليم + الفاتورة للعميل", "primary", self.issue); self.b_issue.setEnabled(self.can_inv); b.addWidget(self.b_issue)
        self.b_rev = theme.btn("🖨 إعادة طباعة الفاتورة", "", self.reprint); b.addWidget(self.b_rev)
        b.addWidget(theme.btn("🚢 بيانات الشحن والجمارك", "", lambda: (lambda i: self.ship(i[0]) if i else theme.info(self, "اختار شحنة"))(cw.selected_ids(self.t))))
        b.addWidget(theme.btn("📦 طباعة بيان التعبئة (Packing)", "", lambda: [self.packing(i) for i in cw.selected_ids(self.t)]))
        b.addStretch(); self.sum = theme.hint(""); b.addWidget(self.sum)
        b.addWidget(theme.btn("⬇ نموذج فاتورة Excel (فاضي)", "", self.inv_template))
        b.addWidget(theme.btn("⬆ استيراد فواتير Excel", "excel", self.inv_import))
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "فواتير التصدير"))); v.addLayout(b)
        self.t = cw.table(["إذن التسليم", "إذن المخزن (CPS)", "التصريح", "العميل", "الدولة", "الكمية م2 / كرتونة", "القيمة ($)", "سعر الصرف",
                           "المعادل (ج.م)", "تاريخ الخروج", "الحالة", "الفاتورة", "إجراءات"], (95, 110, 90, 240, 90, 150, 110, 80, 130, 140, 130, 90))
        v.addWidget(self.t, 1); self.reload()

    def refresh(self): self.reload()

    def reload(self, *_):
        i = self.view.currentIndex(); self.b_issue.setVisible(i == 0); self.b_rev.setVisible(i > 0)
        d1, d2 = self.dr.range()
        st = [[cy.D_ISSUED], [cy.D_WAIT], [cy.D_INVOICED]][i]
        rows = cy.deliveries_list(d1, d2, "", self.q.text(), statuses=st, channel="export")
        cw.fill(self.t, rows, [("number", "b"), ("cp_number", ""), ("permit", ""), ("customer", "r"), ("country", ""),
                               (lambda r: f"{r['meters']:,.2f} م2 / {r['boxes']:,.0f}", ""), (lambda r: f"$ {r['total']:,.2f}", ""), ("rate", "n"),
                               (lambda r: f"{r['total'] * r['rate']:,.2f}", ""), ("exit_at", "t"), ("status", "s"), ("invoice", "b")])
        cw.add_actions(self.t, rows, lambda r: [("edit", lambda: self.ship(r["id"])), ("view", lambda: self.view_inv(r["id"])),
                                                ("print", lambda: self.print_one(r["id"])), ("box", lambda: self.packing(r["id"]))])
        alld = cy.deliveries_list(channel="export")
        rev = [r for r in alld if r["status"] == cy.D_ISSUED]; wait = [r for r in alld if r["status"] == cy.D_WAIT]
        done = [r for r in alld if r["status"] == cy.D_INVOICED]
        self.k.set([("مستنية إذن التسليم والفاتورة", len(rev), theme.AMBER), ("بانتظار الخروج", len(wait), "#2563EB"),
                    ("تم التصريح ✓", len(done), theme.GREEN), ("قيمة الصادر ($)", f"{sum(r['total'] for r in done):,.2f}", theme.PRIMARY)])
        self.sum.setText(f"{len(rows)} شحنة — $ {sum(r['total'] for r in rows):,.2f}")

    def inv_template(self):
        from PySide6.QtWidgets import QFileDialog
        from .. import invoice_form as F
        p, _ = QFileDialog.getSaveFileName(self, "نموذج فاتورة تصدير Excel", "نموذج فاتورة تصدير.xlsx", "Excel (*.xlsx)")
        if not p: return
        try: F.save_template(p, "export", (sv.get_setting("company_name_ar") or "سيراميكا فينيسيا"))
        except PermissionError: theme.warn(self, "الملف مفتوح في Excel — اقفله وجرّب تاني"); return
        theme.info(self, "اتحفظ نموذج فاتورة التصدير (فاضي — بنفس شكل الفاتورة):\n" + p
                   + "\n\nكل شيت = فاتورة. اكتب فيه وارجع استورده من «⬆ استيراد فواتير Excel».", "تم")

    def inv_import(self):
        """احتياطي: فواتير تصدير من Excel — محمي بالصلاحية والباسوردين ومتسجل؛ بتظهر في الضرائب وفي «مراجعة التصدير (المالية)»"""
        if imp.run(self, self.user, "فواتير التصدير", ex.import_export_invoices): self.reload()

    def ship(self, did):
        """بيانات الشحن والجمارك: الحاوية، الموانئ، الأوزان، البالتات"""
        d = cy.get_delivery(did)
        dlg = QDialog(self); dlg.setWindowTitle(f"بيانات الشحن والجمارك — {d.number}"); dlg.setLayoutDirection(Qt.RightToLeft); dlg.setMinimumWidth(520)
        lay = QVBoxLayout(dlg); lay.addWidget(theme.h2(f"بيانات الشحن والجمارك — {d.number} / {d.customer.name}"))
        lay.addWidget(theme.hint("بتتطبع على فاتورة التصدير وبيان التعبئة (Packing List) — زي ما الجمارك عايزاها"))
        f = QFormLayout(); ed = {}; cur = cy.shipping(did)
        ro = d.status in (cy.D_INVOICED, cy.D_CANCEL) or not self.can_inv
        for k, lbl in cy.SHIP_FIELDS:
            e = QLineEdit(cur.get(k, "")); e.setMinimumHeight(34); e.setReadOnly(ro); ed[k] = e; f.addRow(lbl, e)
        if not cur.get("container"): ed["container"].setPlaceholderText("مثال: عدد 1 سياره برى")
        ed["gross_weight"].setPlaceholderText("بالطن — مثال: 74.000"); ed["net_weight"].setPlaceholderText("بالطن")
        lay.addLayout(f)
        if ro: lay.addWidget(theme.hint("الشحنة خلصت (تم التصريح) — البيانات للعرض بس"))
        b = QHBoxLayout(); b.addStretch()
        def save():
            try: cy.save_shipping(did, {k: e.text() for k, e in ed.items()}, self.user.username)
            except ValueError as e: theme.warn(dlg, str(e)); return
            dlg.accept(); self.reload()
        if not ro: b.addWidget(theme.btn("💾 حفظ", "primary", save))
        b.addWidget(theme.btn("إغلاق", "", dlg.reject)); lay.addLayout(b); dlg.exec()

    def view_inv(self, did):
        from .deliveries_page import DeliveryView
        DeliveryView(did, self).exec()

    def print_one(self, did):
        d = cy.get_delivery(did)
        if not d.invoice_id: theme.info(self, "لسه مطلعتش فاتورة للشحنة دي — اطبع إذن التسليم + الفاتورة الأول"); return
        from .print_invoice import print_invoice
        try: print_invoice(d.invoice_id)
        except Exception as e: theme.warn(self, f"مقدرتش أعمل PDF للفاتورة: {e}")

    def packing(self, did):
        d = cy.get_delivery(did)
        if not d.invoice_id: theme.info(self, "لسه مطلعتش فاتورة للشحنة دي — اطبع إذن التسليم + الفاتورة الأول"); return
        from .print_invoice import print_invoice
        try: print_invoice(d.invoice_id, packing=True)
        except Exception as e: theme.warn(self, f"مقدرتش أعمل PDF لبيان التعبئة: {e}")

    def _print(self, ids):
        from .deliveries_page import print_delivery
        from .print_invoice import print_invoice
        for did in ids:
            print_delivery(self, did); d = cy.get_delivery(did)
            if d and d.invoice_id:
                try: print_invoice(d.invoice_id); print_invoice(d.invoice_id, packing=True)
                except Exception as e: theme.warn(self, f"مقدرتش أعمل PDF للفاتورة: {e}")

    def reprint(self):
        ids = cw.selected_ids(self.t)
        if ids: self._print(ids)

    def issue(self):
        ids = cw.selected_ids(self.t)
        if not ids: theme.info(self, "اختار شحنة أو أكتر"); return
        if not theme.ask(self, f"إصدار إذن التسليم + فاتورة التصدير لـ {len(ids)} شحنة وطباعتهم؟\nبعدها الشحنة تظهر في مكتب الأمن."): return
        try: nums = cy.export_issue_invoices(ids, self.user.username)
        except ValueError as e: theme.warn(self, str(e)); return
        self._print(ids)
        theme.info(self, "اتعملت فواتير التصدير:\n" + "، ".join(nums), "تم"); self.reload()


# ====================================================================== قائمة أسعار التصدير
class ExportPriceListPage(QWidget):
    """أسعار التصدير بالدولار للمتر (حسب المقاس والمواصفات والفرز) + الزيادات — بتنزل لوحدها في تصريح التصدير"""
    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        self.can_edit = sv.can(user, "exchange_rate")
        self.b_save = theme.btn("💾 حفظ قائمة الأسعار", "primary", self.save); self.b_save.setVisible(self.can_edit)
        acts = [self.b_save, theme.btn("⬆ استيراد قائمة", "excel", self.price_import) if self.can_edit else None,
                theme.btn("⬇ تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "قائمة أسعار التصدير")),
                theme.btn("⬇ نموذج", "", self.price_template) if self.can_edit else None,
                theme.btn("↻ تحديث", "", self.reload)]
        v.addWidget(cw.banner("قائمة أسعار التصدير",
                              "سعر المتر بالدولار حسب المقاس والمواصفات — الفرز الأول والثاني، والزيادات للألوان والليزر. تقدر تستورد قايمة جديدة أو تصدّر الحالية.",
                              [a for a in acts if a], EXPORT_COLOR))
        # ---- سطر التغطية (كام صنف اتسعّر)
        self.cov = QLabel(""); self.cov.setWordWrap(True)
        self.cov.setStyleSheet("font-weight:700;font-size:11pt;padding:6px 10px;background:#ECFEFF;border:1px solid #A5F3FC;border-radius:8px;color:#0E7490")
        v.addWidget(self.cov)
        self.tabs = QTabWidget(); v.addWidget(self.tabs, 1)
        # ======= تاب 1: قائمة الأسعار =======
        w1 = QWidget(); w1.setObjectName("tabpage"); w1.setStyleSheet("#tabpage{background:white}"); l1 = QVBoxLayout(w1)
        self.t = cw.table(["المقاس", "المواصفات", "الوصف (زي الورقة)", "أول ($)", "ثاني ($)"], (160, 240, 320, 110, 110), multi=False)
        self.t.setEditTriggers(cw.QAbstractItemView.AllEditTriggers if self.can_edit else cw.QAbstractItemView.NoEditTriggers)
        l1.addWidget(self.t, 1)
        h = QHBoxLayout()
        if self.can_edit:
            h.addWidget(theme.btn("+ سطر", "green", self.add_row)); h.addWidget(theme.btn("🗑 حذف السطر", "danger", self.del_row))
        h.addWidget(theme.hint("🟩 مسعّر   🟧 بدون سعر — دوس على الخانة واكتب السعر، والتعديل بيتحفظ لما تضغط «حفظ قائمة الأسعار»."))
        h.addStretch(); l1.addLayout(h)
        # الزيادات
        sc = QFrame(); sc.setStyleSheet("QFrame{background:#F8FAFC;border:1px solid #E2E8F0;border-radius:8px}"); scl = QHBoxLayout(sc)
        scl.addWidget(theme.h2("الزيادات ($ للمتر):")); self.sp = {}
        for k, t in (("exp_add_dark", "أسود/كحلي"), ("exp_add_red", "أحمر/موف"),
                     ("exp_add_laser", "ليزر"), ("exp_second_diff", "الفرز الثاني أقل بـ")):
            d = QDoubleSpinBox(); d.setRange(0, 20); d.setDecimals(3); d.setSuffix(" $"); d.setEnabled(self.can_edit); d.setMaximumWidth(140); self.sp[k] = d
            scl.addSpacing(8); scl.addWidget(QLabel(t)); scl.addWidget(d)
        scl.addStretch(); l1.addWidget(sc)
        if not self.can_edit: l1.addWidget(theme.hint("🔒 التعديل محتاج صلاحية «سعر الدولار الشهري وأسعار التصدير»."))
        self.tabs.addTab(w1, "قائمة الأسعار")
        # ======= تاب 2: الأصناف غير المسعّرة =======
        w2 = QWidget(); w2.setObjectName("tabpage"); w2.setStyleSheet("#tabpage{background:white}"); l2 = QVBoxLayout(w2)
        l2.addWidget(theme.hint("الأصناف النشطة (فرز أول وثاني) اللي لسه ملهاش سعر في القايمة — ضيف لها سطر في «قائمة الأسعار» بنفس المقاس والمواصفات."))
        bar2 = QHBoxLayout(); bar2.addStretch()
        bar2.addWidget(theme.btn("⬇ تصدير Excel", "excel", lambda: tt.export_view(self, self.miss, "أصناف التصدير بدون سعر"))); l2.addLayout(bar2)
        self.miss = cw.table(["المقاس", "المواصفات", "الفرز", "العدد"], (200, 300, 140, 90), multi=False); l2.addWidget(self.miss, 1)
        self.tabs.addTab(w2, "الأصناف غير المسعّرة")
        self.reload()

    def refresh(self): self.reload()

    def price_template(self):
        cur = [[r["sizes"], ex.SPECS[r["spec"]], r["label"], r["first"], r["second"]] for r in ex.price_rules()]
        imp.save_template(self, "قائمة أسعار التصدير", ex.PRICE_COLS, cur[:3], notes=(
            "كل سطر = مقاس + مواصفات. لو موجودين في القايمة السعر بيتحدّث، ولو جداد بيتضافوا — والباقي مش بيتمسح.",
            "المقاس يتكتب 60*30 (ولو أكتر من مقاس بنفس السعر: 60*20|60*14.5).",
            "المواصفات: " + " / ".join(ex.SPECS.values()) + ".",
            "السعر بالدولار للمتر. لو «ثاني» فاضي بيتحسب = أول − فرق الفرز التاني."), choices={"المواصفات": list(ex.SPECS.values())})

    def price_import(self):
        if imp.run(self, self.user, "قائمة أسعار التصدير", ex.import_price_rules): self.reload()

    def _put(self, r, rule):
        from PySide6.QtWidgets import QTableWidgetItem
        self.t.setItem(r, 0, QTableWidgetItem(rule["sizes"]))
        c = QComboBox()
        for k, t in ex.SPECS.items(): c.addItem(t, k)
        c.setCurrentIndex(max(0, c.findData(rule["spec"]))); c.setEnabled(self.can_edit); self.t.setCellWidget(r, 1, c)
        self.t.setItem(r, 2, QTableWidgetItem(rule.get("label", "")))
        priced = float(rule.get("first") or 0) > 0
        tint = QBrush(QColor("#ECFDF5" if priced else "#FFF7ED"))      # 🟩 مسعّر / 🟧 بدون سعر
        for col, k in ((3, "first"), (4, "second")):
            it = QTableWidgetItem(f"{float(rule[k]):.2f}"); it.setTextAlignment(Qt.AlignCenter); it.setBackground(tint); self.t.setItem(r, col, it)

    def reload(self, *_):
        ex.seed_price_rules_if_empty()
        rules = ex.price_rules(); self.t.setRowCount(len(rules))
        for r, rule in enumerate(rules): self._put(r, rule)
        for k, v in ex.surcharges().items(): self.sp[k].setValue(v)
        c = ex.price_coverage()
        pct = c["priced"] / c["total"] * 100 if c["total"] else 0
        gap = c["total"] - c["priced"]
        self.cov.setText(f"التطبيق على أصناف الفرز الأول والثاني: {c['priced']:,} من {c['total']:,} اتسعّروا من القايمة ({pct:.0f}%)"
                         + (f"  —  باقي {gap:,} صنف بدون سعر (شوف تاب «الأصناف غير المسعّرة»)" if gap else "  —  كله متسعّر ✓"))
        rows = [dict(id=i, size=m["size"], spec=ex.SPECS.get(m["spec"], m["spec"]), sorting=m["sorting"], n=m["n"])
                for i, m in enumerate(c["missing"])]
        cw.fill(self.miss, rows, [("size", "b"), ("spec", "r"), ("sorting", ""), ("n", "n")])

    def add_row(self):
        r = self.t.rowCount(); self.t.setRowCount(r + 1); self._put(r, dict(sizes="", spec="digital", label="", first=0, second=0))

    def del_row(self):
        r = self.t.currentRow()
        if r >= 0: self.t.removeRow(r)

    def save(self):
        if not sv.can(self.user, "exchange_rate"): theme.warn(self, "مالكش صلاحية تعديل أسعار التصدير."); return
        rows = []
        try:
            for r in range(self.t.rowCount()):
                g = lambda c: (self.t.item(r, c).text().strip() if self.t.item(r, c) else "")
                if not g(0): continue
                rows.append(dict(sizes=g(0).replace("×", "*").replace("x", "*"), spec=self.t.cellWidget(r, 1).currentData(), label=g(2),
                                 first=float(g(3) or 0), second=float(g(4) or 0)))
            if not theme.ask(self, f"تحفظ قائمة أسعار التصدير ({len(rows)} سطر)؟\nالتصاريح الجديدة هتاخد الأسعار دي، والقديمة مش هتتغير."): return
            ex.save_price_rules(rows, {k: d.value() for k, d in self.sp.items()}, self.user.username)
        except ValueError as e: theme.warn(self, str(e)); return
        theme.info(self, "اتحفظت قائمة أسعار التصدير ✓", "تم"); self.reload()
