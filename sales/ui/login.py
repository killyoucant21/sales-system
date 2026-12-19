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
        dl = QVBoxLayout(); dl.setSpacing(0); a = QLabel("البرنامج اتعمل بواسطة"); a.setStyleSheet("color:#94A3B8;font-size:9pt")
        n = QLabel(DEV_NAME); n.setStyleSheet("color:white;font-weight:bold;font-size:11pt"); dl.addWidget(a); dl.addWidget(n)
        dv.addLayout(dl, 1); v = QLabel(f"v{APP_VERSION}"); v.setStyleSheet("color:#475569"); dv.addWidget(v); b.addLayout(dv)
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
        for w in (self.u, self.p): w.setMinimumHeight(42)
        if self.first:
            self.fn = QLineEdit(); self.fn.setMinimumHeight(42); self.fn.setPlaceholderText("مثلاً: محمد حازم نوار"); f.addWidget(lab("الاسم (هيظهر في «أهلاً ...»)")); f.addWidget(self.fn)
        f.addWidget(lab("اسم المستخدم")); f.addWidget(self.u); f.addWidget(lab("الباسورد")); f.addWidget(self.p)
        if self.first:
            self.p2 = QLineEdit(); self.p2.setEchoMode(QLineEdit.Password); self.p2.setMinimumHeight(42); f.addWidget(lab("تأكيد الباسورد")); f.addWidget(self.p2)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED};background:transparent"); f.addWidget(self.err)
        f.addStretch()
        ok = theme.btn("إنشاء الحساب والدخول" if self.first else "دخول", "primary", self.go); ok.setDefault(True); ok.setMinimumHeight(46); f.addWidget(ok)
        f.addWidget(theme.btn("خروج", "", self.reject))
        h.addWidget(form, 1)
        self.p.returnPressed.connect(self.go); (self.fn if self.first else self.u).setFocus()

    def go(self):
        try:
            if self.first:
                if self.p.text() != self.p2.text(): raise ValueError("الباسوردين مش زي بعض")
                sv.create_user(self.u.text(), self.p.text(), self.fn.text().strip(), is_admin=True)
            self.user = sv.login(self.u.text(), self.p.text())
            if not self.user: raise ValueError("اسم المستخدم أو الباسورد غلط")
            self.accept()
        except ValueError as e:
            self.err.setText(str(e))
