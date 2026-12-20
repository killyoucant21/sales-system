"""مبيعات التصدير — دليل الوكلاء والعملاء الدوليين."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QDialog, QFormLayout, QLineEdit, QComboBox, QCheckBox, QLabel, QPushButton,
                               QTableWidgetItem, QDoubleSpinBox, QDateEdit, QFrame)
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
            tb.addWidget(theme.btn("تعطيل المختار", "", lambda: self.toggle(False)))
            tb.addWidget(theme.btn("تنشيط المختار", "", lambda: self.toggle(True)))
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
        from PySide6.QtWidgets import QFileDialog
        p, _ = QFileDialog.getSaveFileName(self, "تصدير Excel", "دليل وكلاء التصدير.xlsx", "Excel (*.xlsx)")
        if not p: return
        try: tt.write_xlsx(p, "الوكلاء الدوليين", ex.AGENT_COLS, ex.agents_export_rows(self.rows))
        except PermissionError: theme.warn(self, "الملف مفتوح في Excel — اقفله وجرّب تاني"); return
        theme.info(self, f"اتصدّر {len(self.rows):,} وكيل في:\n{p}", "تم التصدير")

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
        tt.print_html(self, "دليل الوكلاء والعملاء الدوليين", tt.table_html("دليل الوكلاء والعملاء الدوليين", head, rows), landscape=True)



# ====================================================================== سعر صرف العملة (الدولار)
class ExchangeRatePage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        self.can_edit = sv.can(user, "export_sales")
        top = QFrame(); top.setObjectName("banner"); top.setStyleSheet("QFrame#banner{background:#1E293B}")
        th = QHBoxLayout(top); th.setContentsMargins(28, 20, 28, 20); tv = QVBoxLayout()
        a = QLabel("$ سعر الدولار اليوم"); a.setStyleSheet("color:#CBD5E1;font-size:12pt;background:transparent"); tv.addWidget(a)
        self.big = QLabel(""); self.big.setStyleSheet("color:#38BDF8;font-size:40pt;font-weight:bold;background:transparent"); tv.addWidget(self.big)
        self.meta = QLabel(""); self.meta.setStyleSheet("color:#CBD5E1;background:transparent"); tv.addWidget(self.meta)
        th.addLayout(tv, 1)
        if self.can_edit:
            fb = theme.btn("↻ جلب السعر من الإنترنت (API)", "", self.fetch); fb.setMinimumHeight(46); th.addWidget(fb)
        v.addWidget(top)
        row = QHBoxLayout(); row.setSpacing(16)
        ff, fl = theme.card(); fl.addWidget(theme.h2("✎ تحديث سعر العملة"))
        f = QFormLayout(); self.new = QDoubleSpinBox(); self.new.setRange(0, 1000); self.new.setDecimals(2); self.new.setSuffix(" ج.م"); self.new.setMinimumHeight(40)
        self.d = QDateEdit(QDate.currentDate()); self.d.setCalendarPopup(True); self.d.setDisplayFormat("yyyy-MM-dd"); self.d.setMinimumHeight(40)
        f.addRow("السعر الجديد *", self.new); f.addRow("تاريخ التحديث *", self.d); fl.addLayout(f)
        sb = theme.btn("💾 حفظ التحديث", "primary", self.save); sb.setMinimumHeight(44); sb.setEnabled(self.can_edit); fl.addWidget(sb)
        fl.addWidget(theme.hint("السعر ده بيتحط تلقائي في كل تصريح تصدير جديد، والتصريح بيحفظ السعر بتاعه وقت ما اتعمل.")); fl.addStretch()
        row.addWidget(ff, 1)
        hf, hl = theme.card(); hh = QHBoxLayout(); hh.addWidget(theme.h2("⟲ سجل التحديثات السابقة")); hh.addStretch()
        self.cnt = QLabel(""); self.cnt.setStyleSheet("background:#2563EB;color:white;border-radius:8px;padding:2px 10px;font-weight:bold"); hh.addWidget(self.cnt)
        hh.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "سجل سعر الدولار"))); hl.addLayout(hh)
        self.t = cw.table(["السعر", "التغيير", "التاريخ", "وقت التسجيل", "المستخدم", "المصدر"], (110, 90, 110, 150, 120, 80)); hl.addWidget(self.t)
        row.addWidget(hf, 2); v.addLayout(row, 1); self.reload()

    def refresh(self): self.reload()

    def reload(self, *_):
        r = ex.current_rate()
        self.big.setText(f"{r['rate']:,.2f}"); self.new.setValue(r["rate"])
        self.meta.setText(f"📅 تاريخ التحديث: {r['date']:%Y-%m-%d}    👤 آخر تحديث بواسطة: {r['by']}" if r["date"] else "لسه متسجلش سعر — اكتب سعر الدولار واحفظه")
        rows = ex.rate_history(); self.cnt.setText(str(len(rows)))
        cw.fill(self.t, rows, [("rate", "b"), (lambda x: "" if x["change"] is None else (f"▲ {x['change']:,.2f}" if x["change"] > 0 else f"▼ {abs(x['change']):,.2f}" if x["change"] < 0 else "—"), ""),
                               ("date", "d"), ("at", "t"), ("by", ""), ("source", "")])
        for i, x in enumerate(rows):
            if x["change"]: self.t.item(i, 1).setForeground(Qt.red if x["change"] > 0 else Qt.darkGreen)

    def save(self):
        try: ex.set_rate(self.new.value(), self.d.date().toPython(), self.user.username)
        except ValueError as e: theme.warn(self, str(e)); return
        theme.info(self, f"اتحفظ سعر الدولار: {self.new.value():,.2f} ج.م", "تم"); self.reload()

    def fetch(self):
        try: r = ex.fetch_rate_online()
        except RuntimeError as e: theme.warn(self, str(e)); return
        if theme.ask(self, f"السعر من الإنترنت دلوقتي: {r:,.2f} ج.م للدولار\nأحفظه كسعر النهارده؟"):
            ex.set_rate(r, None, self.user.username, "API"); self.reload()


# ====================================================================== تصاريح مبيعات التصدير
from .permits_page import PermitsPage   # noqa: E402

EXPORT_HEAD = ["رقم التصريح", "التاريخ", "كود الوكيل", "العميل الدولي", "الدولة", "نوع التصريح", "الكراتين", "الأمتار م2",
               "الإجمالي ($)", "سعر الصرف", "المعادل (ج.م)", "الحالة", "المسؤول", "وقت الاعتماد"]
EXPORT_COLS = [("number", "b"), ("date", "d"), ("agent_code", ""), ("customer", "r"), ("country", ""), ("sale_type", ""), ("boxes", "n"),
               ("meters", "n"), (lambda r: f"$ {r['total']:,.2f}", ""), ("rate", "n"), ("total_egp", "m"), ("status", "s"), ("created_by", ""), ("approved_at", "t")]


class ExportPermitsPage(PermitsPage):
    CHANNEL = "export"; TITLE = "تصاريح البيع للتصدير"; COLOR = EXPORT_COLOR
    SUB = "تصريح التصدير بالدولار على دليل الوكلاء الدوليين ← إذن مخزن تصدير (CPS) ← مكتب الأمن ← فواتير التصدير"

    def __init__(self, user):
        super().__init__(user)
        if self.b_new: self.b_new.setText("+ تصريح تصدير جديد")
        for b in self.findChildren(QPushButton):
            if b.text() == "إرسال للاعتماد": b.setText("اعتماد المختار"); b.clicked.disconnect(); b.clicked.connect(self.approve_now)
        self.t.setColumnCount(len(EXPORT_HEAD)); self.t.setHorizontalHeaderLabels(EXPORT_HEAD)
        for i, w in enumerate((100, 95, 85, 260, 90, 140, 75, 85, 110, 75, 120, 130, 90)): self.t.setColumnWidth(i, w)
        self.reload()

    def reload(self, *_):
        if not hasattr(self, "t") or self.t.columnCount() != len(EXPORT_HEAD): return super().reload()
        d1, d2 = self.dr.range()
        rows = cy.permits_list(d1, d2, self.st.currentData(), self.q.text(), self.CHANNEL)
        cw.fill(self.t, rows, EXPORT_COLS)
        allr = cy.permits_list(None, None, "", "", self.CHANNEL)
        live = [r for r in allr if r["status"] != cy.P_CANCEL]
        self.k.set([("إجمالي التصاريح", len(allr), "#0F172A"), ("مسودة", sum(r["status"] == cy.P_DRAFT for r in allr), "#475569"),
                    ("معتمدة", sum(r["status"] in (cy.P_APPROVED, cy.P_PARTIAL) for r in allr), theme.GREEN),
                    ("تم التسليم", sum(r["status"] == cy.P_DONE for r in allr), "#1D4ED8"),
                    ("إجمالي ($)", f"{sum(r['total'] for r in live):,.0f}", "#2563EB"), ("سعر الصرف", f"{ex.current_rate()['rate']:,.2f}", theme.AMBER)])
        self.sum.setText(f"{len(rows)} تصريح — $ {sum(r['total'] for r in rows if r['status'] != cy.P_CANCEL):,.2f}")

    def approve_now(self):
        ids = cw.selected_ids(self.t)
        if not ids: theme.info(self, "اختار تصريح أو أكتر"); return
        n = 0
        for i in ids:
            try: cy.instant_approve(i, self.user.username); n += 1
            except ValueError: pass
        theme.info(self, f"اتعتمد {n} تصريح — جاهزين للصرف في مخزن التصدير.", "تم"); self.reload()
