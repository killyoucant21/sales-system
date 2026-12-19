"""حسابات الفاتورة الإلكترونية: كل شركة ليها حساب «فعلي» وحساب «تجريبي».
نفس الحسابات اللي بيستخدمها وسيط التوقيع — محفوظة على الجهاز ده في %APPDATA%\\EtaInvoicing (الـ Secret والـ PIN مشفّرين بحساب الويندوز)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QComboBox, QListWidget, QListWidgetItem,
                               QLabel, QInputDialog, QFileDialog, QSpinBox, QCheckBox, QGridLayout)
from .. import eta_bridge  # noqa: F401  (بيضيف eta_legacy للمسار)
from . import theme
from .icons import icon

ENV_AR = {"prod": "فعلي", "preprod": "تجريبي"}
FIELDS = [("issuer_name", "اسم الشركة (المُصدر)"), ("issuer_rin", "الرقم الضريبي (RIN)"), ("activity_code", "كود النشاط"),
          ("issuer_governate", "المحافظة"), ("issuer_city", "المدينة"), ("issuer_street", "الشارع"), ("issuer_building", "رقم المبنى"),
          ("client_id", "Client ID")]


class EtaAccountsPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user; self.cur = None
        v = QVBoxLayout(self); v.setContentsMargins(28, 22, 28, 22); v.setSpacing(14)
        hd = QHBoxLayout(); col = QVBoxLayout(); col.setSpacing(2); col.addWidget(theme.title("حسابات الفاتورة الإلكترونية"))
        col.addWidget(theme.hint("بيانات كل شركة: الاسم والرقم الضريبي والعنوان والـ Client ID والـ Secret وباسورد التوكن. كل حاجة بتتحفظ مشفّرة على الجهاز ده."))
        hd.addLayout(col); hd.addStretch()
        b = theme.btn("شركة جديدة", "primary", self.new_company); b.setIcon(icon("plus", "white")); hd.addWidget(b)
        hd.addWidget(theme.btn("استيراد ملف حسابات", "excel", self.import_cfg)); hd.addWidget(theme.btn("تصدير ملف حسابات", "", self.export_cfg))
        v.addLayout(hd)

        body = QHBoxLayout(); body.setSpacing(16)
        lf, ll = theme.card(); ll.addWidget(theme.h2("الحسابات"))
        self.lst = QListWidget(); self.lst.setStyleSheet("QListWidget{border:none;background:white} QListWidget::item{padding:10px;border-radius:8px}"
                                                     "QListWidget::item:selected{background:#CCFBF1;color:#0F172A}")
        ll.addWidget(self.lst); self.lst.currentItemChanged.connect(self.show_account); body.addWidget(lf, 1)

        ff, fl = theme.card(); self.head = theme.h2(""); fl.addWidget(self.head)
        g = QGridLayout(); g.setHorizontalSpacing(14); g.setVerticalSpacing(10); self.w = {}
        for i, (k, lbl) in enumerate(FIELDS):
            e = QLineEdit(); self.w[k] = e
            if k in ("issuer_rin", "activity_code", "client_id"): e.setLayoutDirection(Qt.LeftToRight)
            g.addWidget(QLabel(lbl), (i // 2) * 2, i % 2); g.addWidget(e, (i // 2) * 2 + 1, i % 2)
        r = (len(FIELDS) + 1) // 2 * 2
        self.secret = QLineEdit(); self.secret.setEchoMode(QLineEdit.Password); self.secret.setLayoutDirection(Qt.LeftToRight)
        self.pin = QLineEdit(); self.pin.setEchoMode(QLineEdit.Password); self.pin.setLayoutDirection(Qt.LeftToRight)
        g.addWidget(QLabel("Client Secret"), r, 0); g.addWidget(self.secret, r + 1, 0)
        g.addWidget(QLabel("باسورد التوكن (اختياري — عشان الوسيط يشتغل لوحده)"), r, 1); g.addWidget(self.pin, r + 1, 1)
        self.secret_exp = QLineEdit(); self.secret_exp.setPlaceholderText("مثلاً 22/4/2027")
        self.sig = QComboBox(); self.sig.addItem("F (اللي نجح في الـ preprod)", "F"); self.sig.addItem("G (شكل البرنامج القديم)", "G")
        g.addWidget(QLabel("شكل التوقيع"), r + 2, 0); g.addWidget(self.sig, r + 3, 0)
        self.dec = QComboBox(); self.dec.addItem("5 خانات", 5); self.dec.addItem("خانتين", 2)
        g.addWidget(QLabel("تقريب المبالغ"), r + 2, 1); g.addWidget(self.dec, r + 3, 1)
        fl.addLayout(g)
        self.state = QLabel(""); self.state.setWordWrap(True); fl.addWidget(self.state)
        act = QHBoxLayout(); sb = theme.btn("حفظ الحساب", "primary", self.save); sb.setIcon(icon("check", "white")); act.addWidget(sb)
        act.addWidget(theme.btn("فحص التوكن", "", self.check_token)); act.addWidget(theme.btn("اختبار الدخول على المصلحة", "", self.test_login))
        act.addStretch(); act.addWidget(theme.btn("حذف الحساب", "danger", self.delete)); fl.addLayout(act); fl.addStretch()
        body.addWidget(ff, 2); v.addLayout(body, 1)
        n, nl = theme.card("note")
        nl.addWidget(QLabel("الحسابات دي بتتحفظ على الجهاز اللي انت فاتحه دلوقتي. وسيط التوقيع بيستخدمها من نفس الجهاز اللي عليه التوكن — "
                            "فافتح الشاشة دي على جهاز التوكن. لنقل الحسابات لجهاز تاني: «تصدير ملف حسابات» بباسورد، وبعدين «استيراد» هناك.")); v.addWidget(n)
        self.reload()

    # ---------- قايمة الحسابات
    def reload(self, select=None):
        from eta.settings import Settings
        self.lst.blockSignals(True); self.lst.clear()
        try: names = Settings.names()
        except Exception as e: names = []; self.state.setText(str(e))
        for nm in names:
            s = Settings.get(nm); ok = bool(s.client_id and s.secret_enc)
            it = QListWidgetItem(icon("check" if ok else "tax", theme.GREEN if ok else "#94A3B8", 18), f"{nm}"); it.setData(Qt.UserRole, nm)
            it.setToolTip("بياناته كاملة" if ok else "ناقص Client ID أو Secret"); self.lst.addItem(it)
        self.lst.blockSignals(False)
        idx = next((i for i in range(self.lst.count()) if self.lst.item(i).data(Qt.UserRole) == (select or self.cur)), 0)
        if self.lst.count(): self.lst.setCurrentRow(idx)

    def show_account(self, it, _=None):
        if not it: return
        from eta.settings import Settings
        self.cur = it.data(Qt.UserRole); s = Settings.get(self.cur)
        self.head.setText(f"{self.cur}   —   البيئة: {ENV_AR.get(s.env, s.env)}")
        for k, e in self.w.items(): e.setText(str(getattr(s, k, "") or ""))
        self.secret.clear(); self.pin.clear()
        self.secret.setPlaceholderText("✓ محفوظ — سيبه فاضي لو مش هتغيره" if s.secret_enc else "اكتب الـ Client Secret")
        self.pin.setPlaceholderText("✓ محفوظ — سيبه فاضي لو مش هتغيره" if s.pin_enc else "مش محفوظ (هيتسأل عنه)")
        self.sig.setCurrentIndex(max(0, self.sig.findData(s.sig_profile))); self.dec.setCurrentIndex(max(0, self.dec.findData(int(s.decimals))))
        ok = bool(s.client_id and s.secret_enc and s.issuer_rin and s.activity_code)
        self.state.setText("✓ الحساب جاهز للإرسال" if ok else "⚠ الحساب ناقص: لازم Client ID و Secret والرقم الضريبي وكود النشاط")
        self.state.setStyleSheet(f"color:{theme.GREEN if ok else theme.AMBER};font-weight:bold")

    # ---------- حفظ / جديد / حذف
    def save(self):
        if not self.cur: return
        from eta.settings import Settings
        s = Settings.get(self.cur)
        for k, e in self.w.items(): setattr(s, k, e.text().strip())
        if self.secret.text(): s.secret = self.secret.text().strip()
        if self.pin.text(): s.pin = self.pin.text()
        s.sig_profile = self.sig.currentData(); s.decimals = self.dec.currentData()
        s.save(); self.reload(self.cur); theme.info(self, f"اتحفظ الحساب «{self.cur}»", "تم")

    def new_company(self):
        name, ok = QInputDialog.getText(self, "شركة جديدة", "اسم الشركة (هيتعمل لها حساب فعلي وحساب تجريبي):")
        if not ok or not name.strip(): return
        from eta.settings import Settings, SUF_REAL, SUF_TEST, BLANK_ISSUER
        name = name.strip()
        if name + SUF_REAL in Settings.names(): theme.warn(self, "الشركة دي موجودة"); return
        base = Settings.load()
        for suf, env in ((SUF_REAL, "prod"), (SUF_TEST, "preprod")):
            s = Settings(name=name + suf, env=env, pkcs11_dll=base.pkcs11_dll, products_path=base.products_path, **BLANK_ISSUER)
            s.issuer_name = name; s.save()
        self.reload(name + SUF_TEST); theme.info(self, "اتعملت الشركة. اكتب بياناتها في الحسابين (الفعلي والتجريبي) ودوس «حفظ الحساب».", "تم")

    def delete(self):
        if not self.cur or not theme.ask(self, f"تحذف الحساب «{self.cur}»؟ الـ Secret والباسورد بتوعه هيتمسحوا من الجهاز ده."): return
        from eta.settings import Settings
        try: Settings.delete(self.cur)
        except Exception as e: theme.warn(self, str(e)); return
        self.cur = None; self.reload()

    # ---------- ملفات الحسابات
    def import_cfg(self):
        p, _ = QFileDialog.getOpenFileName(self, "ملف الحسابات", "", "ملف إعدادات (*.etacfg)")
        if not p: return
        pw, ok = QInputDialog.getText(self, "ملف الحسابات", "باسورد الملف:", QLineEdit.Password)
        if not ok or not pw: return
        try: n = eta_bridge.import_cfg(p, pw)
        except Exception as e: theme.warn(self, str(e)); return
        self.reload(); theme.info(self, f"اتستورد {n} حساب واتحفظوا على الجهاز ده.", "تم")

    def export_cfg(self):
        p, _ = QFileDialog.getSaveFileName(self, "تصدير ملف الحسابات", "ETA_accounts.etacfg", "ملف إعدادات (*.etacfg)")
        if not p: return
        pw, ok = QInputDialog.getText(self, "باسورد الملف", "اختار باسورد للملف (6 حروف على الأقل) — هتحتاجه وانت بتستورده:", QLineEdit.Password)
        if not ok: return
        try:
            from eta.cfgio import export_settings
            n = export_settings(p, pw)
        except Exception as e: theme.warn(self, str(e)); return
        theme.info(self, f"اتصدّر {n} حساب في:\n{p}\n\nالملف متشفّر بالباسورد اللي اخترته.", "تم")

    def check_token(self):
        from eta.settings import Settings
        try: theme.info(self, eta_bridge.check_token(Settings.get(self.cur)), "فحص التوكن")
        except Exception as e: theme.warn(self, str(e))

    def test_login(self):
        from eta.settings import Settings
        from eta.api import EtaApi
        try:
            EtaApi(Settings.get(self.cur)).auth(); theme.info(self, "الدخول على المصلحة نجح ✓ (Client ID و Secret صح)", "اختبار الدخول")
        except Exception as e: theme.warn(self, str(e))
