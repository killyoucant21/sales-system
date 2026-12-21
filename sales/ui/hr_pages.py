# -*- coding: utf-8 -*-
"""شاشات شؤون العاملين (HR): الدليل، الكروت، المؤثرات، الورديات، التأخيرات،
التقارير، المراسلات، العهد، العيادة، محطة الحضور، والاستحقاقات."""
from __future__ import annotations
import datetime as dt, os, shutil
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox,
                               QTableWidgetItem, QFileDialog, QDialog, QFormLayout, QDoubleSpinBox,
                               QDateEdit, QSpinBox, QTabWidget, QGroupBox, QTextEdit, QCompleter,
                               QAbstractItemView, QFrame)
from . import theme
from . import cycle_widgets as cw
from . import table_tools as tt
from .. import hr, db

COLOR = "#0E7490"   # سماوي غامق لقسم الشؤون الإدارية

ST_LABEL = {"active": "على رأس العمل", "suspended_temp": "موقوف مؤقتًا", "suspended_final": "موقوف نهائي"}
ST_COLOR = {"active": theme.GREEN, "suspended_temp": "#D97706", "suspended_final": "#DC2626"}

AR_MONTHS = ["", "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
EFFECT_COLOR = {"حضور": theme.GREEN, "غياب": "#DC2626", "راحة": "#64748B", "يوم سنوي": "#D4A017",
                "نصف يوم سنوي": "#CA8A04", "عارضة": "#0E7490", "مرضى": "#7C3AED", "إصابة": "#DB2777",
                "بدون أجر": "#334155", "مأمورية": "#2563EB", "عيادة": "#9333EA", "بدل راحة": "#B45309",
                "بدل إصابي": "#BE185D", "غير مكلف": "#475569", "يوم مجموعة الأجر": "#0891B2",
                "نصف يوم بدون أجر": "#1E293B", "لا تغيير": "#94A3B8"}


def photos_dir():
    d = os.path.join(db.app_dir(), "emp_photos")
    os.makedirs(d, exist_ok=True)
    return d


def save_photo(src, code):
    """نسخ صورة الموظف لمجلد الصور وإرجاع المسار."""
    ext = os.path.splitext(src)[1].lower() or ".png"
    dst = os.path.join(photos_dir(), f"{code}{ext}")
    try:
        shutil.copyfile(src, dst)
        return dst
    except Exception:
        return ""


class EmployeePicker(QWidget):
    """بحث واختيار موظف بالكود أو الاسم (مشترك بين الشاشات)."""
    def __init__(self, on_pick=None, placeholder="اكتب كود أو اسم الموظف ثم Enter…"):
        super().__init__()
        self.on_pick = on_pick; self.emp_id = None
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0)
        self.q = QLineEdit(); self.q.setPlaceholderText(placeholder); self.q.setMinimumHeight(40)
        self.q.returnPressed.connect(self.search)
        self.box = QComboBox(); self.box.setMinimumWidth(320); self.box.currentIndexChanged.connect(self._pick)
        self.box.hide()
        h.addWidget(self.q, 1); h.addWidget(self.box)
        h.addWidget(theme.btn("🔎 بحث", "primary", self.search))

    def search(self):
        t = self.q.text().strip()
        if not t:
            return
        res = hr.find_employees(t, limit=40)
        self.box.blockSignals(True); self.box.clear()
        if not res:
            theme.info(self, "مفيش موظف بالبيانات دي."); self.box.hide(); self.box.blockSignals(False); return
        for eid, code, name, dept, sub in res:
            self.box.addItem(f"{code} — {name}", eid)
        self.box.blockSignals(False); self.box.show()
        if len(res) == 1:
            self.box.setCurrentIndex(0); self._pick()

    def _pick(self):
        eid = self.box.currentData()
        if eid:
            self.emp_id = eid
            if self.on_pick:
                self.on_pick(eid)


class EmployeeDirectoryPage(QWidget):
    TITLE = "دليل شؤون الموظفين"
    SUB = "الدليل المركزي الشامل لجميع العاملين بالشركة (التسكين) — بيانات، تصنيف بالحالة، بحث واستيراد"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner(self.TITLE, self.SUB,
                              [theme.btn("➕ إضافة موظف جديد", "primary", self.add),
                               theme.btn("⤓ استيراد التسكين (Excel)", "", self.import_file)], color=COLOR))
        self.k = cw.Kpis(4); v.addWidget(self.k)

        b = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("ابحث بالاسم، الكود، الرقم القومي، التليفون أو القسم…")
        self.q.returnPressed.connect(self.reload)
        self.fac = cw.combo(["كل المصانع"], first=None); self.fac.currentIndexChanged.connect(self.reload)
        self.st = cw.combo(["كل الحالات", "على رأس العمل", "موقوف مؤقتًا", "موقوف نهائي"], first=None)
        self.st.currentIndexChanged.connect(self.reload)
        b.addWidget(self.q, 1)
        b.addWidget(QLabel("المصنع")); b.addWidget(self.fac)
        b.addWidget(QLabel("الحالة")); b.addWidget(self.st)
        b.addWidget(theme.btn("🔎 تصفية", "primary", self.reload))
        v.addLayout(b)

        b2 = QHBoxLayout()
        b2.addWidget(theme.btn("✏️ تعديل", "", self.edit))
        b2.addWidget(theme.btn("⏸ إيقاف مؤقت", "", lambda: self._set("suspended_temp")))
        b2.addWidget(theme.btn("🛑 موقوف نهائي", "", lambda: self._set("suspended_final")))
        b2.addWidget(theme.btn("▶ إعادة للعمل", "green", lambda: self._set("active")))
        b2.addStretch()
        b2.addWidget(theme.btn("🖨 معاينة وطباعة", "", lambda: tt.print_view(self, self.t, "دليل الموظفين")))
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "دليل_الموظفين")))
        v.addLayout(b2)

        self.t = cw.table(["الكود", "اسم الموظف", "المصنع", "القسم / المجموعة", "الوظيفة",
                           "تاريخ التعيين", "الرقم القومي", "الرقم التأميني", "عقد", "الحالة"],
                          (70, 230, 90, 190, 110, 100, 130, 110, 60, 110), multi=False)
        self.t.doubleClicked.connect(lambda *_: self.edit())
        v.addWidget(self.t, 1)
        self._load_factories(); self.reload()

    def add(self):
        if EmployeeDialog(self, user=self.user).exec():
            self._load_factories(); self.reload()

    def edit(self):
        e = self._sel()
        if not e:
            theme.info(self, "اختار موظف الأول."); return
        if EmployeeDialog(self, emp_id=e.id, user=self.user).exec():
            self.reload()

    def _load_factories(self):
        cur = self.fac.currentText()
        self.fac.blockSignals(True)
        self.fac.clear(); self.fac.addItems(["كل المصانع"] + hr.factories())
        i = self.fac.findText(cur)
        if i >= 0: self.fac.setCurrentIndex(i)
        self.fac.blockSignals(False)

    def reload(self, *_):
        st_map = {"على رأس العمل": "active", "موقوف مؤقتًا": "suspended_temp", "موقوف نهائي": "suspended_final"}
        status = st_map.get(self.st.currentText(), "all")
        factory = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        self.rows = hr.directory(status=status, factory=factory, search=self.q.text().strip())
        s = hr.stats()
        self.k.set([("إجمالي الموظفين", s["total"], COLOR), ("على رأس العمل", s["active"], theme.GREEN),
                    ("موقوف مؤقتًا", s["temp"], "#D97706"), ("موقوف نهائي", s["final"], "#DC2626")])
        self.t.setRowCount(0)
        for e in self.rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            vals = [e.code, e.name, e.factory, e.sub_form_emp, e.job,
                    e.hire_date.strftime("%Y-%m-%d") if e.hire_date else "",
                    e.national_id, e.insurance_no, e.contract, ST_LABEL.get(e.status, e.status)]
            for c, val in enumerate(vals):
                it = QTableWidgetItem(str(val)); it.setTextAlignment(Qt.AlignCenter)
                if c == 0: it.setData(Qt.UserRole, e.id)
                if c == 9:
                    it.setForeground(QColor(ST_COLOR.get(e.status, "#334155")))
                self.t.setItem(i, c, it)

    def _sel(self):
        r = self.t.currentRow()
        return self.rows[r] if 0 <= r < len(self.rows) else None

    def _set(self, status):
        e = self._sel()
        if not e:
            theme.info(self, "اختار موظف الأول."); return
        hr.set_status(e.id, status)
        self.reload()

    def import_file(self):
        path, _ = QFileDialog.getOpenFileName(self, "اختر ملف التسكين (Excel)", "", "Excel (*.xlsx *.xlsm)")
        if not path:
            return
        try:
            added, updated = hr.import_tasqeen(path)
            self._load_factories()
            self.reload()
            theme.info(self, f"تم الاستيراد بنجاح.\nمضاف: {added}  —  محدَّث: {updated}", "تم")
        except Exception as ex:
            theme.info(self, f"تعذّر الاستيراد:\n{ex}", "خطأ")

    def refresh(self): self.reload()


# ====================================================================== تسجيل / تعديل موظف
class EmployeeDialog(QDialog):
    """إضافة موظف جديد أو تعديله: البيانات + الصورة + المرتب (يتقفل بعد الحفظ)."""
    def __init__(self, parent=None, emp_id=None, user=None):
        super().__init__(parent)
        self.setWindowTitle("بيانات الموظف"); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(680)
        self.emp_id = emp_id; self.user = user
        self.is_admin = bool(getattr(user, "is_admin", False))
        self.photo_path = ""
        v = QVBoxLayout(self)
        tabs = QTabWidget(); v.addWidget(tabs)

        # ---- تبويب البيانات
        w1 = QWidget(); top = QHBoxLayout(w1)
        f = QFormLayout()
        self.code = QLineEdit(); f.addRow("كود الموظف *", self.code)
        self.name = QLineEdit(); f.addRow("اسم الموظف *", self.name)
        self.factory = QComboBox(); self.factory.setEditable(True); self.factory.addItems(["", "فينيسيا 1", "فينيسيا 2", "فينيسيا 3", "مشترك"]); f.addRow("المصنع", self.factory)
        self.form = QLineEdit(); f.addRow("القسم / الإدارة", self.form)
        self.sub = QLineEdit(); f.addRow("القسم الفرعي / المجموعة", self.sub)
        self.job = QLineEdit(); f.addRow("الوظيفة / المسمى", self.job)
        self.hire = QDateEdit(QDate.currentDate()); self.hire.setCalendarPopup(True); self.hire.setDisplayFormat("yyyy-MM-dd"); f.addRow("تاريخ التعيين", self.hire)
        self.shift = QComboBox(); self.shift.addItems(list(hr.SHIFTS.keys())); f.addRow("الوردية", self.shift)
        self.contract = QComboBox(); self.contract.addItems(["عقد", "بدون"]); f.addRow("عقد / بدون", self.contract)
        self.nat = QLineEdit(); f.addRow("الرقم القومي", self.nat)
        self.ins = QLineEdit(); f.addRow("الرقم التأميني", self.ins)
        self.insjob = QLineEdit(); f.addRow("الوظيفة بالتأمينات", self.insjob)
        self.edu = QLineEdit(); f.addRow("المؤهل الدراسي", self.edu)
        self.marital = QComboBox(); self.marital.addItems([""] + hr.MARITAL); f.addRow("الحالة الاجتماعية", self.marital)
        self.gov = QComboBox(); self.gov.setEditable(True); self.gov.addItems([""] + hr.GOVERNORATES); f.addRow("المحافظة", self.gov)
        self.addr = QLineEdit(); f.addRow("العنوان", self.addr)
        self.box_no = QLineEdit(); f.addRow("رقم البوكس", self.box_no)
        self.phone = QLineEdit(); f.addRow("التليفون", self.phone)
        top.addLayout(f, 1)

        # ---- الصورة
        pc = QVBoxLayout()
        self.pic = QLabel(); self.pic.setFixedSize(150, 170); self.pic.setAlignment(Qt.AlignCenter)
        self.pic.setStyleSheet("border:2px dashed #CBD5E1;border-radius:10px;background:#F8FAFC;color:#94A3B8")
        self.pic.setText("لا صورة")
        pc.addWidget(self.pic); pc.addWidget(theme.btn("📷 اختر صورة", "", self.pick_photo))
        pc.addStretch()
        top.addLayout(pc)
        tabs.addTab(w1, "بيانات الموظف")

        # ---- تبويب المرتب (سرّي)
        w2 = QWidget(); sf = QFormLayout(w2)
        note = QLabel("المرتب سرّي ويظهر في قسم الاستحقاقات فقط. الإجمالي = الشامل + الأداء + الأرباح + التميز. الشهري منفصل.")
        note.setWordWrap(True); note.setStyleSheet("color:#92400E;background:#FEF3C7;border-radius:6px;padding:8px")
        sf.addRow(note)
        self.sal = {}
        for key, lbl in (("shamel", "الشامل"), ("adaa", "الأداء"), ("arbah", "الأرباح"), ("tamayoz", "التميز")):
            sp = QDoubleSpinBox(); sp.setRange(0, 1e7); sp.setGroupSeparatorShown(True); sp.valueChanged.connect(self._recalc)
            self.sal[key] = sp; sf.addRow(lbl, sp)
        self.total_lbl = QLabel("0.00"); self.total_lbl.setStyleSheet(f"color:{COLOR};font-weight:bold;font-size:14pt")
        sf.addRow("الإجمالي", self.total_lbl)
        self.sal["shahri"] = QDoubleSpinBox(); self.sal["shahri"].setRange(0, 1e7); self.sal["shahri"].setGroupSeparatorShown(True)
        sf.addRow("الشهري (منفصل)", self.sal["shahri"])
        self.lock_note = QLabel(""); self.lock_note.setStyleSheet(f"color:{theme.RED}"); sf.addRow(self.lock_note)
        tabs.addTab(w2, "المرتب (استحقاقات)")
        self.tabs = tabs

        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED}"); v.addWidget(self.err)
        h = QHBoxLayout(); h.addStretch()
        h.addWidget(theme.btn("💾 حفظ", "primary", self.save)); h.addWidget(theme.btn("إلغاء", "", self.reject))
        v.addLayout(h)

        if emp_id:
            self._load()
        else:
            self.hire.setDate(QDate.currentDate())

    def pick_photo(self):
        p, _ = QFileDialog.getOpenFileName(self, "صورة الموظف", "", "صور (*.png *.jpg *.jpeg)")
        if p:
            self.photo_path = p
            self.pic.setPixmap(QPixmap(p).scaled(150, 170, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def _recalc(self):
        t = sum(self.sal[k].value() for k in ("shamel", "adaa", "arbah", "tamayoz"))
        self.total_lbl.setText(f"{t:,.2f}")

    def _load(self):
        e = hr.get_employee(self.emp_id)
        if not e:
            return
        self.code.setText(e["code"]); self.code.setReadOnly(True)
        self.name.setText(e["name"]); self.factory.setCurrentText(e["factory"] or "")
        self.form.setText(e["form_emp"]); self.sub.setText(e["sub_form_emp"]); self.job.setText(e["job"])
        if e["hire_date"]:
            self.hire.setDate(QDate(e["hire_date"].year, e["hire_date"].month, e["hire_date"].day))
        self.shift.setCurrentText(e["shift"] or "الوردية الأولى")
        self.contract.setCurrentText(e["contract"] or "عقد")
        self.nat.setText(e["national_id"]); self.ins.setText(e["insurance_no"]); self.insjob.setText(e["insurance_job"])
        self.edu.setText(e["education"]); self.marital.setCurrentText(e["marital"] or "")
        self.gov.setCurrentText(""); self.addr.setText(e["address"]); self.box_no.setText(e["box_no"]); self.phone.setText(e["phone"])
        if e["photo"] and os.path.exists(e["photo"]):
            self.pic.setPixmap(QPixmap(e["photo"]).scaled(150, 170, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        # المرتب
        sal = hr.get_salary(self.emp_id)
        if sal:
            for k in ("shamel", "adaa", "arbah", "tamayoz", "shahri"):
                self.sal[k].setValue(sal[k])
            self._recalc()
            if sal["locked"] and not self.is_admin:
                for sp in self.sal.values():
                    sp.setReadOnly(True)
                self.lock_note.setText("🔒 المرتب متقفل — محتاج تصريح من المدير لتعديله.")

    def save(self):
        try:
            data = dict(code=self.code.text().strip(), name=self.name.text().strip(),
                        factory=self.factory.currentText().strip(), form_emp=self.form.text().strip(),
                        sub_form_emp=self.sub.text().strip(), job=self.job.text().strip(),
                        hire_date=self.hire.date().toString("yyyy-MM-dd"), shift=self.shift.currentText(),
                        contract=self.contract.currentText(), national_id=self.nat.text().strip(),
                        insurance_no=self.ins.text().strip(), insurance_job=self.insjob.text().strip(),
                        education=self.edu.text().strip(), marital=self.marital.currentText(),
                        address=self.addr.text().strip(), box_no=self.box_no.text().strip(), phone=self.phone.text().strip())
            if not data["code"] or not data["name"]:
                self.err.setText("لازم الكود والاسم."); return
            if self.photo_path:
                data["photo"] = save_photo(self.photo_path, data["code"])
            self.emp_id = hr.save_employee(data, self.emp_id)
            # المرتب
            uname = getattr(self.user, "username", "")
            vals = {k: self.sal[k].value() for k in ("shamel", "adaa", "arbah", "tamayoz", "shahri")}
            if any(vals.values()):
                ok, msg = hr.save_salary(self.emp_id, vals, user=uname, is_admin=self.is_admin)
                if not ok:
                    theme.warn(self, msg + "\nاتحفظت باقي البيانات، والمرتب زي ما هو.")
            self.accept()
        except Exception as e:
            self.err.setText(str(e))


# ====================================================================== تسجيل كروت الموظفين
class CardRegistrationPage(QWidget):
    TITLE = "تسجيل كروت الموظفين"
    SUB = "ربط كارت QR بالموظف — حط الكارت في الـ USB يكتب الكود، أو ولّد كود جديد"

    def __init__(self, user):
        super().__init__(); self.user = user; self.emp = None
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner(self.TITLE, self.SUB, color=COLOR))
        self.picker = EmployeePicker(on_pick=self.load); v.addWidget(self.picker)

        self.card_box, cl = theme.card()
        g = QFormLayout()
        self.l_code = QLabel("—"); self.l_name = QLabel("—"); self.l_dept = QLabel("—")
        for lab in (self.l_code, self.l_name, self.l_dept):
            lab.setStyleSheet("font-weight:bold;font-size:12pt;color:#0F172A")
        g.addRow("كود الموظف", self.l_code); g.addRow("اسم الموظف", self.l_name); g.addRow("الإدارة / القسم", self.l_dept)
        self.card = QLineEdit(); self.card.setPlaceholderText("حط الكارت على الجهاز (USB) — الكود هيتكتب هنا…")
        self.card.setMinimumHeight(44); self.card.setStyleSheet("font-size:14pt;letter-spacing:2px")
        g.addRow("كود الكارت", self.card)
        cl.addLayout(g)
        hb = QHBoxLayout()
        hb.addWidget(theme.btn("🎲 توليد كود جديد", "", self.generate))
        hb.addWidget(theme.btn("💾 حفظ الكارت", "primary", self.save)); hb.addStretch()
        cl.addLayout(hb)
        v.addWidget(self.card_box)
        self.card_box.setEnabled(False)

        v.addWidget(theme.h2("آخر الكروت المربوطة"))
        self.t = cw.table(["كود الموظف", "اسم الموظف", "القسم", "كود الكارت"], (90, 240, 200, 160), multi=False)
        v.addWidget(self.t, 1)
        self.reload_recent()

    def load(self, emp_id):
        self.emp = hr.employee_brief(emp_id)
        self.card_box.setEnabled(True)
        self.l_code.setText(self.emp["code"]); self.l_name.setText(self.emp["name"])
        self.l_dept.setText(f'{self.emp["dept"]} — {self.emp["sub"]}')
        from .. import hr as _hr
        e = _hr.get_employee(emp_id)
        self.card.setText(e["card_code"] or "")
        self.card.setFocus()

    def generate(self):
        self.card.setText(hr.gen_card_code())

    def save(self):
        if not self.emp:
            return
        ok, msg = hr.set_card(self.emp["id"], self.card.text().strip(), getattr(self.user, "username", ""))
        theme.info(self, msg, "تم" if ok else "تنبيه")
        if ok:
            self.reload_recent()

    def reload_recent(self):
        from sqlalchemy import select
        from ..models import Employee
        self.t.setRowCount(0)
        with db.session() as s:
            rows = s.scalars(select(Employee).where(Employee.card_code != "").order_by(Employee.id.desc()).limit(50)).all()
            for e in rows:
                i = self.t.rowCount(); self.t.insertRow(i)
                for c, val in enumerate([e.code, e.name, e.sub_form_emp, e.card_code]):
                    it = QTableWidgetItem(str(val)); it.setTextAlignment(Qt.AlignCenter); self.t.setItem(i, c, it)

    def refresh(self): self.reload_recent()


# ====================================================================== مؤثرات الموظفين
class EmployeeEffectsPage(QWidget):
    TITLE = "مؤثرات الموظفين"
    SUB = "الدورة الشهرية (21 → 20): الرصيد السنوي والعارض، الحركة اليومية، التأخيرات"

    def __init__(self, user):
        super().__init__(); self.user = user; self.emp_id = None
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(theme.h2("مؤثرات الموظفين")); head.addStretch()
        head.addWidget(theme.btn("💾 حفظ التعديلات", "green", self.save_changes))
        head.addWidget(theme.btn("➕ إضافة رصيد", "primary", self.add_balance))
        head.addWidget(theme.btn("🧹 رصيد صفر", "", self.zero_balance))
        v.addLayout(head)
        self.picker = EmployeePicker(on_pick=self.load); v.addWidget(self.picker)

        self.info_box, il = theme.card()
        ih = QHBoxLayout()
        self.i_code = QLabel("—"); self.i_name = QLabel("—"); self.i_dept = QLabel("—")
        for x in (self.i_code, self.i_name, self.i_dept):
            x.setStyleSheet("font-weight:bold;color:#0F172A")
        ih.addWidget(QLabel("الكود:")); ih.addWidget(self.i_code); ih.addSpacing(20)
        ih.addWidget(QLabel("الاسم:")); ih.addWidget(self.i_name); ih.addSpacing(20)
        ih.addWidget(QLabel("القسم:")); ih.addWidget(self.i_dept); ih.addStretch()
        il.addLayout(ih)
        self.k = cw.Kpis(7); il.addWidget(self.k)
        v.addWidget(self.info_box); self.info_box.setEnabled(False)

        cyc = QHBoxLayout()
        self.month = QComboBox()
        today = dt.date.today()
        for m in range(1, 13):
            pm = m - 1 or 12
            self.month.addItem(f"{AR_MONTHS[m]} (21 {AR_MONTHS[pm]} – 20 {AR_MONTHS[m]})", m)
        self.month.setCurrentIndex(today.month - 1)
        self.year = QComboBox(); [self.year.addItem(str(y), y) for y in range(today.year - 1, today.year + 2)]
        self.year.setCurrentText(str(today.year))
        cyc.addWidget(QLabel("دورة شهر:")); cyc.addWidget(self.month)
        cyc.addWidget(QLabel("السنة:")); cyc.addWidget(self.year)
        cyc.addWidget(theme.btn("👁 عرض", "primary", self.reload_cycle)); cyc.addStretch()
        v.addLayout(cyc)

        self.t = cw.table(["التاريخ", "اليوم", "الحركة الحالية", "الحركة المطلوبة", "الوردية", "التأخير (دقيقة)"],
                          (110, 90, 130, 170, 140, 110), multi=False)
        v.addWidget(self.t, 1)
        self.editors = {}

    def load(self, emp_id):
        self.emp_id = emp_id
        e = hr.employee_brief(emp_id)
        self.info_box.setEnabled(True)
        self.i_code.setText(e["code"]); self.i_name.setText(e["name"]); self.i_dept.setText(f'{e["dept"]} / {e["sub"]}')
        self._refresh_kpis(); self.reload_cycle()

    def _refresh_kpis(self):
        s = hr.effects_summary(self.emp_id)
        self.k.set([("الرصيد السنوي", s["annual_total"], "#D4A017"), ("الرصيد العارض", s["casual_total"], "#0E7490"),
                    ("خصم سنوي", s["annual_used"], "#DB2777"), ("خصم عارض", s["casual_used"], "#DC2626"),
                    ("المتبقي سنوي", s["annual_left"], theme.GREEN), ("المتبقي عارض", s["casual_left"], "#059669"),
                    ("إجمالي التأخيرات", s["late_total"], "#7C3AED")])

    def reload_cycle(self):
        if not self.emp_id:
            return
        y = self.year.currentData(); m = self.month.currentData()
        rows = hr.cycle_rows(self.emp_id, y, m)
        self.t.setRowCount(0); self.editors = {}
        AR_DAYS = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
        for r in rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            d = r["date"]
            self.t.setItem(i, 0, _cell(d.strftime("%Y-%m-%d")))
            self.t.setItem(i, 1, _cell(AR_DAYS[d.weekday()]))
            cur = r["effect"] or "—"
            cit = _cell(cur); 
            if r["effect"]:
                cit.setForeground(QColor(EFFECT_COLOR.get(r["effect"], "#334155")))
            self.t.setItem(i, 2, cit)
            combo = QComboBox(); combo.addItem("لا تغيير", ""); [combo.addItem(x, x) for x in hr.EFFECTS if x != "لا تغيير"]
            if r["effect"] and r["effect"] in hr.EFFECTS:
                combo.setCurrentText(r["effect"])
            self.t.setCellWidget(i, 3, combo)
            self.t.setItem(i, 4, _cell(r["shift"] or ""))
            sp = QSpinBox(); sp.setRange(0, 600); sp.setValue(r["late"])
            self.t.setCellWidget(i, 5, sp)
            self.editors[i] = (d, combo, sp)

    def save_changes(self):
        if not self.emp_id:
            theme.info(self, "اختار موظف الأول."); return
        n = 0
        for i, (d, combo, sp) in self.editors.items():
            eff = combo.currentData() if combo.currentData() else combo.currentText()
            shift = self.t.item(i, 4).text() if self.t.item(i, 4) else ""
            if combo.currentData():  # في تغيير
                hr.set_effect(self.emp_id, d, combo.currentData(), shift=shift, late=sp.value(), user=getattr(self.user, "username", ""))
                n += 1
            elif sp.value() > 0:
                hr.set_delay(self.emp_id, d, sp.value(), getattr(self.user, "username", ""))
                n += 1
        self._refresh_kpis(); self.reload_cycle()
        theme.info(self, f"اتحفظ {n} تعديل.", "تم")

    def add_balance(self):
        if not self.emp_id:
            theme.info(self, "اختار موظف الأول."); return
        d = BalanceDialog(self); 
        if d.exec():
            hr.add_balance(self.emp_id, d.annual.value(), d.casual.value())
            self._refresh_kpis()

    def zero_balance(self):
        if not self.emp_id:
            return
        if theme.ask(self, "تصفير الرصيد السنوي والعارض للموظف ده؟"):
            hr.set_balance(self.emp_id, annual=0, casual=0); self._refresh_kpis()

    def refresh(self): pass


class BalanceDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("إضافة رصيد"); self.setLayoutDirection(Qt.RightToLeft)
        v = QVBoxLayout(self); f = QFormLayout()
        self.annual = QDoubleSpinBox(); self.annual.setRange(0, 365); self.casual = QDoubleSpinBox(); self.casual.setRange(0, 365)
        f.addRow("رصيد سنوي يُضاف", self.annual); f.addRow("رصيد عارض يُضاف", self.casual)
        v.addLayout(f)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("إضافة", "primary", self.accept)); h.addWidget(theme.btn("إلغاء", "", self.reject))
        v.addLayout(h)


def _cell(text):
    it = QTableWidgetItem("" if text is None else str(text)); it.setTextAlignment(Qt.AlignCenter); return it


# ====================================================================== إحصائيات المؤثرات
class EffectsStatsPage(QWidget):
    TITLE = "إحصائيات المؤثرات"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("إحصائيات المؤثرات", "لوحة أرقام المؤثرات خلال الدورة الشهرية لكل المصانع", color=COLOR))
        cyc = QHBoxLayout()
        self.month = QComboBox(); [self.month.addItem(f"{AR_MONTHS[m]}", m) for m in range(1, 13)]
        today = dt.date.today(); self.month.setCurrentIndex(today.month - 1)
        self.year = QComboBox(); [self.year.addItem(str(y), y) for y in range(today.year - 1, today.year + 2)]; self.year.setCurrentText(str(today.year))
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None)
        cyc.addWidget(QLabel("الشهر:")); cyc.addWidget(self.month); cyc.addWidget(QLabel("السنة:")); cyc.addWidget(self.year)
        cyc.addWidget(QLabel("المصنع:")); cyc.addWidget(self.fac)
        cyc.addWidget(theme.btn("📊 عرض", "primary", self.reload)); cyc.addStretch()
        v.addLayout(cyc)
        self.k = cw.Kpis(6); v.addWidget(self.k)
        self.k2 = cw.Kpis(6); v.addWidget(self.k2)
        self.t = cw.table(["المؤثر", "العدد"], (260, 120), multi=False); v.addWidget(self.t, 1)
        self.reload()

    def reload(self):
        y = self.year.currentData(); m = self.month.currentData()
        fac = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        d = hr.effects_stats(y, m, fac); c = d["counts"]
        self.k.set([("إجمالي الموظفين", d["employees"], "#0891B2"), ("حضور", c.get("حضور", 0), theme.GREEN),
                    ("غياب", c.get("غياب", 0), "#DC2626"), ("يوم سنوي", c.get("يوم سنوي", 0), "#D97706"),
                    ("نصف يوم سنوي", c.get("نصف يوم سنوي", 0), "#CA8A04"), ("عارضة", c.get("عارضة", 0), "#0E7490")])
        self.k2.set([("مرضى", c.get("مرضى", 0), "#7C3AED"), ("إصابة", c.get("إصابة", 0), "#DB2777"),
                     ("راحة", c.get("راحة", 0), "#64748B"), ("مأمورية", c.get("مأمورية", 0), "#2563EB"),
                     ("بدون أجر", c.get("بدون أجر", 0), "#334155"), ("إجمالي التأخيرات", d["late_total"], "#9333EA")])
        self.t.setRowCount(0)
        for name in hr.EFFECTS:
            if name == "لا تغيير":
                continue
            i = self.t.rowCount(); self.t.insertRow(i)
            self.t.setItem(i, 0, _cell(name)); self.t.setItem(i, 1, _cell(c.get(name, 0)))

    def refresh(self): self.reload()


# ====================================================================== تسجيل التأخيرات
class DelaysPage(QWidget):
    TITLE = "تسجيل التأخيرات"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("تسجيل ومتابعة تأخيرات الموظفين", "التأخيرات اليومية بالدقائق لكل موظف خلال الدورة", color=COLOR))
        b = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("كود أو اسم الموظف…"); self.q.returnPressed.connect(self.reload)
        self.month = QComboBox(); [self.month.addItem(AR_MONTHS[m], m) for m in range(1, 13)]
        today = dt.date.today(); self.month.setCurrentIndex(today.month - 1)
        self.year = QComboBox(); [self.year.addItem(str(y), y) for y in range(today.year - 1, today.year + 2)]; self.year.setCurrentText(str(today.year))
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None)
        b.addWidget(self.q, 1); b.addWidget(QLabel("الشهر:")); b.addWidget(self.month); b.addWidget(QLabel("السنة:")); b.addWidget(self.year)
        b.addWidget(QLabel("المصنع:")); b.addWidget(self.fac); b.addWidget(theme.btn("🔎 عرض", "primary", self.reload))
        v.addLayout(b)
        self.k = cw.Kpis(3); v.addWidget(self.k)
        b2 = QHBoxLayout(); b2.addStretch()
        b2.addWidget(theme.btn("🖨 طباعة", "", lambda: tt.print_view(self, self.t, "تأخيرات الموظفين")))
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "التأخيرات"))); v.addLayout(b2)
        self.t = cw.table(["كود الموظف", "اسم الموظف", "القسم", "التاريخ", "الوردية", "وقت الحضور", "التأخير (دقيقة)"],
                          (90, 230, 160, 100, 120, 100, 120), multi=False)
        v.addWidget(self.t, 1)
        self.reload()

    def reload(self):
        y = self.year.currentData(); m = self.month.currentData()
        fac = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        rows = hr.delays(y, m, fac, self.q.text().strip())
        total = sum(r["late"] for r in rows)
        self.k.set([("عدد التأخيرات", len(rows), "#7C3AED"), ("إجمالي الدقائق", total, "#DC2626"),
                    ("متوسط التأخير", round(total / len(rows), 1) if rows else 0, "#D97706")])
        self.t.setRowCount(0)
        for r in rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([r["code"], r["name"], r["dept"], r["date"].strftime("%Y-%m-%d"),
                                     r["shift"], r["log_in"], r["late"]]):
                self.t.setItem(i, c, _cell(val))

    def refresh(self): self.reload()


# ====================================================================== ورديات الموظفين + الوردية الثالثة
class ShiftsPage(QWidget):
    TITLE = "ورديات الموظفين"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("إدارة وتعيين ورديات الموظفين", "الأولى 7–3 • الثانية 3–10 • الثالثة (الليلية) 10:30م–7:30ص = ساعة واحدة للعامل", color=COLOR))
        tabs = QTabWidget(); v.addWidget(tabs, 1)

        # تبويب التعيين
        w1 = QWidget(); v1 = QVBoxLayout(w1)
        b = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("كود أو اسم الموظف…"); self.q.returnPressed.connect(self.reload)
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None)
        self.shift = cw.combo(["كل الورديات"] + list(hr.SHIFTS.keys()), first=None)
        b.addWidget(self.q, 1); b.addWidget(QLabel("المصنع:")); b.addWidget(self.fac); b.addWidget(QLabel("الوردية:")); b.addWidget(self.shift)
        b.addWidget(theme.btn("🔎 عرض", "primary", self.reload)); v1.addLayout(b)
        b2 = QHBoxLayout()
        self.set_shift = cw.combo(list(hr.SHIFTS.keys()), first=None)
        b2.addWidget(QLabel("عيّن الوردية:")); b2.addWidget(self.set_shift)
        b2.addWidget(theme.btn("✔ تعيين للمحدد", "green", self.assign)); b2.addStretch()
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "ورديات_الموظفين"))); v1.addLayout(b2)
        self.t = cw.table(["الكود", "اسم الموظف", "المصنع", "القسم", "القسم الفرعي", "الوردية الحالية"],
                          (80, 220, 90, 150, 170, 130), multi=True)
        v1.addWidget(self.t, 1)
        tabs.addTab(w1, "تعيين الورديات")

        # تبويب تقرير الوردية الثالثة
        w2 = QWidget(); v2 = QVBoxLayout(w2)
        cyc = QHBoxLayout()
        self.month = QComboBox(); [self.month.addItem(AR_MONTHS[m], m) for m in range(1, 13)]
        today = dt.date.today(); self.month.setCurrentIndex(today.month - 1)
        self.year = QComboBox(); [self.year.addItem(str(y), y) for y in range(today.year - 1, today.year + 2)]; self.year.setCurrentText(str(today.year))
        cyc.addWidget(QLabel("دورة شهر:")); cyc.addWidget(self.month); cyc.addWidget(QLabel("السنة:")); cyc.addWidget(self.year)
        cyc.addWidget(theme.btn("🌙 عرض التقرير", "primary", self.reload_night)); cyc.addStretch()
        cyc.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.nt, "الوردية_الثالثة")))
        v2.addLayout(cyc)
        self.nk = cw.Kpis(4); v2.addWidget(self.nk)
        self.nt = cw.table(["كود الموظف", "اسم الموظف", "المصنع", "عدد الليالي", "الساعات المستحقة"],
                           (100, 240, 120, 120, 140), multi=False)
        v2.addWidget(self.nt, 1)
        tabs.addTab(w2, "تقرير الوردية الثالثة (الليلية)")
        self.reload(); self.reload_night()

    def reload(self):
        fac = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        sh = "all" if self.shift.currentText() == "كل الورديات" else self.shift.currentText()
        self.rows = hr.shifts_list(fac, sh, self.q.text().strip())
        self.t.setRowCount(0)
        for r in self.rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            it0 = _cell(r["code"]); it0.setData(Qt.UserRole, r["id"]); self.t.setItem(i, 0, it0)
            for c, val in enumerate([r["name"], r["factory"], r["dept"], r["sub"], r["shift"]], start=1):
                self.t.setItem(i, c, _cell(val))

    def assign(self):
        ids = []
        for it in self.t.selectedItems():
            if it.column() == 0:
                ids.append(it.data(Qt.UserRole))
        if not ids:
            theme.info(self, "اختار موظف واحد أو أكتر."); return
        for eid in ids:
            hr.assign_shift(eid, self.set_shift.currentText())
        self.reload()
        theme.info(self, f"اتعيّنت الوردية لـ {len(ids)} موظف.", "تم")

    def reload_night(self):
        y = self.year.currentData(); m = self.month.currentData()
        d = hr.third_shift_report(y, m)
        self.nk.set([("إجمالي الموظفين", d["employees"], "#7C3AED"), ("إجمالي الليالي", d["total_nights"], "#D97706"),
                     ("متوسط الليالي/موظف", d["avg"], theme.GREEN), ("إجمالي الساعات المستحقة", d["total_hours"], "#0891B2")])
        self.nt.setRowCount(0)
        for r in d["rows"]:
            i = self.nt.rowCount(); self.nt.insertRow(i)
            for c, val in enumerate([r["code"], r["name"], r["factory"], r["nights"], r["hours"]]):
                self.nt.setItem(i, c, _cell(val))

    def refresh(self): self.reload()


# ====================================================================== محطة الحضور (USB)
class AttendanceKioskPage(QWidget):
    TITLE = "محطة الحضور (الكارت)"
    SUB = "اختار مكنة المكان — الموظف يضرب كارته على الـ USB، الحضور يتسجّل فورًا في القاعدة"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner(self.TITLE, self.SUB, color=COLOR))
        top = QHBoxLayout()
        self.station = QComboBox(); self._load_stations()
        self.kind = cw.combo(["حضور", "انصراف"], first=None)
        top.addWidget(QLabel("المكنة / المكان:")); top.addWidget(self.station)
        top.addWidget(QLabel("النوع:")); top.addWidget(self.kind)
        top.addWidget(theme.btn("⚙ إدارة المكن", "", self.manage_stations)); top.addStretch()
        v.addLayout(top)

        self.swipe = QLineEdit(); self.swipe.setPlaceholderText("اضرب الكارت هنا…"); self.swipe.setMinimumHeight(50)
        self.swipe.setStyleSheet("font-size:15pt;letter-spacing:3px")
        self.swipe.returnPressed.connect(self.do_swipe)
        v.addWidget(self.swipe)
        self.result = QLabel(""); self.result.setAlignment(Qt.AlignCenter); self.result.setMinimumHeight(60)
        self.result.setStyleSheet("font-size:14pt;font-weight:bold;border-radius:8px;padding:10px")
        v.addWidget(self.result)

        v.addWidget(theme.h2("آخر الضربات"))
        self.t = cw.table(["كود الموظف", "اسم الموظف", "المكنة", "النوع", "الوقت"], (90, 240, 160, 80, 150), multi=False)
        v.addWidget(self.t, 1)
        self.reload()

    def _load_stations(self):
        self.station.clear()
        sts = hr.stations()
        if not sts:
            for f in ["فينيسيا 1", "فينيسيا 2", "فينيسيا 3", "مشترك"]:
                hr.save_station(f"ST-{f}", f"محطة {f}", f)
            sts = hr.stations()
        for st in sts:
            self.station.addItem(f'{st["name"]} ({st["code"]})', st["code"])

    def do_swipe(self):
        code = self.swipe.text().strip()
        if not code:
            return
        emp = hr.swipe_card(code, self.station.currentData(), self.kind.currentText())
        if emp:
            self.result.setText(f'✅ {emp["name"]} — {emp["code"]}\n{emp["dept"]} / {emp["sub"]}')
            self.result.setStyleSheet("font-size:14pt;font-weight:bold;border-radius:8px;padding:10px;background:#DCFCE7;color:#166534")
        else:
            self.result.setText(f"⚠ كارت غير معروف: {code}")
            self.result.setStyleSheet("font-size:14pt;font-weight:bold;border-radius:8px;padding:10px;background:#FEE2E2;color:#991B1B")
        self.swipe.clear(); self.swipe.setFocus(); self.reload()

    def reload(self):
        rows = hr.recent_swipes(50)
        self.t.setRowCount(0)
        for r in rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([r["code"], r["name"], r["station"], r["kind"], r["at"].strftime("%Y-%m-%d %H:%M")]):
                self.t.setItem(i, c, _cell(val))

    def manage_stations(self):
        StationsDialog(self).exec(); self._load_stations()

    def refresh(self): self.reload()


class StationsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("مكن الحضور"); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(520)
        v = QVBoxLayout(self); v.addWidget(theme.h2("مكن الحضور (المحطات)"))
        self.t = cw.table(["الكود", "الاسم", "المصنع"], (120, 220, 140), multi=False); v.addWidget(self.t, 1)
        f = QFormLayout()
        self.code = QLineEdit(); self.name = QLineEdit(); self.fac = QComboBox(); self.fac.setEditable(True)
        self.fac.addItems(["فينيسيا 1", "فينيسيا 2", "فينيسيا 3", "مشترك"])
        f.addRow("كود المكنة", self.code); f.addRow("الاسم", self.name); f.addRow("المصنع", self.fac)
        v.addLayout(f)
        h = QHBoxLayout(); h.addWidget(theme.btn("💾 حفظ/إضافة", "primary", self.save)); h.addStretch(); h.addWidget(theme.btn("إغلاق", "", self.accept))
        v.addLayout(h); self.reload()

    def reload(self):
        self.t.setRowCount(0)
        for st in hr.stations():
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([st["code"], st["name"], st["factory"]]):
                self.t.setItem(i, c, _cell(val))

    def save(self):
        if self.code.text().strip() and self.name.text().strip():
            hr.save_station(self.code.text().strip(), self.name.text().strip(), self.fac.currentText())
            self.code.clear(); self.name.clear(); self.reload()


# ====================================================================== عهد تكنولوجيا المعلومات
class ITCustodyPage(QWidget):
    TITLE = "عهد تكنولوجيا المعلومات"

    def __init__(self, user):
        super().__init__(); self.user = user; self.pick_id = None
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("عهد تكنولوجيا المعلومات", "الأجهزة والعهد المسلّمة للموظفين (لابتوب، موبايل، إكسسوار…)", color=COLOR))
        self.picker = EmployeePicker(on_pick=lambda e: setattr(self, "pick_id", e)); v.addWidget(self.picker)
        f = QHBoxLayout()
        self.item = QLineEdit(); self.item.setPlaceholderText("الصنف (لابتوب / موبايل …)")
        self.serial = QLineEdit(); self.serial.setPlaceholderText("السيريال")
        self.qty = QSpinBox(); self.qty.setRange(1, 999); self.qty.setValue(1)
        f.addWidget(self.item, 2); f.addWidget(self.serial, 1); f.addWidget(QLabel("عدد:")); f.addWidget(self.qty)
        f.addWidget(theme.btn("➕ تسليم عهدة", "primary", self.add)); v.addLayout(f)
        b2 = QHBoxLayout(); b2.addWidget(theme.btn("↩ استرداد العهدة المحددة", "", self.ret)); b2.addStretch()
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "عهد_IT"))); v.addLayout(b2)
        self.t = cw.table(["كود الموظف", "اسم الموظف", "الصنف", "السيريال", "عدد", "تاريخ التسليم", "الحالة"],
                          (90, 200, 160, 120, 60, 110, 90), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def add(self):
        if not self.pick_id:
            theme.info(self, "اختار موظف الأول."); return
        if not self.item.text().strip():
            theme.info(self, "اكتب الصنف."); return
        hr.save_custody(self.pick_id, self.item.text().strip(), self.serial.text().strip(), self.qty.value())
        self.item.clear(); self.serial.clear(); self.reload()

    def ret(self):
        r = self.t.currentRow()
        if 0 <= r < len(self.rows):
            hr.return_custody(self.rows[r]["id"]); self.reload()

    def reload(self):
        self.rows = hr.it_custody_list()
        self.t.setRowCount(0)
        for r in self.rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([r["code"], r["name"], r["item"], r["serial"], r["qty"],
                                     r["given"].strftime("%Y-%m-%d") if r["given"] else "", r["status"]]):
                self.t.setItem(i, c, _cell(val))

    def refresh(self): self.reload()


# ====================================================================== العيادة
class ClinicPage(QWidget):
    TITLE = "العيادة والخدمات الطبية"

    def __init__(self, user):
        super().__init__(); self.user = user; self.pick_id = None
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("العيادة والخدمات الطبية", "تسجيل زيارات العيادة: الشكوى، التشخيص، العلاج، وأيام الراحة الطبية", color=COLOR))
        self.picker = EmployeePicker(on_pick=lambda e: setattr(self, "pick_id", e)); v.addWidget(self.picker)
        f = QFormLayout()
        self.complaint = QLineEdit(); self.diag = QLineEdit(); self.treat = QLineEdit()
        self.rest = QSpinBox(); self.rest.setRange(0, 60)
        f.addRow("الشكوى", self.complaint); f.addRow("التشخيص", self.diag); f.addRow("العلاج", self.treat); f.addRow("أيام الراحة", self.rest)
        v.addLayout(f)
        b = QHBoxLayout(); b.addWidget(theme.btn("💾 تسجيل زيارة", "primary", self.add)); b.addStretch()
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "العيادة"))); v.addLayout(b)
        self.t = cw.table(["كود الموظف", "اسم الموظف", "التاريخ", "الشكوى", "التشخيص", "العلاج", "راحة"],
                          (90, 200, 100, 180, 160, 160, 60), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def add(self):
        if not self.pick_id:
            theme.info(self, "اختار موظف الأول."); return
        if not self.complaint.text().strip():
            theme.info(self, "اكتب الشكوى."); return
        hr.save_clinic(self.pick_id, self.complaint.text().strip(), self.diag.text().strip(),
                       self.treat.text().strip(), self.rest.value(), user=getattr(self.user, "username", ""))
        self.complaint.clear(); self.diag.clear(); self.treat.clear(); self.rest.setValue(0); self.reload()

    def reload(self):
        self.rows = hr.clinic_list()
        self.t.setRowCount(0)
        for r in self.rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([r["code"], r["name"], r["date"].strftime("%Y-%m-%d") if r["date"] else "",
                                     r["complaint"], r["diagnosis"], r["treatment"], r["rest"]]):
                self.t.setItem(i, c, _cell(val))

    def refresh(self): self.reload()


# ====================================================================== الاستحقاقات (سرّي)
class EntitlementsPage(QWidget):
    TITLE = "الاستحقاقات"

    def __init__(self, user):
        super().__init__(); self.user = user
        self.is_admin = bool(getattr(user, "is_admin", False))
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("الاستحقاقات (سرّي)", "إجمالي مرتبات واستحقاقات العاملين — الإجمالي = الشامل + الأداء + الأرباح + التميز",
                              [theme.btn("⤓ استيراد إجمالي الدخل (Excel)", "", self.import_income),
                               theme.btn("⤓ استيراد التميز (Excel)", "", self.import_tamayoz)], color="#7A1026"))
        # تنبيهات تعديل المرتب
        self.alert = QLabel(""); self.alert.setWordWrap(True)
        self.alert.setStyleSheet("background:#FEF3C7;color:#92400E;border-radius:6px;padding:8px")
        v.addWidget(self.alert)
        tabs = QTabWidget(); v.addWidget(tabs, 1)

        # تبويب المرتبات
        w1 = QWidget(); v1 = QVBoxLayout(w1)
        b = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("كود أو اسم الموظف…"); self.q.returnPressed.connect(self.reload)
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None)
        b.addWidget(self.q, 1); b.addWidget(QLabel("المصنع:")); b.addWidget(self.fac); b.addWidget(theme.btn("🔎 عرض", "primary", self.reload))
        b.addStretch(); b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "الاستحقاقات"))); v1.addLayout(b)
        self.k = cw.Kpis(3); v1.addWidget(self.k)
        self.t = cw.table(["الكود", "اسم الموظف", "القسم", "الشامل", "الأداء", "الأرباح", "التميز", "الإجمالي", "الشهري"],
                          (80, 200, 150, 90, 90, 90, 90, 110, 90), multi=False)
        v1.addWidget(self.t, 1)
        tabs.addTab(w1, "مرتبات واستحقاقات العاملين")

        # تبويب تصاريح تعديل المرتب
        w2 = QWidget(); v2 = QVBoxLayout(w2)
        v2.addWidget(theme.hint("طلبات تعديل المرتب من مُدخلي البيانات — اعتمدها عشان يقدروا يعدّلوا."))
        self.pt = cw.table(["#", "الكود", "اسم الموظف", "طالب التعديل", "السبب", "الحالة"], (40, 80, 200, 140, 200, 90), multi=False)
        v2.addWidget(self.pt, 1)
        pb = QHBoxLayout(); pb.addWidget(theme.btn("✔ اعتماد التصريح المحدد", "green", self.approve)); pb.addStretch(); v2.addLayout(pb)
        tabs.addTab(w2, "تصاريح تعديل المرتب")

        self.reload(); self.reload_permits()

    def _check_admin(self):
        if not self.is_admin:
            self.t.setRowCount(0)
            self.k.set([("—", 0, "#7A1026")] * 3)
            return False
        return True

    def reload(self):
        self._load_alerts()
        if not self._check_admin():
            self.alert.setText("🔒 الاستحقاقات سرّية — للمدير فقط."); return
        fac = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        rows = hr.entitlements(self.q.text().strip(), fac)
        tot = sum(r["total"] for r in rows)
        self.k.set([("عدد الموظفين", len(rows), "#7A1026"), ("إجمالي المرتبات", tot, "#D4A017"),
                    ("إجمالي الشهري", sum(r["shahri"] for r in rows), "#0E7490")])
        self.t.setRowCount(0)
        for r in rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([r["code"], r["name"], r["sub"], f'{r["shamel"]:,.0f}', f'{r["adaa"]:,.0f}',
                                     f'{r["arbah"]:,.0f}', f'{r["tamayoz"]:,.0f}', f'{r["total"]:,.0f}', f'{r["shahri"]:,.0f}']):
                self.t.setItem(i, c, _cell(val))

    def _load_alerts(self):
        al = hr.salary_alerts()
        if al:
            names = "، ".join(f'{a["name"]}({a["code"]})' for a in al[:6])
            self.alert.setText(f"🔔 تنبيه: اتعدّل المرتب لـ {len(al)} موظف: {names}{' …' if len(al) > 6 else ''}")
            self.alert.show()
        else:
            self.alert.hide()

    def reload_permits(self):
        self.permits = hr.salary_permits("pending")
        self.pt.setRowCount(0)
        for n, p in enumerate(self.permits, 1):
            i = self.pt.rowCount(); self.pt.insertRow(i)
            for c, val in enumerate([n, p["code"], p["name"], p["by"], p["reason"], p["status"]]):
                self.pt.setItem(i, c, _cell(val))

    def approve(self):
        r = self.pt.currentRow()
        if 0 <= r < len(self.permits):
            hr.approve_salary_permit(self.permits[r]["id"], getattr(self.user, "username", "admin"))
            self.reload_permits(); theme.info(self, "اتعمد التصريح.", "تم")

    def import_income(self):
        p, _ = QFileDialog.getOpenFileName(self, "ملف إجمالي الدخل", "", "Excel (*.xlsx *.xlsm)")
        if p:
            try:
                n = hr.import_income(p); self.reload(); theme.info(self, f"اتحدّث مرتب {n} موظف.", "تم")
            except Exception as e:
                theme.info(self, f"تعذّر الاستيراد: {e}", "خطأ")

    def import_tamayoz(self):
        p, _ = QFileDialog.getOpenFileName(self, "ملف التميز", "", "Excel (*.xlsx *.xlsm)")
        if p:
            try:
                n = hr.import_tamayoz(p); self.reload(); theme.info(self, f"اتحدّث تميز {n} موظف.", "تم")
            except Exception as e:
                theme.info(self, f"تعذّر الاستيراد: {e}", "خطأ")

    def refresh(self):
        self.reload(); self.reload_permits()


# ====================================================================== تسجيل المؤثرات والجزاءات
class EffectsRegisterPage(QWidget):
    TITLE = "تسجيل المؤثرات والجزاءات"

    def __init__(self, user):
        super().__init__(); self.user = user; self.emp_id = None
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("تسجيل المؤثرات والجزاءات", "سجّل مؤثر (حضور/غياب/سنوي/جزاء…) لموظف في يوم أو فترة", color=COLOR))
        self.picker = EmployeePicker(on_pick=lambda e: setattr(self, "emp_id", e)); v.addWidget(self.picker)
        f = QHBoxLayout()
        self.d1 = QDateEdit(QDate.currentDate()); self.d1.setCalendarPopup(True); self.d1.setDisplayFormat("yyyy-MM-dd")
        self.d2 = QDateEdit(QDate.currentDate()); self.d2.setCalendarPopup(True); self.d2.setDisplayFormat("yyyy-MM-dd")
        self.eff = cw.combo([x for x in hr.EFFECTS if x != "لا تغيير"], first=None)
        self.shift = cw.combo(list(hr.SHIFTS.keys()), first=None)
        f.addWidget(QLabel("من:")); f.addWidget(self.d1); f.addWidget(QLabel("إلى:")); f.addWidget(self.d2)
        f.addWidget(QLabel("المؤثر:")); f.addWidget(self.eff); f.addWidget(QLabel("الوردية:")); f.addWidget(self.shift)
        f.addWidget(theme.btn("💾 تسجيل", "primary", self.apply)); v.addLayout(f)
        v.addWidget(theme.hint("بيسجّل المؤثر لكل يوم في الفترة المحددة. يظهر فورًا في مؤثرات الموظف والإحصائيات."))
        v.addStretch()

    def apply(self):
        if not self.emp_id:
            theme.info(self, "اختار موظف الأول."); return
        d1 = self.d1.date().toPython(); d2 = self.d2.date().toPython()
        if d2 < d1:
            d1, d2 = d2, d1
        n = 0; d = d1
        while d <= d2:
            hr.set_effect(self.emp_id, d, self.eff.currentText(), shift=self.shift.currentText(), user=getattr(self.user, "username", ""))
            n += 1; d += dt.timedelta(days=1)
        theme.info(self, f"اتسجّل المؤثر «{self.eff.currentText()}» لـ {n} يوم.", "تم")

    def refresh(self): pass


# ====================================================================== استعلام المؤثرات (مصفوفة)
class EffectsInquiryPage(QWidget):
    TITLE = "استعلام المؤثرات"

    COLS = ["حضور", "غياب", "سنوي", "نصف سنوي", "عارضة", "مرضى", "إصابة", "بدون أجر", "راحة", "مأمورية", "عيادة"]
    MAP = {"حضور": "حضور", "غياب": "غياب", "سنوي": "يوم سنوي", "نصف سنوي": "نصف يوم سنوي", "عارضة": "عارضة",
           "مرضى": "مرضى", "إصابة": "إصابة", "بدون أجر": "بدون أجر", "راحة": "راحة", "مأمورية": "مأمورية", "عيادة": "عيادة"}

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("استعلام المؤثرات", "مصفوفة مؤثرات كل موظف خلال الدورة الشهرية", color=COLOR))
        b = QHBoxLayout()
        self.month = QComboBox(); [self.month.addItem(AR_MONTHS[m], m) for m in range(1, 13)]
        today = dt.date.today(); self.month.setCurrentIndex(today.month - 1)
        self.year = QComboBox(); [self.year.addItem(str(y), y) for y in range(today.year - 1, today.year + 2)]; self.year.setCurrentText(str(today.year))
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None)
        b.addWidget(QLabel("الشهر:")); b.addWidget(self.month); b.addWidget(QLabel("السنة:")); b.addWidget(self.year)
        b.addWidget(QLabel("المصنع:")); b.addWidget(self.fac); b.addWidget(theme.btn("📊 عرض", "primary", self.reload))
        b.addStretch(); b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "استعلام_المؤثرات"))); v.addLayout(b)
        self.t = cw.table(["الكود", "اسم الموظف", "القسم"] + self.COLS + ["تأخير"],
                          (70, 190, 130) + tuple([70] * len(self.COLS)) + (70,), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def reload(self):
        y = self.year.currentData(); m = self.month.currentData()
        fac = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        rows = hr.effects_matrix(y, m, fac)
        self.t.setRowCount(0)
        for r in rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            base = [r["code"], r["name"], r["dept"]]
            vals = base + [r["counts"].get(self.MAP[c], 0) for c in self.COLS] + [r["late"]]
            for c, val in enumerate(vals):
                self.t.setItem(i, c, _cell(val))

    def refresh(self): self.reload()


# ====================================================================== أرصدة إجازات الموظفين
class LeaveBalancesPage(QWidget):
    TITLE = "أرصدة إجازات الموظفين"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("أرصدة إجازات الموظفين", "الرصيد السنوي والعارض والمتبقي لكل موظف على رأس العمل", color=COLOR))
        b = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("كود أو اسم الموظف…"); self.q.returnPressed.connect(self.reload)
        b.addWidget(self.q, 1); b.addWidget(theme.btn("🔎 عرض", "primary", self.reload))
        b.addStretch(); b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "أرصدة_الإجازات"))); v.addLayout(b)
        self.t = cw.table(["الكود", "اسم الموظف", "القسم", "رصيد سنوي", "متبقي سنوي", "رصيد عارض", "متبقي عارض"],
                          (80, 220, 160, 110, 110, 110, 110), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def reload(self):
        rows = hr.leave_balances(self.q.text().strip())
        self.t.setRowCount(0)
        for r in rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([r["code"], r["name"], r["dept"], f'{r["annual_total"]:.1f}',
                                     f'{r["annual_left"]:.1f}', f'{r["casual_total"]:.1f}', f'{r["casual_left"]:.1f}']):
                self.t.setItem(i, c, _cell(val))

    def refresh(self): self.reload()


# ====================================================================== إذن خروج وعودة
class ExitReturnPage(QWidget):
    TITLE = "إذن خروج وعودة (أثناء الوردية)"

    def __init__(self, user):
        super().__init__(); self.user = user; self.emp_id = None
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("إذن خروج وعودة الموظفين", "تسجيل خروج الموظف أثناء الوردية وعودته — مهمة عمل / إذن شخصي / مرضي", color=COLOR))
        self.picker = EmployeePicker(on_pick=lambda e: setattr(self, "emp_id", e)); v.addWidget(self.picker)
        f = QHBoxLayout()
        self.kind = cw.combo(["مهمة عمل", "إذن شخصي", "مرضي"], first=None)
        self.reason = QLineEdit(); self.reason.setPlaceholderText("سبب الخروج")
        self.out = QLineEdit(); self.out.setPlaceholderText("وقت الخروج (HH:MM)"); self.out.setMaximumWidth(140)
        f.addWidget(QLabel("النوع:")); f.addWidget(self.kind); f.addWidget(self.reason, 1)
        f.addWidget(self.out); f.addWidget(theme.btn("➕ تسجيل خروج", "primary", self.add)); v.addLayout(f)
        b2 = QHBoxLayout(); b2.addWidget(theme.btn("↩ تسجيل العودة للمحدد", "green", self.ret)); b2.addStretch()
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "إذن_خروج_وعودة"))); v.addLayout(b2)
        self.t = cw.table(["كود", "اسم الموظف", "القسم", "التاريخ", "السبب", "النوع", "وقت الخروج", "وقت العودة"],
                          (70, 190, 140, 100, 170, 100, 100, 100), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def add(self):
        if not self.emp_id:
            theme.info(self, "اختار موظف الأول."); return
        hr.save_exit(self.emp_id, self.reason.text().strip(), self.out.text().strip(),
                     kind=self.kind.currentText(), user=getattr(self.user, "username", ""))
        self.reason.clear(); self.out.clear(); self.reload()

    def ret(self):
        r = self.t.currentRow()
        if 0 <= r < len(self.rows):
            t, ok = _input_time(self)
            if ok:
                hr.mark_return(self.rows[r]["id"], t); self.reload()

    def reload(self):
        self.rows = hr.exits_list()
        self.t.setRowCount(0)
        for r in self.rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([r["code"], r["name"], r["dept"], r["date"].strftime("%Y-%m-%d") if r["date"] else "",
                                     r["reason"], r["kind"], r["out"], r["back"]]):
                self.t.setItem(i, c, _cell(val))

    def refresh(self): self.reload()


def _input_time(parent):
    from PySide6.QtWidgets import QInputDialog
    t, ok = QInputDialog.getText(parent, "وقت العودة", "اكتب وقت العودة (HH:MM):", text=dt.datetime.now().strftime("%H:%M"))
    return t, ok


# ====================================================================== تسجيل الانصراف والخروج
class CheckoutPage(QWidget):
    TITLE = "تسجيل الانصراف والخروج"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("تسجيل انصراف وخروج الموظفين", "حضور اليوم ومتابعة انصراف الموظفين من المحطات", color=COLOR))
        self.k = cw.Kpis(3); v.addWidget(self.k)
        b = QHBoxLayout(); b.addStretch(); b.addWidget(theme.btn("🔄 تحديث", "primary", self.reload))
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "الحضور_والانصراف"))); v.addLayout(b)
        self.t = cw.table(["كود الموظف", "اسم الموظف", "المحطة", "النوع", "الوقت"], (100, 240, 180, 90, 160), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def reload(self):
        rows = hr.recent_swipes(200)
        att = sum(1 for r in rows if r["kind"] == "حضور")
        out = sum(1 for r in rows if r["kind"] == "انصراف")
        self.k.set([("إجمالي الضربات", len(rows), COLOR), ("حضور", att, theme.GREEN), ("انصراف", out, "#D97706")])
        self.t.setRowCount(0)
        for r in rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([r["code"], r["name"], r["station"], r["kind"], r["at"].strftime("%Y-%m-%d %H:%M")]):
                self.t.setItem(i, c, _cell(val))

    def refresh(self): self.reload()


# ====================================================================== التقرير الشامل
class ComprehensiveReportPage(QWidget):
    TITLE = "تقرير متابعة حركات وحضور الموظفين الشامل"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("تقرير متابعة حركات وحضور الموظفين الشامل",
                              "تقرير تفصيلي لكافة حركات الموظفين اليومية: الحضور، التأخير، الغياب، الإجازات والراحات", color=COLOR))
        b = QHBoxLayout()
        self.day = QDateEdit(QDate.currentDate()); self.day.setCalendarPopup(True); self.day.setDisplayFormat("yyyy-MM-dd")
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None)
        self.kind = cw.combo(["كل الحركات"] + [x for x in hr.EFFECTS if x != "لا تغيير"], first=None)
        b.addWidget(QLabel("التاريخ:")); b.addWidget(self.day); b.addWidget(QLabel("المصنع:")); b.addWidget(self.fac)
        b.addWidget(QLabel("الحركة:")); b.addWidget(self.kind); b.addWidget(theme.btn("📋 عرض", "primary", self.reload))
        b.addStretch(); b.addWidget(theme.btn("🖨 طباعة", "", lambda: tt.print_view(self, self.t, "التقرير الشامل")))
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "التقرير_الشامل"))); v.addLayout(b)
        self.k = cw.Kpis(4); v.addWidget(self.k)
        self.t = cw.table(["الكود", "اسم الموظف", "المصنع", "القسم الفرعي", "الوردية", "نوع الحركة", "وقت الدخول", "التأخير"],
                          (80, 200, 100, 160, 120, 110, 100, 80), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def reload(self):
        day = self.day.date().toPython()
        fac = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        kind = "all" if self.kind.currentText() == "كل الحركات" else self.kind.currentText()
        d = hr.comprehensive(day, fac, kind)
        self.k.set([("إجمالي الحركات", d["total"], COLOR), ("حضور", d["present"], theme.GREEN),
                    ("غياب", d["absent"], "#DC2626"), ("التاريخ", day.strftime("%Y-%m-%d"), "#334155")])
        self.t.setRowCount(0)
        for r in d["rows"]:
            i = self.t.rowCount(); self.t.insertRow(i)
            vals = [r["code"], r["name"], r["factory"], r["sub"], r["shift"], r["effect"], r["log_in"], r["late"] or ""]
            for c, val in enumerate(vals):
                it = _cell(val)
                if c == 5:
                    it.setForeground(QColor(EFFECT_COLOR.get(r["effect"], "#334155")))
                self.t.setItem(i, c, it)

    def refresh(self): self.reload()


# ====================================================================== مراسلات الموظفين (Postal QR)
class PostalQRPage(QWidget):
    TITLE = "مراسلات الموظفين (QR)"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("مراسلات الموظفين وأغلفة خطابات البريد",
                              "إدخال بيانات خطابات وطرود العاملين وتوليد رموز QR منفصلة لكل بيان، مع طباعة الأغلفة", color=COLOR))
        f = QHBoxLayout()
        self.to = QLineEdit(); self.to.setPlaceholderText("اسم المرسل إليه")
        self.gov = QComboBox(); self.gov.setEditable(True); self.gov.addItems([""] + hr.GOVERNORATES)
        self.govno = QLineEdit(); self.govno.setPlaceholderText("رقم المحافظة"); self.govno.setMaximumWidth(120)
        self.addr = QLineEdit(); self.addr.setPlaceholderText("العنوان")
        self.phone = QLineEdit(); self.phone.setPlaceholderText("رقم التليفون"); self.phone.setMaximumWidth(160)
        f.addWidget(self.to, 1); f.addWidget(self.gov); f.addWidget(self.govno); f.addWidget(self.addr, 1); f.addWidget(self.phone)
        f.addWidget(theme.btn("➕ إضافة", "primary", self.add)); v.addLayout(f)
        b2 = QHBoxLayout(); b2.addStretch()
        b2.addWidget(theme.btn("🖨 طباعة الأغلفة (A4)", "", lambda: tt.print_view(self, self.t, "أغلفة البريد")))
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "مراسلات_البريد"))); v.addLayout(b2)
        self.t = cw.table(["#", "اسم المرسل إليه", "المحافظة", "رقم المحافظة", "العنوان", "رقم التليفون"],
                          (40, 220, 130, 110, 240, 150), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def add(self):
        if not self.to.text().strip():
            theme.info(self, "اكتب اسم المرسل إليه."); return
        hr.save_letter(self.to.text().strip(), self.gov.currentText(), self.govno.text().strip(),
                       self.addr.text().strip(), self.phone.text().strip())
        self.to.clear(); self.govno.clear(); self.addr.clear(); self.phone.clear(); self.reload()

    def reload(self):
        rows = hr.letters_list()
        self.t.setRowCount(0)
        for n, r in enumerate(rows, 1):
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([n, r["to"], r["gov"], r["gov_no"], r["address"], r["phone"]]):
                self.t.setItem(i, c, _cell(val))

    def refresh(self): self.reload()
