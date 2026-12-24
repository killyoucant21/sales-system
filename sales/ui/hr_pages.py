# -*- coding: utf-8 -*-
"""شاشات شؤون العاملين (HR): الدليل، الكروت، المؤثرات، الورديات، التأخيرات،
التقارير، المراسلات، العهد، العيادة، محطة الحضور، والاستحقاقات."""
from __future__ import annotations
import datetime as dt, os, shutil
from PySide6.QtCore import Qt, QDate, QTime
from PySide6.QtGui import QColor, QPixmap, QPen
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QComboBox,
                               QTableWidgetItem, QFileDialog, QDialog, QFormLayout, QDoubleSpinBox,
                               QDateEdit, QSpinBox, QTabWidget, QGroupBox, QTextEdit, QCompleter,
                               QAbstractItemView, QFrame, QTimeEdit, QGridLayout, QCheckBox,
                               QStyledItemDelegate, QStyle, QRadioButton, QButtonGroup)
from . import theme
from . import cycle_widgets as cw
from . import table_tools as tt
from .. import hr, db
from .. import gate_office as sec

COLOR = "#0E7490"   # سماوي غامق لقسم الشؤون الإدارية

ST_LABEL = {"active": "على رأس العمل", "suspended_temp": "موقوف مؤقتًا", "suspended_final": "موقوف نهائي"}
ST_COLOR = {"active": theme.GREEN, "suspended_temp": "#D97706", "suspended_final": "#DC2626"}

AR_MONTHS = ["", "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
EFFECT_COLOR = {"حضور": theme.GREEN, "غياب": "#DC2626", "راحة": "#64748B", "يوم سنوي": "#D4A017",
                "نصف يوم سنوي": "#CA8A04", "عارضة": "#0E7490", "مرضى": "#7C3AED", "إصابة": "#DB2777",
                "بدون أجر": "#334155", "مأمورية": "#2563EB", "عيادة": "#9333EA", "بدل راحة": "#B45309",
                "بدل إصابي": "#BE185D", "غير مكلف": "#475569", "يوم مجموعة الأجر": "#0891B2",
                "نصف يوم بدون أجر": "#1E293B", "لا تغيير": "#94A3B8"}

# خلفيات ملوّنة خفيفة لكل مؤثر (عشان يبان بسرعة في الجدول)
EFFECT_BG = {"حضور": "#DCFCE7", "غياب": "#FEE2E2", "راحة": "#F1F5F9", "يوم سنوي": "#FEF9C3",
             "نصف يوم سنوي": "#FEF9C3", "عارضة": "#CFFAFE", "مرضى": "#EDE9FE", "إصابة": "#FCE7F3",
             "بدون أجر": "#E2E8F0", "نصف يوم بدون أجر": "#E2E8F0", "مأمورية": "#DBEAFE",
             "عيادة": "#F3E8FF", "بدل راحة": "#FEF3C7", "بدل إصابي": "#FCE7F3",
             "غير مكلف": "#E5E7EB", "يوم مجموعة الأجر": "#CFFAFE"}


def _paint_effect(cell, effect):
    """يلوّن خلية المؤثر: نص + خلفية حسب النوع."""
    if not effect or effect == "—":
        return cell
    cell.setForeground(QColor(EFFECT_COLOR.get(effect, "#334155")))
    bg = EFFECT_BG.get(effect)
    if bg:
        cell.setBackground(QColor(bg))
    if effect == "غياب":
        f = cell.font(); f.setBold(True); cell.setFont(f)
    return cell


class BgCellDelegate(QStyledItemDelegate):
    """يرسم خلفية الخلية الملوّنة — لازم لأن QSS بيتخطّى setBackground العادي."""
    @staticmethod
    def _col(v, default):
        if v is None:
            return QColor(default)
        c = v.color() if hasattr(v, "color") else QColor(v)   # QBrush → color
        return c if c.isValid() else QColor(default)

    def paint(self, painter, option, index):
        bg = index.data(Qt.BackgroundRole)
        if bg is not None and not (option.state & QStyle.State_Selected):
            painter.save()
            painter.fillRect(option.rect, self._col(bg, "#FFFFFF"))
            painter.setPen(QPen(QColor("#E2E8F0")))        # خط الفاصل (مربعات)
            painter.drawLine(option.rect.topLeft(), option.rect.bottomLeft())
            painter.setPen(self._col(index.data(Qt.ForegroundRole), "#0F172A"))
            f = index.data(Qt.FontRole)
            if f is not None:
                painter.setFont(f)
            align = index.data(Qt.TextAlignmentRole) or int(Qt.AlignCenter)
            painter.drawText(option.rect.adjusted(6, 0, -6, 0), int(align), str(index.data() or ""))
            painter.restore()
        else:
            super().paint(painter, option, index)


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

    def pick_by_id(self, eid):
        """اختيار موظف برمجيًا (من شاشة تانية)."""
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
        self.k = cw.Kpis(6); v.addWidget(self.k)

        # أزرار الحالة كـ radio
        from PySide6.QtWidgets import QRadioButton, QButtonGroup
        rb = QHBoxLayout(); rb.addWidget(QLabel("تصفية حسب الحالة:"))
        self.rb_group = QButtonGroup(self)
        self.radios = {}
        for key, lbl in (("active", "الذين يعملون فقط"), ("suspended_temp", "موقوفين مؤقتًا"),
                         ("suspended_final", "موقوفين نهائي"), ("all", "الجميع"), ("gate", "بوابة المديرين")):
            r = QRadioButton(lbl); self.rb_group.addButton(r); rb.addWidget(r); self.radios[key] = r
        self.radios["active"].setChecked(True); rb.addStretch()
        v.addLayout(rb)

        b = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("ابحث بالاسم، كود الموظف، الرقم القومي، التليفون…")
        self.q.returnPressed.connect(self.reload)
        self.fac = cw.combo(["كل المصانع"], first=None); self.fac.currentIndexChanged.connect(self.reload)
        b.addWidget(self.q, 1)
        b.addWidget(QLabel("المصنع / الإدارة")); b.addWidget(self.fac)
        b.addWidget(theme.btn("🔎 بحث", "primary", self.reload))
        b.addWidget(theme.btn("↺ إعادة ضبط", "", self.reset_filter))
        b.addStretch()
        b.addWidget(theme.btn("📄 قالب فاضي", "excel", lambda: ImportDialog(self, "employees", self.user).template()))
        b.addWidget(theme.btn("📥 استيراد Excel", "excel", lambda: ImportDialog(self, "employees", self.user, on_done=self.reload).exec()))
        b.addWidget(theme.btn("🖨 معاينة وطباعة", "", lambda: tt.print_view(self, self.t, "دليل الموظفين")))
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "دليل_الموظفين")))
        from .. import services as _svp
        self._can_bulk = _svp.can(user, "edit_records")
        if self._can_bulk:
            b.addWidget(theme.btn("⚡ نقل جماعي", "", self.bulk_transfer))
            b.addWidget(theme.btn("⚡ إيقاف/تفعيل جماعي", "", self.bulk_status))
        v.addLayout(b)

        self.t = cw.table(["", "الحالة", "كود الموظف", "اسم الموظف", "الإدارة / المصنع", "القسم الفرعي",
                           "المسمى الوظيفي", "تاريخ التعيين", "العمليات"],
                          (14, 90, 115, 210, 130, 170, 120, 100, 300), multi=False)
        self.t.verticalHeader().setDefaultSectionSize(44)
        self.t.doubleClicked.connect(lambda *_: self.edit())
        v.addWidget(self.t, 1)
        self._load_factories(); self.reload()
        for r in self.radios.values():
            r.toggled.connect(lambda on: on and self.reload())

    def reset_filter(self):
        self.q.clear(); self.fac.setCurrentIndex(0); self.radios["active"].setChecked(True); self.reload()

    _SCOPE = {"الكل": "all", "مصنع": "factory", "قسم": "dept", "قسم فرعي": "sub", "كود موظف": "code", "أكواد (قائمة)": "codes"}
    _FIELD = {"المصنع": "factory", "القسم": "form_emp", "القسم الفرعي": "sub_form_emp", "الوردية": "shift", "نوع العقد": "contract"}

    def bulk_transfer(self):
        if not getattr(self, "_can_bulk", False):
            return
        from .bulk_dialogs import ask_bulk
        r = ask_bulk(self, "⚡ نقل/تعديل جماعي للموظفين",
                     [("scope", "النطاق", "select", list(self._SCOPE.keys())),
                      ("value", "القيمة (مصنع/قسم/كود — أو أكواد بفاصلة)", "text", None),
                      ("target", "الحقل المراد تغييره", "select", list(self._FIELD.keys())),
                      ("newval", "القيمة الجديدة", "text", None)],
                     "مثال: النطاق=مصنع، القيمة=فينيسيا، الحقل=القسم، الجديد=التعبئة → ينقل كل موظفي المصنع للقسم ده.")
        if not r or not r.get("newval"):
            return
        try:
            n = hr.bulk_employee_update(self._SCOPE.get(r["scope"], "all"), r["value"],
                                        {self._FIELD.get(r["target"], ""): r["newval"]})
        except Exception as e:
            theme.warn(self, str(e)[:200], "خطأ"); return
        theme.info(self, f"تم تعديل {n} موظف", "تم"); self.reload()

    def bulk_status(self):
        if not getattr(self, "_can_bulk", False):
            return
        from .bulk_dialogs import ask_bulk
        r = ask_bulk(self, "⚡ إيقاف/تفعيل جماعي للموظفين",
                     [("scope", "النطاق", "select", list(self._SCOPE.keys())),
                      ("value", "القيمة", "text", None),
                      ("status", "الحالة", "select", ["تفعيل", "إيقاف"])],
                     "لإيقاف أو تفعيل مجموعة موظفين مرة واحدة.")
        if not r:
            return
        new_status = "active" if r["status"] == "تفعيل" else "suspended_temp"
        try:
            n = hr.bulk_employee_update(self._SCOPE.get(r["scope"], "all"), r["value"],
                                        {"status": new_status}, only_active=False)
        except Exception as e:
            theme.warn(self, str(e)[:200], "خطأ"); return
        theme.info(self, f"تم تحديث حالة {n} موظف", "تم"); self.reload()

    def _status_filter(self):
        for k, r in self.radios.items():
            if r.isChecked():
                return k
        return "active"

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
        flt = self._status_filter()
        factory = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        status = "all" if flt in ("all", "gate") else flt
        self.rows = hr.directory(status=status, factory=factory, search=self.q.text().strip())
        if flt == "gate":
            self.rows = [e for e in self.rows if getattr(e, "managers_gate", False)]
        s = hr.directory_stats()
        self.k.set([("إجمالي الموظفين", s["total"], COLOR), ("على رأس العمل", s["active"], theme.GREEN),
                    ("موقوف مؤقتًا", s["temp"], "#D97706"), ("موقوف نهائي", s["final"], "#DC2626"),
                    ("محفوظ صورهم بالشبكة", s["photos"], "#0891B2"), ("بوابة المديرين", s["gate"], "#7C3AED")])
        self.t.setRowCount(0)
        for e in self.rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            # نقطة الحالة
            dot = _cell("●")
            dot.setForeground(QColor(ST_COLOR.get(e.status, "#334155")))
            self.t.setItem(i, 0, dot)
            stit = _cell(ST_LABEL.get(e.status, e.status)); stit.setForeground(QColor(ST_COLOR.get(e.status, "#334155")))
            self.t.setItem(i, 1, stit)
            c0 = _cell(e.code); c0.setData(Qt.UserRole, e.id); self.t.setItem(i, 2, c0)
            self.t.setItem(i, 3, _cell(e.name))
            self.t.setItem(i, 4, _cell(e.factory))
            self.t.setItem(i, 5, _cell(e.sub_form_emp))
            self.t.setItem(i, 6, _cell(e.job))
            self.t.setItem(i, 7, _cell(e.hire_date.strftime("%Y-%m-%d") if e.hire_date else ""))
            # أزرار العمليات داخل الصف
            ops = QWidget(); hl = QHBoxLayout(ops); hl.setContentsMargins(2, 2, 2, 2); hl.setSpacing(4)
            hl.addWidget(theme.btn("✏️ تعديل", "", lambda _=0, eid=e.id: self._edit_id(eid)))
            hl.addWidget(theme.btn("📁 المستندات", "", lambda _=0, eid=e.id: self._docs(eid)))
            if e.status == "active":
                hl.addWidget(theme.btn("⏸ إيقاف", "", lambda _=0, eid=e.id: self._set_id(eid, "suspended_temp")))
            else:
                hl.addWidget(theme.btn("▶ استعاد", "green", lambda _=0, eid=e.id: self._set_id(eid, "active")))
            hl.addStretch()
            self.t.setCellWidget(i, 8, ops)
        from . import cf_widgets as _cfw
        from ..models import Employee as _Emp
        _cfw.fill_grid(self.t, "employee", _Emp, [getattr(e, "id", None) for e in self.rows], 9, has_actions=True)

    def _sel(self):
        r = self.t.currentRow()
        return self.rows[r] if 0 <= r < len(self.rows) else None

    def _edit_id(self, eid):
        if EmployeeDialog(self, emp_id=eid, user=self.user).exec():
            self.reload()

    def _docs(self, eid):
        DocumentsDialog(self, eid).exec()

    def _set_id(self, eid, status):
        hr.set_status(eid, status); self.reload()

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
        self.contract_end = QDateEdit(); self.contract_end.setCalendarPopup(True); self.contract_end.setDisplayFormat("yyyy-MM-dd")
        self.contract_end.setMinimumDate(QDate(2000, 1, 1)); self.contract_end.setSpecialValueText("— بدون تاريخ —")
        self.contract_end.setDate(self.contract_end.minimumDate()); f.addRow("تاريخ انتهاء العقد", self.contract_end)
        self.nat = QLineEdit(); f.addRow("الرقم القومي", self.nat)
        self.ins = QLineEdit(); f.addRow("الرقم التأميني", self.ins)
        self.insjob = QLineEdit(); f.addRow("الوظيفة بالتأمينات", self.insjob)
        self.edu = QLineEdit(); f.addRow("المؤهل الدراسي", self.edu)
        self.specialty = QLineEdit(); f.addRow("التخصص / الشعبة", self.specialty)
        self.marital = QComboBox(); self.marital.addItems([""] + hr.MARITAL); f.addRow("الحالة الاجتماعية", self.marital)
        self.gov = QComboBox(); self.gov.setEditable(True); self.gov.addItems([""] + hr.GOVERNORATES); f.addRow("المحافظة", self.gov)
        self.addr = QLineEdit(); f.addRow("العنوان", self.addr)
        self.box_no = QLineEdit(); f.addRow("رقم البوكس", self.box_no)
        self.phone = QLineEdit()   # مدمج في «الموبايل» — مخفي للتوافق مع البيانات القديمة والبحث
        self.mobile = QLineEdit(); f.addRow("رقم الموبايل", self.mobile)
        self.derived = QLabel(""); self.derived.setStyleSheet("color:#0E7490;background:#ECFEFF;border-radius:6px;padding:6px")
        self.derived.setWordWrap(True); f.addRow("مشتقّات الرقم القومي", self.derived)
        self.nat.textChanged.connect(self._show_derived)
        from PySide6.QtWidgets import QCheckBox
        self.gate = QCheckBox("مسجّل ببوابة المديرين"); f.addRow("", self.gate)
        from . import cf_widgets as _cfw
        self._cf = _cfw.inputs("employee"); _cfw.add_to_form(f, self._cf)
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
        note = QLabel("المرتب سرّي ويظهر في قسم الاستحقاقات فقط. الإجمالي = الشامل + الأداء + الأرباح + التميز + التقييم. الشهري منفصل (مش داخل الإجمالي).")
        note.setWordWrap(True); note.setStyleSheet("color:#92400E;background:#FEF3C7;border-radius:6px;padding:8px")
        sf.addRow(note)
        self.sal = {}
        for key, lbl in (("shamel", "الشامل"), ("adaa", "الأداء"), ("arbah", "الأرباح"), ("tamayoz", "التميز"), ("taqyeem", "التقييم")):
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
        t = sum(self.sal[k].value() for k in ("shamel", "adaa", "arbah", "tamayoz", "taqyeem"))
        self.total_lbl.setText(f"{t:,.2f}")

    def _load(self):
        e = hr.get_employee(self.emp_id)
        if not e:
            return
        from . import cf_widgets as _cfw
        from ..models import Employee as _Emp
        with db.session() as _s:
            _eo = _s.get(_Emp, self.emp_id)
            if _eo: _cfw.load(self._cf, _eo)
        self.code.setText(e["code"]); self.code.setReadOnly(True)
        self.name.setText(e["name"]); self.factory.setCurrentText(e["factory"] or "")
        self.form.setText(e["form_emp"]); self.sub.setText(e["sub_form_emp"]); self.job.setText(e["job"])
        if e["hire_date"]:
            self.hire.setDate(QDate(e["hire_date"].year, e["hire_date"].month, e["hire_date"].day))
        self.shift.setCurrentText(e["shift"] or "الوردية الأولى")
        self.contract.setCurrentText(e["contract"] or "عقد")
        if e.get("contract_end"):
            self.contract_end.setDate(QDate(e["contract_end"].year, e["contract_end"].month, e["contract_end"].day))
        else:
            self.contract_end.setDate(self.contract_end.minimumDate())
        self.nat.setText(e["national_id"]); self.ins.setText(e["insurance_no"]); self.insjob.setText(e["insurance_job"])
        self.edu.setText(e["education"]); self.specialty.setText(e.get("specialty", "")); self.marital.setCurrentText(e["marital"] or "")
        self.gov.setCurrentText(""); self.addr.setText(e["address"]); self.box_no.setText(e["box_no"]); self.phone.setText(e["phone"])
        self.mobile.setText(e.get("mobile", "") or e.get("phone", ""))   # لو رقم قديم اتسجّل في التليفون، يظهر في الموبايل
        self._show_derived()
        self.gate.setChecked(bool(e.get("managers_gate")))
        if e["photo"] and os.path.exists(e["photo"]):
            self.pic.setPixmap(QPixmap(e["photo"]).scaled(150, 170, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        # المرتب
        sal = hr.get_salary(self.emp_id)
        if sal:
            for k in ("shamel", "adaa", "arbah", "tamayoz", "taqyeem", "shahri"):
                self.sal[k].setValue(sal.get(k, 0))
            self._recalc()
            if sal["locked"] and not self.is_admin:
                for sp in self.sal.values():
                    sp.setReadOnly(True)
                self.lock_note.setText("🔒 المرتب متقفل — محتاج تصريح من المدير لتعديله.")

    def _show_derived(self):
        nid = self.nat.text().strip()
        b = hr.nid_birthdate(nid); g = hr.nid_gender(nid); a = hr.age_from_nid(nid)
        if b:
            self.derived.setText(f"النوع: {g or '—'}  •  تاريخ الميلاد: {b:%Y-%m-%d}  •  السن: {a} سنة")
        else:
            self.derived.setText("— اكتب رقم قومي صحيح لعرض النوع والسن —")

    def save(self):
        try:
            data = dict(code=self.code.text().strip(), name=self.name.text().strip(),
                        factory=self.factory.currentText().strip(), form_emp=self.form.text().strip(),
                        sub_form_emp=self.sub.text().strip(), job=self.job.text().strip(),
                        hire_date=self.hire.date().toString("yyyy-MM-dd"), shift=self.shift.currentText(),
                        contract=self.contract.currentText(),
                        contract_end=("" if self.contract_end.date() == self.contract_end.minimumDate()
                                      else self.contract_end.date().toString("yyyy-MM-dd")),
                        national_id=self.nat.text().strip(),
                        insurance_no=self.ins.text().strip(), insurance_job=self.insjob.text().strip(),
                        education=self.edu.text().strip(), marital=self.marital.currentText(),
                        address=self.addr.text().strip(), box_no=self.box_no.text().strip(), phone=self.phone.text().strip(),
                        mobile=self.mobile.text().strip(), specialty=self.specialty.text().strip(),
                        managers_gate=self.gate.isChecked())
            if not data["code"] or not data["name"]:
                self.err.setText("لازم الكود والاسم."); return
            nat = data["national_id"].strip()
            if nat and (len(nat) != 14 or not nat.isdigit()):
                self.err.setText(f"الرقم القومي لازم يكون 14 رقم بالظبط (دخلت {len(nat)})."); return
            mob = hr.norm_mobile(data["mobile"])
            if mob and (len(mob) != 11 or not mob.isdigit()):
                self.err.setText(f"رقم الموبايل لازم يكون 11 رقم بالظبط (دخلت {len(mob)})."); return
            data["mobile"] = mob
            if self.photo_path:
                data["photo"] = save_photo(self.photo_path, data["code"])
            self.emp_id = hr.save_employee(data, self.emp_id)
            from . import cf_widgets as _cfw
            from ..models import Employee as _Emp
            with db.session() as _s:
                _eo = _s.get(_Emp, self.emp_id)
                if _eo: _eo.extra = _cfw.dump(self._cf); _s.commit()
            # المرتب
            uname = getattr(self.user, "username", "")
            vals = {k: self.sal[k].value() for k in ("shamel", "adaa", "arbah", "tamayoz", "taqyeem", "shahri")}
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

        # تنبيه الكروت الناقصة
        self.miss_bar = QFrame(); self.miss_bar.setStyleSheet("QFrame{background:#FEF2F2;border:1px solid #FCA5A5;border-radius:10px}")
        mb = QHBoxLayout(self.miss_bar); mb.setContentsMargins(14, 8, 14, 8)
        self.miss_lbl = QLabel(""); self.miss_lbl.setStyleSheet("color:#B91C1C;font-weight:bold;background:transparent")
        mb.addWidget(self.miss_lbl, 1); mb.addWidget(theme.btn("👁 عرض الموظفين بدون كارت", "", self.show_missing))
        v.addWidget(self.miss_bar)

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
        hb.addWidget(theme.btn("💾 حفظ الكارت", "primary", self.save)); hb.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "كروت_الموظفين"))); hb.addStretch()
        cl.addLayout(hb)
        v.addWidget(self.card_box)
        self.card_box.setEnabled(False)

        v.addWidget(theme.h2("آخر الكروت المربوطة"))
        self.t = cw.table(["كود الموظف", "اسم الموظف", "القسم", "كود الكارت"], (115, 240, 200, 160), multi=False)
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

    def show_missing(self):
        d = MissingCardsDialog(self)
        if d.exec() and d.picked:
            self.picker.pick_by_id(d.picked)

    def _update_missing(self):
        n = hr.missing_cards_count()
        self.miss_lbl.setText(f"⚠️ فيه {n:,} موظف لسه ماتسجّلّهمش كارت" if n else "✅ كل الموظفين على رأس العمل متسجّلّهم كارت")
        self.miss_bar.setVisible(True)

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
        self._update_missing()

    def refresh(self): self.reload_recent()


class MissingCardsDialog(QDialog):
    """قائمة الموظفين بدون كارت — تنبيه + تصدير + اختيار لتسجيل الكارت."""
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("الموظفين بدون كارت"); self.setLayoutDirection(Qt.RightToLeft)
        self.setMinimumSize(760, 520); self.picked = None
        v = QVBoxLayout(self)
        bar = QHBoxLayout()
        self.q = cw.search_box("بحث بالكود أو الاسم…", self.reload)
        bar.addWidget(self.q, 1); bar.addWidget(theme.btn("تصدير Excel", "excel", self.export)); v.addLayout(bar)
        self.lbl = QLabel(""); self.lbl.setStyleSheet("font-weight:bold;color:#B91C1C"); v.addWidget(self.lbl)
        self.t = cw.table(["كود الموظف", "اسم الموظف", "المصنع", "الإدارة", "القسم الفرعي", ""],
                          (115, 220, 110, 150, 150, 120), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def reload(self, *_):
        self.rows = hr.missing_cards(self.q.text().strip())
        self.lbl.setText(f"العدد: {len(self.rows):,} موظف بدون كارت")
        cw.fill(self.t, self.rows, [("code", ""), ("name", "r"), ("factory", ""), ("dept", ""), ("sub", ""), (lambda r: "", "")])
        cw.add_actions(self.t, self.rows, lambda r: [(("tag", theme.PRIMARY, "تسجيل كارت"), lambda rr=r: self.choose(rr["id"]))])

    def choose(self, eid):
        self.picked = eid; self.accept()

    def export(self):
        p, _ = QFileDialog.getSaveFileName(self, "تصدير", "الموظفين_بدون_كارت.xlsx", "Excel (*.xlsx)")
        if p:
            tt.write_xlsx(p, "بدون كارت", ["كود الموظف", "اسم الموظف", "المصنع", "الإدارة", "القسم الفرعي"],
                          [[r["code"], r["name"], r["factory"], r["dept"], r["sub"]] for r in self.rows])
            theme.info(self, "اتحفظ الملف.", "تم")


# ====================================================================== مؤثرات الموظفين
class EmployeeEffectsPage(QWidget):
    TITLE = "مؤثرات الموظفين"
    SUB = "الدورة الشهرية (21 → 20): الرصيد السنوي والعارض، الحركة اليومية، التأخيرات"

    def __init__(self, user):
        super().__init__(); self.user = user; self.emp_id = None
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(10)
        head = QHBoxLayout()
        head.addWidget(theme.h2("مؤثرات الموظفين")); head.addStretch()
        head.addWidget(theme.btn("🚩 غياب أكثر من 5 أيام", "danger", self.absence_alert))
        head.addWidget(theme.btn("💾 حفظ التعديلات", "green", self.save_changes))
        head.addWidget(theme.btn("➕ إضافة رصيد", "primary", self.add_balance))
        head.addWidget(theme.btn("✚ إضافة مؤثرات", "", self.add_effects))
        head.addWidget(theme.btn("📖 دليل الحركات", "", self.guide))
        head.addWidget(theme.btn("🔁 مراجعة", "", self.review))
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
        cyc.addWidget(theme.btn("👁 عرض", "primary", self.reload_cycle))
        cyc.addWidget(theme.btn("📅 عرض الشهر كاملاً حتى يوم 20", "", self.reload_cycle))
        cyc.addStretch()
        cyc.addWidget(theme.btn("📄 قالب فاضي", "excel", lambda: ImportDialog(self, "effects", self.user).template()))
        cyc.addWidget(theme.btn("📥 استيراد مؤثرات Excel", "excel", lambda: ImportDialog(self, "effects", self.user, on_done=self.reload_cycle).exec()))
        cyc.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "مؤثرات_الموظف")))
        v.addLayout(cyc)

        self.cycle_lbl = QLabel(""); self.cycle_lbl.setStyleSheet("font-weight:bold;color:#0F172A;background:#EFF6FF;border-radius:6px;padding:6px")
        v.addWidget(self.cycle_lbl)

        self.t = cw.table(["التاريخ", "اليوم", "الحركة الحالية", "الحركة المطلوبة", "الوردية", "التأخير (دقيقة)"],
                          (110, 90, 130, 170, 140, 110), multi=False)
        self.t.setItemDelegate(BgCellDelegate(self.t))
        v.addWidget(self.t, 1)
        self.editors = {}

    def add_effects(self):
        if not self.emp_id:
            theme.info(self, "اختار موظف الأول."); return
        theme.info(self, "استخدم عمود «الحركة المطلوبة» في الجدول لتسجيل مؤثرات، أو شاشة «تسجيل المؤثرات والجزاءات» لفترة كاملة.", "إضافة مؤثرات")

    def guide(self):
        EffectsLegendDialog(self).exec()

    def review(self):
        if not self.emp_id:
            theme.info(self, "اختار موظف الأول."); return
        s = hr.effects_summary(self.emp_id)
        theme.info(self, f"مراجعة سريعة:\nالرصيد السنوي {s['annual_total']} (متبقي {s['annual_left']})\n"
                         f"الرصيد العارض {s['casual_total']} (متبقي {s['casual_left']})\n"
                         f"إجمالي دقايق التأخير {s['late_total']}", "مراجعة")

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
        s1, s2 = hr.cycle_bounds(y, m)
        recorded = sum(1 for r in rows if r["effect"])
        self.cycle_lbl.setText(f"📋 سجل مؤثرات دورة شهر {m}/{y}  (من {s1.strftime('%Y-%m-%d')} إلى {s2.strftime('%Y-%m-%d')})"
                               f"   —   {recorded} يوم مسجّل من {len(rows)}")
        self.t.setRowCount(0); self.editors = {}
        AR_DAYS = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
        for r in rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            d = r["date"]
            self.t.setItem(i, 0, _cell(d.strftime("%Y-%m-%d")))
            self.t.setItem(i, 1, _cell(AR_DAYS[d.weekday()]))
            cur = r["effect"] or "—"
            cit = _paint_effect(_cell(cur), r["effect"])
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

    def absence_alert(self):
        y = self.year.currentData(); m = self.month.currentData()
        AbsenceAlertDialog(self, y, m, self.user).exec()

    def refresh(self): pass


class AbsenceAlertDialog(QDialog):
    """كشف الموظفين اللي غابوا أكثر من 5 أيام في الدورة — لإرسال الإنذار الأول."""
    def __init__(self, parent, year, month, user=None):
        super().__init__(parent); self.user = user; self.setWindowTitle("🚩 غياب أكثر من 5 أيام"); self.resize(920, 560)
        self.setLayoutDirection(Qt.RightToLeft)
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(theme.h2(f"كشف الغياب — دورة شهر {month}/{year}"))
        top.addStretch()
        top.addWidget(QLabel("الحد الأدنى للإنذار:"))
        self.min_days = QSpinBox(); self.min_days.setRange(1, 31); self.min_days.setValue(5)
        self.min_days.valueChanged.connect(self.reload); top.addWidget(self.min_days)
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None); self.fac.currentIndexChanged.connect(self.reload)
        top.addWidget(self.fac); v.addLayout(top)
        v.addWidget(theme.hint("الأحمر = تعدّى الحد ومستحق الإنذار الأول. تقدر تصدّره Excel وتبعت الإنذارات."))
        self.lbl = QLabel(""); self.lbl.setStyleSheet("font-weight:bold;color:#B91C1C"); v.addWidget(self.lbl)
        self.t = cw.table(["#", "كود الموظف", "اسم الموظف", "القسم", "المصنع", "الموبايل", "أيام الغياب", "تواريخ الغياب"],
                          (44, 110, 200, 150, 110, 120, 100, 240), multi=False)
        self.t.setItemDelegate(BgCellDelegate(self.t))
        v.addWidget(self.t, 1)
        b = QHBoxLayout()
        b.addWidget(theme.btn("🚩 إصدار إنذار أول للمحدّد", "primary", self.issue_warning))
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "غياب_أكثر_من_5_أيام")))
        b.addStretch(); b.addWidget(theme.btn("إغلاق", "", self.accept)); v.addLayout(b)
        self.year, self.month = year, month
        self.reload()

    def issue_warning(self):
        i = self.t.currentRow()
        if not (0 <= i < len(self.rows)):
            theme.info(self, "اختار موظف من القائمة الأول."); return
        r = self.rows[i]
        reason = f"غياب {r['absences']} أيام بدون إذن خلال دورة شهر {self.month}/{self.year} (بتواريخ: {r['days_text']})"
        d = WarningDialog(self, getattr(self, "user", None), emp_id=r["emp_id"], reason=reason, kind="إنذار أول")
        d.exec()

    def reload(self):
        md = self.min_days.value()
        fac = None if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        self.rows = hr.absence_report(self.year, self.month, md, fac)
        rows = self.rows
        over = [r for r in rows if r["over"]]
        self.lbl.setText(f"🚩 عدد المستحقين للإنذار (غياب أكثر من {md} أيام): {len(over)} موظف" if over
                         else f"مفيش حد غاب أكثر من {md} أيام في الدورة دي 👍")
        self.t.setRowCount(0)
        for n, r in enumerate(rows, 1):
            i = self.t.rowCount(); self.t.insertRow(i)
            vals = [n, r["code"], r["name"], r["dept"], r["factory"], r["mobile"], r["absences"], r["days_text"]]
            for c, val in enumerate(vals):
                it = _cell(str(val))
                if r["over"]:
                    it.setForeground(QColor("#B91C1C")); it.setBackground(QColor("#FEE2E2"))
                    if c in (0, 6):
                        f = it.font(); f.setBold(True); it.setFont(f)
                self.t.setItem(i, c, it)


class EffectsLegendDialog(QDialog):
    """دليل كل المؤثرات وألوانها + معناها — مرجع سريع للمستخدم."""
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("📖 دليل الحركات والألوان")
        self.resize(640, 680); self.setLayoutDirection(Qt.RightToLeft)
        v = QVBoxLayout(self)
        v.addWidget(theme.h2("دليل الحركات والمؤثرات — وألوانها"))
        v.addWidget(theme.hint("ده كل المؤثرات المتاحة. تقدر تبحث عن موظف وتغيّر حركته في أي يوم (مثلاً كان «غياب» وهو جه → غيّرها «حضور» أو «مأمورية»)."))
        self.t = cw.table(["المؤثر", "المعنى", "بيخصم رصيد؟"], (180, 300, 120), multi=False)
        self.t.setItemDelegate(BgCellDelegate(self.t))
        self.t.setAlternatingRowColors(False)
        v.addWidget(self.t, 1)
        show = [e for e in hr.EFFECTS if e != "لا تغيير"]
        for e in show:
            i = self.t.rowCount(); self.t.insertRow(i)
            self.t.setItem(i, 0, _paint_effect(_cell(e), e))
            self.t.setItem(i, 1, _cell(_effect_desc(e)))
            bal = "سنوي" if e in hr.ANNUAL_EFFECTS else ("عارضة" if e in hr.CASUAL_EFFECTS else "—")
            self.t.setItem(i, 2, _cell(bal))
        b = QHBoxLayout()
        b.addWidget(theme.btn("🖨 طباعة", "", self._print)); b.addStretch()
        b.addWidget(theme.btn("إغلاق", "", self.accept)); v.addLayout(b)

    def _print(self):
        rows = "".join(
            f"<tr><td style='padding:5px 10px;background:{EFFECT_BG.get(e,'#fff')};"
            f"color:{EFFECT_COLOR.get(e,'#334155')};font-weight:bold'>{e}</td>"
            f"<td style='padding:5px 10px'>{_effect_desc(e)}</td></tr>"
            for e in hr.EFFECTS if e != "لا تغيير")
        html = ("<h3>دليل الحركات والمؤثرات وألوانها</h3>"
                "<table border='1' cellspacing='0' style='border-collapse:collapse'>"
                "<tr style='background:#7A1026;color:white'><th style='padding:6px'>المؤثر</th>"
                f"<th style='padding:6px'>المعنى</th></tr>{rows}</table>")
        tt.print_html(self, "دليل الحركات", html, landscape=False)


class ImportDialog(QDialog):
    """استيراد Excel موحّد: اختيار ملف ← معاينة وتحقق ← وضع (إضافة/تحديث) ← تطبيق + تقرير أخطاء."""
    KINDS = {"employees": "الموظفين", "effects": "مؤثرات الموظفين", "leaves": "إجازات الموظفين"}

    def __init__(self, parent, kind, user=None, on_done=None):
        super().__init__(parent); self.kind = kind; self.user = user; self.on_done = on_done
        self.parsed = []; self.setWindowTitle(f"📥 استيراد {self.KINDS.get(kind, '')} من Excel")
        self.resize(1000, 640); self.setLayoutDirection(Qt.RightToLeft)
        v = QVBoxLayout(self)
        top = QHBoxLayout()
        top.addWidget(theme.btn("📄 نزّل قالب فاضي", "excel", self.template))
        top.addWidget(theme.btn("📂 اختر ملف Excel واعرض المعاينة", "primary", self.choose))
        self.file_lbl = QLabel("لم يتم اختيار ملف"); self.file_lbl.setStyleSheet("color:#64748B")
        top.addWidget(self.file_lbl, 1); v.addLayout(top)
        v.addWidget(theme.hint("الأخضر = سليم هيتسجّل. الأحمر = فيه غلط (مكتوب سببه) وهيتخطّى. صلّح الغلط في Excel وارفع تاني."))
        self.summary = QLabel(""); self.summary.setStyleSheet("font-weight:bold;color:#0F172A"); v.addWidget(self.summary)
        self.t = cw.table(["الصف", "الحالة", "السبب / الملاحظات"] + hr.import_headers(kind),
                          (50, 90, 240) + tuple(120 for _ in hr.import_headers(kind)), multi=False)
        self.t.setItemDelegate(BgCellDelegate(self.t)); self.t.setAlternatingRowColors(False)
        v.addWidget(self.t, 1)
        mode = QHBoxLayout(); mode.addWidget(QLabel("وضع الاستيراد:"))
        self.g = QButtonGroup(self)
        self.r_both = QRadioButton("إضافة وتحديث"); self.r_add = QRadioButton("إضافة الجديد فقط"); self.r_upd = QRadioButton("تحديث الموجود فقط")
        self.r_both.setChecked(True)
        for r, m in ((self.r_both, "both"), (self.r_add, "add"), (self.r_upd, "update")):
            r._mode = m; self.g.addButton(r); mode.addWidget(r)
        mode.addStretch(); v.addLayout(mode)
        b = QHBoxLayout()
        self.apply_btn = theme.btn("✔ تنفيذ الاستيراد", "green", self.apply); self.apply_btn.setEnabled(False)
        b.addWidget(self.apply_btn)
        self.err_btn = theme.btn("⬇ تصدير الأخطاء Excel", "danger", self.export_errors); self.err_btn.setEnabled(False)
        b.addWidget(self.err_btn); b.addStretch(); b.addWidget(theme.btn("إغلاق", "", self.accept)); v.addLayout(b)

    def template(self):
        head, example, valid = hr.import_template_data(self.kind)
        note = f"قالب استيراد {self.KINDS.get(self.kind,'')} — الصف الملوّن مثال، امسحه واكتب بياناتك. الأعمدة اللي فيها قائمة اختر منها."
        tt.save_template(self, f"قالب_{self.KINDS.get(self.kind,'')}.xlsx", head, example, valid, note)

    def choose(self):
        p, _ = QFileDialog.getOpenFileName(self, "اختر ملف Excel", "", "Excel (*.xlsx *.xlsm *.xls);;كل الملفات (*)")
        if not p:
            return
        self.file_lbl.setText(p)
        try:
            self.parsed = hr.parse_import(p, self.kind)
        except Exception as ex:
            theme.warn(self, f"تعذّر قراءة الملف:\n{ex}"); return
        self._fill()

    def _fill(self):
        keys = [c[1] for c in hr.IMPORT_SCHEMAS[self.kind]["cols"]]
        self.t.setRowCount(0)
        ok = sum(1 for r in self.parsed if r["ok"]); bad = len(self.parsed) - ok
        self.summary.setText(f"إجمالي الصفوف: {len(self.parsed)}   —   ✅ سليم: {ok}   —   🚫 فيه غلط: {bad}")
        for r in self.parsed:
            i = self.t.rowCount(); self.t.insertRow(i)
            vals = [r["row"], "✅ سليم" if r["ok"] else "🚫 غلط", r["error"] or ("موجود (تحديث)" if r["exists"] else "جديد (إضافة)")]
            vals += [hr._s(r["data"].get(k)) for k in keys]
            for c, val in enumerate(vals):
                it = _cell(str(val))
                if not r["ok"]:
                    it.setForeground(QColor("#B91C1C")); it.setBackground(QColor("#FEE2E2"))
                elif c == 1:
                    it.setForeground(QColor("#166534")); it.setBackground(QColor("#DCFCE7"))
                self.t.setItem(i, c, it)
        self.apply_btn.setEnabled(ok > 0)
        self.err_btn.setEnabled(bad > 0)

    def _mode(self):
        return self.g.checkedButton()._mode

    def apply(self):
        if not self.parsed:
            return
        res = hr.apply_import(self.kind, self.parsed, self._mode(), user=getattr(self.user, "username", ""))
        msg = f"تم الاستيراد:\n➕ مُضاف: {res['added']}\n✏ مُحدّث: {res['updated']}\n⏭ متخطّى: {res['skipped']}"
        self._last_errors = res["errors"]
        if res["errors"]:
            msg += f"\n🚫 فشل/أخطاء: {len(res['errors'])} (تقدر تصدّرها)"
            self.err_btn.setEnabled(True)
        theme.info(self, msg, "تم")
        if self.on_done:
            self.on_done()

    def export_errors(self):
        errs = getattr(self, "_last_errors", None) or [r for r in self.parsed if not r["ok"]]
        if not errs:
            theme.info(self, "مفيش أخطاء"); return
        keys = [c[1] for c in hr.IMPORT_SCHEMAS[self.kind]["cols"]]
        head = ["الصف", "سبب الخطأ"] + hr.import_headers(self.kind)
        rows = [[r["row"], r["error"]] + [hr._s(r["data"].get(k)) for k in keys] for r in errs]
        stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
        p, _flt = QFileDialog.getSaveFileName(self, "حفظ تقرير الأخطاء", f"أخطاء_الاستيراد_{stamp}.xlsx", "Excel (*.xlsx)")
        if not p:
            return
        if not p.lower().endswith(".xlsx"):
            p += ".xlsx"
        tt.write_xlsx(p, "أخطاء الاستيراد", head, rows)
        theme.info(self, f"اتحفظ تقرير الأخطاء:\n{p}\nصلّح الصفوف دي وارفعها تاني.", "تم")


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
        self.k3 = cw.Kpis(6); v.addWidget(self.k3)
        self.totals = QLabel(""); self.totals.setStyleSheet("font-weight:bold;color:#92400E;background:#FEF3C7;border-radius:6px;padding:6px")
        v.addWidget(self.totals)
        tabs = QTabWidget(); v.addWidget(tabs, 1)
        # تبويب: عدّاد المؤثرات
        w1 = QWidget(); v1 = QVBoxLayout(w1)
        b1 = QHBoxLayout(); b1.addStretch(); b1.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "عدّاد_المؤثرات"))); v1.addLayout(b1)
        self.t = cw.table(["المؤثر", "العدد"], (260, 120), multi=False); v1.addWidget(self.t, 1)
        tabs.addTab(w1, "عدّاد المؤثرات")
        # تبويب: مصفوفة الحركات لجميع الموظفين
        w2 = QWidget(); v2 = QVBoxLayout(w2)
        b2 = QHBoxLayout(); b2.addStretch(); b2.addWidget(theme.btn("تصدير المصفوفة Excel", "excel", lambda: tt.export_view(self, self.mt, "مصفوفة_الموظفين"))); v2.addLayout(b2)
        self.MCOLS = ["حضور", "غياب", "يوم سنوي", "نصف يوم سنوي", "عارضة", "مرضى", "إصابة", "بدون أجر", "راحة", "مأمورية", "عيادة", "بدل راحة", "غير مكلف"]
        self.mt = cw.table(["الكود", "اسم الموظف", "القسم"] + self.MCOLS + ["تأخير"],
                           (70, 180, 120) + tuple([62] * len(self.MCOLS)) + (62,), multi=False)
        v2.addWidget(self.mt, 1)
        tabs.addTab(w2, "مصفوفة الحركات لجميع الموظفين")
        # تبويب: ملخص الإدارات والمصانع
        w3 = QWidget(); v3 = QVBoxLayout(w3)
        b3 = QHBoxLayout(); b3.addStretch(); b3.addWidget(theme.btn("تصدير الملخص Excel", "excel", lambda: tt.export_view(self, self.dt, "ملخص_الإدارات"))); v3.addLayout(b3)
        self.dt = cw.table(["الإدارة / القسم"] + self.MCOLS + ["الإجمالي"],
                           (240,) + tuple([62] * len(self.MCOLS)) + (80,), multi=False)
        v3.addWidget(self.dt, 1)
        tabs.addTab(w3, "ملخص الإدارات والمصانع")
        self.reload()

    def reload(self):
        y = self.year.currentData(); m = self.month.currentData()
        fac = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        d = hr.effects_stats(y, m, fac); c = d["counts"]
        g = theme.GREEN
        self.k.set([("إجمالي الموظفين", d["employees"], "#0891B2"), ("حضور", c.get("حضور", 0), g),
                    ("غياب", c.get("غياب", 0), "#DC2626"), ("يوم سنوي", c.get("يوم سنوي", 0), "#D97706"),
                    ("عارضة", c.get("عارضة", 0), "#0E7490"), ("نصف يوم سنوي", c.get("نصف يوم سنوي", 0), "#CA8A04")])
        self.k2.set([("مرضى", c.get("مرضى", 0), "#7C3AED"), ("بدل إصابي", c.get("بدل إصابي", 0), "#2563EB"),
                     ("عيادة", c.get("عيادة", 0), "#8B5CF6"), ("راحة أسبوعية", c.get("راحة", 0), "#0891B2"),
                     ("يوم مجموعة الأجر", c.get("يوم مجموعة الأجر", 0), "#3B82F6"), ("بدون أجر", c.get("بدون أجر", 0), "#334155")])
        self.k3.set([("إصابة", c.get("إصابة", 0), "#DB2777"), ("مأمورية", c.get("مأمورية", 0), "#2563EB"),
                     ("نصف يوم بدون أجر", c.get("نصف يوم بدون أجر", 0), "#64748B"), ("بدل راحة", c.get("بدل راحة", 0), "#CA8A04"),
                     ("غير مكلف", c.get("غير مكلف", 0), "#94A3B8"), ("إجمالي التأخيرات", d["late_total"], "#9333EA")])
        self.totals.setText(f"📊 إجمالي الحركات المسجّلة بالفترة: {d['total_moves']:,}   —   عدد الموظفين المشمولين: {d['employees']:,}")
        self.t.setRowCount(0)
        for name in hr.EFFECTS:
            if name == "لا تغيير":
                continue
            i = self.t.rowCount(); self.t.insertRow(i)
            self.t.setItem(i, 0, _cell(name)); self.t.setItem(i, 1, _cell(c.get(name, 0)))
        # المصفوفة
        mrows = hr.effects_matrix(y, m, fac)
        self.mt.setRowCount(0)
        for r in mrows:
            i = self.mt.rowCount(); self.mt.insertRow(i)
            vals = [r["code"], r["name"], r["dept"]] + [r["counts"].get(cc, 0) for cc in self.MCOLS] + [r["late"]]
            for cI, val in enumerate(vals):
                self.mt.setItem(i, cI, _cell(val))
        # ملخص الإدارات
        drows = hr.effects_dept_summary(y, m, fac)
        self.dt.setRowCount(0)
        for r in drows:
            i = self.dt.rowCount(); self.dt.insertRow(i)
            vals = [r["dept"]] + [r["counts"].get(cc, 0) for cc in self.MCOLS] + [r["total"]]
            for cI, val in enumerate(vals):
                self.dt.setItem(i, cI, _cell(val))

    def refresh(self): self.reload()


# ====================================================================== تسجيل التأخيرات
def _time_edit(hhmm):
    """محرر وقت 24 ساعة (HH:MM) بخانة ماسك، اتجاه LTR عشان يتقري صح مش مقلوب."""
    e = QLineEdit(); e.setInputMask("99:99"); e.setMinimumHeight(34)
    e.setLayoutDirection(Qt.LeftToRight); e.setAlignment(Qt.AlignCenter)
    e.setStyleSheet("font-size:12pt;letter-spacing:1px")
    try:
        h, m = str(hhmm).split(":")[:2]; e.setText(f"{int(h):02d}:{int(m):02d}")
    except Exception:
        e.setText("08:00")
    return e


def _te_value(e):
    t = e.text().strip()
    try:
        h, m = t.split(":")[:2]; return f"{int(h):02d}:{int(m):02d}"
    except Exception:
        return "08:00"


class GateTimesDialog(QDialog):
    """ضبط ماكينة الحضور والانصراف (بوابة الأمن) — مطابق للصورة:
    لكل وردية: نافذة الحضور (يفتح من/يقفل عند) + بدء احتساب التأخير + نافذة الانصراف."""
    SHIFTS = [("الوردية الأولى", "الوردية الأولى (الصباحية)", "#2563EB"),
              ("الوردية الثانية", "الوردية الثانية (المسائية)", "#0E7490"),
              ("الوردية الثالثة", "الوردية الثالثة (الليلية)", "#4338CA")]

    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("ضبط ماكينة الحضور والانصراف (بوابة الأمن)")
        self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(820)
        v = QVBoxLayout(self); v.setSpacing(12)
        v.addWidget(cw.banner("ضبط ماكينة الحضور والانصراف (بوابة الأمن)",
                              "التحكّم المركزي في مواعيد فتح وغلق نوافذ الحضور والانصراف للورديات. مفيش بصم بعد غلق نافذة الحضور. الصيغة 24 ساعة (HH:MM).", color=COLOR))
        g = QHBoxLayout(); g.setSpacing(12)
        cur = hr.gate_settings(); self.cards = {}
        for key, title, col in self.SHIFTS:
            rec = cur[key]
            box = QFrame(); box.setStyleSheet(f"QFrame{{background:white;border:1px solid #E2E8F0;border-top:4px solid {col};border-radius:12px}}")
            bl = QVBoxLayout(box); bl.setContentsMargins(14, 12, 14, 12); bl.setSpacing(8)
            t = QLabel(title); t.setStyleSheet(f"color:{col};font-weight:bold;font-size:12pt;background:transparent"); bl.addWidget(t)
            grid = QGridLayout(); grid.setVerticalSpacing(6)
            grid.addWidget(QLabel("<b>نافذة الحضور (دخول):</b>"), 0, 0, 1, 2)
            grid.addWidget(QLabel("يفتح من"), 1, 0); eo = _time_edit(rec["entry_open"]); grid.addWidget(eo, 1, 1)
            grid.addWidget(QLabel("يقفل عند"), 2, 0); ec = _time_edit(rec["entry_close"]); grid.addWidget(ec, 2, 1)
            grid.addWidget(QLabel("<b style='color:#B91C1C'>بدء احتساب التأخير من الساعة:</b>"), 3, 0, 1, 2)
            lf = _time_edit(rec["late_from"]); grid.addWidget(lf, 4, 0, 1, 2)
            grid.addWidget(QLabel("<b>نافذة الانصراف (خروج):</b>"), 5, 0, 1, 2)
            grid.addWidget(QLabel("يفتح من"), 6, 0); xo = _time_edit(rec["exit_open"]); grid.addWidget(xo, 6, 1)
            grid.addWidget(QLabel("يقفل عند"), 7, 0); xc = _time_edit(rec["exit_close"]); grid.addWidget(xc, 7, 1)
            bl.addLayout(grid)
            self.cards[key] = {"entry_open": eo, "entry_close": ec, "late_from": lf, "exit_open": xo, "exit_close": xc}
            g.addWidget(box)
        v.addLayout(g)
        hb = QHBoxLayout(); hb.addStretch()
        hb.addWidget(theme.btn("إلغاء", "", self.reject))
        hb.addWidget(theme.btn("💾 حفظ وتطبيق الإعدادات الآن", "primary", self.save)); v.addLayout(hb)

    def save(self):
        mapping = {}
        for key, w in self.cards.items():
            mapping[key] = {f: _te_value(te) for f, te in w.items()}
        hr.set_gate_settings(mapping); self.accept()


class DelaysPage(QWidget):
    TITLE = "تسجيل التأخيرات"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(10)
        v.addWidget(cw.banner("تسجيل ومتابعة تأخيرات الموظفين",
                              "التأخير = البصمة − ساعة «بدء احتساب التأخير» للوردية (مطابق لماكينة بوابة الأمن). يتجاهل الإذن والمأمورية. بالدقايق + عدد المرات", color=COLOR))
        # صف 1: فلترة
        b = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("كود أو اسم الموظف…"); self.q.returnPressed.connect(self.reload)
        self.month = QComboBox(); [self.month.addItem(AR_MONTHS[m], m) for m in range(1, 13)]
        today = dt.date.today(); self.month.setCurrentIndex(today.month - 1)
        self.year = QComboBox(); [self.year.addItem(str(y), y) for y in range(today.year - 1, today.year + 2)]; self.year.setCurrentText(str(today.year))
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None)
        b.addWidget(self.q, 1); b.addWidget(QLabel("الشهر:")); b.addWidget(self.month); b.addWidget(QLabel("السنة:")); b.addWidget(self.year)
        b.addWidget(QLabel("المصنع:")); b.addWidget(self.fac); b.addWidget(theme.btn("🔎 عرض", "primary", self.reload))
        v.addLayout(b)
        # صف 2: أزرار الحساب والسماح والتصدير/الاستيراد
        b2 = QHBoxLayout()
        b2.addWidget(theme.btn("⚙ احتساب التأخير تلقائيًا", "primary", self.auto_calc))
        b2.addWidget(theme.btn("🕒 ضبط مواعيد الورديات (الحضور/التأخير)", "", self.edit_late_from))
        b2.addWidget(theme.btn("🧹 تصفير التأخيرات", "", self.reset))
        b2.addStretch()
        b2.addWidget(theme.btn("⤓ استيراد Excel", "", self.import_file))
        b2.addWidget(theme.btn("🖨 طباعة", "", lambda: tt.print_view(self, self.t, "تأخيرات الموظفين")))
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "التأخيرات")))
        v.addLayout(b2)
        # كروت تصنيف المتأخرين بعدد المرات
        self.k = cw.Kpis(4); v.addWidget(self.k)
        self.k2 = cw.Kpis(4); v.addWidget(self.k2)
        self.t = cw.table(["كود الموظف", "اسم الموظف", "القسم", "التاريخ", "الوردية", "وقت الحضور (البصمة)", "التأخير (دقيقة)", "التأخير (قائمة)"],
                          (115, 210, 140, 100, 115, 130, 110, 120), multi=False)
        v.addWidget(self.t, 1)
        self.reload()

    def auto_calc(self):
        y = self.year.currentData(); m = self.month.currentData()
        n = hr.compute_lateness(y, m)
        theme.info(self, f"اتحسب التأخير تلقائيًا لـ {n} سجل حضور.", "تم"); self.reload()

    def edit_late_from(self):
        if GateTimesDialog(self).exec():
            theme.info(self, "اتحفظت مواعيد الورديات. اعمل «احتساب التأخير» تاني عشان يتطبّق.", "تم")

    def reset(self):
        if theme.ask(self, "تصفير كل التأخيرات في الدورة دي؟"):
            hr.reset_lateness(self.year.currentData(), self.month.currentData()); self.reload()

    def import_file(self):
        p, _ = QFileDialog.getOpenFileName(self, "استيراد تأخيرات (Excel)", "", "Excel (*.xlsx *.xlsm)")
        if p:
            try:
                n = hr.import_delays(p); self.reload(); theme.info(self, f"اتحدّث {n} سجل تأخير.", "تم")
            except Exception as e:
                theme.info(self, f"تعذّر الاستيراد: {e}", "خطأ")

    def reload(self):
        y = self.year.currentData(); m = self.month.currentData()
        fac = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        rows = hr.delays(y, m, fac, self.q.text().strip())
        st = hr.lateness_stats(y, m, fac)
        bk = st["buckets"]
        self.k.set([("إجمالي الموظفين", st["total_emps"], "#0F172A"), ("المتأخرين (1–5)", st["in_1_5"], "#D97706"),
                    ("بدون تأخير", st["clean"], theme.GREEN), ("إجمالي الدقايق", st["total_minutes"], "#DC2626")])
        self.k2.set([("تأخير أول مرة", bk["1"], "#0891B2"), ("تأخير تاني مرة", bk["2"], "#7C3AED"),
                     ("تأخير 3 مرات", bk["3"], "#DB2777"), ("تأخير 4–5+", bk["4"] + bk["5+"], "#991B1B")])
        self.t.setRowCount(0)
        for r in rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([r["code"], r["name"], r["dept"], r["date"].strftime("%Y-%m-%d"),
                                     r["shift"], r["log_in"], r["late"], f'{r["late"]} دقيقة' if r["late"] else "بدون تأخير"]):
                self.t.setItem(i, c, _cell(val))

    def refresh(self): self.reload()


# ====================================================================== ورديات الموظفين
class ShiftsPage(QWidget):
    TITLE = "ورديات الموظفين"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(10)
        v.addWidget(cw.banner("إدارة وتعيين ورديات الموظفين",
                              "تعيين وتغيير وردية كل عامل (فردي أو مجموعة) على فترة • الوردية الثالثة (الليلية) = ساعة واحدة للعامل تُحسب إضافي • المواعيد من «ضبط مواعيد الورديات»", color=COLOR))
        tabs = QTabWidget(); v.addWidget(tabs, 1)
        today = dt.date.today()

        # ---- تبويب 1: إدارة الورديات اليومية
        w1 = QWidget(); v1 = QVBoxLayout(w1)
        b = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث بكود أو اسم الموظف…"); self.q.returnPressed.connect(self.reload)
        self.d1 = QDateEdit(QDate(today.year, today.month, 1)); self.d1.setCalendarPopup(True); self.d1.setDisplayFormat("yyyy-MM-dd")
        self.d2 = QDateEdit(QDate.currentDate()); self.d2.setCalendarPopup(True); self.d2.setDisplayFormat("yyyy-MM-dd")
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None)
        self.shift = cw.combo(["كل الورديات"] + list(hr.SHIFTS.keys()), first=None)
        b.addWidget(self.q, 1); b.addWidget(QLabel("من:")); b.addWidget(self.d1); b.addWidget(QLabel("إلى:")); b.addWidget(self.d2)
        b.addWidget(QLabel("المصنع:")); b.addWidget(self.fac); b.addWidget(QLabel("الوردية:")); b.addWidget(self.shift)
        b.addWidget(theme.btn("🔎 بحث", "primary", self.reload)); v1.addLayout(b)
        b2 = QHBoxLayout()
        b2.addWidget(theme.btn("➕ إضافة/تعيين وردية", "primary", self.add_shift))
        b2.addStretch()
        b2.addWidget(theme.btn("🖨 طباعة", "", lambda: tt.print_view(self, self.t, "ورديات الموظفين")))
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "ورديات_الموظفين"))); v1.addLayout(b2)
        self.t = cw.table(["كود الموظف", "اسم الموظف", "القسم", "القسم الفرعي", "اليوم", "التاريخ", "الوردية", "آخر تعديل", "إجراء"],
                          (115, 190, 140, 150, 85, 100, 130, 150, 90), multi=False)
        v1.addWidget(self.t, 1)
        tabs.addTab(w1, "إدارة الورديات اليومية")

        # ---- تبويب 2: استيراد الورديات
        w2 = QWidget(); v2 = QVBoxLayout(w2)
        v2.addWidget(theme.h2("استيراد ورديات الموظفين من Excel"))
        self.imp_k = cw.Kpis(3); v2.addWidget(self.imp_k)
        # القوالب
        tb = QHBoxLayout()
        tb.addWidget(theme.btn("📄 قالب القائمة (كود/تاريخ/وردية)", "", self.template))
        tb.addWidget(theme.btn("📅 قالب المصفوفة الشهرية (1..31)", "", self.template_matrix)); tb.addStretch(); v2.addLayout(tb)
        # نمط الملف + المعالجة
        opt = QFormLayout()
        self.imp_fmt = cw.combo([], first=None)
        self.imp_fmt.addItem("اكتشاف تلقائي ذكي", "auto"); self.imp_fmt.addItem("نمط القائمة (أعمدة كود/تاريخ/وردية)", "list")
        self.imp_fmt.addItem("المصفوفة الشهرية (أعمدة الأيام 1..31)", "matrix")
        self.imp_mode = cw.combo([], first=None)
        self.imp_mode.addItem("استبدال وتحديث ورديات الفترة (موصى به)", "replace")
        self.imp_mode.addItem("إضافة فقط بدون حذف (Append)", "append")
        self.imp_m = QComboBox(); [self.imp_m.addItem(AR_MONTHS[m], m) for m in range(1, 13)]; self.imp_m.setCurrentIndex(today.month - 1)
        self.imp_y = QComboBox(); [self.imp_y.addItem(str(y), y) for y in range(today.year - 1, today.year + 2)]; self.imp_y.setCurrentText(str(today.year))
        opt.addRow("نمط وهيكل الملف:", self.imp_fmt)
        opt.addRow("معالجة التكرار:", self.imp_mode)
        mrow = QHBoxLayout(); mrow.addWidget(QLabel("الشهر:")); mrow.addWidget(self.imp_m); mrow.addWidget(QLabel("السنة:")); mrow.addWidget(self.imp_y); mrow.addStretch()
        opt.addRow("للمصفوفة الشهرية:", self._wrap(mrow))
        v2.addLayout(opt)
        v2.addWidget(theme.hint("المصفوفة الشهرية: عمود كود + أعمدة أيام 1..31، قيمة الخلية = الوردية (الأولى/الثانية/الثالثة أو 1/2/3/ر). حدّد الشهر والسنة."))
        ib = QHBoxLayout(); ib.addWidget(theme.btn("⤓ فحص واستيراد ملف Excel", "primary", self.import_file)); ib.addStretch(); v2.addLayout(ib)
        v2.addStretch()
        tabs.addTab(w2, "استيراد الورديات (Excel)")

        # ---- تبويب 3: حذف الورديات المجمّع
        w3 = QWidget(); v3 = QVBoxLayout(w3)
        v3.addWidget(theme.h2("حذف ورديات الموظفين المجمّع"))
        v3.addWidget(theme.hint("⚠ يحذف كل الورديات المسجّلة ضمن المعايير. راجع المعاينة واكتب «تأكيد الحذف» قبل التنفيذ. (الحذف يُسجّل في سجل التدقيق)"))
        gf = QFormLayout()
        self.dd1 = QDateEdit(QDate(today.year, today.month, 1)); self.dd1.setCalendarPopup(True); self.dd1.setDisplayFormat("yyyy-MM-dd")
        self.dd2 = QDateEdit(QDate.currentDate()); self.dd2.setCalendarPopup(True); self.dd2.setDisplayFormat("yyyy-MM-dd")
        self.del_shift = cw.combo(["كل أنواع الورديات"] + list(hr.SHIFTS.keys()) + ["راحة"], first=None)
        self.del_fac = cw.combo(["كل المصانع"] + hr.factories(), first=None)
        self.del_sub = QLineEdit(); self.del_sub.setPlaceholderText("قسم فرعي (اختياري)")
        gf.addRow("من تاريخ *", self.dd1); gf.addRow("إلى تاريخ *", self.dd2)
        gf.addRow("نوع الوردية", self.del_shift); gf.addRow("المصنع", self.del_fac); gf.addRow("القسم الفرعي", self.del_sub)
        v3.addLayout(gf)
        db_ = QHBoxLayout(); db_.addWidget(theme.btn("👁 معاينة السجلات المراد حذفها", "primary", self.preview_delete)); db_.addStretch(); v3.addLayout(db_)
        self.del_info = QLabel(""); self.del_info.setStyleSheet("font-weight:bold;color:#991B1B"); v3.addWidget(self.del_info)
        self.del_t = cw.table(["#", "كود الموظف", "اسم الموظف", "القسم", "القسم الفرعي", "التاريخ", "اليوم", "الوردية"],
                              (44, 110, 190, 140, 150, 110, 90, 120), multi=False)
        v3.addWidget(self.del_t, 1)
        cf = QHBoxLayout()
        cf.addWidget(QLabel("اكتب «تأكيد الحذف» للتفعيل:"))
        self.del_confirm = QLineEdit(); self.del_confirm.setPlaceholderText("تأكيد الحذف"); self.del_confirm.setMaximumWidth(200)
        self.del_confirm.textChanged.connect(self._check_confirm)
        self.del_btn = theme.btn("🗑 تنفيذ الحذف النهائي الآن", "", self.do_delete); self.del_btn.setEnabled(False)
        cf.addWidget(self.del_confirm); cf.addWidget(self.del_btn); cf.addStretch(); v3.addLayout(cf)
        tabs.addTab(w3, "حذف الورديات المجمّع")

        # ---- تبويب 4: تقرير الوردية الثالثة (إضافي — تقويمي)
        w4 = QWidget(); v4 = QVBoxLayout(w4)
        cyc = QHBoxLayout()
        self.month = QComboBox(); [self.month.addItem(AR_MONTHS[m], m) for m in range(1, 13)]
        self.month.setCurrentIndex(today.month - 1)
        self.year = QComboBox(); [self.year.addItem(str(y), y) for y in range(today.year - 1, today.year + 2)]; self.year.setCurrentText(str(today.year))
        cyc.addWidget(QLabel("الشهر (تقويمي 1→30/31):")); cyc.addWidget(self.month); cyc.addWidget(QLabel("السنة:")); cyc.addWidget(self.year)
        self.night_fac = cw.combo(["كل المصانع"] + hr.factories(), first=None)
        cyc.addWidget(QLabel("المصنع:")); cyc.addWidget(self.night_fac)
        cyc.addStretch()
        v4.addLayout(cyc)
        cyc2 = QHBoxLayout()
        self.night_style = cw.combo([], first=None)
        self.night_style.addItem("إجمالي عدد السهرات لكل موظف", "total"); self.night_style.addItem("تفصيلي الحركات يومًا بيوم", "detail")
        cyc2.addWidget(QLabel("أسلوب التقرير:")); cyc2.addWidget(self.night_style)
        self.night_nofri = QCheckBox("استبعاد كل أيام الجُمَع في الفترة"); cyc2.addWidget(self.night_nofri)
        cyc2.addWidget(theme.btn("🌙 عرض التقرير", "primary", self.reload_night))
        cyc2.addStretch()
        cyc2.addWidget(theme.btn("🖨 طباعة", "", lambda: tt.print_view(self, self.nt, "تقرير الوردية الثالثة")))
        cyc2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.nt, "الوردية_الثالثة")))
        v4.addLayout(cyc2)
        v4.addWidget(theme.hint("الوردية الثالثة = إضافي: ساعة واحدة لكل ليلة، بالدورة التقويمية (1 → 30/31)، منفصلة عن دورة المؤثرات."))
        self.nk = cw.Kpis(4); v4.addWidget(self.nk)
        self.nt = cw.table(["كود الموظف", "اسم الموظف", "المصنع", "أول سهرة", "آخر سهرة", "عدد الليالي", "الساعات المستحقة (إضافي)"],
                           (110, 220, 110, 110, 110, 100, 160), multi=False)
        v4.addWidget(self.nt, 1)
        tabs.addTab(w4, "تقرير الوردية الثالثة (إضافي)")
        self.reload(); self.reload_night(); self._refresh_imp_stats()

    def _wrap(self, layout):
        w = QWidget(); w.setLayout(layout); return w

    def _dates(self):
        return self.d1.date().toPython(), self.d2.date().toPython()

    def reload(self):
        d1, d2 = self._dates()
        fac = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        sh = "all" if self.shift.currentText() == "كل الورديات" else self.shift.currentText()
        self.rows = hr.shift_days(d1, d2, fac, sh, self.q.text().strip())
        cw.fill(self.t, self.rows, [("code", ""), ("name", "r"), ("dept", ""), ("sub", ""), ("day", ""),
                                    ("date", "d"), ("shift", "b"), ("modified_at", "t"), (lambda r: "", "")])
        cw.add_actions(self.t, self.rows, lambda r: [(("edit", theme.PRIMARY, "تغيير الوردية"), lambda rr=r: self.edit_row(rr))])

    def edit_row(self, r):
        from PySide6.QtWidgets import QInputDialog
        shifts = list(hr.SHIFTS.keys())
        cur = shifts.index(r["shift"]) if r["shift"] in shifts else 0
        val, ok = QInputDialog.getItem(self, "تغيير وردية الموظف",
                                       f"{r['name']} ({r['code']}) — {r['date']:%Y-%m-%d}\nاختر الوردية الجديدة:",
                                       shifts, cur, False)
        if ok and val:
            hr.update_shift_day(r["id"], val, getattr(self.user, "username", "")); self.reload()

    def add_shift(self):
        d = ShiftAssignDialog(self, self.user)
        if d.exec():
            self.reload()

    def _refresh_imp_stats(self):
        st = hr.shift_stats()
        latest = st["latest"].strftime("%Y-%m-%d") if st["latest"] else "—"
        self.imp_k.set([("إجمالي الورديات المسجلة", f"{st['total']:,}", "#0F172A"),
                        ("ورديات الشهر الحالي", f"{st['current_month']:,}", "#0E7490"),
                        ("أحدث تاريخ وردية", latest, theme.GREEN)])

    def import_file(self):
        p, _ = QFileDialog.getOpenFileName(self, "ملف الورديات", "", "Excel (*.xlsx *.xlsm)")
        if not p:
            return
        try:
            n = hr.import_shifts(p, mode=self.imp_mode.currentData(), fmt=self.imp_fmt.currentData(),
                                 year=self.imp_y.currentData(), month=self.imp_m.currentData())
            self.reload(); self._refresh_imp_stats()
            theme.info(self, f"اتستورد/اتحدّث {n} وردية.", "تم")
        except Exception as e:
            theme.info(self, f"تعذّر الاستيراد: {e}", "خطأ")

    def template(self):
        p, _ = QFileDialog.getSaveFileName(self, "قالب القائمة", "قالب_الورديات_قائمة.xlsx", "Excel (*.xlsx)")
        if p:
            tt.write_xlsx(p, "قالب القائمة", ["كود الموظف", "التاريخ", "الوردية"],
                          [["100005", "2026-12-21", "الوردية الأولى"], ["100008", "2026-12-21", "الوردية الثالثة"]])
            theme.info(self, "اتحفظ قالب القائمة.", "تم")

    def template_matrix(self):
        p, _ = QFileDialog.getSaveFileName(self, "قالب المصفوفة الشهرية", "قالب_الورديات_مصفوفة.xlsx", "Excel (*.xlsx)")
        if p:
            days = [str(i) for i in range(1, 32)]
            tt.write_xlsx(p, "مصفوفة شهرية", ["كود الموظف"] + days,
                          [["100005", "1", "1", "ر", "2", "2"] + [""] * 26,
                           ["100008", "3", "3", "ر", "1", "1"] + [""] * 26])
            theme.info(self, "اتحفظ قالب المصفوفة (الخلية = 1/2/3 أو ر للراحة). حدّد الشهر والسنة عند الاستيراد.", "تم")

    def _del_params(self):
        return (self.dd1.date().toPython(), self.dd2.date().toPython(),
                "all" if self.del_shift.currentText() == "كل أنواع الورديات" else self.del_shift.currentText(),
                "all" if self.del_fac.currentText() == "كل المصانع" else self.del_fac.currentText(),
                self.del_sub.text().strip() or None)

    def preview_delete(self):
        d1, d2, sh, fac, sub = self._del_params()
        data = hr.shifts_matching(d1, d2, sh, fac, sub)
        rows = data["rows"]
        parts = "  •  ".join(f"{k}: {v}" for k, v in data["counts"].items()) or "لا يوجد"
        self.del_info.setText(f"⚠ عدد الورديات المطابقة: {len(rows)}   ({parts})")
        cw.fill(self.del_t, [dict(p=n, **r) for n, r in enumerate(rows, 1)],
                [("p", ""), ("code", ""), ("name", "r"), ("dept", ""), ("sub", ""), ("date", "d"), ("day", ""), ("shift", "b")])
        self.del_confirm.clear(); self.del_btn.setEnabled(False)
        self._pending_delete = (d1, d2, sh, fac, sub)

    def _check_confirm(self, txt):
        self.del_btn.setEnabled(txt.strip() == "تأكيد الحذف" and bool(getattr(self, "_pending_delete", None)))

    def do_delete(self):
        if self.del_confirm.text().strip() != "تأكيد الحذف" or not getattr(self, "_pending_delete", None):
            return
        d1, d2, sh, fac, sub = self._pending_delete
        n = hr.bulk_delete_shifts(d1, d2, sh, fac, sub)
        self.del_info.setText(f"🗑 اتحذف {n} وردية (اتسجّل في سجل التدقيق).")
        self.del_t.setRowCount(0); self.del_confirm.clear(); self.del_btn.setEnabled(False)
        self._pending_delete = None; self.reload()

    def reload_night(self):
        y = self.year.currentData(); m = self.month.currentData()
        fac = "all" if self.night_fac.currentText() == "كل المصانع" else self.night_fac.currentText()
        detail = self.night_style.currentData() == "detail"
        d = hr.third_shift_report(y, m, exclude_fridays=self.night_nofri.isChecked(), factory=fac, detail=detail)
        self.nk.set([("إجمالي الموظفين", d["employees"], "#7C3AED"), ("إجمالي سهرات الوردية الثالثة", d["total_nights"], "#D97706"),
                     ("متوسط السهرات/موظف", d["avg"], theme.GREEN), ("الأيام المستبعدة", d["excluded"], "#64748B")])
        if detail:
            self.nt.setColumnCount(5)
            self.nt.setHorizontalHeaderLabels(["كود الموظف", "اسم الموظف", "المصنع", "التاريخ", "اليوم"])
            cw.fill(self.nt, d["detail_rows"], [("code", ""), ("name", "r"), ("factory", ""), ("date", "d"), ("day", "")])
        else:
            self.nt.setColumnCount(7)
            self.nt.setHorizontalHeaderLabels(["كود الموظف", "اسم الموظف", "المصنع", "أول سهرة", "آخر سهرة", "عدد الليالي", "الساعات المستحقة (إضافي)"])
            cw.fill(self.nt, d["rows"], [("code", ""), ("name", "r"), ("factory", ""), ("first_night", "d"),
                                        ("last_night", "d"), ("nights", ""), ("hours", "")])

    def refresh(self): self.reload(); self._refresh_imp_stats()


class ShiftAssignDialog(QDialog):
    """إضافة/تعيين وردية لموظف أو مجموعة على فترة."""
    def __init__(self, parent=None, user=None):
        super().__init__(parent); self.user = user; self.emp_ids = []
        self.setWindowTitle("تعيين وردية"); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(560)
        v = QVBoxLayout(self); v.addWidget(theme.h2("تعيين/تغيير وردية بالنطاق"))
        # اختيار النطاق: موظفين محددين أو قسم/مصنع/قسم فرعي كامل
        sc = QHBoxLayout()
        self.scope = cw.combo([], first=None)
        self.scope.addItem("موظفين محددين", "employees"); self.scope.addItem("قسم كامل", "dept")
        self.scope.addItem("مصنع كامل", "factory"); self.scope.addItem("قسم فرعي", "sub")
        self.scope.addItem("كود موظف", "code"); self.scope.addItem("كل الموظفين", "all")
        self.scope.currentIndexChanged.connect(self._scope_changed)
        sc.addWidget(QLabel("النطاق:")); sc.addWidget(self.scope, 1); v.addLayout(sc)
        self.picker = EmployeePicker(on_pick=self._add_emp, placeholder="ابحث وأضف موظف…"); v.addWidget(self.picker)
        self.chosen = QLabel("لم يتم اختيار موظفين بعد"); self.chosen.setWordWrap(True)
        self.chosen.setStyleSheet("background:#F1F5F9;border-radius:6px;padding:8px"); v.addWidget(self.chosen)
        self.scope_dept = QComboBox(); self.scope_dept.setEditable(True); self.scope_dept.addItems([""] + hr.departments())
        self.scope_fac = cw.combo(hr.factories(), first=None)
        self.scope_sub = QLineEdit(); self.scope_sub.setPlaceholderText("اسم القسم الفرعي")
        self.scope_code = QLineEdit(); self.scope_code.setPlaceholderText("كود الموظف")
        for wdg in (self.scope_dept, self.scope_fac, self.scope_sub, self.scope_code):
            wdg.setVisible(False); v.addWidget(wdg)
        f = QFormLayout()
        today = dt.date.today()
        self.d1 = QDateEdit(QDate.currentDate()); self.d1.setCalendarPopup(True); self.d1.setDisplayFormat("yyyy-MM-dd")
        self.d2 = QDateEdit(QDate.currentDate()); self.d2.setCalendarPopup(True); self.d2.setDisplayFormat("yyyy-MM-dd")
        self.shift = cw.combo(list(hr.SHIFTS.keys()), first=None)
        f.addRow("من تاريخ", self.d1); f.addRow("إلى تاريخ", self.d2); f.addRow("الوردية", self.shift)
        v.addLayout(f)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("✔ تعيين", "green", self.apply)); h.addWidget(theme.btn("إلغاء", "", self.reject))
        v.addLayout(h)

    def _scope_changed(self):
        sc = self.scope.currentData()
        self.picker.setVisible(sc == "employees"); self.chosen.setVisible(sc == "employees")
        self.scope_dept.setVisible(sc == "dept"); self.scope_fac.setVisible(sc == "factory")
        self.scope_sub.setVisible(sc == "sub"); self.scope_code.setVisible(sc == "code")

    def _add_emp(self, eid):
        if eid not in self.emp_ids:
            self.emp_ids.append(eid)
        names = [hr.employee_brief(e)["name"] for e in self.emp_ids]
        self.chosen.setText("الموظفين: " + "، ".join(names))

    def apply(self):
        d1 = self.d1.date().toPython(); d2 = self.d2.date().toPython()
        if d2 < d1:
            d1, d2 = d2, d1
        sc = self.scope.currentData(); uname = getattr(self.user, "username", "")
        if sc == "employees":
            if not self.emp_ids:
                theme.info(self, "اختار موظف واحد على الأقل."); return
            n = hr.assign_shift_range(self.emp_ids, d1, d2, self.shift.currentText(), uname); cnt = len(self.emp_ids)
        else:
            val = {"dept": self.scope_dept.currentText(), "factory": self.scope_fac.currentText(),
                   "sub": self.scope_sub.text().strip(), "code": self.scope_code.text().strip(), "all": ""}.get(sc, "")
            if sc in ("dept", "sub") and not val:
                theme.info(self, "حدّد القسم الأول."); return
            if sc == "code" and not val:
                theme.info(self, "اكتب كود الموظف."); return
            n, cnt = hr.assign_shift_scope(sc, val, d1, d2, self.shift.currentText(), uname)
            if not cnt:
                theme.info(self, "مفيش موظفين في النطاق ده."); return
        theme.info(self, f"اتعيّنت الوردية لـ {cnt} موظف × الأيام = {n} سجل.", "تم")
        self.accept()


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

        # بطاقة بيانات الموظف وعدّاداته (تظهر مع كل ضربة)
        self.card_info = QFrame(); self.card_info.setStyleSheet("QFrame{background:#F8FAFC;border:2px solid #0E7490;border-radius:12px}")
        ci = QHBoxLayout(self.card_info); ci.setContentsMargins(18, 12, 18, 12)
        self.ci_name = QLabel("—"); self.ci_name.setStyleSheet("font-size:16pt;font-weight:bold;color:#0E7490;background:transparent")
        self.ci_meta = QLabel(""); self.ci_meta.setStyleSheet("color:#475569;background:transparent;font-size:11pt")
        left = QVBoxLayout(); left.addWidget(self.ci_name); left.addWidget(self.ci_meta)
        ci.addLayout(left); ci.addStretch()
        self.ci_present = self._stat("أيام الحضور", "#166534", "#DCFCE7")
        self.ci_absent = self._stat("أيام الغياب", "#B91C1C", "#FEE2E2")
        self.ci_late = self._stat("التأخيرات", "#92400E", "#FEF3C7")
        for s in (self.ci_present, self.ci_absent, self.ci_late):
            ci.addWidget(s["box"])
        self.card_info.setVisible(False)
        v.addWidget(self.card_info)

        v.addWidget(theme.h2("آخر الضربات"))
        self.t = cw.table(["كود الموظف", "اسم الموظف", "المكنة", "النوع", "الوقت"], (115, 240, 160, 80, 150), multi=False)
        v.addWidget(self.t, 1)
        self.reload()

    def _stat(self, label, color, bg):
        box = QFrame(); box.setStyleSheet(f"QFrame{{background:{bg};border-radius:10px}}"); box.setMinimumWidth(110)
        lv = QVBoxLayout(box); lv.setContentsMargins(14, 8, 14, 8)
        num = QLabel("0"); num.setAlignment(Qt.AlignCenter); num.setStyleSheet(f"font-size:22pt;font-weight:bold;color:{color};background:transparent")
        lb = QLabel(label); lb.setAlignment(Qt.AlignCenter); lb.setStyleSheet(f"color:{color};background:transparent;font-size:10pt")
        lv.addWidget(num); lv.addWidget(lb)
        return {"box": box, "num": num}

    def _show_info(self, emp):
        c = hr.cycle_counts(emp["id"])
        self.ci_name.setText(emp["name"])
        self.ci_meta.setText(f'كود: {emp["code"]}   •   {emp.get("dept","")} / {emp.get("sub","")}')
        self.ci_present["num"].setText(str(c["present"]))
        self.ci_absent["num"].setText(str(c["absent"]))
        self.ci_late["num"].setText(str(c["late_days"]))
        self.card_info.setVisible(True)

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
        # غلق البوابة خارج مواعيد الوردية — مفيش بصم بعد نافذة الحضور/الانصراف
        known = hr.employee_by_card(code)
        if known:
            is_open, msg = hr.gate_open_for(known.get("shift") or "الوردية الأولى")
            if not is_open:
                self.result.setText(f"🔒 {known['name']} — {known['code']}\n{msg}")
                self.result.setStyleSheet("font-size:13pt;font-weight:bold;border-radius:8px;padding:10px;background:#FEF3C7;color:#92400E")
                self._show_info(known)
                self.swipe.clear(); self.swipe.setFocus(); return
        emp = hr.swipe_card(code, self.station.currentData(), self.kind.currentText())
        if emp:
            if emp.get("already"):
                self.result.setText(f'ℹ تم التسجيل مسبقًا — {emp["name"]}')
                self.result.setStyleSheet("font-size:14pt;font-weight:bold;border-radius:8px;padding:10px;background:#FEF3C7;color:#92400E")
            else:
                self.result.setText(f'✅ تم تسجيل {self.kind.currentText()} — {emp["name"]}')
                self.result.setStyleSheet("font-size:14pt;font-weight:bold;border-radius:8px;padding:10px;background:#DCFCE7;color:#166534")
            self._show_info(emp)
        else:
            self.result.setText(f"⚠ كارت غير معروف: {code}")
            self.result.setStyleSheet("font-size:14pt;font-weight:bold;border-radius:8px;padding:10px;background:#FEE2E2;color:#991B1B")
            self.card_info.setVisible(False)
        self.swipe.clear(); self.swipe.setFocus(); self.reload()

    def showEvent(self, e):
        super().showEvent(e); self.swipe.setFocus()

    def focusInEvent(self, e):
        super().focusInEvent(e); self.swipe.setFocus()

    def mousePressEvent(self, e):
        super().mousePressEvent(e); self.swipe.setFocus()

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
        from . import cf_widgets as _cfw
        self._cf = _cfw.inputs("custody"); _cfw.add_to_bar(f, self._cf)
        f.addWidget(theme.btn("➕ تسليم عهدة", "primary", self.add)); v.addLayout(f)
        b2 = QHBoxLayout(); b2.addWidget(theme.btn("↩ استرداد العهدة المحددة", "", self.ret)); b2.addStretch()
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "عهد_IT"))); v.addLayout(b2)
        self.t = cw.table(["كود الموظف", "اسم الموظف", "الصنف", "السيريال", "عدد", "تاريخ التسليم", "الحالة"],
                          (115, 200, 150, 120, 55, 110, 90), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def add(self):
        if not self.pick_id:
            theme.info(self, "اختار موظف الأول."); return
        if not self.item.text().strip():
            theme.info(self, "اكتب الصنف."); return
        hr.save_custody(self.pick_id, self.item.text().strip(), self.serial.text().strip(), self.qty.value())
        from . import cf_widgets as _cfw
        from ..models import ITCustody as _ITC
        with db.session() as _s:
            _o = _s.query(_ITC).filter_by(employee_id=self.pick_id).order_by(_ITC.id.desc()).first()
            if _o: _o.extra = _cfw.dump(self._cf); _s.commit()
        for _w in self._cf.values(): _w.clear()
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
        from . import cf_widgets as _cfw
        from ..models import ITCustody as _ITC
        _cfw.fill_grid(self.t, "custody", _ITC, [r.get("id") for r in self.rows], 7)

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
        from . import cf_widgets as _cfw
        self._cf = _cfw.inputs("clinic"); _cfw.add_to_form(f, self._cf)
        v.addLayout(f)
        b = QHBoxLayout(); b.addWidget(theme.btn("💾 تسجيل زيارة", "primary", self.add)); b.addStretch()
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "العيادة"))); v.addLayout(b)
        self.t = cw.table(["كود الموظف", "اسم الموظف", "التاريخ", "الشكوى", "التشخيص", "العلاج", "راحة"],
                          (115, 200, 100, 175, 155, 155, 55), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def add(self):
        if not self.pick_id:
            theme.info(self, "اختار موظف الأول."); return
        if not self.complaint.text().strip():
            theme.info(self, "اكتب الشكوى."); return
        hr.save_clinic(self.pick_id, self.complaint.text().strip(), self.diag.text().strip(),
                       self.treat.text().strip(), self.rest.value(), user=getattr(self.user, "username", ""))
        from . import cf_widgets as _cfw
        from ..models import ClinicVisit as _CV
        with db.session() as _s:
            _o = _s.query(_CV).filter_by(employee_id=self.pick_id).order_by(_CV.id.desc()).first()
            if _o: _o.extra = _cfw.dump(self._cf); _s.commit()
        for _w in self._cf.values(): _w.clear()
        self.complaint.clear(); self.diag.clear(); self.treat.clear(); self.rest.setValue(0); self.reload()

    def reload(self):
        self.rows = hr.clinic_list()
        self.t.setRowCount(0)
        for r in self.rows:
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([r["code"], r["name"], r["date"].strftime("%Y-%m-%d") if r["date"] else "",
                                     r["complaint"], r["diagnosis"], r["treatment"], r["rest"]]):
                self.t.setItem(i, c, _cell(val))
        from . import cf_widgets as _cfw
        from ..models import ClinicVisit as _CV
        _cfw.fill_grid(self.t, "clinic", _CV, [r.get("id") for r in self.rows], 7)

    def refresh(self): self.reload()


# ====================================================================== الاستحقاقات (سرّي)
class EntitlementsPage(QWidget):
    TITLE = "الاستحقاقات"

    def __init__(self, user):
        super().__init__(); self.user = user
        self.is_admin = bool(getattr(user, "is_admin", False))
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("الاستحقاقات (سرّي)", "إجمالي مرتبات واستحقاقات العاملين — الإجمالي = الشامل + الأداء + الأرباح + التميز + التقييم",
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
        # الحقول الإضافية اللي عرّفها المستخدم للمؤثر
        from .. import custom_fields as _cf
        self._cf = {}
        _defs = _cf.get_defs("effect")
        if _defs:
            cf_bar = QHBoxLayout()
            for _lbl in _defs:
                _w = QLineEdit(); _w.setPlaceholderText(_lbl); self._cf[_lbl] = _w
                cf_bar.addWidget(QLabel(_lbl + ":")); cf_bar.addWidget(_w)
            cf_bar.addStretch(); v.addLayout(cf_bar)
        v.addWidget(theme.hint("بيسجّل المؤثر لكل يوم في الفترة المحددة. يظهر فورًا في مؤثرات الموظف والإحصائيات."))
        v.addStretch()

    def apply(self):
        if not self.emp_id:
            theme.info(self, "اختار موظف الأول."); return
        d1 = self.d1.date().toPython(); d2 = self.d2.date().toPython()
        if d2 < d1:
            d1, d2 = d2, d1
        from .. import custom_fields as _cf
        _extra = _cf.dump({_lbl: _w.text().strip() for _lbl, _w in self._cf.items()}) if self._cf else ""
        n = 0; d = d1
        while d <= d2:
            hr.set_effect(self.emp_id, d, self.eff.currentText(), shift=self.shift.currentText(), user=getattr(self.user, "username", ""), extra=_extra)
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
        f.addWidget(self.out)
        from . import cf_widgets as _cfw
        self._cf = _cfw.inputs("exit"); _cfw.add_to_bar(f, self._cf)
        f.addWidget(theme.btn("➕ تسجيل خروج", "primary", self.add)); v.addLayout(f)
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
        from . import cf_widgets as _cfw
        from ..models import EmployeeExit as _EEx
        with db.session() as _s:
            _o = _s.query(_EEx).filter_by(employee_id=self.emp_id).order_by(_EEx.id.desc()).first()
            if _o: _o.extra = _cfw.dump(self._cf); _s.commit()
        for _w in self._cf.values(): _w.clear()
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
        from . import cf_widgets as _cfw
        from ..models import EmployeeExit as _EEx
        _cfw.fill_grid(self.t, "exit", _EEx, [r.get("id") for r in self.rows], 8)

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
        v.addWidget(cw.banner("تسجيل انصراف وخروج الموظفين",
                              "حدّد الموظفين، طبّق وقت الانصراف عليهم دفعة واحدة، أو عيّن/ألغِ خروج لكل صف", color=COLOR))
        self.k = cw.Kpis(3); v.addWidget(self.k)
        b = QHBoxLayout()
        self.day = QDateEdit(QDate.currentDate()); self.day.setCalendarPopup(True); self.day.setDisplayFormat("yyyy-MM-dd")
        self.q = QLineEdit(); self.q.setPlaceholderText("كود أو اسم الموظف…"); self.q.returnPressed.connect(self.reload)
        b.addWidget(QLabel("التاريخ:")); b.addWidget(self.day); b.addWidget(self.q, 1)
        b.addWidget(theme.btn("🔄 تحديث", "primary", self.reload)); v.addLayout(b)
        b2 = QHBoxLayout()
        b2.addWidget(theme.btn("☑ تحديد الكل", "", self.select_all))
        self.out_time = QLineEdit(dt.datetime.now().strftime("%H:%M")); self.out_time.setMaximumWidth(90)
        b2.addWidget(QLabel("وقت الانصراف:")); b2.addWidget(self.out_time)
        b2.addWidget(theme.btn("⏱ تطبيق الوقت على المحدد", "primary", self.apply_time))
        b2.addWidget(theme.btn("✔ تعيين خروج للمحدد", "green", self.set_out))
        b2.addWidget(theme.btn("✖ إلغاء خروج المحدد", "", self.cancel_out))
        b2.addStretch()
        b2.addWidget(theme.btn("💾 حفظ جميع التعديلات", "green", self.save_all))
        b2.addWidget(theme.btn("🖨 طباعة", "", lambda: tt.print_view(self, self.t, "الانصراف والخروج")))
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "الحضور_والانصراف")))
        v.addLayout(b2)
        self.t = cw.table(["#", "كود الموظف", "اسم الموظف", "القسم", "الوردية", "وقت الدخول", "تسجيل الخروج", "وقت الخروج"],
                          (40, 115, 210, 140, 115, 105, 120, 105), multi=True)
        v.addWidget(self.t, 1); self.reload()

    def reload(self):
        day = self.day.date().toPython()
        rows = hr.attendance_today(day, self.q.text().strip())
        att = len(rows); out = sum(1 for r in rows if r["out_time"])
        self.k.set([("إجمالي الحضور", att, COLOR), ("تم تسجيل انصرافهم", out, theme.GREEN),
                    ("بانتظار الانصراف", att - out, "#D97706")])
        self.rows = rows; self.t.setRowCount(0); self.out_editors = {}
        for n, r in enumerate(rows, 1):
            i = self.t.rowCount(); self.t.insertRow(i)
            c1 = _cell(n); c1.setData(Qt.UserRole, r["id"]); self.t.setItem(i, 0, c1)
            self.t.setItem(i, 1, _cell(r["code"])); self.t.setItem(i, 2, _cell(r["name"]))
            self.t.setItem(i, 3, _cell(r["dept"])); self.t.setItem(i, 4, _cell(r["shift"]))
            self.t.setItem(i, 5, _cell(r["log_in"]))
            status = "✓ خرج" if r["out_time"] else "— لم يسجّل"
            self.t.setItem(i, 6, _cell(status))
            te = QLineEdit(r["out_time"] or ""); te.setAlignment(Qt.AlignCenter)
            self.t.setCellWidget(i, 7, te); self.out_editors[i] = (r["id"], te)

    def select_all(self):
        self.t.selectAll()

    def _sel_rows(self):
        return sorted({it.row() for it in self.t.selectedItems()})

    def apply_time(self):
        for i in self._sel_rows():
            if i in self.out_editors:
                self.out_editors[i][1].setText(self.out_time.text().strip())

    def set_out(self):
        for i in self._sel_rows():
            if i in self.out_editors and not self.out_editors[i][1].text().strip():
                self.out_editors[i][1].setText(self.out_time.text().strip())

    def cancel_out(self):
        for i in self._sel_rows():
            if i in self.out_editors:
                self.out_editors[i][1].setText("")

    def save_all(self):
        n = 0
        for i, (eff_id, te) in self.out_editors.items():
            hr.set_checkout(eff_id, te.text().strip()); n += 1
        theme.info(self, f"اتحفظ {n} صف.", "تم"); self.reload()

    def refresh(self): self.reload()


# ====================================================================== التقرير الشامل
class ComprehensiveReportPage(QWidget):
    TITLE = "تقرير متابعة حركات وحضور الموظفين الشامل"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("تقرير متابعة حركات وحضور الموظفين الشامل",
                              "تقرير تفصيلي لكافة حركات الموظفين اليومية: الحضور، التأخير، الغياب، المأموريات والأذونات، الإجازات والراحات", color=COLOR))
        b = QHBoxLayout()
        self.day = QDateEdit(QDate.currentDate()); self.day.setCalendarPopup(True); self.day.setDisplayFormat("yyyy-MM-dd")
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None)
        self.kind = cw.combo(["كل الحركات"] + [x for x in hr.EFFECTS if x != "لا تغيير"], first=None)
        self.mode = cw.combo(["بيان حركات تفصيلي", "إحصائيات مجمعة بالأقسام", "تقرير مكتب الأمن (حضور فقط)"], first=None)
        b.addWidget(QLabel("التاريخ:")); b.addWidget(self.day); b.addWidget(QLabel("المصنع:")); b.addWidget(self.fac)
        b.addWidget(QLabel("الحركة:")); b.addWidget(self.kind); b.addWidget(QLabel("النوع:")); b.addWidget(self.mode)
        b.addWidget(theme.btn("📋 عرض", "primary", self.reload))
        b.addStretch(); b.addWidget(theme.btn("🖨 طباعة التقرير الشامل", "", lambda: tt.print_view(self, self.t, "التقرير الشامل")))
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "التقرير_الشامل"))); v.addLayout(b)
        self.k = cw.Kpis(6); v.addWidget(self.k)
        self.t = cw.table(["الكود", "اسم الموظف", "المصنع", "القسم الفرعي", "الوردية", "نوع الحركة", "وقت الدخول", "وقت الانصراف", "مأموريات وأذونات", "التأخير"],
                          (70, 180, 90, 150, 110, 100, 90, 90, 130, 70), multi=False)
        self.t.setItemDelegate(BgCellDelegate(self.t))
        v.addWidget(self.t, 1); self.reload()

    def reload(self):
        day = self.day.date().toPython()
        fac = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        kind = "all" if self.kind.currentText() == "كل الحركات" else self.kind.currentText()
        mode = self.mode.currentText()
        if mode == "تقرير مكتب الأمن (حضور فقط)":
            kind = "حضور"
        d = hr.comprehensive(day, fac, kind)
        self.k.set([("إجمالي القوة", d["total"], COLOR), ("حضور فعلي", d["present"], theme.GREEN),
                    ("غياب", d["absent"], "#DC2626"), ("مأموريات/أذونات", d.get("missions", 0), "#2563EB"),
                    ("إجازات سنوي/مرضي", d.get("leaves", 0), "#D4A017"), ("راحات أسبوعية", d.get("rests", 0), "#64748B")])
        self.t.setRowCount(0)
        if mode == "إحصائيات مجمعة بالأقسام":
            self.t.setHorizontalHeaderLabels(["الإدارة / القسم", "إجمالي", "حضور", "غياب", "سنوي", "عارضة", "مرضى", "مأمورية", "راحة", "تأخير"])
            for g in d.get("grouped", []):
                i = self.t.rowCount(); self.t.insertRow(i)
                vals = [g["dept"], g["total"], g["c"].get("حضور", 0), g["c"].get("غياب", 0), g["c"].get("يوم سنوي", 0),
                        g["c"].get("عارضة", 0), g["c"].get("مرضى", 0), g["c"].get("مأمورية", 0), g["c"].get("راحة", 0), g["late"]]
                for c, val in enumerate(vals):
                    self.t.setItem(i, c, _cell(val))
        else:
            self.t.setHorizontalHeaderLabels(["الكود", "اسم الموظف", "المصنع", "القسم الفرعي", "الوردية", "نوع الحركة", "وقت الدخول", "وقت الانصراف", "مأموريات وأذونات", "التأخير"])
            for r in d["rows"]:
                i = self.t.rowCount(); self.t.insertRow(i)
                vals = [r["code"], r["name"], r["factory"], r["sub"], r["shift"], r["effect"], r["log_in"],
                        r.get("out_time", ""), r.get("mission", ""), r["late"] or ""]
                for c, val in enumerate(vals):
                    it = _cell(val)
                    if c == 5:
                        _paint_effect(it, r["effect"])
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
        bar = QHBoxLayout()
        bar.addWidget(theme.btn("👥 اختيار من موظفي الشركة", "primary", self.from_employees))
        bar.addWidget(theme.btn("⤓ استيراد من Excel", "", self.import_file))
        bar.addWidget(theme.btn("📄 نموذج فارغ", "", self.template))
        bar.addStretch()
        bar.addWidget(theme.btn("🖨 طباعة الأغلفة (A4) مع QR", "", self.print_covers))
        bar.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "مراسلات_البريد")))
        v.addLayout(bar)
        f = QHBoxLayout()
        self.to = QLineEdit(); self.to.setPlaceholderText("اسم المرسل إليه")
        self.gov = QComboBox(); self.gov.setEditable(True); self.gov.addItems([""] + hr.GOVERNORATES)
        self.govno = QLineEdit(); self.govno.setPlaceholderText("رقم المحافظة"); self.govno.setMaximumWidth(120)
        self.addr = QLineEdit(); self.addr.setPlaceholderText("العنوان")
        self.phone = QLineEdit(); self.phone.setPlaceholderText("رقم التليفون"); self.phone.setMaximumWidth(160)
        f.addWidget(self.to, 1); f.addWidget(self.gov); f.addWidget(self.govno); f.addWidget(self.addr, 1); f.addWidget(self.phone)
        from . import cf_widgets as _cfw
        self._cf = _cfw.inputs("letter"); _cfw.add_to_bar(f, self._cf)
        f.addWidget(theme.btn("➕ إضافة صف", "primary", self.add)); v.addLayout(f)
        self.t = cw.table(["#", "اسم المرسل إليه", "المحافظة", "رقم المحافظة", "العنوان", "رقم التليفون",
                           "QR الاسم", "QR كود المحافظة", "QR العنوان", "QR التليفون"],
                          (44, 180, 110, 95, 200, 120, 76, 96, 76, 76), multi=False)
        self.t.verticalHeader().setDefaultSectionSize(56)
        # الأعمدة الأربعة بتاعة الـ QR جنب بعض بعرض ثابت (التليفون مايبعدش) — العمود اللي يتمدد هو «العنوان»
        from PySide6.QtWidgets import QHeaderView
        hh = self.t.horizontalHeader(); hh.setStretchLastSection(False)
        hh.setSectionResizeMode(4, QHeaderView.Stretch)
        for col in (6, 7, 8, 9):
            hh.setSectionResizeMode(col, QHeaderView.Fixed)
        v.addWidget(theme.hint("تتولّد أكواد الـ QR الأربعة (الاسم • كود المحافظة • العنوان • التليفون) تلقائيًا وبشكل فوري محليًا (Offline 100%) لكل خطاب."))
        v.addWidget(self.t, 1); self.reload()

    def add(self):
        if not self.to.text().strip():
            theme.info(self, "اكتب اسم المرسل إليه."); return
        hr.save_letter(self.to.text().strip(), self.gov.currentText(), self.govno.text().strip(),
                       self.addr.text().strip(), self.phone.text().strip())
        from . import cf_widgets as _cfw
        from ..models import PostalLetter as _PL
        with db.session() as _s:
            _o = _s.query(_PL).order_by(_PL.id.desc()).first()
            if _o: _o.extra = _cfw.dump(self._cf); _s.commit()
        for _w in self._cf.values(): _w.clear()
        self.to.clear(); self.govno.clear(); self.addr.clear(); self.phone.clear(); self.reload()

    def from_employees(self):
        d = PickEmployeesDialog(self)
        if d.exec():
            for eid in d.chosen_ids:
                e = hr.get_employee(eid)
                hr.save_letter(e["name"], "", "", e["address"], e["phone"])
            self.reload()

    def import_file(self):
        p, _ = QFileDialog.getOpenFileName(self, "ملف المراسلات", "", "Excel (*.xlsx *.xlsm)")
        if p:
            try:
                n = hr.import_letters(p); self.reload(); theme.info(self, f"اتستورد {n} خطاب.", "تم")
            except Exception as e:
                theme.info(self, f"تعذّر الاستيراد: {e}", "خطأ")

    def template(self):
        p, _ = QFileDialog.getSaveFileName(self, "نموذج المراسلات", "نموذج_المراسلات.xlsx", "Excel (*.xlsx)")
        if p:
            tt.write_xlsx(p, "مراسلات", ["اسم المرسل إليه", "المحافظة", "رقم المحافظة", "العنوان", "رقم التليفون"],
                          [["أحمد محمد", "القاهرة", "1", "شارع التحرير", "01000000000"]])
            theme.info(self, "اتحفظ النموذج.", "تم")

    def print_covers(self):
        """طباعة أغلفة البريد A4 مع QR لكل بيان."""
        rows = hr.letters_list()
        if not rows:
            theme.info(self, "مفيش خطابات."); return
        cells = ""
        for r in rows:
            qr_name = _qr_data_uri(r["to"]); qr_addr = _qr_data_uri(r["address"]); qr_gov = _qr_data_uri(r["gov"]); qr_ph = _qr_data_uri(r["phone"])
            cells += (f"<div style='border:2px solid #7A1026;border-radius:8px;padding:14px;margin:8px;width:13cm;display:inline-block;vertical-align:top'>"
                      f"<div style='font-size:16pt;font-weight:bold'>{r['to']}</div>"
                      f"<div>المحافظة: {r['gov']} ({r['gov_no']})</div>"
                      f"<div>العنوان: {r['address']}</div>"
                      f"<div>ت: {r['phone']}</div>"
                      f"<div style='margin-top:8px'>"
                      f"<img src='{qr_name}' width='70'/> <img src='{qr_addr}' width='70'/> "
                      f"<img src='{qr_gov}' width='70'/> <img src='{qr_ph}' width='70'/></div></div>")
        html = f"<h3 style='text-align:center'>أغلفة خطابات البريد — سيراميكا فينيسيا</h3>{cells}"
        tt.print_html(self, "أغلفة البريد", html, landscape=False)

    def reload(self):
        rows = hr.letters_list()
        self.t.setRowCount(0)
        for n, r in enumerate(rows, 1):
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([n, r["to"], r["gov"], r["gov_no"], r["address"], r["phone"]]):
                self.t.setItem(i, c, _cell(val))
            # الأربع أعمدة QR: الاسم، كود المحافظة، العنوان، التليفون
            self.t.setCellWidget(i, 6, _qr_cell(r["to"]))
            self.t.setCellWidget(i, 7, _qr_cell(r["gov_no"] or r["gov"]))
            self.t.setCellWidget(i, 8, _qr_cell(r["address"]))
            self.t.setCellWidget(i, 9, _qr_cell(r["phone"]))

    def refresh(self): self.reload()


def _qr_data_uri(text):
    """توليد QR كـ data-uri للطباعة."""
    import io, base64
    try:
        import qrcode
        img = qrcode.make(str(text) or " ")
        buf = io.BytesIO(); img.save(buf, format="PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        return ""


def _qr_pixmap(text, size=46):
    """QR كـ QPixmap لعرضه داخل خلية الجدول (يتولّد محليًا offline)."""
    import io
    try:
        import qrcode
        img = qrcode.make(str(text) or " ")
        buf = io.BytesIO(); img.save(buf, format="PNG")
        pm = QPixmap(); pm.loadFromData(buf.getvalue(), "PNG")
        return pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    except Exception:
        return QPixmap()


def _qr_cell(text):
    """ويدجت خلية فيها QR مصغّر."""
    lab = QLabel(); lab.setAlignment(Qt.AlignCenter); lab.setStyleSheet("background:transparent")
    pm = _qr_pixmap(text)
    if not pm.isNull():
        lab.setPixmap(pm)
    else:
        lab.setText("—")
    return lab


class PickEmployeesDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent); self.setWindowTitle("اختيار موظفين"); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(520)
        self.chosen_ids = []
        v = QVBoxLayout(self); v.addWidget(theme.h2("اختيار من موظفي الشركة"))
        self.picker = EmployeePicker(on_pick=self._add); v.addWidget(self.picker)
        self.lst = QLabel("لا أحد بعد"); self.lst.setWordWrap(True); self.lst.setStyleSheet("background:#F1F5F9;border-radius:6px;padding:8px")
        v.addWidget(self.lst)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("إضافة الكل", "primary", self.accept)); h.addWidget(theme.btn("إلغاء", "", self.reject))
        v.addLayout(h)

    def _add(self, eid):
        if eid not in self.chosen_ids:
            self.chosen_ids.append(eid)
        self.lst.setText("، ".join(hr.employee_brief(e)["name"] for e in self.chosen_ids))


def _effect_desc(e):
    D = {"حضور": "حضور عادي في الوردية", "غياب": "غياب بدون إذن", "راحة": "راحة أسبوعية",
         "يوم سنوي": "إجازة سنوية كاملة (تُخصم من الرصيد السنوي)", "نصف يوم سنوي": "نصف يوم سنوي (نصف من الرصيد السنوي)",
         "عارضة": "إجازة عارضة (تُخصم من الرصيد العارض)", "مرضى": "إجازة مرضية", "إصابة": "إصابة عمل",
         "بدون أجر": "إجازة بدون أجر", "نصف يوم بدون أجر": "نصف يوم بدون أجر", "يوم مجموعة الأجر": "يوم ضمن مجموعة الأجر",
         "عيادة": "زيارة عيادة", "بدل راحة": "بدل راحة أسبوعية", "بدل إصابي": "بدل إصابة",
         "مأمورية": "مأمورية عمل خارجية (لا تأخير)", "غير مكلف": "غير مكلّف بوردية", "لا تغيير": "بدون تغيير على الحركة الحالية"}
    return D.get(e, "")


# ====================================================================== مستندات الموظف (PDF)
DOC_TYPES = ["شهادة الميلاد", "المؤهل / شهادة التخرج", "الموقف من التجنيد", "الكشف الطبي",
             "صورة البطاقة", "عقد العمل", "شهادة خبرة", "أخرى"]


def docs_dir():
    d = os.path.join(db.app_dir(), "emp_docs")
    os.makedirs(d, exist_ok=True)
    return d


class DocumentsDialog(QDialog):
    """مستندات الموظف — رفع PDF (ميلاد، تخرج، جيش، كشف طبي…) وعرضها."""
    def __init__(self, parent=None, emp_id=None):
        super().__init__(parent); self.emp_id = emp_id
        e = hr.employee_brief(emp_id)
        self.setWindowTitle(f"مستندات: {e['name']}"); self.setLayoutDirection(Qt.RightToLeft); self.setMinimumWidth(620)
        v = QVBoxLayout(self)
        v.addWidget(theme.h2(f"مستندات الموظف — {e['code']} / {e['name']}"))
        v.addWidget(theme.hint("ارفع ملفات الموظف PDF (شهادة ميلاد، تخرج، موقف تجنيد، كشف طبي…). بتتخزن على البرنامج."))
        f = QHBoxLayout()
        self.dtype = cw.combo(DOC_TYPES, first=None)
        f.addWidget(QLabel("نوع المستند:")); f.addWidget(self.dtype)
        f.addWidget(theme.btn("⤓ رفع PDF", "primary", self.upload)); f.addStretch()
        v.addLayout(f)
        self.t = cw.table(["نوع المستند", "الملف", "تاريخ الرفع"], (180, 260, 140), multi=False)
        v.addWidget(self.t, 1)
        hb = QHBoxLayout()
        hb.addWidget(theme.btn("👁 فتح", "", self.open_doc)); hb.addWidget(theme.btn("🗑 حذف", "", self.delete_doc))
        hb.addStretch(); hb.addWidget(theme.btn("إغلاق", "", self.accept))
        v.addLayout(hb); self.reload()

    def reload(self):
        self.docs = hr.employee_docs(self.emp_id)
        self.t.setRowCount(0)
        for d in self.docs:
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([d["type"], os.path.basename(d["path"]), d["at"].strftime("%Y-%m-%d") if d["at"] else ""]):
                self.t.setItem(i, c, _cell(val))

    def upload(self):
        p, _ = QFileDialog.getOpenFileName(self, "ملف المستند (PDF)", "", "PDF (*.pdf);;صور (*.png *.jpg)")
        if not p:
            return
        e = hr.employee_brief(self.emp_id)
        ext = os.path.splitext(p)[1].lower() or ".pdf"
        safe = self.dtype.currentText().replace(" ", "_").replace("/", "-")
        dst = os.path.join(docs_dir(), f"{e['code']}_{safe}{ext}")
        try:
            shutil.copyfile(p, dst)
            hr.add_document(self.emp_id, self.dtype.currentText(), dst)
            self.reload()
        except Exception as ex:
            theme.info(self, f"تعذّر الرفع: {ex}", "خطأ")

    def _sel(self):
        r = self.t.currentRow()
        return self.docs[r] if 0 <= r < len(self.docs) else None

    def open_doc(self):
        d = self._sel()
        if d and os.path.exists(d["path"]):
            from PySide6.QtGui import QDesktopServices
            from PySide6.QtCore import QUrl
            QDesktopServices.openUrl(QUrl.fromLocalFile(d["path"]))

    def delete_doc(self):
        d = self._sel()
        if d and theme.ask(self, "حذف المستند ده؟"):
            hr.delete_document(d["id"]); self.reload()


# ====================================================================== حركة الموظفين والغياب
class MovementAbsencePage(QWidget):
    TITLE = "تغيير حركة الموظفين والغياب"

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("تغيير حركة الموظفين (غياب ← حضور / راحة / غير مكلف)",
                              "تحديد الموظفين الغايبين وتغيير حركتهم، أو تحريك جماعي بالنطاق (مصنع/قسم) ليوم إجازة", color=COLOR))
        tabs = QTabWidget(); v.addWidget(tabs, 1)
        w0 = QWidget(); v = QVBoxLayout(w0)
        b = QHBoxLayout()
        self.d1 = QDateEdit(QDate.currentDate()); self.d1.setCalendarPopup(True); self.d1.setDisplayFormat("yyyy-MM-dd")
        self.d2 = QDateEdit(QDate.currentDate()); self.d2.setCalendarPopup(True); self.d2.setDisplayFormat("yyyy-MM-dd")
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None)
        b.addWidget(QLabel("من:")); b.addWidget(self.d1); b.addWidget(QLabel("إلى:")); b.addWidget(self.d2)
        b.addWidget(QLabel("المصنع:")); b.addWidget(self.fac); b.addWidget(theme.btn("🔎 بحث الغياب", "primary", self.reload)); v.addLayout(b)
        b2 = QHBoxLayout()
        b2.addWidget(theme.btn("☑ تحديد الكل", "", lambda: self.t.selectAll()))
        self.new_move = cw.combo(["حضور", "راحة", "غير مكلف"], first=None)
        b2.addWidget(QLabel("غيّر إلى:")); b2.addWidget(self.new_move)
        b2.addWidget(theme.btn("✔ تطبيق التغيير على المحدد", "green", self.apply)); b2.addStretch()
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "حركة_وغياب"))); v.addLayout(b2)
        self.k = cw.Kpis(1); v.addWidget(self.k)
        self.t = cw.table(["#", "كود الموظف", "اسم الموظف", "القسم", "التاريخ", "الحركة الحالية"],
                          (40, 115, 220, 160, 110, 120), multi=True)
        v.addWidget(self.t, 1)
        tabs.addTab(w0, "تغيير حركة الغائبين")

        # ---- تبويب: تحريك جماعي بالنطاق (يوم إجازة)
        wb = QWidget(); vb = QVBoxLayout(wb)
        vb.addWidget(theme.hint("مثال: يوم إجازة رسمي — اللي حضر وضرب كارت يفضل «حضور»، والباقي تحطّه «غير مكلف» دفعة واحدة للمصنع كله. فعّل «اللي ملهمش حركة بس» عشان متلمسش اللي حضروا."))
        gf = QFormLayout()
        self.by_day = QDateEdit(QDate.currentDate()); self.by_day.setCalendarPopup(True); self.by_day.setDisplayFormat("yyyy-MM-dd")
        self.by_scope = cw.combo([], first=None)
        self.by_scope.addItem("كل الموظفين", "all"); self.by_scope.addItem("مصنع", "factory")
        self.by_scope.addItem("قسم", "dept"); self.by_scope.addItem("قسم فرعي", "sub")
        self.by_scope.addItem("كود موظف", "code"); self.by_scope.addItem("موظف (بالاسم)", "employee")
        self.by_scope.currentIndexChanged.connect(self._scope_changed)
        self.by_fac = cw.combo(hr.factories(), first=None)
        self.by_dept = QComboBox(); self.by_dept.setEditable(True); self.by_dept.addItems([""] + hr.departments())
        self.by_sub = QLineEdit(); self.by_sub.setPlaceholderText("اسم القسم الفرعي")
        self.by_code = QLineEdit(); self.by_code.setPlaceholderText("كود الموظف")
        self._by_emp_id = None
        self.by_pick = EmployeePicker(on_pick=lambda e: setattr(self, "_by_emp_id", e), placeholder="ابحث بالاسم وأضف موظف…")
        self.by_move = cw.combo(["غير مكلف", "راحة", "حضور", "غياب", "مأمورية"], first=None)
        self.by_onlyempty = QCheckBox("طبّق على اللي ملهمش حركة في اليوم ده بس (موصى به)"); self.by_onlyempty.setChecked(True)
        gf.addRow("اليوم", self.by_day); gf.addRow("النطاق", self.by_scope)
        self.scope_row = QHBoxLayout(); self.scope_row.addWidget(self.by_fac); self.scope_row.addWidget(self.by_dept)
        self.scope_row.addWidget(self.by_sub); self.scope_row.addWidget(self.by_code)
        gf.addRow("تحديد النطاق", self._wrap(self.scope_row))
        gf.addRow("", self.by_pick)
        gf.addRow("الحركة", self.by_move); gf.addRow("", self.by_onlyempty)
        vb.addLayout(gf)
        bb = QHBoxLayout(); bb.addWidget(theme.btn("👁 معاينة المتأثرين", "primary", self.preview_bulk)); bb.addStretch(); vb.addLayout(bb)
        self.by_info = QLabel(""); self.by_info.setStyleSheet("font-weight:bold;color:#0E7490"); vb.addWidget(self.by_info)
        self.bt = cw.table(["#", "كود الموظف", "اسم الموظف", "القسم", "المصنع", "الحركة الحالية"],
                           (44, 115, 220, 160, 110, 130), multi=False)
        vb.addWidget(self.bt, 1)
        ab = QHBoxLayout()
        self.by_apply = theme.btn("✔ تطبيق الحركة الجماعية الآن", "green", self.apply_bulk); self.by_apply.setEnabled(False)
        ab.addWidget(self.by_apply); ab.addStretch()
        ab.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.bt, "تحريك_جماعي"))); vb.addLayout(ab)
        tabs.addTab(wb, "تحريك جماعي بالنطاق")
        self._scope_changed(); self.reload()

    def _wrap(self, layout):
        w = QWidget(); w.setLayout(layout); return w

    def _scope_changed(self):
        sc = self.by_scope.currentData()
        self.by_fac.setVisible(sc == "factory"); self.by_dept.setVisible(sc == "dept")
        self.by_sub.setVisible(sc == "sub"); self.by_code.setVisible(sc == "code")
        self.by_pick.setVisible(sc == "employee")

    def _scope_value(self):
        sc = self.by_scope.currentData()
        return sc, {"factory": self.by_fac.currentText(), "dept": self.by_dept.currentText(),
                    "sub": self.by_sub.text().strip(), "code": self.by_code.text().strip(),
                    "employee": str(self._by_emp_id or "")}.get(sc, "")

    def preview_bulk(self):
        sc, val = self._scope_value()
        self._pending = (self.by_day.date().toPython(), sc, val, self.by_onlyempty.isChecked())
        rows = hr.preview_bulk_effect(self._pending[0], sc, val, self._pending[3])
        self.by_info.setText(f"عدد اللي هتتطبّق عليهم «{self.by_move.currentText()}»: {len(rows):,} موظف")
        cw.fill(self.bt, [dict(p=n, **r) for n, r in enumerate(rows, 1)],
                [("p", ""), ("code", ""), ("name", "r"), ("dept", ""), ("factory", ""), ("current", "")])
        self.by_apply.setEnabled(bool(rows))

    def apply_bulk(self):
        if not getattr(self, "_pending", None):
            return
        day, sc, val, oe = self._pending
        eff = self.by_move.currentText()
        if not theme.ask(self, f"تطبيق «{eff}» على {self.bt.rowCount()} موظف في يوم {day}؟"):
            return
        n = hr.bulk_set_effect(day, eff, sc, val, oe, user=getattr(self.user, "username", ""))
        self.by_info.setText(f"✔ اتطبّقت «{eff}» على {n} موظف (اتسجّل في سجل التدقيق).")
        self.bt.setRowCount(0); self.by_apply.setEnabled(False); self._pending = None

    def reload(self):
        d1 = self.d1.date().toPython(); d2 = self.d2.date().toPython()
        fac = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        self.rows = hr.absence_list(d1, d2, fac)
        self.k.set([("عدد أيام الغياب", len(self.rows), "#DC2626")])
        self.t.setRowCount(0)
        for n, r in enumerate(self.rows, 1):
            i = self.t.rowCount(); self.t.insertRow(i)
            c0 = _cell(n); c0.setData(Qt.UserRole, (r["emp_id"], r["date"])); self.t.setItem(i, 0, c0)
            for c, val in enumerate([r["code"], r["name"], r["dept"], r["date"].strftime("%Y-%m-%d"), r["effect"]], start=1):
                self.t.setItem(i, c, _cell(val))

    def apply(self):
        sel = sorted({it.row() for it in self.t.selectedItems()})
        if not sel:
            theme.info(self, "اختار موظف واحد على الأقل."); return
        n = 0
        for i in sel:
            eid, day = self.t.item(i, 0).data(Qt.UserRole)
            hr.set_effect(eid, day, self.new_move.currentText(), user=getattr(self.user, "username", "")); n += 1
        theme.info(self, f"اتغيّرت حركة {n} سجل إلى «{self.new_move.currentText()}».", "تم"); self.reload()

    def refresh(self): self.reload()


# ====================================================================== الحضور اللحظي (من بالداخل الآن)
class AlertsPage(QWidget):
    TITLE = "لوحة التنبيهات"
    SUB = "كل اللي محتاج متابعة في مكان واحد: قرب سن المعاش، بيانات ناقصة، عقود قربت تنتهي، كروت ناقصة، غياب كتير."

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("لوحة تنبيهات الشؤون الإدارية", self.SUB, color=COLOR))
        bar = QHBoxLayout()
        bar.addWidget(QLabel("المصنع:"))
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None); self.fac.currentIndexChanged.connect(self.reload)
        bar.addWidget(self.fac)
        bar.addWidget(theme.btn("🔄 تحديث", "primary", self.reload)); bar.addStretch()
        v.addLayout(bar)
        self.k = cw.Kpis(5); v.addWidget(self.k)
        self.tabs = QTabWidget(); v.addWidget(self.tabs, 1)
        # تبويب لكل نوع تنبيه
        self.t_pension = self._tab("قرب سن المعاش", ["كود", "الاسم", "القسم", "المصنع", "السن الحالي", "سن المعاش", "تاريخ المعاش", "الحالة"],
                                   (85, 300, 150, 100, 85, 85, 110, 110), "معاش")
        self.t_missing = self._tab("بيانات ناقصة", ["كود", "الاسم", "القسم", "المصنع", "الناقص"],
                                   (85, 300, 180, 120, 200), "بيانات_ناقصة")
        self.t_contract = self._tab("عقود قربت تنتهي", ["كود", "الاسم", "القسم", "المصنع", "تاريخ الانتهاء", "باقي (يوم)", "الحالة"],
                                    (85, 300, 150, 110, 120, 95, 100), "عقود")
        self.t_cards = self._tab("كروت ناقصة", ["كود", "الاسم", "القسم", "المصنع"], (85, 320, 200, 140), "كروت_ناقصة")
        self.t_absence = self._tab("غياب أكثر من 5 أيام", ["كود", "الاسم", "القسم", "المصنع", "الموبايل", "أيام الغياب"],
                                   (85, 300, 150, 110, 120, 95), "غياب")
        self.reload()

    def _tab(self, title, headers, widths, export_name):
        w = QWidget(); lv = QVBoxLayout(w)
        t = cw.table(headers, widths, multi=False); t.setItemDelegate(BgCellDelegate(t)); t.setAlternatingRowColors(False)
        lv.addWidget(t, 1)
        b = QHBoxLayout(); b.addStretch()
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, t, export_name)))
        b.addWidget(theme.btn("طباعة", "", lambda: tt.print_view(self, t, title))); lv.addLayout(b)
        self.tabs.addTab(w, title)
        return t

    def reload(self):
        fac = None if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        al = hr.hr_alerts(fac)
        c = al["counts"]
        self.k.set([("قرب المعاش", c["pension"], "#B45309"), ("بيانات ناقصة", c["missing_data"], "#DC2626"),
                    ("عقود قربت تنتهي", c["contracts"], "#CA8A04"), ("كروت ناقصة", c["missing_cards"], "#7C3AED"),
                    ("غياب >5", c["absence"], "#B91C1C")])
        # عدّل عنوان كل تبويب بالعدد
        titles = [("قرب سن المعاش", c["pension"]), ("بيانات ناقصة", c["missing_data"]),
                  ("عقود قربت تنتهي", c["contracts"]), ("كروت ناقصة", c["missing_cards"]), ("غياب أكثر من 5 أيام", c["absence"])]
        for i, (ttl, n) in enumerate(titles):
            self.tabs.setTabText(i, f"{ttl}  ({n})")
        self._fill(self.t_pension, [[r["code"], r["name"], r["dept"], r["factory"], r["age"], r.get("pension_age", ""),
                                     r["retire_on"], "⚠ تعدّى المعاش" if r.get("overdue") else "قرب"] for r in al["pension"]],
                   red=lambda r: r[7].startswith("⚠"))
        self._fill(self.t_missing, [[r["code"], r["name"], r["dept"], r["factory"], r["gaps"]] for r in al["missing_data"]], red=lambda r: True)
        self._fill(self.t_contract, [[r["code"], r["name"], r["dept"], r["factory"], r["end"], r["days_left"],
                                      "⚠ انتهى" if r.get("expired") else "قرب"] for r in al["contracts"]],
                   red=lambda r: r[6].startswith("⚠"))
        self._fill(self.t_cards, [[r["code"], r["name"], r["dept"], r["factory"]] for r in al["missing_cards"]])
        self._fill(self.t_absence, [[r["code"], r["name"], r["dept"], r["factory"], r["mobile"], r["absences"]] for r in al["absence"]],
                   red=lambda r: True)

    def _fill(self, t, rows, red=None):
        t.setRowCount(0)
        for r in rows:
            i = t.rowCount(); t.insertRow(i)
            hot = red(r) if red else False
            for ci, val in enumerate(r):
                it = _cell(str(val))
                if hot:
                    it.setForeground(QColor("#B91C1C")); it.setBackground(QColor("#FEE2E2"))
                t.setItem(i, ci, it)

    def refresh(self):
        self.reload()


class WarningDialog(QDialog):
    """إصدار إنذار جديد لموظف."""
    def __init__(self, parent, user, emp_id=None, reason="", kind=None):
        super().__init__(parent); self.user = user; self.emp_id = emp_id
        self.setWindowTitle("➕ إصدار إنذار"); self.resize(560, 420); self.setLayoutDirection(Qt.RightToLeft)
        v = QVBoxLayout(self); v.addWidget(theme.h2("إصدار إنذار / جزاء"))
        self.picker = EmployeePicker(on_pick=self._pick, placeholder="كود أو اسم الموظف…")
        v.addWidget(self.picker)
        self.who = QLabel("لم يتم اختيار موظف"); self.who.setStyleSheet("background:#F1F5F9;border-radius:6px;padding:8px;font-weight:bold")
        v.addWidget(self.who)
        f = QFormLayout()
        self.kind = cw.combo(hr.WARNING_KINDS, first=None); f.addRow("درجة الإنذار", self.kind)
        self.date = QDateEdit(QDate.currentDate()); self.date.setCalendarPopup(True); self.date.setDisplayFormat("yyyy-MM-dd")
        f.addRow("التاريخ", self.date)
        self.reason = QTextEdit(); self.reason.setPlaceholderText("سبب الإنذار (مثلاً: غياب 7 أيام بدون إذن خلال الدورة)")
        self.reason.setMaximumHeight(90); self.reason.setText(reason); f.addRow("السبب", self.reason)
        self.penalty = QLineEdit(); self.penalty.setPlaceholderText("اختياري: خصم يوم / خصم 3 أيام…"); f.addRow("الجزاء (اختياري)", self.penalty)
        from . import cf_widgets as _cfw
        self._cf = _cfw.inputs("warning"); _cfw.add_to_form(f, self._cf)
        v.addLayout(f)
        self.err = QLabel(""); self.err.setStyleSheet("color:#DC2626"); v.addWidget(self.err)
        b = QHBoxLayout()
        b.addWidget(theme.btn("🖨 حفظ وطباعة الخطاب", "primary", lambda: self.save(do_print=True)))
        b.addWidget(theme.btn("💾 حفظ فقط", "green", lambda: self.save(do_print=False)))
        b.addStretch(); b.addWidget(theme.btn("إلغاء", "", self.reject)); v.addLayout(b)
        if emp_id:
            self._pick(emp_id)
        if kind:
            self.kind.setCurrentText(kind)

    def _pick(self, eid):
        self.emp_id = eid
        b = hr.employee_brief(eid)
        self.who.setText(f"{b['name']}  —  كود {b['code']}")
        self.kind.setCurrentText(hr.next_warning_kind(eid))

    def save(self, do_print=False):
        if not self.emp_id:
            self.err.setText("اختار موظف الأول."); return
        reason = self.reason.toPlainText().strip()
        if not reason:
            self.err.setText("اكتب سبب الإنذار."); return
        kind = self.kind.currentText(); date = self.date.date().toPython(); pen = self.penalty.text().strip()
        hr.save_warning(self.emp_id, kind, reason, date, pen, getattr(self.user, "username", ""))
        from . import cf_widgets as _cfw
        from ..models import Warning as _Wrn
        with db.session() as _s:
            _wo = _s.query(_Wrn).filter_by(employee_id=self.emp_id).order_by(_Wrn.id.desc()).first()
            if _wo: _wo.extra = _cfw.dump(self._cf); _s.commit()
        if do_print:
            tt.print_html(self, "خطاب إنذار", hr.warning_letter_html(self.emp_id, kind, reason, date, pen), landscape=False)
        self.accept()


def _badge_html(emp):
    """كارت تعريف موظف للطباعة — بيانات + QR بكود الموظف."""
    import html as _h
    qr = _qr_data_uri(emp.get("card_code") or emp["code"])
    company = ""
    try:
        from .. import services as _sv
        company = _sv.get_setting("company_name_ar") or ""
    except Exception:
        pass
    img = f'<img src="{qr}" width="130" height="130">' if qr else ""
    return f"""<div style="width:330px;border:2px solid #0E7490;border-radius:14px;padding:14px;font-family:'Segoe UI',Tahoma">
<div style="text-align:center;color:#0E7490;font-weight:bold;font-size:13pt;border-bottom:2px solid #0E7490;padding-bottom:6px">{_h.escape(company)}</div>
<table width="100%" style="margin-top:8px"><tr>
<td style="font-size:11pt;line-height:2">
<b style="font-size:13pt;color:#0F172A">{_h.escape(emp['name'])}</b><br>
الكود: <b>{_h.escape(emp['code'])}</b><br>
القسم: {_h.escape(emp.get('dept') or '')}<br>
الوظيفة: {_h.escape(emp.get('job') or '')}</td>
<td style="text-align:center;width:140px">{img}<br><span style="font-size:8pt;color:#777">امسح للتحقق</span></td>
</tr></table></div>"""


class SheetsBadgesPage(QWidget):
    TITLE = "كشوف وبطاقات"
    SUB = "كشف حضور يومي جاهز للتوقيع، وكارت تعريف الموظف بالـ QR — للطباعة."

    def __init__(self, user):
        super().__init__(); self.user = user; self.emp_id = None
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("كشوف وبطاقات الطباعة", self.SUB, color=COLOR))
        tabs = QTabWidget(); v.addWidget(tabs, 1)

        # تبويب 1: كشف حضور يومي للتوقيع
        w1 = QWidget(); l1 = QVBoxLayout(w1)
        f = QHBoxLayout()
        self.day = QDateEdit(QDate.currentDate()); self.day.setCalendarPopup(True); self.day.setDisplayFormat("yyyy-MM-dd")
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None)
        self.dept = QComboBox(); self.dept.setEditable(True); self.dept.addItems([""] + hr.departments())
        self.shift = cw.combo(["كل الورديات"] + list(hr.SHIFTS.keys()), first=None)
        f.addWidget(QLabel("اليوم:")); f.addWidget(self.day)
        f.addWidget(QLabel("المصنع:")); f.addWidget(self.fac)
        f.addWidget(QLabel("القسم:")); f.addWidget(self.dept)
        f.addWidget(QLabel("الوردية:")); f.addWidget(self.shift)
        f.addWidget(theme.btn("👁 عرض", "primary", self.load_sheet)); f.addStretch()
        f.addWidget(theme.btn("🖨 طباعة كشف التوقيع", "green", self.print_sheet)); f.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "كشف_الحضور"))); l1.addLayout(f)
        l1.addWidget(theme.hint("كشف بأسماء العاملين وخانات توقيع الحضور والانصراف — للتوقيع اليدوي أو الطوارئ لو الكارت وقع."))
        self.t = cw.table(["#", "كود الموظف", "اسم الموظف", "القسم", "الوردية", "توقيع الحضور", "توقيع الانصراف"],
                          (44, 110, 240, 180, 110, 150, 150), multi=False)
        l1.addWidget(self.t, 1)
        tabs.addTab(w1, "كشف حضور يومي للتوقيع")

        # تبويب 2: كارت موظف QR
        w2 = QWidget(); l2 = QVBoxLayout(w2)
        self.picker = EmployeePicker(on_pick=self._pick, placeholder="كود أو اسم الموظف لعرض كارته…"); l2.addWidget(self.picker)
        self.badge = QTextEdit(); self.badge.setReadOnly(True); self.badge.setMaximumHeight(230); self.badge.setStyleSheet("background:#F8FAFC")
        l2.addWidget(self.badge)
        bb = QHBoxLayout(); bb.addWidget(theme.btn("🖨 طباعة الكارت", "green", self.print_badge)); bb.addStretch(); l2.addLayout(bb)
        l2.addStretch()
        tabs.addTab(w2, "كارت موظف (QR)")
        self.load_sheet()

    # ---- كشف يومي
    def load_sheet(self):
        fac = None if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        sh = None if self.shift.currentText() == "كل الورديات" else self.shift.currentText()
        self.roster = hr.roster(fac, self.dept.currentText().strip() or None, sh)
        self.t.setRowCount(0)
        for n, r in enumerate(self.roster, 1):
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([n, r["code"], r["name"], r["dept"], r["shift"], "", ""]):
                self.t.setItem(i, c, _cell(str(val)))

    def print_sheet(self):
        if not self.roster:
            theme.info(self, "مفيش عاملين في النطاق ده."); return
        day = self.day.date().toString("yyyy-MM-dd")
        head = ["#", "كود", "اسم الموظف", "القسم", "الوردية", "توقيع الحضور", "توقيع الانصراف"]
        rows = [[n, r["code"], r["name"], r["dept"], r["shift"], "", ""] for n, r in enumerate(self.roster, 1)]
        sub = f"كشف حضور وتوقيع يوم {day}"
        tt.print_html(self, "كشف الحضور اليومي", tt.table_html("كشف الحضور اليومي للتوقيع", head, rows, sub), landscape=True)

    # ---- كارت QR
    def _pick(self, eid):
        self.emp_id = eid
        r = next((x for x in hr.roster() if x["id"] == eid), None) or hr.employee_brief(eid)
        self._emp = r
        self.badge.setHtml(_badge_html(r))

    def print_badge(self):
        if not self.emp_id:
            theme.info(self, "اختار موظف الأول."); return
        tt.print_html(self, "كارت موظف", f'<div style="text-align:center;padding:30px">{_badge_html(self._emp)}</div>', landscape=False)

    def refresh(self):
        self.load_sheet()


class CertificatesPage(QWidget):
    TITLE = "الشهادات والمستخرجات"
    SUB = "إصدار شهادة خبرة / إفادة تأمينية / بيان حالة — متملّاة تلقائيًا من بيانات الموظف، طباعة أو PDF أو Word، مع سجل بكل ما صدر."

    def __init__(self, user):
        super().__init__(); self.user = user; self.emp_id = None
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("الشهادات والمستخرجات", self.SUB, color=COLOR))
        box, bl = theme.card()
        self.picker = EmployeePicker(on_pick=self._pick, placeholder="كود أو اسم الموظف…"); bl.addWidget(self.picker)
        self.who = QLabel("لم يتم اختيار موظف"); self.who.setStyleSheet("background:#F1F5F9;border-radius:6px;padding:8px;font-weight:bold")
        bl.addWidget(self.who)
        f = QFormLayout()
        self.kind = cw.combo(hr.CERT_KINDS, first=None); f.addRow("نوع الشهادة", self.kind)
        self.to_whom = QLineEdit(); self.to_whom.setPlaceholderText("الجهة الموجّه إليها (اختياري) — مثلاً: البنك الأهلي / لمن يهمه الأمر")
        f.addRow("الجهة", self.to_whom)
        from . import cf_widgets as _cfw
        self._cf = _cfw.inputs("certificate"); _cfw.add_to_form(f, self._cf)
        bl.addLayout(f)
        ab = QHBoxLayout()
        ab.addWidget(theme.btn("🖨 طباعة / PDF", "primary", self.print_cert))
        ab.addWidget(theme.btn("⤓ تصدير Word", "", self.export_word))
        ab.addWidget(theme.btn("💾 حفظ في السجل", "green", self.save_log))
        ab.addStretch(); bl.addLayout(ab)
        v.addWidget(box)
        hd = QHBoxLayout(); hd.addWidget(theme.h2("سجل الشهادات الصادرة")); hd.addStretch()
        hd.addWidget(QLabel("النوع:"))
        self.fk = cw.combo(["الكل"] + hr.CERT_KINDS, first=None); self.fk.currentIndexChanged.connect(self.reload); hd.addWidget(self.fk)
        hd.addWidget(theme.btn("🗑 حذف", "danger", self.delete_sel))
        hd.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "سجل_الشهادات")))
        v.addLayout(hd)
        self.t = cw.table(["#", "كود", "اسم الموظف", "القسم", "نوع الشهادة", "الجهة", "التاريخ", "المستخدم"],
                          (44, 90, 200, 150, 150, 180, 100, 90), multi=False)
        v.addWidget(self.t, 1)
        self.reload()

    def _pick(self, eid):
        self.emp_id = eid
        b = hr.employee_brief(eid)
        self.who.setText(f"{b['name']}  —  كود {b['code']}")

    def _need(self):
        if not self.emp_id:
            theme.info(self, "اختار موظف الأول."); return False
        return True

    def print_cert(self):
        if not self._need():
            return
        html = hr.certificate_html(self.emp_id, self.kind.currentText(), self.to_whom.text().strip())
        tt.print_html(self, self.kind.currentText(), html, landscape=False)

    def export_word(self):
        if not self._need():
            return
        b = hr.employee_brief(self.emp_id); kind = self.kind.currentText()
        name = f"{kind}_{b['name']}.docx".replace(" ", "_")
        p, _flt = QFileDialog.getSaveFileName(self, "تصدير Word", name, "Word (*.docx)")
        if not p:
            return
        if not p.lower().endswith(".docx"):
            p += ".docx"
        try:
            hr.certificate_docx(p, self.emp_id, kind, self.to_whom.text().strip())
            theme.info(self, f"اتحفظت الشهادة Word في:\n{p}", "تم")
        except Exception as ex:
            theme.warn(self, f"تعذّر إنشاء ملف Word:\n{ex}")

    def save_log(self):
        if not self._need():
            return
        hr.save_certificate(self.emp_id, self.kind.currentText(), self.to_whom.text().strip(),
                            user=getattr(self.user, "username", ""))
        from . import cf_widgets as _cfw
        from ..models import Certificate as _Crt
        with db.session() as _s:
            _o = _s.query(_Crt).filter_by(employee_id=self.emp_id).order_by(_Crt.id.desc()).first()
            if _o: _o.extra = _cfw.dump(self._cf); _s.commit()
        theme.info(self, "اتسجّلت الشهادة في السجل.", "تم"); self.reload()

    def reload(self):
        kind = self.fk.currentText()
        self.rows = hr.certificates_list(kind=kind)
        self.t.setRowCount(0)
        for n, r in enumerate(self.rows, 1):
            i = self.t.rowCount(); self.t.insertRow(i)
            for c, val in enumerate([n, r["code"], r["name"], r["dept"], r["kind"], r["to_whom"], r["date"], r["by_user"]]):
                self.t.setItem(i, c, _cell(str(val)))
        from . import cf_widgets as _cfw
        from ..models import Certificate as _Crt
        _cfw.fill_grid(self.t, "certificate", _Crt, [r.get("id") for r in self.rows], 8)

    def delete_sel(self):
        i = self.t.currentRow()
        if not (0 <= i < len(self.rows)):
            theme.info(self, "اختار شهادة من السجل الأول."); return
        r = self.rows[i]
        if theme.ask(self, f"حذف «{r['kind']}» الخاصة بـ {r['name']} من السجل؟"):
            hr.delete_certificate(r["id"]); self.reload()

    def refresh(self):
        self.reload()


class WarningsPage(QWidget):
    TITLE = "سجل الإنذارات والجزاءات"
    SUB = "إصدار وتسجيل الإنذارات (لفت نظر/أول/ثانٍ/ثالث/نهائي)، وطباعة خطاب الإنذار الجاهز، ومتابعة سجل كل موظف."

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("سجل الإنذارات والجزاءات", self.SUB, color=COLOR))
        bar = QHBoxLayout()
        bar.addWidget(theme.btn("➕ إصدار إنذار", "primary", self.add))
        bar.addWidget(QLabel("الدرجة:"))
        self.fk = cw.combo(["الكل"] + hr.WARNING_KINDS, first=None); self.fk.currentIndexChanged.connect(self.reload); bar.addWidget(self.fk)
        bar.addWidget(QLabel("المصنع:"))
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None); self.fac.currentIndexChanged.connect(self.reload); bar.addWidget(self.fac)
        bar.addStretch()
        bar.addWidget(theme.btn("🖨 طباعة خطاب المحدّد", "", self.print_sel))
        bar.addWidget(theme.btn("🗑 حذف", "danger", self.delete_sel))
        bar.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "سجل_الإنذارات")))
        v.addLayout(bar)
        self.t = cw.table(["#", "كود", "اسم الموظف", "القسم", "المصنع", "الدرجة", "السبب", "التاريخ", "الجزاء", "المستخدم"],
                          (44, 90, 190, 140, 100, 100, 260, 100, 120, 90), multi=False)
        self.t.setItemDelegate(BgCellDelegate(self.t)); self.t.setAlternatingRowColors(False)
        v.addWidget(self.t, 1)
        self.reload()

    _KIND_BG = {"لفت نظر": "#FEF9C3", "إنذار أول": "#FEE2E2", "إنذار ثانٍ": "#FECACA",
                "إنذار ثالث": "#FCA5A5", "إنذار نهائي": "#F87171"}

    def reload(self):
        kind = self.fk.currentText()
        fac = None if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        self.rows = hr.warnings_list(kind=kind, factory=fac)
        self.t.setRowCount(0)
        for n, r in enumerate(self.rows, 1):
            i = self.t.rowCount(); self.t.insertRow(i)
            vals = [n, r["code"], r["name"], r["dept"], r["factory"], r["kind"], r["reason"], r["date"], r["penalty"], r["by_user"]]
            for c, val in enumerate(vals):
                it = _cell(str(val))
                if c == 5:
                    it.setForeground(QColor("#7A1026")); it.setBackground(QColor(self._KIND_BG.get(r["kind"], "#FEE2E2")))
                self.t.setItem(i, c, it)

    def add(self):
        d = WarningDialog(self, self.user)
        if d.exec():
            self.reload()

    def _sel(self):
        i = self.t.currentRow()
        return self.rows[i] if 0 <= i < len(self.rows) else None

    def print_sel(self):
        r = self._sel()
        if not r:
            theme.info(self, "اختار إنذار من القائمة الأول."); return
        tt.print_html(self, "خطاب إنذار", hr.warning_letter_html(r["emp_id"], r["kind"], r["reason"], None, r["penalty"]), landscape=False)

    def delete_sel(self):
        r = self._sel()
        if not r:
            theme.info(self, "اختار إنذار من القائمة الأول."); return
        if theme.ask(self, f"حذف «{r['kind']}» الخاص بـ {r['name']}؟"):
            hr.delete_warning(r["id"]); self.reload()

    def refresh(self):
        self.reload()


class ExportCarsPage(QWidget):
    TITLE = "سيارات التصدير بالدول (خروج)"
    SUB = "متابعة سيارات ومنصرف مبيعات التصدير بالدول — عدد السيارات الخارجة من بوابة الأمن وإجمالي الأمتار والكراتين لكل دولة."

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("مكتب الأمن والبوابة — سيارات التصدير بالدول", self.SUB, color="#DC2626"))
        bar = QHBoxLayout()
        bar.addWidget(QLabel("حركة اليوم:"))
        self.day = QDateEdit(QDate.currentDate()); self.day.setCalendarPopup(True); self.day.setDisplayFormat("yyyy-MM-dd")
        self.day.dateChanged.connect(self.reload); bar.addWidget(self.day)
        self.alldates = QCheckBox("كل التواريخ"); self.alldates.stateChanged.connect(self.reload); bar.addWidget(self.alldates)
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث بالسيارة / السائق / العميل / الدولة…"); self.q.textChanged.connect(self._fill)
        bar.addWidget(self.q, 1)
        bar.addWidget(theme.btn("🔎 بحث", "primary", self.reload))
        bar.addWidget(theme.btn("🖨 طباعة البيان A4", "", self.print_report))
        bar.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "سيارات_التصدير")))
        v.addLayout(bar)
        self.k = cw.Kpis(5); v.addWidget(self.k)
        self.t = cw.table(["الدولة", "عدد السيارات", "تصاريح خروج", "خرجت من البوابة", "داخل المصنع (انتظار)",
                           "إجمالي الأمتار (م²)", "إجمالي الكراتين"],
                          (180, 110, 110, 150, 160, 160, 140), multi=False)
        v.addWidget(self.t, 1)
        self.reload()

    def reload(self):
        d = None if self.alldates.isChecked() else self.day.date().toPython()
        self.data = sec.export_cars_by_country(d)
        self.k.set([("دول التصدير", self.data["n_countries"], "#0E7490"),
                    ("إجمالي السيارات", self.data["total_cars"], "#2563EB"),
                    ("خرجت من البوابة", self.data["total_out"], theme.GREEN),
                    ("داخل المصنع (انتظار)", self.data["total_in"], "#B45309"),
                    ("إجمالي الأمتار / الكراتين", f"{self.data['total_m']:,.0f} / {self.data['total_c']:,.0f}", "#DC2626")])
        self._fill()

    def _fill(self):
        term = self.q.text().strip()
        self.t.setRowCount(0)
        for c in self.data["countries"]:
            if term and term not in c["country"]:
                continue
            i = self.t.rowCount(); self.t.insertRow(i)
            vals = [c["country"], c["cars"], c["permits"], c["out"], c["inside"],
                    f"{c['meters']:,.2f}", f"{c['cartons']:,.0f}"]
            for ci, val in enumerate(vals):
                it = _cell(str(val))
                if ci == 0:
                    f = it.font(); f.setBold(True); it.setFont(f)
                if ci == 4 and c["inside"]:
                    it.setForeground(QColor("#B45309"))
                self.t.setItem(i, ci, it)

    def print_report(self):
        head = ["الدولة", "عدد السيارات", "تصاريح خروج", "خرجت", "داخل المصنع", "إجمالي الأمتار", "إجمالي الكراتين"]
        rows = [[c["country"], c["cars"], c["permits"], c["out"], c["inside"], f"{c['meters']:,.2f}", f"{c['cartons']:,.0f}"]
                for c in self.data["countries"]]
        d = "كل التواريخ" if self.alldates.isChecked() else self.day.date().toString("yyyy-MM-dd")
        tt.print_html(self, "سيارات التصدير بالدول", tt.table_html("سيارات التصدير بالدول (خروج)", head, rows, f"حركة {d}"), landscape=True)

    def refresh(self):
        self.reload()


class SecurityDispatchPage(QWidget):
    TITLE = "بيان منصرف مكتب أمن البوابة"
    SUB = "بيان كميات المنصرف الخارج من بوابة الأمن (شامل محلي + تصدير + دعاية) بالمقاس والسعة والدرجات — بالمتر والكرتونة."

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("بيان منصرف مكتب أمن البوابة", self.SUB, color="#DC2626"))
        bar = QHBoxLayout()
        bar.addWidget(QLabel("تاريخ البيان:"))
        self.day = QDateEdit(QDate.currentDate()); self.day.setCalendarPopup(True); self.day.setDisplayFormat("yyyy-MM-dd")
        bar.addWidget(self.day)
        bar.addWidget(QLabel("نوع المنصرف:"))
        self.kind = cw.combo(["الكل (شامل محلي + تصدير + دعاية)", "محلي", "تصدير", "دعاية"], first=None)
        bar.addWidget(self.kind)
        bar.addWidget(theme.btn("🔎 عرض المنصرف", "primary", self.reload)); bar.addStretch()
        bar.addWidget(theme.btn("🖨 طباعة البيان (A4)", "", self.print_report))
        bar.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "منصرف_البوابة")))
        v.addLayout(bar)
        self.k = cw.Kpis(4); v.addWidget(self.k)
        self.lbl = QLabel(""); self.lbl.setStyleSheet("font-weight:bold;color:#0F172A"); v.addWidget(self.lbl)
        self.t = cw.table(["المقاس", "السعة", "أول", "ثاني", "تجاري", "رابع", "الإجمالي"],
                          (150, 90, 130, 130, 130, 130, 150), multi=False)
        v.addWidget(self.t, 1)
        self.reload()

    def _kind(self):
        t = self.kind.currentText()
        return "الكل" if t.startswith("الكل") else t

    def reload(self):
        d = self.day.date().toPython()
        self.data = sec.gate_dispatch(d, self._kind())
        kp = self.data["kpis"]
        self.k.set([("إجمالي المنصرف العام (متر²)", f"{self.data['grand_m']:,.2f}", "#DC2626"),
                    ("منصرف محلي (متر² / إذن)", f"{kp['محلي']['m']:,.0f} / {kp['محلي']['n']}", "#2563EB"),
                    ("منصرف تصدير (متر² / إذن)", f"{kp['تصدير']['m']:,.0f} / {kp['تصدير']['n']}", "#059669"),
                    ("منصرف دعاية (متر² / إذن)", f"{kp['دعاية']['m']:,.0f} / {kp['دعاية']['n']}", "#B45309")])
        self.lbl.setText(f"عدد البنود: {self.data['n_items']} مقاس وسعة   —   إجمالي الكراتين: {self.data['grand_c']:,.0f} كرتونة")
        self.t.setRowCount(0)
        for r in self.data["rows"]:
            i = self.t.rowCount(); self.t.insertRow(i)
            vals = [r["size"], f"{r['cap']:g}", self._m(r["أول"]), self._m(r["ثاني"]),
                    self._m(r["تجاري"]), self._m(r["رابع"]), self._m(r["total"])]
            for c, val in enumerate(vals):
                it = _cell(val)
                if c == 6:
                    f = it.font(); f.setBold(True); it.setFont(f); it.setForeground(QColor("#0F172A"))
                self.t.setItem(i, c, it)
        # صف الإجماليات
        tt_ = self.data["totals"]
        i = self.t.rowCount(); self.t.insertRow(i)
        totals = ["الإجماليات", "", self._m(tt_["أول"]), self._m(tt_["ثاني"]), self._m(tt_["تجاري"]),
                  self._m(tt_["رابع"]), self._m(tt_["total"])]
        for c, val in enumerate(totals):
            it = _cell(val); it.setBackground(QColor("#1E293B")); it.setForeground(QColor("#FFFFFF"))
            f = it.font(); f.setBold(True); it.setFont(f); self.t.setItem(i, c, it)

    @staticmethod
    def _m(x):
        return f"{x:,.2f}" if x else ""

    def print_report(self):
        d = self.day.date().toString("yyyy-MM-dd")
        head = ["المقاس", "السعة", "أول", "ثاني", "تجاري", "رابع", "الإجمالي"]
        rows = [[r["size"], f"{r['cap']:g}", self._m(r["أول"]), self._m(r["ثاني"]), self._m(r["تجاري"]),
                 self._m(r["رابع"]), self._m(r["total"])] for r in self.data["rows"]]
        tt_ = self.data["totals"]
        rows.append(["الإجماليات (م²)", "", self._m(tt_["أول"]), self._m(tt_["ثاني"]), self._m(tt_["تجاري"]),
                     self._m(tt_["رابع"]), self._m(tt_["total"])])
        sub = f"بيان منصرف البوابة ({self.kind.currentText()}) — {d}"
        tt.print_html(self, "بيان منصرف البوابة", tt.table_html("بيان منصرف مكتب أمن البوابة", head, rows, sub), landscape=True)

    def refresh(self):
        self.reload()


class GateMachinePage(QWidget):
    TITLE = "ضبط ماكينة الحضور والانصراف"
    SUB = "التحكّم المركزي في مواعيد فتح وغلق نوافذ الحضور والانصراف للورديات لكافة البوابات. مفيش بصم بعد غلق النافذة. الصيغة 24 ساعة (HH:MM)."
    SHIFTS = [("الوردية الأولى", "الوردية الأولى (الصباحية)", "#2563EB"),
              ("الوردية الثانية", "الوردية الثانية (المسائية)", "#0E7490"),
              ("الوردية الثالثة", "الوردية الثالثة (الليلية)", "#4338CA")]

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("ضبط ماكينة الحضور والانصراف (بوابة الأمن)", self.SUB, color="#DC2626"))
        top, tl = theme.card()
        tl.addWidget(theme.h2("فترة استعلام الحركات والأرصدة (كافة ماكينات وبوابات الشركة)"))
        tl.addWidget(theme.hint("تحدّد بداية ونهاية الشهر المالي اللي يظهر للموظف حركاته وأرصدته عند تمرير الكارت على أي ماكينة."))
        qf = QHBoxLayout()
        self.q_from = QDateEdit(QDate.currentDate().addDays(-30)); self.q_from.setCalendarPopup(True); self.q_from.setDisplayFormat("yyyy-MM-dd")
        self.q_to = QDateEdit(QDate.currentDate()); self.q_to.setCalendarPopup(True); self.q_to.setDisplayFormat("yyyy-MM-dd")
        qf.addWidget(QLabel("تاريخ بداية فترة الاستعلام:")); qf.addWidget(self.q_from)
        qf.addWidget(QLabel("تاريخ نهاية فترة الاستعلام:")); qf.addWidget(self.q_to); qf.addStretch()
        tl.addLayout(qf); v.addWidget(top)
        g = QHBoxLayout(); g.setSpacing(12)
        cur = hr.gate_settings(); self.cards = {}
        for key, title, col in self.SHIFTS:
            rec = cur[key]
            box = QFrame(); box.setStyleSheet(f"QFrame{{background:white;border:1px solid #E2E8F0;border-top:4px solid {col};border-radius:12px}}")
            bl = QVBoxLayout(box); bl.setContentsMargins(14, 12, 14, 12); bl.setSpacing(8)
            t = QLabel(title); t.setStyleSheet(f"color:{col};font-weight:bold;font-size:13pt;background:transparent"); bl.addWidget(t)
            nm = QLabel(f"مسمى الوردية في النظام: <b>{key}</b>"); nm.setStyleSheet("background:transparent;color:#475569"); bl.addWidget(nm)
            grid = QGridLayout(); grid.setVerticalSpacing(6)
            grid.addWidget(QLabel("<b style='color:#1D4ED8'>⟐ نافذة الحضور (دخول):</b>"), 0, 0, 1, 2)
            grid.addWidget(QLabel("يفتح من"), 1, 0); eo = _time_edit(rec["entry_open"]); grid.addWidget(eo, 1, 1)
            grid.addWidget(QLabel("يقفل عند"), 2, 0); ec = _time_edit(rec["entry_close"]); grid.addWidget(ec, 2, 1)
            grid.addWidget(QLabel("<b style='color:#7C3AED'>⟐ نافذة الانصراف (خروج):</b>"), 3, 0, 1, 2)
            grid.addWidget(QLabel("يفتح من"), 4, 0); xo = _time_edit(rec["exit_open"]); grid.addWidget(xo, 4, 1)
            grid.addWidget(QLabel("يقفل عند"), 5, 0); xc = _time_edit(rec["exit_close"]); grid.addWidget(xc, 5, 1)
            grid.addWidget(QLabel("<b style='color:#B91C1C'>⏱ يبدأ احتساب التأخير من الساعة:</b>"), 6, 0, 1, 2)
            lf = _time_edit(rec["late_from"]); grid.addWidget(lf, 7, 0, 1, 2)
            bl.addLayout(grid)
            self.cards[key] = {"entry_open": eo, "entry_close": ec, "late_from": lf, "exit_open": xo, "exit_close": xc}
            g.addWidget(box)
        v.addLayout(g)
        hb = QHBoxLayout(); hb.addStretch()
        hb.addWidget(theme.btn("💾 حفظ وتطبيق الإعدادات الآن", "green", self.save)); v.addLayout(hb)
        v.addStretch()

    def save(self):
        mapping = {k: {f: _te_value(te) for f, te in w.items()} for k, w in self.cards.items()}
        hr.set_gate_settings(mapping)
        theme.info(self, "اتحفظت مواعيد البوابات وبدء احتساب التأخير، وبتتطبّق على كل الماكينات حالًا.", "تم")

    def refresh(self): pass


class GateAttendancePage(QWidget):
    TITLE = "بيان دخول الموظفين (حضور)"
    SUB = "حصر حركة حضور ودخول العاملين الفعليين بالبوابة والورديات بالدقائق واللحظات (حضور فقط) — خاص بمكتب الأمن."

    def __init__(self, user):
        super().__init__(); self.user = user; self.mode = "detail"
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("مكتب الأمن وبوابة الدخول — بيان دخول الموظفين (حضور البوابة)", self.SUB, color="#DC2626"))
        bar = QHBoxLayout()
        bar.addWidget(QLabel("تاريخ الحضور:"))
        self.day = QDateEdit(QDate.currentDate()); self.day.setCalendarPopup(True); self.day.setDisplayFormat("yyyy-MM-dd")
        self.day.dateChanged.connect(self.reload); bar.addWidget(self.day)
        bar.addWidget(QLabel("الوردية:"))
        self.shift = cw.combo(["كل الورديات"] + list(hr.SHIFTS.keys()), first=None); self.shift.currentIndexChanged.connect(self.reload); bar.addWidget(self.shift)
        bar.addWidget(QLabel("المصنع/الإدارة:"))
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None); self.fac.currentIndexChanged.connect(self.reload); bar.addWidget(self.fac)
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث بالكود أو الاسم…"); self.q.textChanged.connect(self._fill); bar.addWidget(self.q, 1)
        v.addLayout(bar)
        self.k = cw.Kpis(3); v.addWidget(self.k)
        tog = QHBoxLayout()
        self.b_detail = theme.btn("📋 بيان تفصيلي (حضور الموظفين)", "primary", lambda: self._set_mode("detail"))
        self.b_group = theme.btn("🧩 بيان مجمع بالأقسام", "", lambda: self._set_mode("group"))
        tog.addWidget(self.b_detail); tog.addWidget(self.b_group); tog.addStretch()
        tog.addWidget(theme.btn("🖨 طباعة بيان الدخول", "", self.print_report))
        tog.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "بيان_دخول_الموظفين")))
        v.addLayout(tog)
        self.hint = QLabel("يعرض هذا التقرير الموظفين الحاضرين بالبوابة فقط لاستبعاد الغائبين وتسهيل عمل الأمن.")
        self.hint.setStyleSheet("color:#0E7490;background:#ECFEFF;border-radius:6px;padding:6px"); v.addWidget(self.hint)
        self.t = cw.table([""], (80,), multi=False)
        self.t.setItemDelegate(BgCellDelegate(self.t)); self.t.setAlternatingRowColors(False)
        v.addWidget(self.t, 1)
        self.reload()

    def _set_mode(self, m):
        self.mode = m
        self.b_detail.setObjectName("primary" if m == "detail" else ""); self.b_group.setObjectName("primary" if m == "group" else "")
        self.b_detail.setStyleSheet(theme.QSS); self.b_group.setStyleSheet(theme.QSS)
        self._fill()

    def reload(self):
        d = self.day.date().toPython()
        sh = None if self.shift.currentText() == "كل الورديات" else self.shift.currentText()
        fac = None if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        self.rows = hr.gate_attendance(d, sh, fac)
        depts = len({r["sub"] or r["dept"] for r in self.rows})
        shift_lbl = self.shift.currentText()
        self.k.set([("إجمالي الحاضرين بالبوابة", len(self.rows), theme.GREEN),
                    ("الأقسام المغطاة بالحضور", depts, "#0E7490"),
                    ("المتأخرون", sum(1 for r in self.rows if r["tier"]), "#DC2626")])
        self._fill()

    def _fill(self):
        if self.mode == "group":
            self.t.setColumnCount(4)
            self.t.setHorizontalHeaderLabels(["القسم / المجموعة", "عدد الحاضرين", "تأخير رقم 1", "تأخير رقم 2"])
            for i, w in enumerate((320, 150, 130, 130)):
                self.t.setColumnWidth(i, w)
            data = hr.gate_attendance_by_dept(self.day.date().toPython(),
                    None if self.shift.currentText() == "كل الورديات" else self.shift.currentText(),
                    None if self.fac.currentText() == "كل المصانع" else self.fac.currentText())
            self.t.setRowCount(0)
            for r in data:
                i = self.t.rowCount(); self.t.insertRow(i)
                self.t.setItem(i, 0, _cell(r["dept"])); self.t.setItem(i, 1, _cell(str(r["present"])))
                c2 = _cell(str(r["late1"])); c3 = _cell(str(r["late2"]))
                if r["late1"]: c2.setForeground(QColor("#B91C1C"))
                if r["late2"]: c3.setForeground(QColor("#B91C1C"))
                self.t.setItem(i, 2, c2); self.t.setItem(i, 3, c3)
            return
        self.t.setColumnCount(9)
        self.t.setHorizontalHeaderLabels(["#", "كود الموظف", "اسم الموظف", "القسم الفرعي (المجموعة)", "المصنع/الإدارة",
                                          "الوردية", "حالة التأخير", "وقت الدخول", "وقت الانصراف"])
        for i, w in enumerate((44, 100, 200, 190, 150, 110, 120, 100, 100)):
            self.t.setColumnWidth(i, w)
        term = self.q.text().strip()
        rows = [r for r in self.rows if not term or term in r["code"] or term in r["name"]]
        self.t.setRowCount(0)
        for n, r in enumerate(rows, 1):
            i = self.t.rowCount(); self.t.insertRow(i)
            vals = [n, r["code"], r["name"], r["sub"], r["dept"], r["shift"], r["status"],
                    f"AM {r['log_in']}" if r["log_in"] else "—", f"PM {r['out_time']}" if r["out_time"] else "—"]
            for c, val in enumerate(vals):
                it = _cell(str(val))
                if c == 6:
                    if r["tier"]:
                        it.setForeground(QColor("#B91C1C")); it.setBackground(QColor("#FEE2E2"))
                    else:
                        it.setForeground(QColor("#166534")); it.setBackground(QColor("#DCFCE7"))
                self.t.setItem(i, c, it)

    def print_report(self):
        d = self.day.date().toString("yyyy-MM-dd")
        head = ["#", "كود", "اسم الموظف", "القسم الفرعي", "المصنع/الإدارة", "الوردية", "حالة التأخير", "وقت الدخول", "وقت الانصراف"]
        rows = [[n, r["code"], r["name"], r["sub"], r["dept"], r["shift"], r["status"],
                 r["log_in"], r["out_time"]] for n, r in enumerate(self.rows, 1)]
        sub = f"كشف حضور الموظفين بالبوابة ({len(self.rows)} حاضر) — {d} | {self.shift.currentText()}"
        tt.print_html(self, "بيان دخول الموظفين", tt.table_html("بيان دخول الموظفين (حضور البوابة)", head, rows, sub), landscape=True)

    def refresh(self):
        self.reload()


class LivePresencePage(QWidget):
    TITLE = "من بالداخل الآن"
    SUB = "متابعة لحظية: مين حضر النهاردة وماسجّلش خروج — مجمّع لكل مصنع. يتحدّث مع كل ضربة كارت."

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("الحضور اللحظي — من بالداخل الآن", self.SUB, color=COLOR))
        bar = QHBoxLayout()
        bar.addWidget(theme.btn("🔄 تحديث", "primary", self.reload))
        self.mode = cw.combo(["بالداخل الآن", "اللي خرجوا", "الكل"], first=None); bar.addWidget(QLabel("العرض:")); bar.addWidget(self.mode)
        self.mode.currentIndexChanged.connect(self.reload)
        bar.addStretch()
        bar.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "الحضور_اللحظي")))
        v.addLayout(bar)
        self.k = cw.Kpis(4); v.addWidget(self.k)
        self.fac_k = cw.Kpis(4); v.addWidget(self.fac_k)
        self.t = cw.table(["كود الموظف", "اسم الموظف", "المصنع", "القسم", "الوردية", "وقت الحضور", "الحالة", "وقت الخروج"],
                          (115, 220, 110, 150, 120, 110, 100, 110), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def reload(self, *_):
        d = hr.live_presence()
        self.k.set([("إجمالي حضور اليوم", d["n_total"], "#0F172A"),
                    ("بالداخل الآن", d["n_inside"], theme.GREEN),
                    ("سجّلوا خروج", d["n_left"], "#D97706"),
                    ("عدد المصانع", len(d["factories"]), "#0E7490")])
        facs = d["factories"][:4]
        self.fac_k.set([(f["factory"], f["inside"], "#0E7490") for f in facs] +
                       [("", 0, "#CBD5E1")] * (4 - len(facs)))
        m = self.mode.currentText()
        rows = d["inside"] if m == "بالداخل الآن" else (d["left"] if m == "اللي خرجوا" else d["inside"] + d["left"])
        cw.fill(self.t, rows, [("code", ""), ("name", "r"), ("factory", ""), ("dept", ""),
                               ("shift", ""), ("log_in", ""), ("state", ""), ("out_time", "")])

    def refresh(self): self.reload()


# ====================================================================== سجل التدقيق (مين عمل إيه)
class AuditLogPage(QWidget):
    TITLE = "سجل التدقيق"
    SUB = "مين فتح/عدّل إيه وإمتى — مستندات، مرتبات، كروت، خروج، حذف ورديات… للرجوع في أي وقت."

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("سجل التدقيق (Audit Log)", self.SUB, color=COLOR))
        bar = QHBoxLayout()
        self.q = cw.search_box("بحث بالاسم، المستخدم، التفاصيل…", self.reload); bar.addWidget(self.q, 1)
        self.act = cw.combo(hr.audit_actions()); bar.addWidget(QLabel("الإجراء:")); bar.addWidget(self.act)
        self.act.currentIndexChanged.connect(self.reload)
        bar.addWidget(theme.btn("🔄 تحديث", "primary", self.reload))
        bar.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "سجل_التدقيق")))
        v.addLayout(bar)
        self.t = cw.table(["الوقت", "المستخدم", "الإجراء", "على مين / إيه", "تفاصيل"],
                          (150, 130, 130, 240, 240), multi=False)
        v.addWidget(self.t, 1); self.reload()

    def reload(self, *_):
        act = self.act.currentData() or None
        rows = hr.audit_log(500, act, self.q.text().strip())
        cw.fill(self.t, rows, [("at", "t"), ("by", ""), ("action", ""), ("target", "r"), ("detail", "r")])

    def refresh(self): self.reload()


# ====================================================================== صحيفة الإجازات ومطابقة الرصيد
class LeaveSheetPage(QWidget):
    TITLE = "صحيفة الإجازات ومطابقة الرصيد"
    SUB = "استخراج وطباعة بيان صحيفة الإجازات السنوي والعارضة، وإقرار مطابقة وترحيل الرصيد، ومتابعة من تم تسليمهم."

    def __init__(self, user):
        super().__init__(); self.user = user; self.emp = None
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("صحيفة الإجازات ومطابقة الأرصدة", self.SUB, color=COLOR))
        # اختيار الموظف + السنة + النطاق
        top = QHBoxLayout()
        self.picker = EmployeePicker(on_pick=self.load, placeholder="كود أو اسم الموظف لعرض صحيفة إجازاته…")
        today = dt.date.today()
        self.year = QComboBox(); [self.year.addItem(str(y), y) for y in range(2022, today.year + 2)]
        self.year.setCurrentText(str(today.year)); self.year.currentIndexChanged.connect(self.reload)
        self.scope = QComboBox(); self.scope.addItem("السنوي والعارضة فقط", "annual_casual"); self.scope.addItem("جميع الإجازات", "all")
        self.scope.currentIndexChanged.connect(self.reload)
        top.addWidget(self.picker, 1); top.addWidget(QLabel("السنة:")); top.addWidget(self.year)
        top.addWidget(QLabel("نطاق الإجازات:")); top.addWidget(self.scope)
        v.addLayout(top)
        # بطاقة بيانات الموظف + الرصيد الحالي
        self.hdr = QFrame(); self.hdr.setStyleSheet("QFrame{background:#F8FAFC;border:1px solid #E2E8F0;border-radius:12px}")
        hl = QHBoxLayout(self.hdr); hl.setContentsMargins(16, 10, 16, 10)
        self.h_name = QLabel("— اختر موظف —"); self.h_name.setStyleSheet("font-size:13pt;font-weight:bold;color:#0E7490;background:transparent")
        self.h_meta = QLabel(""); self.h_meta.setStyleSheet("color:#475569;background:transparent")
        self.h_annual = QLabel(""); self.h_annual.setStyleSheet("background:#FEF9C3;border-radius:8px;padding:6px 12px;font-weight:bold;color:#854D0E")
        self.h_casual = QLabel(""); self.h_casual.setStyleSheet("background:#CCFBF1;border-radius:8px;padding:6px 12px;font-weight:bold;color:#115E59")
        hl.addWidget(self.h_name); hl.addSpacing(10); hl.addWidget(self.h_meta, 1)
        hl.addWidget(self.h_annual); hl.addWidget(self.h_casual)
        v.addWidget(self.hdr)
        # كروت
        self.k = cw.Kpis(4); v.addWidget(self.k)
        # أزرار
        bar = QHBoxLayout()
        bar.addWidget(theme.btn("📅 صحيفة الإجازات", "primary", self.reload))
        bar.addWidget(theme.btn("✔ إقرار مطابقة وترحيل الرصيد", "", self.reconcile))
        bar.addWidget(theme.btn("🚫 استنفاد الرصيد (إيقاف + إقرار)", "danger", self.exhaust_balance))
        bar.addWidget(theme.btn("📊 ملخص السنوات (2022–الآن)", "", self.year_summary))
        bar.addStretch()
        bar.addWidget(theme.btn("📄 قالب فاضي", "excel", lambda: ImportDialog(self, "leaves", self.user).template()))
        bar.addWidget(theme.btn("📥 استيراد إجازات Excel", "excel", lambda: ImportDialog(self, "leaves", self.user, on_done=self.reload).exec()))
        bar.addWidget(theme.btn("🖨 طباعة صحيفة الإجازات", "", self.print_sheet))
        bar.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "صحيفة_الإجازات")))
        v.addLayout(bar)
        # جدول الإجازات
        self.t = cw.table(["p", "التاريخ", "اليوم", "نوع الإجازة", "الوردية", "المسجّل"],
                          (50, 130, 110, 150, 150, 150), multi=False)
        v.addWidget(self.t, 1)
        # سجل الإقرارات
        v.addWidget(theme.h2("سجل إقرار مطابقة الرصيد"))
        self.rt = cw.table(["كود الموظف", "اسم الموظف", "القسم", "السنوي", "العارضة", "البيان / ملاحظات", "سجّل بواسطة", "التاريخ", ""],
                           (115, 200, 150, 90, 90, 200, 130, 150, 70), multi=False)
        v.addWidget(self.rt, 1)
        self.reload_reconciles()

    def load(self, emp_id):
        self.emp = emp_id; self.reload()

    def reload(self, *_):
        if not self.emp:
            return
        sh = hr.leave_sheet(self.emp, self.year.currentData(), self.scope.currentData())
        if not sh:
            return
        blocked = hr.is_leave_blocked(self.emp)
        tag = "   🚫 موقوف صرف إجازات (استنفد رصيده)" if blocked else ""
        self.h_name.setText(f"{sh['name']}  ({sh['code']}){tag}")
        self.h_meta.setText(f"{sh['dept']} — {sh['sub']}   •   {sh['national_id']}")
        self.h_annual.setText(f"الرصيد السنوي الحالي: {sh['annual_left']:.2f}")
        self.h_casual.setText(f"الرصيد العارض الحالي: {sh['casual_left']:.2f}")
        self.k.set([(f"سنوي ({sh['year']})", sh["annual_total"], "#D4A017"),
                    ("نصف سنوي", sh["half"], "#CA8A04"),
                    (f"عارضة ({sh['year']})", sh["casual_total"], "#0E7490"),
                    ("إجمالي سنوي + عارضة", sh["annual_total"] + sh["casual_total"], theme.GREEN)])
        cw.fill(self.t, [dict(p=n, **r) for n, r in enumerate(sh["rows"], 1)],
                [("p", ""), ("date", "d"), ("day", ""), ("type", ""), ("shift", ""), ("by", "")])

    def exhaust_balance(self):
        if not self.emp:
            theme.info(self, "اختر موظف الأول."); return
        if hr.is_leave_blocked(self.emp):
            if theme.ask(self, "الموظف ده موقوف صرف إجازات حاليًا.\nعايز تعيد تفعيله (تسمح بصرف إجازات تاني)؟"):
                hr.set_leave_block(self.emp, False, getattr(self.user, "username", ""))
                theme.info(self, "اتعاد تفعيل صرف الإجازات للموظف.", "تم"); self.reload()
            return
        if not theme.ask(self, "إيقاف صرف الإجازات للموظف ده (استنفد رصيده)؟\n"
                               "هيتمنع تسجيل أي إجازة ليه لحد ما تعيد تفعيله، وهيتطبع إقرار يمضيه."):
            return
        hr.set_leave_block(self.emp, True, getattr(self.user, "username", ""))
        tt.print_html(self, "إقرار استنفاد الرصيد", hr.leave_exhausted_ack_html(self.emp), landscape=False)
        self.reload()

    def reconcile(self):
        if not self.emp:
            theme.info(self, "اختر موظف الأول."); return
        if not theme.ask(self, "تأكيد إقرار مطابقة وترحيل رصيد إجازات الموظف للسنة دي؟"):
            return
        hr.leave_reconcile(self.emp, self.year.currentData(), "إقرار مطابقة الرصيد", getattr(self.user, "username", ""))
        theme.info(self, "اتسجّل إقرار المطابقة.", "تم"); self.reload_reconciles()

    def year_summary(self):
        if not self.emp:
            theme.info(self, "اختر موظف الأول."); return
        rows = hr.leave_year_summary(self.emp, 2022, dt.date.today().year)
        html = "<h3 style='text-align:center'>ملخص إجازات السنوات</h3><table border=1 cellpadding=6 style='border-collapse:collapse;margin:auto'>"
        html += "<tr style='background:#EEF2F7'><th>السنة</th><th>سنوي مستخدم</th><th>عارض مستخدم</th><th>الإجمالي</th><th>متبقي سنوي</th><th>متبقي عارض</th></tr>"
        for r in rows:
            html += f"<tr><td>{r['year']}</td><td>{r['annual_used']:.1f}</td><td>{r['casual_used']:.1f}</td><td>{r['total']:.1f}</td><td>{r['annual_left']:.1f}</td><td>{r['casual_left']:.1f}</td></tr>"
        html += "</table>"
        tt.print_html(self, "ملخص السنوات", html)

    def print_sheet(self):
        if not self.emp:
            theme.info(self, "اختر موظف الأول."); return
        sh = hr.leave_sheet(self.emp, self.year.currentData(), self.scope.currentData())
        rows = "".join(f"<tr><td>{n}</td><td>{r['date']:%Y-%m-%d}</td><td>{r['day']}</td><td>{r['type']}</td><td>{r['shift']}</td><td>{r['by']}</td></tr>"
                       for n, r in enumerate(sh["rows"], 1))
        html = (f"<h3 style='text-align:center'>صحيفة إجازات {sh['name']} ({sh['code']}) — سنة {sh['year']}</h3>"
                f"<p style='text-align:center'>الرصيد السنوي: {sh['annual_total']:.0f} • المتبقي: {sh['annual_left']:.2f} — "
                f"العارض: {sh['casual_total']:.0f} • المتبقي: {sh['casual_left']:.2f}</p>"
                f"<table border=1 cellpadding=6 style='border-collapse:collapse;width:100%'>"
                f"<tr style='background:#EEF2F7'><th>p</th><th>التاريخ</th><th>اليوم</th><th>نوع الإجازة</th><th>الوردية</th><th>المسجّل</th></tr>{rows}</table>")
        tt.print_html(self, "صحيفة الإجازات", html)

    def reload_reconciles(self):
        rows = hr.leave_reconciles(self.year.currentData())
        cw.fill(self.rt, rows, [("code", ""), ("name", "r"), ("dept", ""), ("annual", "n"), ("casual", "n"),
                                ("note", "r"), ("by", ""), ("at", "t"), (lambda r: "", "")])
        cw.add_actions(self.rt, rows, lambda r: [(("x", "#DC2626", "حذف"), lambda rr=r: self._del(rr["id"]))])

    def _del(self, rid):
        if theme.ask(self, "حذف الإقرار ده؟"):
            hr.delete_reconcile(rid); self.reload_reconciles()

    def refresh(self): self.reload(); self.reload_reconciles()


# ====================================================================== تحليل التسكين (داش بورد)
class TasqeenDashboardPage(QWidget):
    TITLE = "تحليل التسكين (داش بورد)"
    SUB = "إجمالي العاملين ومتوسطات وتوزيعات وجودة البيانات (الرقم القومي والموبايل والرقم التأميني) — يتحدّث من قاعدة الموظفين."

    def __init__(self, user):
        super().__init__(); self.user = user
        v = QVBoxLayout(self); v.setContentsMargins(20, 20, 20, 20); v.setSpacing(12)
        v.addWidget(cw.banner("داش بورد تحليل التسكين", self.SUB, color=COLOR))
        bar = QHBoxLayout()
        self.fac = cw.combo(["كل المصانع"] + hr.factories(), first=None)
        bar.addWidget(QLabel("المصنع:")); bar.addWidget(self.fac)
        bar.addWidget(theme.btn("📊 تحديث", "primary", self.reload)); bar.addStretch()
        bar.addWidget(theme.btn("⤓ تصدير التحليل كامل Excel", "excel", self.export_all))
        v.addLayout(bar)
        self.k = cw.Kpis(6); v.addWidget(self.k)
        self.k2 = cw.Kpis(6); v.addWidget(self.k2)
        tabs = QTabWidget(); v.addWidget(tabs, 1)
        # تحليل بالمصنع
        self.t_fac = cw.table(["المصنع", "الإجمالي", "عقد", "بدون عقد", "ذكور", "إناث", "متوسط السن", "متوسط مدة الخدمة"],
                              (150, 90, 80, 90, 80, 80, 110, 140), multi=False)
        tabs.addTab(self._tab(self.t_fac, "تحليل بالمصنع"), "تحليل بالمصنع")
        # حصر الأقسام
        self.t_dept = cw.table(["القسم", "المصنع", "العدد", "النسبة %", "عقد", "بدون", "ذكور", "إناث", "عدد الوظائف", "متوسط السن", "متوسط الخدمة"],
                               (230, 110, 70, 80, 70, 70, 70, 70, 100, 100, 110), multi=False)
        tabs.addTab(self._tab(self.t_dept, "حصر الأقسام"), "حصر الأقسام")
        # حصر الوظائف
        self.t_job = cw.table(["الوظيفة", "العدد", "النسبة %", "عدد الأقسام", "أشكال كتابة الوظيفة (وعددها)"],
                              (200, 80, 90, 100, 560), multi=False)
        tabs.addTab(self._tab(self.t_job, "حصر الوظائف"), "حصر الوظائف")
        # حصر المؤهلات
        self.t_qual = cw.table(["مجموعة المؤهل", "العدد", "النسبة %"], (260, 110, 110), multi=False)
        self.t_qual_raw = cw.table(["المؤهل (كما هو مكتوب)", "العدد", "النسبة %"], (300, 110, 110), multi=False)
        qw = QWidget(); qh = QHBoxLayout(qw); qh.setContentsMargins(0, 0, 0, 0)
        c1 = QVBoxLayout(); c1.addWidget(theme.h2("مجموعات المؤهلات")); c1.addWidget(self.t_qual)
        c2 = QVBoxLayout(); c2.addWidget(theme.h2("المؤهل كما هو مكتوب")); c2.addWidget(self.t_qual_raw)
        qh.addLayout(c1, 1); qh.addLayout(c2, 1); tabs.addTab(qw, "حصر المؤهلات")
        # جودة البيانات
        self.t_q = cw.table(["البيان", "سليم", "ناقص", "غلط", "مكرر"], (200, 110, 110, 110, 110), multi=False)
        tabs.addTab(self._tab(self.t_q, "جودة البيانات"), "جودة البيانات")
        self.reload()

    def _tab(self, table, name):
        w = QWidget(); lay = QVBoxLayout(w)
        b = QHBoxLayout(); b.addStretch(); b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, table, name))); lay.addLayout(b)
        lay.addWidget(table, 1); return w

    def reload(self, *_):
        fac = "all" if self.fac.currentText() == "كل المصانع" else self.fac.currentText()
        d = hr.tasqeen_analysis(fac); self.d = d
        self.k.set([("إجمالي العاملين", f"{d['total']:,}", "#0F172A"), ("عقد", f"{d['aqd']:,}", theme.GREEN),
                    ("بدون عقد", f"{d['bedoon']:,}", "#D97706"), ("ذكور", f"{d['males']:,}", "#2563EB"),
                    ("إناث", f"{d['females']:,}", "#DB2777"), ("المحذوفين (استقالات)", f"{d['deleted']:,}", "#DC2626")])
        self.k2.set([("متوسط السن", d["avg_age"], "#0E7490"), ("متوسط مدة الخدمة (سنة)", d["avg_svc"], "#7C3AED"),
                     ("عدد الأقسام", d["n_depts"], "#334155"), ("عدد الوظائف المجمّعة", d["n_jobs"], "#0891B2"),
                     ("رقم قومي فيه مشكلة", d["nid_bad"], "#DC2626"), ("رقم تأميني فيه مشكلة", d["ins_bad"], "#B45309")])
        cw.fill(self.t_fac, d["by_factory"], [("factory", ""), ("total", ""), ("aqd", ""), ("bedoon", ""),
                                              ("males", ""), ("females", ""), ("avg_age", ""), ("avg_svc", "")])
        cw.fill(self.t_dept, d["by_dept"], [("dept", "r"), ("factory", ""), ("total", ""), ("pct", ""), ("aqd", ""),
                                            ("bedoon", ""), ("males", ""), ("females", ""), ("n_jobs", ""), ("avg_age", ""), ("avg_svc", "")])
        cw.fill(self.t_job, d["by_job"], [("job", "r"), ("total", ""), ("pct", ""), ("n_depts", ""), ("variants", "r")])
        cw.fill(self.t_qual, d["by_qual"], [("group", "r"), ("count", ""), ("pct", "")])
        cw.fill(self.t_qual_raw, d["by_qual_raw"], [("edu", "r"), ("count", ""), ("pct", "")])
        qrows = [{"k": k, **v} for k, v in d["quality"].items()]
        self.t_q.setRowCount(0)
        for k, v in d["quality"].items():
            i = self.t_q.rowCount(); self.t_q.insertRow(i)
            for c, val in enumerate([k, v.get("سليم", 0), v.get("ناقص", 0), v.get("غلط", 0), v.get("مكرر", "—")]):
                self.t_q.setItem(i, c, _cell(val))

    def export_all(self):
        p, _ = QFileDialog.getSaveFileName(self, "تصدير تحليل التسكين", "تحليل_التسكين.xlsx", "Excel (*.xlsx)")
        if not p:
            return
        d = self.d
        sheets = {
            "حصر الأقسام": (["القسم", "المصنع", "العدد", "النسبة%", "عقد", "بدون", "ذكور", "إناث", "عدد الوظائف", "متوسط السن", "متوسط الخدمة"],
                           [[r["dept"], r["factory"], r["total"], r["pct"], r["aqd"], r["bedoon"], r["males"], r["females"], r["n_jobs"], r["avg_age"], r["avg_svc"]] for r in d["by_dept"]]),
            "حصر الوظائف": (["الوظيفة", "العدد", "النسبة%", "عدد الأقسام", "أشكال الكتابة"],
                           [[r["job"], r["total"], r["pct"], r["n_depts"], r["variants"]] for r in d["by_job"]]),
            "حصر المؤهلات": (["مجموعة المؤهل", "العدد", "النسبة%"], [[r["group"], r["count"], r["pct"]] for r in d["by_qual"]]),
            "تحليل بالمصنع": (["المصنع", "الإجمالي", "عقد", "بدون", "ذكور", "إناث", "متوسط السن", "متوسط الخدمة"],
                            [[r["factory"], r["total"], r["aqd"], r["bedoon"], r["males"], r["females"], r["avg_age"], r["avg_svc"]] for r in d["by_factory"]]),
        }
        tt.write_xlsx_multi(p, sheets) if hasattr(tt, "write_xlsx_multi") else tt.write_xlsx(p, "حصر الأقسام", *sheets["حصر الأقسام"])
        theme.info(self, "اتحفظ ملف التحليل.", "تم")

    def refresh(self): self.reload()
