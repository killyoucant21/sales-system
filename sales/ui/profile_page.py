"""الملف الشخصي — كل مستخدم يعدّل بياناته (الاسم/الإيميل/المسمى/الصورة) ويغيّر الباسورد بنفسه."""
import base64
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap, QImage
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QLabel, QFrame, QFileDialog
from .. import services as sv
from . import theme, cycle_widgets as cw


def photo_pixmap(b64, size=120):
    """بيحوّل Base64 لصورة دايرية الحجم المطلوب — أو None لو فاضي."""
    if not b64: return None
    try:
        img = QImage.fromData(base64.b64decode(b64))
        if img.isNull(): return None
        return QPixmap.fromImage(img).scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    except Exception:
        return None


class ProfilePage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(24, 20, 24, 20); v.setSpacing(14)
        v.addWidget(cw.banner("الملف الشخصي", "بياناتك الشخصية وتغيير كلمة المرور", color=theme.PRIMARY))

        row = QHBoxLayout(); row.setSpacing(16)
        # ---- البيانات الشخصية
        c1, l1 = theme.card(); l1.addWidget(theme.h2("البيانات الشخصية"))
        # صورة الملف الشخصي
        ph = QHBoxLayout()
        self.avatar = QLabel(); self.avatar.setFixedSize(96, 96); self.avatar.setAlignment(Qt.AlignCenter)
        self.avatar.setStyleSheet("background:#EEF2F7;border:2px solid #CBD5E1;border-radius:48px;color:#94A3B8;font-size:11pt")
        self._set_avatar(getattr(user, "photo", "") or "")
        ph.addWidget(self.avatar)
        pv = QVBoxLayout()
        pv.addWidget(theme.btn("📷 اختر صورة", "", self.choose_photo))
        pv.addWidget(theme.btn("🗑 شيل الصورة", "", self.clear_photo)); pv.addStretch()
        ph.addLayout(pv); ph.addStretch(); l1.addLayout(ph)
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

    def _set_avatar(self, b64):
        self._photo = b64 or ""
        pm = photo_pixmap(b64, 96)
        if pm: self.avatar.setPixmap(pm)
        else: self.avatar.clear(); self.avatar.setText("مفيش صورة")

    def choose_photo(self):
        path, _ = QFileDialog.getOpenFileName(self, "اختر صورة", "", "الصور (*.png *.jpg *.jpeg *.bmp)")
        if not path: return
        img = QImage(path)
        if img.isNull(): self.msg1.setText("الصورة مش مقروءة"); self.msg1.setStyleSheet(f"color:{theme.RED}"); return
        img = img.scaled(256, 256, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        from PySide6.QtCore import QBuffer, QByteArray
        ba = QByteArray(); buf = QBuffer(ba); buf.open(QBuffer.WriteOnly); img.save(buf, "PNG"); buf.close()
        b64 = base64.b64encode(bytes(ba)).decode()
        try:
            sv.update_user(self.user.id, photo=b64)
            self.user.photo = b64; self._set_avatar(b64)
            self.msg1.setText("✅ اتحفظت الصورة"); self.msg1.setStyleSheet(f"color:{theme.GREEN};font-weight:bold")
        except Exception as e:
            self.msg1.setText(str(e)); self.msg1.setStyleSheet(f"color:{theme.RED}")

    def clear_photo(self):
        try:
            sv.update_user(self.user.id, photo=""); self.user.photo = ""; self._set_avatar("")
            self.msg1.setText("✅ اتشالت الصورة"); self.msg1.setStyleSheet(f"color:{theme.GREEN};font-weight:bold")
        except Exception as e:
            self.msg1.setText(str(e)); self.msg1.setStyleSheet(f"color:{theme.RED}")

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
