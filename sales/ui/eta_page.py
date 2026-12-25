"""قسم «الفواتير الإلكترونية»:
- تبويب «فواتير البرنامج»: حالة كل فاتورة ومرتجع عند المصلحة، إرسال/إعادة إرسال، تحميل PDF، فتح على البوابة.
- تبويب «إرسال من ملف Excel»: نفس برنامج الفاتورة الإلكترونية القديم (ملف فيه شيت الفواتير وشيت البنود) — بيمضي بالتوكن اللي في الجهاز ده.
"""
import os, datetime as dt
from PySide6.QtCore import Qt, QDate, QUrl
from PySide6.QtGui import QDesktopServices, QColor, QBrush
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit, QComboBox, QDateEdit, QTabWidget,
                               QTableWidget, QTableWidgetItem, QAbstractItemView, QHeaderView, QFileDialog, QPlainTextEdit,
                               QInputDialog, QApplication, QCheckBox, QTableWidgetSelectionRange)
from .. import services as sv, eta_bridge
from . import theme, table_tools as tt
from .icons import icon, pixmap

STATUSES = ["كل الحالات", "لم ترسل", "في الانتظار", "Submitted", "Valid", "مرفوضة"]
PORTAL = {"prod": "https://invoicing.eta.gov.eg/documents/{}", "preprod": "https://preprod.invoicing.eta.gov.eg/documents/{}"}


def account_box():
    """اختيار الشركة والبيئة (من حسابات الضرائب على الجهاز ده)"""
    comp = QComboBox(); env = QComboBox(); env.addItem("تجريبي (preprod)", "preprod"); env.addItem("فعلي (prod)", "prod")
    try: comp.addItems(eta_bridge.companies())
    except Exception: pass
    try:
        t = sv.eta_target()
        if t["company"]: comp.setCurrentText(t["company"])
        env.setCurrentIndex(max(0, env.findData(t["env"])))
    except Exception: pass
    return comp, env


from PySide6.QtCore import Signal, QThread
from PySide6.QtWidgets import QDialog, QProgressBar


class _SendWorker(QThread):
    """بيمضي ويبعت الفواتير واحدة واحدة عشان يبان التقدم ويقدر يقف في النص"""
    step = Signal(int, str); line = Signal(str); done = Signal(list, str)

    def __init__(self, s, invs, pin):
        super().__init__(); self.s, self.invs, self.pin = s, invs, pin; self.stop = False

    def run(self):
        from eta.engine import send
        import eta.engine as _en
        _en.DATE_MODE = "today"          # ملف الإكسيل: زي برنامج الفاتورة الإلكترونية — دايماً بتاريخ ووقت الإرسال
        from eta.token import TokenSigner, PinError
        res, err = [], ""
        try:
            with TokenSigner(self.s.pkcs11_dll, self.pin, self.s.cert_thumbprint) as sg:
                for k, inv in enumerate(self.invs, 1):
                    if self.stop: err = "STOP"; break
                    self.step.emit(k, inv.internal_id)
                    res += send(self.s, [inv], sg, self.line.emit)
        except PinError as e: err = "PIN:" + str(e)
        except Exception as e: err = str(e)
        self.done.emit(res, err)


class SendProgressDialog(QDialog):
    """«جاري التوقيع والرفع إلى مصلحة الضرائب» — زي البرنامج القديم، وفيها زرار إيقاف"""
    def __init__(self, parent, s, invs, pin):
        super().__init__(parent); self.setWindowTitle("إرسال للضرائب"); self.setModal(True); self.setMinimumWidth(560)
        self.setWindowFlag(Qt.WindowCloseButtonHint, False)
        self.setStyleSheet("QDialog{background:#0F172A} QLabel{background:transparent;color:white}")
        v = QVBoxLayout(self); v.setContentsMargins(30, 26, 30, 26); v.setSpacing(14)
        t = QLabel("⚡ جاري التوقيع والرفع إلى مصلحة الضرائب"); t.setAlignment(Qt.AlignCenter); t.setStyleSheet("font-size:15pt;font-weight:bold"); v.addWidget(t)
        env = "الفعلي (LIVE)" if s.env == "prod" else "التجريبي"
        e = QLabel(f"على {env}"); e.setAlignment(Qt.AlignCenter); e.setStyleSheet(f"color:{'#FCA5A5' if s.env == 'prod' else '#FCD34D'};font-weight:bold"); v.addWidget(e)
        self.bar = QProgressBar(); self.bar.setRange(0, len(invs)); self.bar.setValue(0); self.bar.setTextVisible(True); self.bar.setFormat("%v من %m")
        self.bar.setStyleSheet("QProgressBar{background:#1E293B;border:1px solid #334155;border-radius:8px;color:white;text-align:center;height:22px}"
                               "QProgressBar::chunk{background:#38BDF8;border-radius:7px}")
        v.addWidget(self.bar)
        self.now = QLabel("بيجهّز التوكن…"); self.now.setAlignment(Qt.AlignCenter); self.now.setStyleSheet("color:#38BDF8;font-weight:bold;font-size:11.5pt"); v.addWidget(self.now)
        w = QLabel("🔒 يرجى عدم فصل فلاشة التوقيع (USB Token)"); w.setAlignment(Qt.AlignCenter); w.setStyleSheet("color:#CBD5E1"); v.addWidget(w)
        self.stop_b = theme.btn("⏹  إيقاف عملية الإرسال", "danger", self.ask_stop); self.stop_b.setMinimumHeight(46)
        self.stop_b.setStyleSheet("QPushButton{background:#DC2626;color:white;border:none;border-radius:10px;font-weight:bold;font-size:11pt;padding:0 24px}"
                                  "QPushButton:disabled{background:#7F1D1D;color:#FCA5A5}")
        h = QHBoxLayout(); h.addStretch(); h.addWidget(self.stop_b); h.addStretch(); v.addLayout(h)
        self.n = len(invs); self.res, self.err = [], ""
        self.w = _SendWorker(s, invs, pin)
        self.w.step.connect(self.on_step); self.w.line.connect(lambda m: parent.L(m) if hasattr(parent, "L") else None)
        self.w.done.connect(self.on_done); self.w.start()

    def on_step(self, k, num):
        self.bar.setValue(k - 1); self.now.setText(f"⚡ جاري توقيع ورفع الفاتورة #{num}   ({k} من {self.n})")

    def ask_stop(self):
        self.w.stop = True; self.stop_b.setEnabled(False); self.stop_b.setText("هيقف بعد الفاتورة اللي شغالة دلوقتي…")

    def on_done(self, res, err):
        self.res, self.err = res, err; self.bar.setValue(len(res)); self.accept()

    def reject(self):          # Esc = إيقاف (مش قفل فجأة في نص التوقيع)
        self.ask_stop()


class TypeSelector(QWidget):
    """اختيار نوع الفواتير: الاتنين / مبيعات محلي / تصدير (/ مرتجعات) — أزرار واضحة بدل قايمة"""
    changed = Signal()
    OPTS = [("all", "الاتنين (محلي + تصدير)", "invoice", "#0F766E"), ("local", "مبيعات محلي بس", "invoice", "#0D9488"),
            ("export", "تصدير بس", "globe", "#2563EB")]

    def __init__(self, with_returns=False):
        super().__init__(); self.setStyleSheet("background:transparent")
        from PySide6.QtWidgets import QPushButton, QButtonGroup
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(8)
        a = QLabel("نوع الفواتير:"); a.setStyleSheet("font-weight:bold"); h.addWidget(a)
        self.g = QButtonGroup(self); self.b = {}
        opts = self.OPTS + ([("return", "مرتجعات بس", "return", "#B91C1C")] if with_returns else [])
        for key, text, ic, col in opts:
            b = QPushButton("  " + text); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setIcon(icon(ic, col, 16)); b.setMinimumHeight(34)
            b.setStyleSheet(f"QPushButton{{background:white;border:2px solid #CBD5E1;border-radius:9px;font-weight:600;color:#334155;padding:0 12px}}"
                            f"QPushButton:checked{{background:{col};border-color:{col};color:white}}")
            self.g.addButton(b); self.b[key] = b; h.addWidget(b); b.clicked.connect(lambda *_: self.changed.emit())
        self.b["all"].setChecked(True); h.addStretch()

    def key(self):
        return next(k for k, b in self.b.items() if b.isChecked())

    def value(self):
        """(kind, channel) لـ eta_documents"""
        return {"all": ("", ""), "local": ("sale", "local"), "export": ("sale", "export"), "return": ("return", "")}[self.key()]


def edit_invoice_gs1(parent, invoice_id):
    """تعديل GS1 لأصناف فاتورة (حتى لو نهائية أو مرفوضة) — وبعدها عرض الإرسال"""
    info = sv.invoice_gs1_lines(invoice_id)
    if info["eta"] in sv.ETA_LOCKED:
        theme.warn(parent, f"الفاتورة {info['number']} حالتها «{info['eta']}» — مينفعش تتعدّل دلوقتي"); return False
    from .gs1_dialog import Gs1Dialog
    d = Gs1Dialog(info["lines"], parent, f"تعديل GS1 — {info['number']}", "احفظ الأكواد في كتالوج الأصناف كمان")
    if not d.exec() or not d.result: return False
    try: n = sv.set_invoice_gs1(invoice_id, d.result, d.extra_checked)
    except ValueError as e: theme.warn(parent, str(e)); return False
    if info["status"] == "نهائية" and theme.ask(parent, f"اتعدّل GS1 في {n} سطر.\nتبعت الفاتورة {info['number']} للضرائب دلوقتي؟"):
        r = sv.queue_eta([invoice_id])
        if r["queued"]: theme.info(parent, "اتحطّت في طابور الإرسال — وسيط التوقيع هيبعتها.", "تم")
        else: theme.warn(parent, "\n".join(r["errors"]))
    return True


class EtaPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(28, 22, 28, 22); v.setSpacing(14)
        from . import cycle_widgets as cw
        v.addWidget(cw.banner("الفواتير الإلكترونية", "متابعة كل الفواتير والمرتجعات عند مصلحة الضرائب، والإرسال من ملفات Excel زي البرنامج القديم", [], "#5B21B6"))
        v.addWidget(self.build_target())
        self.kpi = QGridLayout(); self.kpi.setSpacing(12); v.addLayout(self.kpi)
        v.addWidget(self.build_legend())
        self.tabs = QTabWidget(); self.tabs.setStyleSheet(
            "QTabWidget::pane{border:1px solid #E2E8F0;border-radius:14px;background:white;top:-1px}"
            "QTabBar::tab{background:transparent;padding:10px 22px;font-weight:600;color:#64748B;border:none}"
            "QTabBar::tab:selected{color:#0F766E;border-bottom:3px solid #0F766E}")
        self.tabs.addTab(self.build_docs(), icon("invoice", theme.PRIMARY), "فواتير البرنامج")
        self.tabs.addTab(self.build_excel(), icon("upload", theme.PRIMARY), "إرسال من ملف Excel")
        v.addWidget(self.tabs, 1)
        self.reload()

    # ================================================================== فواتير البرنامج
    def build_docs(self):
        w = QWidget(); w.setObjectName("tabpage"); w.setStyleSheet("#tabpage{background:white}"); v = QVBoxLayout(w); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(10)
        bar = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث (F2): رقم الفاتورة / العميل / UUID / الرقم الضريبي / النوع"); bar.addWidget(self.q, 1)
        today = QDate.currentDate()
        from . import cycle_widgets as cw
        # تاريخ من/إلى بالشكل الجديد + أزرار (السابق/أمس/أول أمس/التالي) بدل القديم
        self.dr = cw.DateRange(days_back=today.day() - 1, on_change=self.reload)
        self.d1 = self.dr.d1; self.d2 = self.dr.d2        # توافق مع باقي الكود
        bar.addWidget(self.dr)
        self.st = QComboBox(); self.st.addItems(STATUSES); bar.addWidget(self.st)
        v.addLayout(bar)
        self.kindsel = TypeSelector(with_returns=True); self.kindsel.changed.connect(self.reload); v.addWidget(self.kindsel)
        b2 = QHBoxLayout()
        sb = theme.btn("إرسال المعلَّم للضرائب", "primary", self.send); sb.setIcon(icon("send", "white")); b2.addWidget(sb)
        b2.addWidget(theme.btn("إرسال كل اللي «لم ترسل»", "", self.send_all))
        b2.addWidget(theme.btn("تعديل GS1", "", self.edit_gs1)); b2.addWidget(theme.btn("شيل من الانتظار", "", self.unqueue)); b2.addWidget(theme.btn("فك «جاري الإرسال»", "", self.unstick))
        b2.addWidget(theme.btn("فتح على بوابة المصلحة", "", self.portal)); b2.addWidget(theme.btn("تحميل PDF من المصلحة", "", self.pdf))
        b2.addStretch()
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "الفواتير الإلكترونية")))
        b2.addWidget(theme.btn("طباعة", "", lambda: tt.print_view(self, self.t, "الفواتير الإلكترونية",
                                                                f"من {self.d1.date().toString('yyyy-MM-dd')} إلى {self.d2.date().toString('yyyy-MM-dd')}")))
        v.addLayout(b2)
        self.t = QTableWidget(0, 10)
        self.t.setHorizontalHeaderLabels(["الرقم", "النوع", "التاريخ", "العميل", "الرقم الضريبي", "الإجمالي", "حالة الضرائب", "البيئة", "UUID", "ملاحظات الرد"])
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows); self.t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers); self.t.verticalHeader().setVisible(False); self.t.verticalHeader().setDefaultSectionSize(42)
        self.t.setAlternatingRowColors(True); self.t.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.t.setMinimumHeight(600)      # الجدول يبان كبير وواضح مش مضغوط تحت الكروت
        self.t.horizontalHeader().setMinimumSectionSize(70)
        for i, wd in enumerate((90, 110, 95, 0, 110, 110, 180, 70, 150, 240)):
            if wd: self.t.setColumnWidth(i, wd)
        from . import cycle_widgets as cw
        self.chk = cw.CheckBar(self.t, "المعلَّم للإرسال"); v.addWidget(self.chk)
        v.addWidget(self.t, 1)
        self.sum = theme.hint(""); v.addWidget(self.sum)
        self.q.textChanged.connect(self.reload); self.st.currentIndexChanged.connect(self.reload)
        # تواريخ DateRange موصّلة بالفعل بـ on_change=self.reload
        from PySide6.QtGui import QShortcut, QKeySequence       # F2 = يفتح قايمة اختيار الفاتورة (رقم/نوع/تاريخ/عميل)
        QShortcut(QKeySequence("F2"), self, activated=self.pick_general)
        return w

    def pick_general(self):
        """F2: قايمة اختيار بكل الفواتير — الرقم العام + النوع + التاريخ + العميل، وتختار منها"""
        import datetime as _dt
        from . import cycle_widgets as cw
        docs = sv.eta_documents(_dt.date(2000, 1, 1), _dt.date(2100, 1, 1), "", "", "", "")
        if not docs:
            self.q.setFocus(); self.q.selectAll(); return
        items = []
        for d in docs:
            kindtxt = "مرتجع" if d["kind"] == "return" else ("تصدير" if d["channel"] == "export" else "مبيعات محلي")
            items.append((f"{d['number']}   —   {kindtxt}   —   {d['date']:%Y-%m-%d}   —   {d['customer']}", d["number"]))
        dlg = cw.PickFromList(self, "اختَر فاتورة (رقم عام / نوع / تاريخ / عميل)", items, "ابحث برقم الفاتورة / العميل / النوع…")
        if dlg.exec() and dlg.picked:
            self.dr.all.setChecked(True)            # اعرض كل التواريخ عشان الفاتورة تبان مهما كان تاريخها
            self.q.setText(dlg.picked)              # فلترة على رقم الفاتورة → reload تلقائي

    # ---------- اختيار الشركة والبيئة (تجريبي / فعلي)
    def build_target(self):
        from PySide6.QtWidgets import QFrame, QPushButton, QButtonGroup
        f = QFrame(); f.setObjectName("target"); h = QHBoxLayout(f); h.setContentsMargins(16, 10, 16, 10); h.setSpacing(10)
        a = QLabel("الإرسال رايح على:"); a.setStyleSheet("font-weight:bold;font-size:11pt;background:transparent"); h.addWidget(a)
        h.addWidget(QLabel("الشركة")); self.t_comp = QComboBox(); self.t_comp.setMinimumWidth(240)
        try: self.t_comp.addItems(eta_bridge.companies())
        except Exception: pass
        h.addWidget(self.t_comp)
        h.addSpacing(10); h.addWidget(QLabel("البيئة"))
        self.envg = QButtonGroup(self); self.envb = {}
        for key, text, ic, col in (("preprod", "  تجريبي", "flask", "#B45309"), ("prod", "  فعلي", "send", "#B91C1C")):
            b = QPushButton(text); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setIcon(icon(ic, col, 18)); b.setMinimumHeight(38); b.setMinimumWidth(120)
            b.setStyleSheet(f"QPushButton{{background:white;border:2px solid #CBD5E1;border-radius:10px;font-weight:bold;color:#334155;padding:0 14px}}"
                            f"QPushButton:checked{{background:{col};border-color:{col};color:white}}")
            self.envg.addButton(b); self.envb[key] = b; h.addWidget(b)
        self.t_note = QLabel(""); self.t_note.setStyleSheet("background:transparent;font-weight:600"); h.addWidget(self.t_note, 1)
        # ---- مربع احتياطي: إرسال بتاريخ اليوم (فاضي = بتاريخ الفاتورة)
        from PySide6.QtWidgets import QCheckBox
        self.today_cb = QCheckBox("📅 إرسال بتاريخ اليوم (احتياطي)")
        self.today_cb.setToolTip("فاضي (العادي): الفواتير بتتبعت بتاريخها.\nمتعلّم: أي فاتورة تتبعت بتاريخ ووقت الإرسال (النهارده) — للاستخدام لو حصلت مشكلة.")
        self.today_cb.setStyleSheet("QCheckBox{background:transparent;font-weight:bold;color:#6D28D9;font-size:10.5pt} QCheckBox:checked{color:#B91C1C}")
        self.today_cb.setChecked((sv.get_setting("eta_send_today", "0") or "0") == "1")
        self.today_cb.toggled.connect(self.set_today_mode); h.addWidget(self.today_cb)
        t = sv.eta_target()
        if t["company"]: self.t_comp.setCurrentText(t["company"])
        self.envb.get(t["env"], self.envb["preprod"]).setChecked(True); self._paint_target(f)
        self.t_frame = f
        self.envb["preprod"].clicked.connect(lambda: self.set_target("preprod")); self.envb["prod"].clicked.connect(lambda: self.set_target("prod"))
        self.t_comp.currentIndexChanged.connect(lambda *_: self.set_target(self.env_now(), quiet=True))
        return f

    def set_today_mode(self, on):
        sv.set_settings({"eta_send_today": "1" if on else "0"})
        from .. import eta_bridge as _eb
        _eb.apply_date_mode()
        if on: theme.info(self, "اتعلّم «إرسال بتاريخ اليوم»: الفواتير اللي هتتبعت من دلوقتي هتاخد تاريخ ووقت الإرسال.\nشيل العلامة لما تخلص عشان يرجع للعادي.", "تنبيه")

    def env_now(self):
        return "prod" if self.envb["prod"].isChecked() else "preprod"

    def _paint_target(self, f=None):
        f = f or self.t_frame; prod = self.env_now() == "prod"
        f.setStyleSheet("QFrame#target{background:%s;border:2px solid %s;border-radius:14px}" % (("#FEF2F2", "#FCA5A5") if prod else ("#FFFBEB", "#FCD34D")))
        self.t_note.setText("🔴 فعلي — الفواتير بتتبعت رسمي لمصلحة الضرائب" if prod else "🧪 تجريبي — للتجربة بس، مش بتتحسب عند المصلحة")
        self.t_note.setStyleSheet(f"background:transparent;font-weight:bold;color:{'#B91C1C' if prod else '#B45309'}")

    def set_target(self, env, quiet=False):
        old = sv.eta_target()
        if env == "prod" and old["env"] != "prod" and not quiet:
            if not theme.ask(self, f"تحويل الإرسال لـ «فعلي» على شركة «{self.t_comp.currentText()}»؟\n\nأي فاتورة هتتبعت من دلوقتي هتروح رسمي لمصلحة الضرائب."):
                self.envb[old["env"]].setChecked(True); return
        try: sv.set_eta_target(self.t_comp.currentText(), env, self.user)
        except PermissionError as e:
            theme.warn(self, str(e)); self.envb[old["env"]].setChecked(True); return
        if hasattr(self, "env"):                     # تبويب الإكسل يمشي على نفس الاختيار
            self.env.setCurrentIndex(max(0, self.env.findData(env)))
            if self.comp.findText(self.t_comp.currentText()) >= 0: self.comp.setCurrentText(self.t_comp.currentText())
        self._paint_target(); self.reload()

    # ---------- دليل ألوان الحالات
    def build_legend(self):
        from PySide6.QtWidgets import QFrame
        f = QFrame(); f.setObjectName("legend"); f.setStyleSheet("QFrame#legend{background:white;border:1px solid #E2E8F0;border-radius:12px}")
        h = QHBoxLayout(f); h.setContentsMargins(14, 8, 14, 8); h.setSpacing(18)
        a = QLabel("دليل الألوان:"); a.setStyleSheet("font-weight:bold;color:#334155"); h.addWidget(a)
        for st, desc in (("Valid", "معتمدة عند المصلحة"), ("Submitted", "اتبعتت ومستنية رد المصلحة"), ("Invalid", "فيها مشكلة — شوف «ملاحظات الرد»"),
                         ("", "لسه متبعتتش"), ("في الانتظار", "الوسيط هيبعتها")):
            h.addWidget(theme.pill(st)); d = QLabel(desc); d.setStyleSheet("color:#64748B;font-size:9pt"); h.addWidget(d)
        h.addStretch(); return f

    def kpi_card(self, idx, title, value, tint, color, ic, sub=""):
        # كروت مُصغّرة (ارتفاع أقل) عشان الجدول ياخد أكبر مساحة ممكنة من الشاشة
        f, l = theme.card(); f.setMaximumHeight(58)
        try: l.setContentsMargins(8, 3, 8, 3)
        except Exception: pass
        h = QHBoxLayout(); h.setSpacing(6); b = QLabel(); b.setFixedSize(26, 26); b.setAlignment(Qt.AlignCenter); b.setPixmap(pixmap(ic, color, 15))
        b.setStyleSheet(f"background:{tint};border-radius:7px"); h.addWidget(b)
        c = QVBoxLayout(); c.setSpacing(0); a = QLabel(title); a.setStyleSheet("color:#475569;font-size:7.5pt"); n = QLabel(value); n.setStyleSheet(f"font-size:13pt;font-weight:bold;color:{color}")
        c.addWidget(a); c.addWidget(n)
        if sub: s_ = QLabel(sub); s_.setStyleSheet("color:#94A3B8;font-size:7pt"); c.addWidget(s_)
        h.addLayout(c, 1); l.addLayout(h); self.kpi.addWidget(f, idx // 4, idx % 4)

    def reload(self, *_):
        while self.kpi.count():
            wd = self.kpi.takeAt(0).widget()
            if wd: wd.hide(); wd.setParent(None); wd.deleteLater()
        env = self.env_now() if hasattr(self, "envb") else "preprod"; envt = "فعلي" if env == "prod" else "تجريبي"
        k = sv.eta_dashboard(env)
        self.kpi_card(0, "اتبعت النهارده", str(k["sent_today"]), "#EDE9FE", "#6D28D9", "send", f"{k['today_value']:,.2f} ج.م — {envt}")
        self.kpi_card(1, "إجمالي الفواتير المُرسلة", str(k["today_total"]), "#E0F2FE", "#0369A1", "invoice", f"على {envt}")
        self.kpi_card(2, "مبيعات محلي اتبعتت النهارده", str(k["today_local"]), "#CCFBF1", "#0F766E", "invoice")
        self.kpi_card(3, "تصدير اتبعت النهارده", str(k["today_export"]), "#DBEAFE", "#1D4ED8", "globe")
        self.kpi_card(4, "تم الإرسال (الكل)", str(k["sent"]), "#DBEAFE", "#1D4ED8", "plane", f"منهم {k['submitted']} جاري المراجعة — {envt}")
        self.kpi_card(5, "في انتظار الإرسال", str(k["pending"]), "#FEF3C7", "#B45309", "hourglass", "لم تُرسل + في الطابور")
        self.kpi_card(6, "مقبولة (Valid)", str(k["valid"]), "#D1FAE5", "#047857", "check", f"على {envt}")
        self.kpi_card(7, "مرفوضة / أخطاء", str(k["rejected"]), "#FEE2E2", "#B91C1C", "x", "شوف «ملاحظات الرد»")
        if not hasattr(self, "t"): return
        st = self.st.currentText(); st = "" if st == "كل الحالات" else st
        kind, ch = self.kindsel.value()
        import datetime as _dt
        a, b = (self.dr.range() if hasattr(self, "dr") else (self.d1.date().toPython(), self.d2.date().toPython()))
        if a is None: a, b = _dt.date(2000, 1, 1), _dt.date(2100, 1, 1)      # «كل التواريخ»
        rows = sv.eta_documents(a, b, st, kind, self.q.text().strip(), ch)
        from . import cycle_widgets as cw
        self.t.blockSignals(True); self.t.setRowCount(0); self.t.setRowCount(len(rows)); tot = 0
        for r, d in enumerate(rows):
            vals = (d["number"], "مرتجع" if d["kind"] == "return" else ("تصدير" if d["channel"] == "export" else "مبيعات محلي"), f"{d['date']:%Y-%m-%d}", d["customer"], d["tax_id"],
                    f"{d['total']:,.2f}", theme.PILL.get(d["eta"], (d["eta"],))[0], {"prod": "فعلي", "preprod": "تجريبي"}.get(d["env"], ""), d["uuid"], d["err"])
            for c_, val in enumerate(vals):
                it = QTableWidgetItem(val or "")
                if c_ == 6: it.setForeground(Qt.transparent)
                if c_ == 9 and val: it.setToolTip(val); it.setForeground(QBrush(QColor(theme.RED)))
                self.t.setItem(r, c_, it)
            self.t.item(r, 0).setData(Qt.UserRole, d["id"]); self.t.item(r, 0).setData(Qt.UserRole + 1, d)
            if d["eta"] in ("", "Invalid", "Rejected", "Error", "في الانتظار", "جاري الإرسال"): cw.make_checkable(self.t.item(r, 0))   # اللي ينفع يتبعت أو يتشال من الطابور
            self.t.setCellWidget(r, 6, theme.pill(d["eta"])); tot += d["total"] if d["kind"] == "sale" else -d["total"]
        self.t.blockSignals(False); self.chk.update()
        self.sum.setText(f"{len(rows)} مستند — الصافي {tot:,.2f} ج.م — الإرسال الفعلي بيعمله «وسيط التوقيع» على جهاز التوكن")

    def refresh(self): self.reload()

    def selected(self):
        """المعلَّم بالتشيك بوكس — ولو مفيش حاجة معلَّمة: الصفوف المحددة"""
        from . import cycle_widgets as cw
        rows = cw.checked_rows(self.t) or sorted({i.row() for i in self.t.selectedIndexes()})
        return [self.t.item(r, 0).data(Qt.UserRole + 1) for r in rows]

    def check_gs1(self, ids):
        """قبل الإرسال: لو فيه أصناف من غير GS1 تظهر كلها مرة واحدة تكمّلها، وبعدين الإرسال"""
        miss = sv.missing_gs1(ids)
        if not miss: return True
        from .gs1_dialog import Gs1Dialog
        rows = [(code, f"{desc}   —   في: {'، '.join(nums[:4])}{' …' if len(nums) > 4 else ''}", "") for code, (desc, nums) in miss.items()]
        nf = len({n for _, nums in miss.values() for n in nums})
        d = Gs1Dialog(rows, self, f"قبل الإرسال: {len(miss)} صنف من غير GS1 في {nf} فاتورة")
        if d.exec() and d.result:
            sv.apply_gs1_to_invoices(ids, d.result)
        left = sv.missing_gs1(ids)
        if left:
            bad = len({n for _, nums in left.values() for n in nums})
            return theme.ask(self, f"لسه فيه {len(left)} صنف من غير GS1 في {bad} فاتورة — الفواتير دي مش هتتبعت.\nتبعت الباقي؟")
        return True

    def _perm_send(self, channels):
        """صلاحيات الإرسال المنفصلة: محلي / تصدير (المدير بيعدّي الكل)."""
        if any(c == "local" for c in channels) and not sv.can(self.user, "eta_send_local"):
            theme.warn(self, "مالكش صلاحية «إرسال فواتير المبيعات المحلي للضرائب»."); return False
        if any(c == "export" for c in channels) and not sv.can(self.user, "eta_send_export"):
            theme.warn(self, "مالكش صلاحية «إرسال فواتير التصدير للضرائب»."); return False
        return True

    def send(self):
        ds = self.selected()
        if not ds: theme.info(self, "علّم ☑ على الفواتير اللي عايز تبعتها (أو «تحديد الكل»)"); return
        if not self._perm_send([d.get("channel") for d in ds]): return
        if not theme.ask(self, f"تبعت {len(ds)} فاتورة للضرائب على «{sv.eta_target()['company']}» — {'فعلي' if sv.eta_target()['env'] == 'prod' else 'تجريبي'}؟"): return
        if not self.check_gs1([d["id"] for d in ds]): return
        r = sv.queue_eta([d["id"] for d in ds])
        msg = f"اتحطّت {r['queued']} في طابور الإرسال — وسيط التوقيع هيبعتها."
        if r["errors"]: msg += "\n\nمتبعتتش:\n" + "\n".join(r["errors"][:15])
        theme.info(self, msg, "إرسال للضرائب"); self.reload()

    def send_all(self):
        kind, ch = self.kindsel.value()
        rows = sv.eta_documents(self.d1.date().toPython(), self.d2.date().toPython(), "لم ترسل", kind, "", ch)
        if not rows: theme.info(self, "مفيش فواتير «لم ترسل» في الفترة دي"); return
        if not self._perm_send([d.get("channel") for d in rows]): return
        if not theme.ask(self, f"تبعت {len(rows)} مستند للضرائب؟"): return
        if not self.check_gs1([d["id"] for d in rows]): return
        r = sv.queue_eta([d["id"] for d in rows])
        msg = f"اتحطّت {r['queued']} في طابور الإرسال."
        if r["errors"]: msg += "\n\nمتبعتتش:\n" + "\n".join(r["errors"][:15])
        theme.info(self, msg, "إرسال للضرائب"); self.reload()

    def edit_gs1(self):
        ds = self.selected()
        if len(ds) != 1: theme.info(self, "اختار فاتورة واحدة"); return
        edit_invoice_gs1(self, ds[0]["id"]); self.reload()

    def unqueue(self):
        n = sv.eta_cancel_queue([d["id"] for d in self.selected()]); theme.info(self, f"اتشالت {n} من الانتظار"); self.reload()

    def unstick(self):
        n = sv.eta_unstick([d["id"] for d in self.selected()]); theme.info(self, f"رجعت {n} للانتظار"); self.reload()

    def portal(self):
        ds = [d for d in self.selected() if d["uuid"]]
        if not ds: theme.info(self, "اختار مستند ليه UUID (اتبعت للمصلحة)"); return
        for d in ds[:5]: QDesktopServices.openUrl(QUrl(PORTAL.get(d["env"] or "prod").format(d["uuid"])))

    def pdf(self):
        ds = [d for d in self.selected() if d["uuid"] and d["eta"] == "Valid"]
        if not ds: theme.info(self, "اختار فواتير حالتها «مقبولة» (Valid)"); return
        folder = QFileDialog.getExistingDirectory(self, "الفولدر اللي هتتحفظ فيه ملفات PDF")
        if not folder: return
        from eta.api import EtaApi
        done, errs, apis = 0, [], {}
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            comps = eta_bridge.companies()
            for d in ds:
                env = d["env"] or "prod"
                if env not in apis:
                    comp = comps[0] if len(comps) == 1 else None
                    if comp is None:
                        QApplication.restoreOverrideCursor()
                        comp, ok = QInputDialog.getItem(self, "الشركة", f"الفواتير دي بتاعة أنهي شركة ({'فعلي' if env == 'prod' else 'تجريبي'})؟", comps, 0, False)
                        QApplication.setOverrideCursor(Qt.WaitCursor)
                        if not ok: break
                    apis[env] = EtaApi(eta_bridge.profile(comp, env))
                data, err = apis[env].pdf(d["uuid"])
                if data is None: errs.append(f"{d['number']}: {err}"); continue
                safe = "".join(ch if ch.isalnum() or ch in " -_." else "_" for ch in f"{d['number']} - {d['customer']}")[:150]
                with open(os.path.join(folder, safe + ".pdf"), "wb") as f: f.write(data)
                done += 1
        except Exception as e:
            errs.append(str(e))
        finally:
            QApplication.restoreOverrideCursor()
        theme.info(self, f"اتنزّل {done} ملف PDF في:\n{folder}" + (("\n\nمشاكل:\n" + "\n".join(errs[:10])) if errs else ""), "PDF")

    # ================================================================== الإرسال من ملف Excel (البرنامج القديم)
    def build_excel(self):
        w = QWidget(); w.setObjectName("tabpage"); w.setStyleSheet("#tabpage{background:white}"); v = QVBoxLayout(w); v.setContentsMargins(18, 16, 18, 16); v.setSpacing(10)
        v.addWidget(theme.hint("نفس ملفات برنامج الفاتورة الإلكترونية: شيت الفواتير + شيت البنود (محلي أو تصدير، وإشعارات خصم/إضافة). "
                               "الإرسال هنا بيمضي بالتوكن المتركب في الجهاز ده على طول، والنتايج بتتكتب في نفس الملف."))
        r1 = QHBoxLayout()
        self.comp, self.env = account_box(); r1.addWidget(QLabel("الشركة")); r1.addWidget(self.comp, 1); r1.addWidget(QLabel("البيئة")); r1.addWidget(self.env)
        v.addLayout(r1)
        rf = QHBoxLayout(); self.files = {}
        for key, text in (("local", "ملف مبيعات محلي"), ("export", "ملف التصدير")):
            e = QLineEdit(); e.setReadOnly(True); e.setPlaceholderText(f"{text}…"); self.files[key] = e
            rf.addWidget(QLabel(text)); rf.addWidget(e, 1)
            ob = theme.btn("اختيار", "excel", lambda _=False, k=key: self.pick_file(k)); ob.setIcon(icon("upload", "#15803D")); rf.addWidget(ob)
            rf.addWidget(theme.btn("✕", "", lambda _=False, k=key: (self.files[k].clear(), self.x_load())))
        v.addLayout(rf)
        self.file = self.files["local"]          # توافق مع الكود القديم
        self.xkind = TypeSelector(); self.xkind.changed.connect(self.x_filter); v.addWidget(self.xkind)
        r2 = QHBoxLayout()
        sb = theme.btn("إرسال المعلَّم", "primary", self.x_send); sb.setIcon(icon("send", "white")); r2.addWidget(sb)
        r2.addWidget(theme.btn("تحديث الحالة من المصلحة", "", self.x_refresh)); r2.addWidget(theme.btn("تحميل PDF للمقبولة", "", self.x_pdf))
        r2.addWidget(theme.btn("إضافة / تعديل GS1", "", self.x_gs1)); r2.addWidget(theme.btn("فحص التوكن", "", self.x_token)); r2.addStretch()
        self.only_new = QCheckBox("علّم اللي ينفع يتبعت بس لوحده"); self.only_new.setChecked(True); r2.addWidget(self.only_new); v.addLayout(r2)
        self.xt = QTableWidget(0, 7); self.xt.setHorizontalHeaderLabels(["الرقم", "النوع", "العميل", "الإجمالي", "الحالة", "UUID", "مشاكل / ملاحظات"])
        self.xt.setColumnWidth(1, 150)
        self.xt.setSelectionBehavior(QAbstractItemView.SelectRows); self.xt.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.xt.setEditTriggers(QAbstractItemView.NoEditTriggers); self.xt.verticalHeader().setVisible(False); self.xt.verticalHeader().setDefaultSectionSize(40)
        self.xt.setMinimumHeight(600); self.xt.setAlternatingRowColors(True)      # جدول المعاينة يبان كبير وواضح
        self.xt.horizontalHeader().setSectionResizeMode(6, QHeaderView.Stretch)
        for i, wd in enumerate((110, 90, 260, 120, 110, 230)): self.xt.setColumnWidth(i, wd)
        from . import cycle_widgets as cw
        self.xchk = cw.CheckBar(self.xt, "المعلَّم للإرسال"); v.addWidget(self.xchk)
        v.addWidget(self.xt, 2)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMaximumHeight(140); v.addWidget(self.log)
        self.invs = []
        return w

    def L(self, text):
        self.log.appendPlainText(f"[{dt.datetime.now():%H:%M:%S}] {text}"); QApplication.processEvents()

    def prof(self):
        if not self.comp.currentText(): raise RuntimeError("مفيش حسابات — ضيفها من «حسابات الضرائب»")
        return eta_bridge.profile(self.comp.currentText(), self.env.currentData())

    def pick_file(self, key="local"):
        from ..table_reader import FILE_FILTER
        from .import_dialog import open_file
        p, _ = QFileDialog.getOpenFileName(self, "ملف الفواتير", "", FILE_FILTER)
        if not p: return
        real = open_file(self, p)                 # لو متقفل بباسورد: بيسأل ويفك لنسخة مؤقتة
        if not real: return
        if not hasattr(self, "_xtmp"): self._xtmp = {}
        if real != p: self._xtmp[key] = real
        else: self._xtmp.pop(key, None)
        self.files[key].setText(p); self.x_load()

    def x_load(self):
        from eta.builder import load_invoices
        self.invs = []
        for key, e in self.files.items():
            if not e.text(): continue
            path = getattr(self, "_xtmp", {}).get(key) or e.text()
            try: got = load_invoices(path, self.prof())
            except Exception as ex: theme.warn(self, f"{e.text()}:\n{ex}"); continue
            for i in got: i.src = path
            if got and got[0].kind != key:          # الملف اتحط في الخانة الغلط — ننقله للخانة الصح
                other = "export" if key == "local" else "local"
                if not self.files[other].text(): self.files[other].setText(e.text()); e.clear()
            self.invs += got
        from . import cycle_widgets as cw
        self.xt.blockSignals(True); self.xt.setRowCount(0); self.xt.setRowCount(len(self.invs))
        for r, i in enumerate(self.invs):
            notes = " | ".join(i.problems or []) or " | ".join(i.warnings or []) or i.err
            vals = (i.internal_id, ("تصدير" if i.kind == "export" else "مبيعات محلي") + (" — " + i.type_ar if i.doc_type != "I" else ""),
                    i.customer, f"{i.total:,.2f}", i.status or "لم ترسل", i.uuid, notes)
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val or ""))
                if c == 6 and i.problems: it.setForeground(QBrush(QColor(theme.RED)))
                self.xt.setItem(r, c, it)
            cw.make_checkable(self.xt.item(r, 0), self.only_new.isChecked() and i.sendable)
        self.xt.blockSignals(False); self.x_filter()
        ok = sum(1 for i in self.invs if i.sendable)
        self.L(f"اتقرا {len(self.invs)} مستند — جاهز للإرسال: {ok} — فيه مشاكل: {sum(1 for i in self.invs if i.problems)}")

    def x_filter(self, *_):
        """إظهار النوع المختار بس (والمخفي بيتشال منه العلامة عشان ميتبعتش)"""
        k = self.xkind.key(); self.xt.blockSignals(True)
        for r, i in enumerate(self.invs):
            hide = k != "all" and i.kind != k
            self.xt.setRowHidden(r, hide)
            if hide and self.xt.item(r, 0): self.xt.item(r, 0).setCheckState(Qt.Unchecked)
        self.xt.blockSignals(False); self.xchk.update()

    def x_sel(self):
        from . import cycle_widgets as cw
        rows = cw.checked_rows(self.xt) or sorted({i.row() for i in self.xt.selectedIndexes()})
        return [self.invs[r] for r in rows if not self.xt.isRowHidden(r)]

    def _apply(self, results):
        from eta.engine import write_back
        by = {r["id"]: r for r in results}
        for i in self.invs:
            r = by.get(i.internal_id)
            if r: i.status = r["status"]; i.uuid = r.get("uuid") or i.uuid
        for src in dict.fromkeys(getattr(i, "src", "") for i in self.invs):
            if not src: continue
            try: out = write_back(src, [i for i in self.invs if getattr(i, "src", "") == src], results); self.L(f"النتايج اتكتبت في: {out}")
            except Exception as e: self.L(f"⚠ {e}")
        self.x_load()

    def x_send(self):
        invs = [i for i in self.x_sel() if i.sendable]
        if not invs: theme.info(self, "اختار مستندات ينفع تتبعت (من غير مشاكل ومش متبعتة قبل كده)"); return
        if not self._perm_send([i.kind for i in invs]): return
        s = self.prof()
        env = "الفعلي (LIVE)" if s.env == "prod" else "التجريبي"
        local = sum(1 for i in invs if i.kind == "local"); export = len(invs) - local
        if not theme.ask(self, f"متأكد إنك عايز توقّع وترفع {len(invs)} مستند على {env}؟\n"
                               f"(مبيعات محلي: {local} — تصدير: {export}) — شركة «{self.comp.currentText()}»\n\n"
                               "• اتأكد إن فلاشة التوقيع (USB Token) متوصلة."): return
        pin = s.pin or QInputDialog.getText(self, "باسورد التوكن", "اكتب باسورد التوكن:", QLineEdit.Password)[0]
        if not pin: return
        d = SendProgressDialog(self, s, invs, pin); d.exec()
        res, err = d.res, d.err
        if err.startswith("PIN:"): s.pin = ""; s.save(); theme.warn(self, err[4:])
        elif err == "STOP": theme.info(self, f"الإرسال وقف بعد {len({r['id'] for r in res})} مستند — الباقي متبعتش.", "اتوقف")
        elif err: theme.warn(self, err)
        for r in res: self.L(f"{r['id']}: {r['status']} {r.get('err') or ''}".strip())
        if res:
            # تسجيل اللي اتبعت فعلاً في سجل الإرسال الموحّد عشان إحصائيات الشاشة تتحدّث (محلي/تصدير/إجمالي)
            by = {i.internal_id: i for i in self.invs}
            items = [dict(number=i.internal_id, kind=i.kind, total=getattr(i, "total", 0), status=r["status"])
                     for r in res if (i := by.get(r["id"])) is not None and r.get("status") in ("Submitted", "Valid")]
            if items:
                try: sv.record_eta_sent(items, s.env, source="excel")
                except Exception as e: self.L(f"⚠ تعذّر تسجيل الإحصائيات: {e}")
            self._apply(res)
            self.reload()          # تحديث كروت الإحصائيات فوراً بعد الإرسال

    def x_refresh(self):
        if not self.invs: return
        from eta.engine import refresh
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: res = refresh(self.prof(), self.x_sel() or self.invs, self.L)
        except Exception as e: QApplication.restoreOverrideCursor(); theme.warn(self, str(e)); return
        QApplication.restoreOverrideCursor(); self._apply(res)

    def x_pdf(self):
        if not self.invs: return
        folder = QFileDialog.getExistingDirectory(self, "فولدر ملفات PDF")
        if not folder: return
        from eta.engine import download_pdfs
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: res = download_pdfs(self.prof(), self.x_sel() or self.invs, folder, self.L)
        except Exception as e: QApplication.restoreOverrideCursor(); theme.warn(self, str(e)); return
        QApplication.restoreOverrideCursor(); theme.info(self, f"اتنزّل {sum(1 for r in res if r['status'] == 'PDF')} ملف في:\n{folder}", "PDF")

    def x_gs1(self):
        if not self.invs: theme.info(self, "اختار ملف الفواتير الأول"); return
        sel = self.x_sel() or self.invs
        rows, seen = [], set()
        for i in sel:
            for code, desc in (i.missing or []):
                if code not in seen: seen.add(code); rows.append((code, desc, ""))
        if not rows:
            from eta.gs1 import load_overrides
            ov = load_overrides()
            for i in sel:
                for l in i.doc.get("invoiceLines", []):
                    c = l.get("internalCode", "")
                    if c and c not in seen: seen.add(c); rows.append((c, l.get("description", ""), ov.get(c) or l.get("itemCode", "")))
            if not rows: return
            title = "تعديل GS1 (كل أصناف المحدد)"
        else:
            title = "إضافة GS1 للأصناف الناقصة"
        from .gs1_dialog import Gs1Dialog
        d = Gs1Dialog(rows, self, title, "اكتب الأكواد في ملف الإكسيل نفسه كمان (شيت البنود)")
        if not d.exec() or not d.result: return
        from eta import gs1 as G
        for c, g in d.result.items(): G.save_override(c, g)
        sv.set_items_gs1(d.result)
        if d.extra_checked:
            for e in self.files.values():
                if not e.text(): continue
                try: self.L(f"اتكتب GS1 في {G.write_to_excel(e.text(), d.result)} صف في {os.path.basename(e.text())}")
                except Exception as ex: theme.warn(self, str(ex))
        self.L(f"اتحفظ {len(d.result)} كود GS1 (بيتفتكروا في المرات الجاية)"); self.x_load()

    def x_token(self):
        try: theme.info(self, eta_bridge.check_token(self.prof()), "فحص التوكن")
        except Exception as e: theme.warn(self, str(e))
