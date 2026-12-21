from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QFrame
from .. import services as sv, db, APP_VERSION
from . import theme

DEV_NAME = "محمد حازم نوار"


class LoginDialog(QDialog):
    """شاشة الدخول (كل موظف بيدخل باسمه). لو مفيش مستخدمين لسه: بتعمل المدير الأول."""
    def __init__(self):
        super().__init__()
        self.user = None
        self.first = sv.users_count() == 0
        self.setWindowTitle("تسجيل الدخول — برنامج المبيعات"); self.setFixedSize(880, 540 if not self.first else 600)
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(0)

        # ---- لوحة البراند (كحلي)
        brand = QFrame(); brand.setObjectName("side"); brand.setFixedWidth(380); b = QVBoxLayout(brand); b.setContentsMargins(36, 40, 36, 30)
        lg = QLabel(); pm = QPixmap(db.resource("assets", "logo_white.png"))
        if not pm.isNull(): lg.setPixmap(pm.scaledToWidth(300, Qt.SmoothTransformation))
        lg.setAlignment(Qt.AlignCenter); b.addWidget(lg); b.addSpacing(24)
        t = QLabel("نظام المبيعات والمخازن\nوالفاتورة الإلكترونية"); t.setStyleSheet("color:white;font-size:15pt;font-weight:bold"); t.setAlignment(Qt.AlignCenter); b.addWidget(t)
        s = QLabel("فواتير · مرتجعات · مخزون · تقارير · ربط مع مصلحة الضرائب"); s.setStyleSheet("color:#94A3B8"); s.setAlignment(Qt.AlignCenter); s.setWordWrap(True); b.addWidget(s)
        b.addStretch()
        dv = QHBoxLayout(); ph = QLabel(); ph.setPixmap(theme.round_pixmap(db.resource("assets", "me_round.png"), 52)); dv.addWidget(ph)
        dl = QVBoxLayout(); dl.setSpacing(0); a = QLabel("تطوير وملكية"); a.setStyleSheet("color:#94A3B8;font-size:9pt")
        n = QLabel(DEV_NAME); n.setStyleSheet("color:white;font-weight:bold;font-size:11pt"); dl.addWidget(a); dl.addWidget(n)
        dv.addLayout(dl, 1); v = QLabel(f"v{APP_VERSION}"); v.setStyleSheet("color:#475569"); dv.addWidget(v); b.addLayout(dv)
        from .. import COPYRIGHT
        cp = QLabel(COPYRIGHT); cp.setAlignment(Qt.AlignCenter); cp.setStyleSheet("color:#64748B;font-size:8.5pt;margin-top:6px"); b.addWidget(cp)
        h.addWidget(brand)

        # ---- الفورم
        form = QFrame(); form.setStyleSheet("QFrame{background:white}"); f = QVBoxLayout(form); f.setContentsMargins(48, 48, 48, 36); f.setSpacing(8)
        tt = QLabel("إنشاء حساب المدير" if self.first else "أهلاً بيك"); tt.setStyleSheet("font-size:20pt;font-weight:bold;background:transparent")
        f.addWidget(tt)
        hint = QLabel("أول مرة على البرنامج: اعمل حساب المدير، وبعدين ضيف باقي الموظفين من «المستخدمين والصلاحيات»."
                      if self.first else "كل موظف يدخل باسم المستخدم بتاعه.")
        hint.setStyleSheet(f"color:{theme.MUTED};background:transparent"); hint.setWordWrap(True); f.addWidget(hint); f.addSpacing(14)
        lab = lambda x: (lambda l: (l.setStyleSheet("color:#334155;font-weight:600;background:transparent"), l)[1])(QLabel(x))
        self.u = QLineEdit(); self.p = QLineEdit(); self.p.setEchoMode(QLineEdit.Password)
        for w in (self.u, self.p): w.setMinimumHeight(42); w.setAlignment(Qt.AlignCenter)      # الكتابة في النص
        if self.first:
            self.fn = QLineEdit(); self.fn.setMinimumHeight(42); self.fn.setAlignment(Qt.AlignCenter); self.fn.setPlaceholderText("مثلاً: محمد حازم نوار"); f.addWidget(lab("الاسم (هيظهر في «أهلاً ...»)")); f.addWidget(self.fn)
        f.addWidget(lab("اسم المستخدم")); f.addWidget(self.u); f.addWidget(lab("الباسورد")); f.addWidget(self.p)
        if self.first:
            self.p2 = QLineEdit(); self.p2.setEchoMode(QLineEdit.Password); self.p2.setMinimumHeight(42); self.p2.setAlignment(Qt.AlignCenter); f.addWidget(lab("تأكيد الباسورد")); f.addWidget(self.p2)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED};background:transparent"); f.addWidget(self.err)
        f.addStretch()
        ok = theme.btn("إنشاء الحساب والدخول" if self.first else "دخول", "primary", self.go); ok.setDefault(True); ok.setMinimumHeight(46); f.addWidget(ok)
        f.addWidget(theme.btn("خروج", "", self.reject))
        if not self.first:
            fg = QLabel("<a href='#'>نسيت الباسورد؟ (مفتاح الطوارئ)</a>"); fg.setAlignment(Qt.AlignCenter); fg.setStyleSheet("background:transparent")
            fg.linkActivated.connect(lambda *_: self.recover()); f.addWidget(fg)
        h.addWidget(form, 1)
        self.p.returnPressed.connect(self.go); (self.fn if self.first else self.u).setFocus()

    def go(self):
        try:
            if self.first:
                if self.p.text() != self.p2.text(): raise ValueError("الباسوردين مش زي بعض")
                sv.create_user(self.u.text(), self.p.text(), self.fn.text().strip(), is_admin=True)
            self.user = sv.login(self.u.text(), self.p.text())
            if not self.user:
                from .. import audit
                audit.log(self.u.text().strip(), "محاولة دخول غلط", result="فشل")
                raise ValueError("اسم المستخدم أو الباسورد غلط")
            self.accept()
        except ValueError as e:
            self.err.setText(str(e))

    def recover(self):
        from PySide6.QtWidgets import QFormLayout
        from .. import recovery
        d = QDialog(self); d.setWindowTitle("مفتاح الطوارئ — رجوع باسورد الأدمن"); d.setLayoutDirection(Qt.RightToLeft); d.setMinimumWidth(460)
        v = QVBoxLayout(d)
        hl = QLabel("اكتب مفتاح الطوارئ اللي على الورقة، واسم مستخدم الأدمن، والباسورد الجديد.\nالمفتاح بيشتغل مرة واحدة — بعدها اعمل مفتاح جديد من «المستخدمين والصلاحيات».")
        hl.setWordWrap(True); v.addWidget(hl)
        fl = QFormLayout(); k = QLineEdit(); k.setPlaceholderText("XXXXX-XXXXX-XXXXX-XXXXX"); k.setLayoutDirection(Qt.LeftToRight)
        un = QLineEdit(self.u.text()); p1 = QLineEdit(); p2 = QLineEdit()
        for w in (p1, p2): w.setEchoMode(QLineEdit.Password)
        for w in (k, un, p1, p2): w.setMinimumHeight(38); w.setAlignment(Qt.AlignCenter)
        fl.addRow("مفتاح الطوارئ", k); fl.addRow("اسم مستخدم الأدمن", un); fl.addRow("الباسورد الجديد", p1); fl.addRow("تأكيده", p2); v.addLayout(fl)
        er = QLabel(""); er.setStyleSheet(f"color:{theme.RED}"); er.setWordWrap(True); v.addWidget(er)
        def go():
            if p1.text() != p2.text(): er.setText("الباسوردين مش زي بعض"); return
            try: recovery.reset_admin_password(k.text(), un.text(), p1.text())
            except ValueError as e: er.setText(str(e)); return
            theme.info(d, "اتغيّر الباسورد ✓ — ادخل بالباسورد الجديد.\nمفتاح الطوارئ اتلغى: اعمل واحد جديد من «المستخدمين والصلاحيات» واكتبه على ورقة.", "تم")
            self.u.setText(un.text()); self.p.clear(); d.accept()
        b = QHBoxLayout(); b.addStretch(); b.addWidget(theme.btn("تغيير الباسورد", "primary", go)); b.addWidget(theme.btn("إلغاء", "", d.reject)); v.addLayout(b)
        d.exec()
