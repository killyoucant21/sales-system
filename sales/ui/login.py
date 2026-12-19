from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QLineEdit, QFormLayout, QHBoxLayout
from .. import services as sv, db
from . import theme


class LoginDialog(QDialog):
    """شاشة الدخول. لو مفيش مستخدمين لسه: بتعمل المدير الأول."""
    def __init__(self):
        super().__init__()
        self.user = None
        self.first = sv.users_count() == 0
        self.setWindowTitle("تسجيل الدخول"); self.setMinimumWidth(380)
        v = QVBoxLayout(self); v.setSpacing(10)
        pm = QPixmap(db.resource("assets", "logo.png"))
        if not pm.isNull():
            lg = QLabel(); lg.setPixmap(pm.scaledToHeight(110, Qt.SmoothTransformation)); lg.setAlignment(Qt.AlignCenter); v.addWidget(lg)
        t = theme.title(sv.get_setting("company_name_ar", "برنامج المبيعات")); t.setAlignment(Qt.AlignCenter); v.addWidget(t)
        v.addWidget(theme.hint("أول مرة: اعمل حساب المدير (هتقدر تضيف باقي المستخدمين بعدين)" if self.first else "اكتب اسم المستخدم والباسورد"))
        f = QFormLayout()
        self.u = QLineEdit(); self.p = QLineEdit(); self.p.setEchoMode(QLineEdit.Password)
        f.addRow("اسم المستخدم", self.u); f.addRow("الباسورد", self.p)
        if self.first:
            self.p2 = QLineEdit(); self.p2.setEchoMode(QLineEdit.Password); f.addRow("تأكيد الباسورد", self.p2)
            self.fn = QLineEdit(); f.addRow("الاسم", self.fn)
        v.addLayout(f)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED}; background:transparent;"); v.addWidget(self.err)
        h = QHBoxLayout(); ok = theme.btn("إنشاء الحساب" if self.first else "دخول", "primary", self.go); ok.setDefault(True)
        h.addWidget(ok); h.addWidget(theme.btn("خروج", "", self.reject)); v.addLayout(h)
        self.u.setFocus()

    def go(self):
        try:
            if self.first:
                if self.p.text() != self.p2.text(): raise ValueError("الباسوردين مش زي بعض")
                sv.create_user(self.u.text(), self.p.text(), self.fn.text(), is_admin=True)
            self.user = sv.login(self.u.text(), self.p.text())
            if not self.user: raise ValueError("اسم المستخدم أو الباسورد غلط")
            self.accept()
        except ValueError as e:
            self.err.setText(str(e))
