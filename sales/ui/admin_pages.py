import os
from ..table_reader import FILE_FILTER
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QComboBox, QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, QLineEdit, QDialog, QFormLayout,
                               QCheckBox, QFileDialog, QAbstractItemView, QLabel, QGroupBox, QInputDialog, QSpinBox)
from sqlalchemy import select
from .. import db, services as sv
from ..models import User, Warehouse
from ..security import PERMS, PERM_GROUPS, ROLE_BUNDLES
from . import theme, table_tools as tt


# ------------------------------------------------------------------ المخازن
class WarehousesPage(QWidget):
    def __init__(self, user):
        super().__init__(); v = QVBoxLayout(self); self.can_edit = sv.can(user, "warehouses")
        from . import cycle_widgets as cw
        v.addWidget(cw.banner("المخازن", "مخازن الشركة", [], "#92400E"))
        bar = QHBoxLayout()
        if self.can_edit:
            bar.addWidget(theme.btn("+ مخزن جديد", "primary", self.new)); bar.addWidget(theme.btn("تغيير الاسم", "", self.rename))
            bar.addWidget(theme.btn("تفعيل / تعطيل", "", self.toggle))
        bar.addStretch(); v.addLayout(bar)
        self.t = QTableWidget(0, 2); self.t.setHorizontalHeaderLabels(["المخزن", "الحالة"]); self.t.setColumnWidth(0, 300)
        tt.bar_buttons(bar, self, self.t, "المخازن", self.imp, self.can_edit)
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows); self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.verticalHeader().setVisible(False); self.t.horizontalHeader().setStretchLastSection(True); v.addWidget(self.t)
        v.addWidget(theme.hint("الأرصدة والحركة في قسم «أرصدة المخزون».")); self.reload()

    def reload(self):
        with db.session() as s: rows = list(s.scalars(select(Warehouse).order_by(Warehouse.id)))
        self.t.setRowCount(len(rows))
        for r, w in enumerate(rows):
            a = QTableWidgetItem(w.name); a.setData(Qt.UserRole, w.id); self.t.setItem(r, 0, a)
            self.t.setItem(r, 1, QTableWidgetItem("نشط" if w.active else "معطل"))

    def _id(self):
        r = self.t.currentRow(); return self.t.item(r, 0).data(Qt.UserRole) if r >= 0 else None

    def new(self):
        n, ok = QInputDialog.getText(self, "مخزن جديد", "اسم المخزن:")
        if ok and n.strip():
            with db.session() as s:
                if s.scalar(select(Warehouse).where(Warehouse.name == n.strip())): theme.warn(self, "الاسم ده موجود"); return
                s.add(Warehouse(name=n.strip())); s.commit()
            self.reload()

    def rename(self):
        i = self._id()
        if i is None: return
        n, ok = QInputDialog.getText(self, "تغيير الاسم", "الاسم الجديد:", text=self.t.item(self.t.currentRow(), 0).text())
        if ok and n.strip():
            with db.session() as s: s.get(Warehouse, i).name = n.strip(); s.commit()
            self.reload()

    def imp(self):
        p, _ = QFileDialog.getOpenFileName(self, "ملف المخازن (عمود «المخزن»)", "", FILE_FILTER)
        if not p: return
        try: r = sv.import_warehouses(p)
        except Exception as e: theme.warn(self, f"الملف مش مفهوم: {e}"); return
        theme.info(self, f"اتضاف {r['new']} مخزن جديد", "تم الاستيراد"); self.reload()

    def toggle(self):
        i = self._id()
        if i is None: return
        with db.session() as s: w = s.get(Warehouse, i); w.active = not w.active; s.commit()
        self.reload()


# ------------------------------------------------------------------ المستخدمين
class UserDialog(QDialog):
    def __init__(self, parent=None, uid=None):
        super().__init__(parent); self.uid = uid
        self.setWindowTitle("بيانات المستخدم والصلاحيات"); self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumWidth(900); self.resize(1000, 740)
        from PySide6.QtWidgets import QScrollArea, QGridLayout, QFrame
        _outer = QVBoxLayout(self); _outer.setContentsMargins(0, 0, 0, 0); _outer.setSpacing(0)

        # ---------- رأس النافذة
        head = QFrame(); head.setStyleSheet(f"background:{theme.PRIMARY};")
        hv = QVBoxLayout(head); hv.setContentsMargins(22, 15, 22, 15); hv.setSpacing(3)
        ht = QLabel("بيانات المستخدم والصلاحيات"); ht.setStyleSheet("color:white;font-size:16pt;font-weight:bold;background:transparent;")
        hs = QLabel("اختر القسم فتتظبط صلاحياته تلقائيًا، وتقدر تعدّل أي صلاحية تحت."); hs.setStyleSheet("color:#F3D9DF;font-size:10pt;background:transparent;")
        hv.addWidget(ht); hv.addWidget(hs); _outer.addWidget(head)

        # ---------- منطقة تمرير
        _sc = QScrollArea(); _sc.setWidgetResizable(True); _sc.setFrameShape(QScrollArea.NoFrame)
        _sc.setStyleSheet(f"QScrollArea{{background:{theme.BG};border:none;}}"); _outer.addWidget(_sc, 1)
        _inner = QWidget(); _inner.setStyleSheet(f"background:{theme.BG};"); _sc.setWidget(_inner)
        body = QVBoxLayout(_inner); body.setContentsMargins(20, 18, 20, 18); body.setSpacing(16)

        self.un = QLineEdit(); self.fn = QLineEdit(); self.pw = QLineEdit(); self.pw.setEchoMode(QLineEdit.Password)
        self.pw.setPlaceholderText("سيبه فاضي لو مش هتغيّره" if uid else "اكتب باسورد")
        def _lab(t):
            x = QLabel(t); x.setStyleSheet(f"color:{theme.MUTED};font-weight:bold;background:transparent;"); return x

        # ====== كارت: بيانات المستخدم
        c1, c1l = theme.card(); c1l.addWidget(theme.h2("بيانات المستخدم"))
        g1 = QGridLayout(); g1.setHorizontalSpacing(16); g1.setVerticalSpacing(6)
        g1.addWidget(_lab("اسم المستخدم"), 0, 0); g1.addWidget(self.un, 1, 0)
        g1.addWidget(_lab("الاسم الكامل"), 0, 1); g1.addWidget(self.fn, 1, 1)
        g1.addWidget(_lab("الباسورد"), 0, 2); g1.addWidget(self.pw, 1, 2)
        for i in range(3): g1.setColumnStretch(i, 1)
        c1l.addLayout(g1)
        g2 = QGridLayout(); g2.setHorizontalSpacing(16); g2.setVerticalSpacing(6)
        self.role = QComboBox(); self.role.setMinimumHeight(34)
        for name in ROLE_BUNDLES: self.role.addItem(name)
        self.role.currentTextChanged.connect(self._apply_role)
        g2.addWidget(_lab("القسم / الدور الوظيفي"), 0, 0); g2.addWidget(self.role, 1, 0)
        self.admin = QCheckBox("مدير — كل الصلاحيات"); self.active = QCheckBox("الحساب نشط"); self.active.setChecked(True)
        ch = QHBoxLayout(); ch.addWidget(self.admin); ch.addSpacing(20); ch.addWidget(self.active); ch.addStretch()
        g2.addWidget(_lab("نوع الحساب"), 0, 1); g2.addLayout(ch, 1, 1)
        g2.setColumnStretch(0, 2); g2.setColumnStretch(1, 3)
        c1l.addLayout(g2); body.addWidget(c1)

        # ====== كارت: الصلاحيات في شبكة كروت
        c2, c2l = theme.card()
        hh = QHBoxLayout(); hh.addWidget(theme.h2("الصلاحيات حسب القسم")); hh.addStretch()
        hh.addWidget(theme.hint("كل قسم في كارت لوحده — زرّ «الكل» بيعلّم القسم كله.")); c2l.addLayout(hh)
        self.cb = {}; self._grp_all = []
        # باليتة متناسقة مع العنابي بتاع البرنامج — ألوان عميقة هادية
        GRP_COLORS = {"المبيعات": "#7A1026", "المالية والحسابات": "#0F766E", "المخازن والتسليم": "#1E40AF",
                      "الأمن والبوابة": "#92400E", "الفواتير الإلكترونية والضرائب": "#5B21B6", "إدارة النظام": "#334155"}
        grouped = {k for _, ks in PERM_GROUPS for k in ks}
        extra = [k for k in PERMS if k not in grouped]
        gmap = {name: [k for k in keys if k in PERMS] for name, keys in PERM_GROUPS}
        if extra: gmap["صلاحيات أخرى"] = extra
        # ترتيب الأعمدة متوازن عشان الكروت تملا الشاشة من غير فراغات
        COLS = [["المبيعات"],
                ["المالية والحسابات", "الأمن والبوابة"],
                ["الفواتير الإلكترونية والضرائب", "المخازن والتسليم", "إدارة النظام"]]
        placed = {n for col in COLS for n in col}
        for n in list(gmap):                                  # أي قسم جديد → أقصر عمود
            if n not in placed:
                COLS[min(range(3), key=lambda i: sum(len(gmap.get(x, [])) for x in COLS[i]))].append(n)

        def _make_card(grp_name, keys):
            color = GRP_COLORS.get(grp_name, "#6B6684")
            box = QFrame(); box.setStyleSheet(f"QFrame{{background:white;border:1px solid {theme.BORDER};border-radius:12px;}}")
            bv = QVBoxLayout(box); bv.setContentsMargins(0, 0, 0, 10); bv.setSpacing(0)
            hd = QFrame(); hd.setStyleSheet(f"background:{color};border-top-left-radius:12px;border-top-right-radius:12px;")
            hdl = QHBoxLayout(hd); hdl.setContentsMargins(12, 7, 12, 7)
            gl = QLabel(grp_name); gl.setStyleSheet("color:white;font-weight:bold;font-size:11pt;background:transparent;border:none;")
            allcb = QCheckBox("الكل"); allcb.setStyleSheet("color:white;font-weight:bold;background:transparent;border:none;")
            hdl.addWidget(gl); hdl.addStretch(); hdl.addWidget(allcb); bv.addWidget(hd)
            inner = QVBoxLayout(); inner.setContentsMargins(12, 9, 12, 2); inner.setSpacing(6)
            for k in keys:
                self.cb[k] = QCheckBox(PERMS[k]); self.cb[k].setStyleSheet("background:transparent;border:none;")
                inner.addWidget(self.cb[k])
            bv.addLayout(inner)
            def _t(c, ks_=keys):
                for kk in ks_: self.cb[kk].setChecked(c)
            allcb.toggled.connect(_t); self._grp_all.append(allcb)
            return box

        cols_row = QHBoxLayout(); cols_row.setSpacing(14)
        for col in COLS:
            cv = QVBoxLayout(); cv.setSpacing(14)
            for grp_name in col:
                if grp_name in gmap: cv.addWidget(_make_card(grp_name, gmap[grp_name]))
            cv.addStretch(1); cols_row.addLayout(cv, 1)
        c2l.addLayout(cols_row); body.addWidget(c2)

        # ====== كارت: المراجعة والاعتماد في ورديات
        c3, c3l = theme.card(); c3l.addWidget(theme.h2("صلاحية المراجعة والاعتماد في ورديات معيّنة"))
        c3l.addWidget(theme.hint("بيتحكم في المراجعة والاعتماد سوا. لو مش معلّم أي وردية = يشتغل في أي وقت. "
                                 "مثال: لو المالية مش موجودة وردية 2 أو 3 — ادّي مراجع الوردية دي صلاحية «اعتماد التصاريح» وعلّم ورديته، يقدر يعتمد بدالهم."))
        self.shift_cb = {}; sh = QHBoxLayout()
        for n in (1, 2, 3):
            self.shift_cb[n] = QCheckBox(sv.shift_label(n)); sh.addWidget(self.shift_cb[n])
        sh.addStretch(); c3l.addLayout(sh); body.addWidget(c3); body.addStretch()

        def _admin_toggle(c):
            self.role.setEnabled(not c)
            for w in self.cb.values(): w.setEnabled(not c)
            for a in self._grp_all: a.setEnabled(not c)
        self.admin.toggled.connect(_admin_toggle)

        # ---------- فوتر
        foot = QFrame(); foot.setStyleSheet(f"background:white;border-top:1px solid {theme.BORDER};")
        fv = QVBoxLayout(foot); fv.setContentsMargins(20, 12, 20, 12); fv.setSpacing(8)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED};font-weight:bold;background:transparent;"); fv.addWidget(self.err)
        fb = QHBoxLayout(); fb.addStretch(); fb.addWidget(theme.btn("إلغاء", "", self.reject)); fb.addWidget(theme.btn("حفظ المستخدم", "primary", self.save))
        fv.addLayout(fb); _outer.addWidget(foot)

        if uid:
            with db.session() as s:
                u = s.get(User, uid); self.un.setText(u.username); self.un.setReadOnly(True); self.fn.setText(u.full_name)
                self.admin.setChecked(u.is_admin); self.active.setChecked(u.active)
                for k in (u.perms or "").split(","):
                    if k in self.cb: self.cb[k].setChecked(True)
                for x in (u.review_shifts or "").split(","):
                    if x.strip().isdigit() and int(x) in self.shift_cb: self.shift_cb[int(x)].setChecked(True)

    def _apply_role(self, name):
        keys = ROLE_BUNDLES.get(name, [])
        if keys == ["__admin__"]:
            self.admin.setChecked(True); return
        if not keys and name.startswith("—"): return   # «بدون» = سيب اللي معلّم زي ما هو
        self.admin.setChecked(False)
        for k, c in self.cb.items(): c.setChecked(k in keys)   # يعلّم صلاحيات القسم ويشيل الباقي

    def save(self):
        perms = [k for k, c in self.cb.items() if c.isChecked()]
        shifts = [n for n, c in self.shift_cb.items() if c.isChecked()]
        try:
            if self.uid:
                sv.update_user(self.uid, self.fn.text(), perms, self.admin.isChecked(), self.active.isChecked(), self.pw.text() or None, shifts)
            else:
                uid = sv.create_user(self.un.text(), self.pw.text(), self.fn.text(), self.admin.isChecked(), perms)
                sv.update_user(uid, active=self.active.isChecked(), review_shifts=shifts)
            self.accept()
        except ValueError as e:
            self.err.setText(str(e))


class UsersPage(QWidget):
    def __init__(self, user):
        from . import cycle_widgets as cw
        super().__init__(); v = QVBoxLayout(self); v.addWidget(cw.banner("المستخدمين والصلاحيات", "كل موظف بيدخل باسمه، والأدمن بيحدد كل واحد يقدر يعمل إيه", [], "#334155"))
        self.user = user
        bar = QHBoxLayout(); bar.addWidget(theme.btn("+ مستخدم جديد", "primary", self.new)); bar.addWidget(theme.btn("تعديل", "", self.edit))
        if user.is_admin:
            self.b_rec = theme.btn("🔑 مفتاح الطوارئ", "", self.recovery_key); bar.addWidget(self.b_rec)
            self.rec_lbl = theme.hint(""); bar.addWidget(self.rec_lbl)
        bar.addStretch(); v.addLayout(bar)
        self.t = cw.table(["المستخدم", "الاسم", "النوع", "الحالة", "إجراءات"], (170, 230, 110, 110))
        tt.bar_buttons(bar, self, self.t, "المستخدمين")
        v.addWidget(self.t); self.t.doubleClicked.connect(lambda *_: self.edit()); self.reload(); self._rec_info()

    def reload(self):
        from . import cycle_widgets as cw
        with db.session() as s: objs = list(s.scalars(select(User).order_by(User.id)))
        rows = [dict(id=u.id, username=u.username, full_name=u.full_name,
                     kind="مدير" if u.is_admin else "مستخدم", status="نشط" if u.active else "موقوف") for u in objs]
        cw.fill(self.t, rows, [("username", "b"), ("full_name", "r"), ("kind", ""), ("status", "s")])
        cw.add_actions(self.t, rows, lambda r: [("edit", (lambda uid=r["id"]: self._edit_id(uid)))])

    def _rec_info(self):
        if not getattr(self, "rec_lbl", None): return
        from .. import recovery
        i = recovery.info()
        self.rec_lbl.setText(f"✓ في مفتاح طوارئ — اتعمل {i['at']} بواسطة {i['by']}" if i["exists"] else "⚠ مفيش مفتاح طوارئ — اعمل واحد")
        self.rec_lbl.setStyleSheet(f"color:{theme.GREEN if i['exists'] else theme.RED};font-weight:bold")

    def recovery_key(self):
        from .. import recovery
        if not theme.ask(self, ("اعمل مفتاح طوارئ جديد؟ المفتاح القديم هيتلغي.\n\n" if recovery.exists() else "اعمل مفتاح طوارئ؟\n\n")
                         + "المفتاح ده بيرجّع باسورد أي أدمن لو اتنسي. هيظهر مرة واحدة بس — اكتبه على ورقة وشيلها في مكان أمين.\n"
                         "ماتبعتهوش لحد على الموبايل أو الإيميل أو الشات."): return
        key = recovery.create(self.user)
        d = QDialog(self); d.setWindowTitle("مفتاح الطوارئ"); d.setLayoutDirection(Qt.RightToLeft); d.setMinimumWidth(520); v = QVBoxLayout(d)
        v.addWidget(theme.h2("اكتب المفتاح ده على ورقة دلوقتي"))
        kl = QLabel(key); kl.setAlignment(Qt.AlignCenter); kl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        kl.setStyleSheet("font-family:Consolas,monospace;font-size:20pt;font-weight:bold;letter-spacing:2px;background:#F1F5F9;border:2px dashed #0F766E;border-radius:12px;padding:16px")
        v.addWidget(kl)
        n = QLabel("• مش هيظهر تاني — البرنامج مش حافظه، حافظ نسخة متشفّرة بس.\n• بيشتغل مرة واحدة من شاشة الدخول «نسيت الباسورد؟».\n"
                   "• لو حد عرفه: اعمل مفتاح جديد فوراً (القديم بيتلغي).\n• ماتصوّرهوش وماتبعتهوش لحد.")
        n.setWordWrap(True); v.addWidget(n)
        b = QHBoxLayout(); b.addStretch(); b.addWidget(theme.btn("كتبته — إغلاق", "primary", d.accept)); v.addLayout(b); d.exec()
        self._rec_info()

    def new(self):
        if UserDialog(self).exec(): self.reload()

    def _edit_id(self, uid):
        if uid is not None and UserDialog(self, uid).exec(): self.reload()

    def edit(self):
        uid = None
        for r in range(self.t.rowCount()):                     # المستخدم المعلَّم بالتشيك بوكس الأول
            it0 = self.t.item(r, 0)
            if it0 and it0.checkState() == Qt.Checked: uid = it0.data(Qt.UserRole); break
        if uid is None:
            r = self.t.currentRow()
            if r < 0: theme.info(self, "علّم مستخدم بالمربع (أو اختر سطر) وبعدين «تعديل»"); return
            uid = self.t.item(r, 0).data(Qt.UserRole)
        self._edit_id(uid)


# ------------------------------------------------------------------ الإعدادات
class SettingsPage(QWidget):
    FIELDS = (("company_name_ar", "اسم الشركة (عربي)"), ("company_name_en", "اسم الشركة (إنجليزي)"), ("tax_id", "الرقم الضريبي للشركة"),
              ("address", "العنوان"), ("phone", "التليفون"))

    def __init__(self, user):
        from . import cycle_widgets as cw
        super().__init__(); self.user = user
        from PySide6.QtWidgets import QScrollArea
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QScrollArea.NoFrame)
        inner = QWidget(); sc.setWidget(inner); outer.addWidget(sc); v = QVBoxLayout(inner); v.addWidget(cw.banner("الإعدادات", "بيانات الشركة، الترقيم، الضريبة، النسخ الاحتياطي، وباسورد الاستيراد", [], "#334155"))
        g = QGroupBox("بيانات الشركة (بتظهر على الفاتورة المطبوعة)"); f = QFormLayout(g); self.w = {}
        for k, lbl in self.FIELDS:
            self.w[k] = QLineEdit(sv.get_setting(k)); f.addRow(lbl, self.w[k])
        v.addWidget(g)
        g2 = QGroupBox("ترقيم الفواتير"); f2 = QFormLayout(g2)
        self.w["inv_prefix"] = QLineEdit(sv.get_setting("inv_prefix", "A-")); f2.addRow("بادئة المبيعات المحلي (مثلاً A-)", self.w["inv_prefix"])
        self.next = QSpinBox(); self.next.setRange(1, 99_999_999); self.next.setValue(int(sv.get_setting("inv_next", "1") or 1)); f2.addRow("رقم فاتورة المحلي الجاية", self.next)
        self.w["cashinv_prefix"] = QLineEdit(sv.get_setting("cashinv_prefix", "N-")); f2.addRow("بادئة النقدي (N-)", self.w["cashinv_prefix"])
        self.cashnext = QSpinBox(); self.cashnext.setRange(1, 99_999_999); self.cashnext.setValue(int(sv.get_setting("cashinv_next", "1") or 1)); f2.addRow("رقم فاتورة النقدي الجاية", self.cashnext)
        self.w["exinv_prefix"] = QLineEdit(sv.get_setting("exinv_prefix", "E-")); f2.addRow("بادئة التصدير (E-)", self.w["exinv_prefix"])
        self.exnext = QSpinBox(); self.exnext.setRange(1, 99_999_999); self.exnext.setValue(int(sv.get_setting("exinv_next", "1") or 1)); f2.addRow("رقم فاتورة التصدير الجاية", self.exnext)
        self.w["pe_prefix"] = QLineEdit(sv.get_setting("pe_prefix", "Pe-")); f2.addRow("بادئة التصريح (Pe-)", self.w["pe_prefix"])
        self.penext = QSpinBox(); self.penext.setRange(1, 99_999_999); self.penext.setValue(int(sv.get_setting("pe_next", "1") or 1)); f2.addRow("رقم التصريح الجاي (محلي/تصدير/نقدي)", self.penext)
        self.vat = QSpinBox(); self.vat.setRange(0, 30); self.vat.setValue(int(float(sv.get_setting("vat_rate", "14")))); self.vat.setSuffix(" %"); f2.addRow("ضريبة القيمة المضافة (على الكل)", self.vat)
        self.idle = QSpinBox(); self.idle.setRange(0, 240); self.idle.setValue(int(sv.get_setting("idle_logout_min", "15") or 15)); self.idle.setSuffix(" دقيقة")
        self.idle.setSpecialValueText("مقفول"); f2.addRow("خروج أوتوماتيك لو الجهاز ساب من غير شغل", self.idle)
        v.addWidget(g2)
        h = QHBoxLayout(); h.addWidget(theme.btn("حفظ الإعدادات", "primary", self.save)); h.addStretch(); v.addLayout(h)
        g3 = QGroupBox("قاعدة البيانات"); f3 = QVBoxLayout(g3)
        self.path = QLabel(db.describe()); self.path.setWordWrap(True); self.path.setTextInteractionFlags(Qt.TextSelectableByMouse); f3.addWidget(self.path)
        h3 = QHBoxLayout(); h3.addWidget(theme.btn("تغيير الاتصال (SQL Server / محلي)", "", self.change_db))
        h3.addWidget(theme.btn("📂 افتح فولدر القاعدة", "", self.open_db_folder))
        h3.addWidget(theme.btn("📥 نقل / دمج بيانات من قاعدة محلية", "", self.migrate_data)); h3.addStretch(); f3.addLayout(h3)
        f3.addWidget(theme.hint("بعد تغيير الاتصال لازم تقفل البرنامج وتفتحه تاني. "
                                "ولو عندك بيانات على جهاز كان شغّال لوحده، استخدم «نقل / دمج بيانات» عشان تضمّها على السيرفر."))
        v.addWidget(g3)
        # ---- النسخ الاحتياطي الأوتوماتيك
        from .. import autobackup as ab
        gb = QGroupBox("النسخة الاحتياطية الأوتوماتيك (كل يوم)"); fb = QFormLayout(gb)
        self.bk_auto = QCheckBox("شغّال — نسخة كل يوم أوتوماتيك"); self.bk_auto.setChecked(ab.status()["on"]); fb.addRow("", self.bk_auto)
        if db.is_mssql():
            self.bk_dir = QLineEdit(sv.get_setting("backup_dir_server", "")); self.bk_dir.setPlaceholderText(r"فولدر على السيرفر نفسه — مثلاً D:\SQLBackups")
            fb.addRow("فولدر النسخ على السيرفر", self.bk_dir)
        else:
            self.bk_dir = QLineEdit(ab.folder())
            hbk = QHBoxLayout(); hbk.addWidget(self.bk_dir, 1); hbk.addWidget(theme.btn("📁 اختيار المكان", "", self.pick_backup_dir))
            fb.addRow("فولدر النسخ", hbk)
            self.bk_keep = QSpinBox(); self.bk_keep.setRange(1, 365); self.bk_keep.setValue(ab.keep_days()); self.bk_keep.setSuffix(" يوم"); fb.addRow("احتفظ بآخر", self.bk_keep)
        self.bk_state = QLabel(""); self.bk_state.setWordWrap(True); fb.addRow("آخر نسخة", self.bk_state)
        hb = QHBoxLayout(); hb.addWidget(theme.btn("💾 حفظ إعدادات النسخ", "primary", self.save_backup)); hb.addWidget(theme.btn("نسخة دلوقتي", "", self.backup_now)); hb.addStretch(); fb.addRow(hb)
        fb.addRow(theme.hint("الأحسن يبقى الفولدر على هارد تاني أو فلاشة/شبكة — لو الجهاز باظ النسخة تفضل موجودة."))
        v.addWidget(gb); self._bk_state()
        g4 = QGroupBox("الفاتورة الإلكترونية"); f4 = QVBoxLayout(g4)
        f4.addWidget(theme.hint("«إرسال للضرائب» من الفواتير والمرتجعات بيحط المستند في الطابور، و«وسيط التوقيع» على جهاز التوكن بيمضيه ويبعته. "
                                "الوسيط بيتفتح من اختصار «وسيط التوقيع» على سطح المكتب، أو من هنا لو التوكن في الجهاز ده."))
        h4 = QHBoxLayout(); h4.addWidget(theme.btn("فتح وسيط التوقيع على الجهاز ده", "green", self.open_agent)); h4.addStretch(); f4.addLayout(h4)
        v.addWidget(g4)
        # ===== حول البرنامج + حقوق الملكية =====
        from .. import OWNER, OWNER_EN, APP_NAME, APP_NAME_AR, APP_VERSION, COPYRIGHT, COPYRIGHT_EN, NOTICE
        gca = QGroupBox("حول البرنامج"); fca = QVBoxLayout(gca)
        about = QLabel(
            f"<div style='text-align:center'>"
            f"<div style='font-size:15pt;font-weight:bold;color:#7A1026'>{APP_NAME_AR}</div>"
            f"<div style='font-size:10pt;color:#D4A017;font-weight:bold'>Ceramica Venezia — ERP</div>"
            f"<div style='margin-top:4px;color:#64748b'>الإصدار {APP_VERSION}</div>"
            f"<div style='margin-top:10px;font-size:11pt'>تطوير وملكية: <b>{OWNER}</b> — {OWNER_EN}</div>"
            f"<div style='margin-top:6px;font-weight:bold'>{COPYRIGHT}</div>"
            f"<div style='color:#64748b'>{COPYRIGHT_EN}</div>"
            f"</div>")
        about.setWordWrap(True); about.setTextFormat(Qt.RichText); fca.addWidget(about)
        note = QLabel(NOTICE); note.setWordWrap(True)
        note.setStyleSheet("color:#64748b;font-size:9pt;background:#fdf6e9;border:1px solid #e8d9b5;border-radius:6px;padding:8px")
        fca.addWidget(note)
        v.addWidget(gca)
        if user.is_admin:
            from .. import import_guard as ig
            g5 = QGroupBox("باسورد استيراد الإكسل (الأدمن بس)"); f5 = QVBoxLayout(g5)
            self.imp_state = theme.hint(""); f5.addWidget(self.imp_state)
            f5.addWidget(theme.hint("أي حد عنده صلاحية «استيراد ملفات Excel» لازم يكتب باسورده + الباسورد ده. "
                                    "غيّره وقت ما تحب واديه للي محتاجه بس. كل استيراد (ومحاولة غلط) بيتسجل بالجهاز."))
            h5 = QHBoxLayout(); self.imp_pw = QLineEdit(); self.imp_pw.setEchoMode(QLineEdit.Password); self.imp_pw.setPlaceholderText("باسورد استيراد جديد (6 على الأقل)")
            self.imp_pw2 = QLineEdit(); self.imp_pw2.setEchoMode(QLineEdit.Password); self.imp_pw2.setPlaceholderText("تأكيد الباسورد")
            h5.addWidget(self.imp_pw); h5.addWidget(self.imp_pw2); h5.addWidget(theme.btn("حفظ باسورد الاستيراد", "primary", self.save_imp_pw))
            h5.addWidget(theme.btn("سجل الاستيراد", "", self.show_log)); f5.addLayout(h5)
            h6 = QHBoxLayout(); h6.addWidget(theme.btn("🔒 قفل الاستيراد دلوقتي (على الكل)", "danger", self.lock_imp)); h6.addStretch(); f5.addLayout(h6)
            # ---- باسورد تعديل الصنف (مستقل عن باسورد الاستيراد)
            f5.addWidget(theme.h2("🔑 باسورد تعديل الصنف"))
            self.ie_state = theme.hint(""); f5.addWidget(self.ie_state)
            f5.addWidget(theme.hint("باسورد مستقل بيتطلب قبل تعديل أو حذف صنف في دليل الأصناف. لو مش متحدد بيُستخدم باسورد المستخدم نفسه."))
            h7 = QHBoxLayout(); self.ie_pw = QLineEdit(); self.ie_pw.setEchoMode(QLineEdit.Password); self.ie_pw.setPlaceholderText("باسورد تعديل الصنف (6 على الأقل)")
            self.ie_pw2 = QLineEdit(); self.ie_pw2.setEchoMode(QLineEdit.Password); self.ie_pw2.setPlaceholderText("تأكيد الباسورد")
            h7.addWidget(self.ie_pw); h7.addWidget(self.ie_pw2); h7.addWidget(theme.btn("حفظ باسورد تعديل الصنف", "primary", self.save_item_edit_pw)); f5.addLayout(h7)
            # ---- باسورد المعاينة والتصدير (مستقل)
            f5.addWidget(theme.h2("🔑 باسورد المعاينة والتصدير"))
            self.pe_state = theme.hint(""); f5.addWidget(self.pe_state)
            f5.addWidget(theme.hint("باسورد مستقل بيتطلب قبل «معاينة وتعديل الأسعار» وقبل تصدير أي Excel. سيبه فاضي = من غير حماية."))
            h8 = QHBoxLayout(); self.pe_pw = QLineEdit(); self.pe_pw.setEchoMode(QLineEdit.Password); self.pe_pw.setPlaceholderText("باسورد المعاينة والتصدير (6 على الأقل)")
            self.pe_pw2 = QLineEdit(); self.pe_pw2.setEchoMode(QLineEdit.Password); self.pe_pw2.setPlaceholderText("تأكيد الباسورد")
            h8.addWidget(self.pe_pw); h8.addWidget(self.pe_pw2); h8.addWidget(theme.btn("حفظ باسورد المعاينة والتصدير", "primary", self.save_pe_pw)); f5.addLayout(h8)
            v.addWidget(g5); self.user = user; self._imp_state(); self._ie_state(); self._pe_state()
        v.addStretch()

    def _imp_state(self):
        from .. import import_guard as ig
        self.imp_state.setText("الحالة: ✓ باسورد الاستيراد متحدد" if ig.import_password_set() else "الحالة: ⚠ باسورد الاستيراد لسه متحددش — الاستيراد مقفول على الكل")

    def _ie_state(self):
        from .. import import_guard as ig
        self.ie_state.setText("الحالة: ✓ باسورد تعديل الصنف متحدد" if ig.item_edit_password_set() else "الحالة: ⚠ مش متحدد — بيُستخدم باسورد المستخدم")

    def save_item_edit_pw(self):
        from .. import import_guard as ig
        if self.ie_pw.text() != self.ie_pw2.text(): theme.warn(self, "الباسوردين مش زي بعض"); return
        try: ig.set_item_edit_password(self.user, self.ie_pw.text())
        except (ValueError, PermissionError) as e: theme.warn(self, str(e)); return
        self.ie_pw.clear(); self.ie_pw2.clear(); self._ie_state(); theme.info(self, "اتحفظ باسورد تعديل الصنف ✓", "تم")

    def _pe_state(self):
        from .. import import_guard as ig
        self.pe_state.setText("الحالة: ✓ باسورد المعاينة والتصدير متحدد" if ig.preview_export_password_set() else "الحالة: ⚠ مش متحدد — المعاينة والتصدير مفتوحين من غير باسورد")

    def save_pe_pw(self):
        from .. import import_guard as ig
        if self.pe_pw.text() != self.pe_pw2.text(): theme.warn(self, "الباسوردين مش زي بعض"); return
        try: ig.set_preview_export_password(self.user, self.pe_pw.text())
        except (ValueError, PermissionError) as e: theme.warn(self, str(e)); return
        self.pe_pw.clear(); self.pe_pw2.clear(); self._pe_state()
        theme.info(self, "اتحفظ باسورد المعاينة والتصدير ✓" if ig.preview_export_password_set() else "اتشال باسورد المعاينة والتصدير — بقى مفتوح", "تم")

    def save_imp_pw(self):
        from .. import import_guard as ig
        if self.imp_pw.text() != self.imp_pw2.text(): theme.warn(self, "الباسوردين مش زي بعض"); return
        try: ig.set_import_password(self.user, self.imp_pw.text())
        except (ValueError, PermissionError) as e: theme.warn(self, str(e)); return
        self.imp_pw.clear(); self.imp_pw2.clear(); self._imp_state(); theme.info(self, "اتحفظ باسورد الاستيراد الجديد ✓", "تم")

    def lock_imp(self):
        from .. import import_guard as ig
        if not theme.ask(self, "قفل الاستيراد على الكل دلوقتي؟\nالباسورد الحالي هيبطل، ومحدش هيقدر يستورد لحد ما تحط باسورد جديد."): return
        ig.lock_import(self.user); self._imp_state(); theme.info(self, "اتقفل الاستيراد ✓ — حط باسورد جديد لما تحب تفتحه.", "تم")

    def show_log(self):
        ImportLogDialog(self).exec()

    def save(self):
        vals = {k: w.text().strip() for k, w in self.w.items()}; vals["inv_next"] = self.next.value(); vals["vat_rate"] = self.vat.value()
        vals["exinv_next"] = self.exnext.value(); vals["cashinv_next"] = self.cashnext.value()
        vals["pe_next"] = self.penext.value()
        vals["idle_logout_min"] = str(self.idle.value())
        sv.set_settings(vals); theme.info(self, "اتحفظت الإعدادات")

    def open_agent(self):
        import sys, subprocess
        args = [sys.executable, "--agent"] if getattr(sys, "frozen", False) else [sys.executable, os.path.abspath(sys.argv[0]), "--agent"]
        try: subprocess.Popen(args)
        except Exception as e: theme.warn(self, f"مقدرتش أفتح الوسيط: {e}")

    def change_db(self):
        from .connection_dialog import ConnectionDialog
        if ConnectionDialog(self).exec():
            self.path.setText(db.describe())
            theme.info(self, "اتحفظ الاتصال الجديد. اقفل البرنامج وافتحه تاني عشان يشتغل عليه.", "تم")

    def migrate_data(self):
        from .migrate_dialog import DataMigrateDialog
        DataMigrateDialog(self).exec()

    def pick_backup_dir(self):
        """اختيار فولدر حفظ النسخة الاحتياطية المحلية بنافذة استعراض."""
        from PySide6.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(self, "اختار فولدر حفظ النسخة الاحتياطية", self.bk_dir.text() or "")
        if d: self.bk_dir.setText(d)

    def open_db_folder(self):
        """يفتح فولدر القاعدة المحلية (فيه ملف sales.db) في الإكسبلورر — عشان تلاقيه بسهولة للنسخ أو النقل/الدمج."""
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        import os as _os
        folder = db.app_dir()
        f = db.db_path()
        if _os.name == "nt" and _os.path.exists(f):
            try: _os.system(f'explorer /select,"{f}"'); return     # بيفتح الفولدر ومعلّم على الملف نفسه
            except Exception: pass
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))

    def _bk_state(self):
        from .. import autobackup as ab
        st = ab.status()
        t = f"✓ {st['last']}\n{st['file']}" if st["last"] else "⚠ لسه مفيش نسخة"
        if st["err"]: t += f"\n✗ آخر محاولة فشلت: {st['err']}"
        self.bk_state.setText(t); self.bk_state.setStyleSheet(f"color:{theme.RED if st['err'] or not st['last'] else theme.GREEN};font-weight:bold")

    def save_backup(self):
        vals = {"backup_auto": "1" if self.bk_auto.isChecked() else "0"}
        if db.is_mssql(): vals["backup_dir_server"] = self.bk_dir.text().strip()
        else: vals.update(backup_dir=self.bk_dir.text().strip(), backup_keep=str(self.bk_keep.value()))
        sv.set_settings(vals); theme.info(self, "اتحفظت إعدادات النسخ الاحتياطي ✓", "تم"); self._bk_state()

    def backup_now(self):
        from .. import autobackup as ab
        try: p = ab.run_now(getattr(self, "user", None).username if getattr(self, "user", None) else "")
        except Exception as e: theme.warn(self, f"النسخة فشلت:\n{e}"); self._bk_state(); return
        theme.info(self, "اتعملت نسخة احتياطية:\n" + p, "تم"); self._bk_state()

    def backup(self):
        try: theme.info(self, "اتعملت نسخة احتياطية في:\n" + db.backup(), "تم")
        except Exception as e: theme.warn(self, str(e))


class ImportLogDialog(QDialog):
    """سجل استيراد الإكسل — للعرض بس، مفيش مسح."""
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("سجل استيراد الإكسل"); self.resize(1250, 620)
        from .. import import_guard as ig
        from . import cycle_widgets as cw, table_tools as tt
        v = QVBoxLayout(self)
        t = cw.table(["#", "التاريخ والوقت", "المستخدم", "الصفحة", "الملف", "جديد", "اتحدّث", "اسم الجهاز", "مستخدم الويندوز", "IP", "النتيجة", "ملاحظة"],
                     (50, 140, 100, 160, 200, 60, 60, 130, 120, 110, 110, 200))
        rows = ig.log_rows()
        cw.fill(t, rows, [("id", ""), ("at", "t"), ("user", "b"), ("page", ""), ("file", "r"), ("added", ""), ("updated", ""),
                          ("computer", ""), ("win_user", ""), ("ip", ""), ("result", ""), ("note", "r")])
        for r, row in enumerate(rows):
            if row["result"] != "تم": t.item(r, 10).setForeground(Qt.red)
        v.addWidget(theme.hint("السجل ده للعرض بس — محدش يقدر يمسح منه من جوه البرنامج.")); v.addWidget(t, 1)
        h = QHBoxLayout(); h.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, t, "سجل استيراد الإكسل"))); h.addStretch()
        h.addWidget(theme.btn("إغلاق", "", self.accept)); v.addLayout(h)


# ------------------------------------------------------------------ سجل الحركات (الأدمن بس)
class AuditPage(QWidget):
    """كل العمليات المهمة: مين عمل إيه وإمتى ومن أنهي جهاز — للعرض بس، مفيش مسح"""
    def __init__(self, user):
        from . import cycle_widgets as cw
        super().__init__(); self.user = user; v = cw.page_layout(self)
        v.addWidget(cw.banner("سجل الحركات", "كل اللي اتعمل في البرنامج: تصاريح، إذون، خروج، مراجعة، فواتير، ضرائب، أسعار، مستخدمين، دخول وخروج — "
                              "باسم الموظف والجهاز. للعرض بس، ومحدش يقدر يمسحه.", [theme.btn("تحديث", "", self.reload)], "#334155"))
        if not user.is_admin:
            v.addWidget(theme.hint("السجل ده للأدمن بس.")); return
        b = QHBoxLayout(); self.q = cw.search_box("بحث باسم الموظف أو الـ IP…", self.reload); b.addWidget(self.q, 1)
        self.dr = cw.DateRange(0, all_dates=False, on_change=self.reload); b.addWidget(self.dr); v.addLayout(b)
        b2 = QHBoxLayout(); self.sum = theme.hint(""); b2.addWidget(self.sum); b2.addStretch()
        self.t = cw.table(["الوقت", "الموظف", "العملية", "على", "التفاصيل", "النتيجة", "الجهاز", "IP"], (140, 120, 200, 180, 380, 70, 130, 110), multi=False)
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "سجل الحركات")))
        b2.addWidget(theme.btn("طباعة", "", lambda: tt.print_view(self, self.t, "سجل الحركات", ""))); v.addLayout(b2)
        v.addWidget(self.t, 1); self.reload()

    def refresh(self): self.reload()

    def reload(self, *_):
        if not self.user.is_admin: return
        from .. import audit
        from . import cycle_widgets as cw
        d1, d2 = self.dr.range(); rows = audit.rows(d1, d2, self.q.text())
        for r in rows: r["at_s"] = f"{r['at']:%Y-%m-%d %H:%M:%S}"
        cw.fill(self.t, rows, [("at_s", ""), ("user", "b"), ("action", ""), ("target", ""), ("details", "r"), ("result", "s"), ("computer", ""), ("ip", "")])
        self.sum.setText(f"{len(rows):,} حركة")


class CustomFieldsPage(QWidget):
    """تعريف الأعمدة/الحقول الإضافية لكل كيان — بتظهر في البرنامج والويب."""
    TITLE = "الحقول الإضافية"

    def __init__(self, user):
        from . import cycle_widgets as cw
        from .. import custom_fields as cf
        super().__init__(); self.user = user; self.cf = cf
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("الحقول الإضافية (أعمدة تضيفها بنفسك)",
                              "عرّف أعمدة زيادة لأي كيان — بتظهر في شاشة الإدخال والجدول، في البرنامج والويب", [], "#7C3AED"))
        bar = QHBoxLayout()
        self.ent = QComboBox()
        for key, label in cf.ENTITIES.items():
            self.ent.addItem(label, key)
        self.ent.currentIndexChanged.connect(self.reload)
        bar.addWidget(QLabel("الكيان:")); bar.addWidget(self.ent, 1)
        self.fld = QLineEdit(); self.fld.setPlaceholderText("اسم الحقل الجديد (مثلاً: مندوب المبيعات)")
        bar.addWidget(self.fld, 2)
        self.ftype = QComboBox(); self.ftype.addItem("نص", "text"); self.ftype.addItem("قايمة اختيار", "list")
        self.ftype.currentIndexChanged.connect(self._sync_type); bar.addWidget(QLabel("النوع:")); bar.addWidget(self.ftype)
        bar.addWidget(theme.btn("➕ إضافة حقل", "primary", self.add))
        v.addLayout(bar)
        # خانة اختيارات القايمة (تظهر لما النوع = قايمة اختيار)
        self.choices = QLineEdit(); self.choices.setPlaceholderText("اختيارات القايمة مفصولة بفاصلة — مثلاً: ممتاز، جيد، ضعيف")
        self.choices.hide(); self.choices.returnPressed.connect(self.add); v.addWidget(self.choices)
        self.t = QTableWidget(0, 3); self.t.setHorizontalHeaderLabels(["اسم الحقل", "النوع / الاختيارات", "حذف"])
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers); self.t.verticalHeader().setVisible(False)
        self.t.setColumnWidth(0, 260); self.t.setColumnWidth(1, 360); self.t.horizontalHeader().setStretchLastSection(True)
        v.addWidget(self.t, 1)
        v.addWidget(theme.hint("بعد ما تضيف حقل بيظهر فورًا في شاشة الإدخال وفي الجدول للكيان ده — وبرضه في الموقع (الويب). "
                               "«قايمة اختيار» = الموظف يختار من قايمة منسدلة (بسكرول بار) بدل ما يكتب."))
        self.fld.returnPressed.connect(self.add)
        self.reload()

    def _sync_type(self, *_):
        self.choices.setVisible(self.ftype.currentData() == "list")

    def _entity(self):
        return self.ent.currentData()

    def reload(self, *_):
        ent = self._entity()
        defs = self.cf.field_defs(ent)
        self.t.setRowCount(0)
        for d in defs:
            i = self.t.rowCount(); self.t.insertRow(i)
            it = QTableWidgetItem(d["label"]); it.setTextAlignment(Qt.AlignCenter); self.t.setItem(i, 0, it)
            desc = "نص" if d["type"] == "text" else ("قايمة: " + "، ".join(d["choices"]))
            it2 = QTableWidgetItem(desc); it2.setTextAlignment(Qt.AlignCenter); self.t.setItem(i, 1, it2)
            btn = theme.btn("🗑 حذف", "danger", lambda _=0, n=d["label"]: self.remove(n))
            self.t.setCellWidget(i, 2, btn)

    def add(self):
        name = self.fld.text().strip()
        if not name:
            theme.info(self, "اكتب اسم الحقل الأول."); return
        typ = self.ftype.currentData()
        choices = [c.strip() for c in self.choices.text().replace("،", ",").split(",") if c.strip()] if typ == "list" else []
        if typ == "list" and not choices:
            theme.info(self, "اكتب اختيارات القايمة مفصولة بفاصلة."); return
        self.cf.add_field(self._entity(), name, typ, choices)
        self.fld.clear(); self.choices.clear(); self.reload()

    def remove(self, name):
        if theme.ask(self, f"حذف الحقل «{name}»؟ (البيانات المتسجّلة فيه بتفضل محفوظة)"):
            self.cf.remove_field(self._entity(), name); self.reload()
