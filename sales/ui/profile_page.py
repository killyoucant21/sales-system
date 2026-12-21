"""الملف الشخصي — كل مستخدم يعدّل بياناته (الاسم/الإيميل/المسمى) ويغيّر الباسورد بنفسه."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QLabel, QFrame
from .. import services as sv
from . import theme, cycle_widgets as cw


class ProfilePage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(24, 20, 24, 20); v.setSpacing(14)
        v.addWidget(cw.banner("الملف الشخصي", "بياناتك الشخصية وتغيير كلمة المرور", color=theme.PRIMARY))

        row = QHBoxLayout(); row.setSpacing(16)
        # ---- البيانات الشخصية
        c1, l1 = theme.card(); l1.addWidget(theme.h2("البيانات الشخصية"))
        f = QFormLayout()
        self.full = QLineEdit(user.full_name or ""); f.addRow("الاسم الكامل", self.full)
        self.uname = QLineEdit(user.username); self.uname.setReadOnly(True); self.uname.setStyleSheet("color:#94A3B8"); f.addRow("اسم الدخول", self.uname)
        self.email = QLineEdit(getattr(user, "email", "") or ""); self.email.setPlaceholderText("example@mail.com"); f.addRow("البريد الإلكتروني", self.email)
        self.job = QLineEdit(getattr(user, "job_title", "") or ""); self.job.setPlaceholderText("مثال: مدير عام / محاسب"); f.addRow("المسمى الوظيفي", self.job)
        role = "مدير (Super Admin)" if user.is_admin else "مستخدم"
        rl = QLabel(role); rl.setStyleSheet(f"color:{theme.PRIMARY};font-weight:bold"); f.addRow("نوع الحساب", rl)
        l1.addLayout(f)
        self.msg1 = QLabel(""); l1.addWidget(self.msg1)
        b1 = QHBoxLayout(); b1.addStretch(); b1.addWidget(theme.btn("💾 حفظ البيانات", "primary", self.save_info)); l1.addLayout(b1)
        row.addWidget(c1, 1)

        # ---- تغيير كلمة المرور
        c2, l2 = theme.card(); l2.addWidget(theme.h2("تغيير كلمة المرور"))
        g = QFormLayout()
        self.cur = QLineEdit(); self.cur.setEchoMode(QLineEdit.Password); g.addRow("كلمة المرور الحالية", self.cur)
        self.new = QLineEdit(); self.new.setEchoMode(QLineEdit.Password); g.addRow("كلمة المرور الجديدة", self.new)
        self.new2 = QLineEdit(); self.new2.setEchoMode(QLineEdit.Password); g.addRow("تأكيد كلمة المرور", self.new2)
        l2.addLayout(g)
        tip = QLabel("• 4 حروف على الأقل  • متشاركهاش مع حد  • غيّرها كل فترة"); tip.setStyleSheet("color:#94A3B8;font-size:9pt"); l2.addWidget(tip)
        self.msg2 = QLabel(""); l2.addWidget(self.msg2)
        b2 = QHBoxLayout(); b2.addStretch(); b2.addWidget(theme.btn("🔑 تحديث كلمة المرور", "", self.change_pw)); l2.addLayout(b2)
        row.addWidget(c2, 1)
        v.addLayout(row); v.addStretch()

    def save_info(self):
        try:
            sv.update_user(self.user.id, full_name=self.full.text().strip(), email=self.email.text(), job_title=self.job.text())
            self.user.full_name = self.full.text().strip()
            self.msg1.setText("✅ اتحفظت"); self.msg1.setStyleSheet(f"color:{theme.GREEN};font-weight:bold")
        except Exception as e:
            self.msg1.setText(str(e)); self.msg1.setStyleSheet(f"color:{theme.RED}")

    def change_pw(self):
        if self.new.text() != self.new2.text():
            self.msg2.setText("تأكيد كلمة المرور مش مطابق"); self.msg2.setStyleSheet(f"color:{theme.RED}"); return
        try:
            sv.update_user(self.user.id, new_password=self.new.text(), old_password=self.cur.text())
            self.cur.clear(); self.new.clear(); self.new2.clear()
            self.msg2.setText("✅ كلمة المرور اتغيّرت"); self.msg2.setStyleSheet(f"color:{theme.GREEN};font-weight:bold")
        except Exception as e:
            self.msg2.setText(str(e)); self.msg2.setStyleSheet(f"color:{theme.RED}")

    def refresh(self): pass
