from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, QLineEdit, QDialog, QFormLayout,
                               QComboBox, QCheckBox, QFileDialog, QAbstractItemView, QLabel, QDoubleSpinBox)
from sqlalchemy import select
from .. import db, services as sv
from ..models import Customer
from . import cycle_widgets as cw
from . import theme, table_tools as tt

TYPES = {"B": "شركة (B)", "P": "شخص (P)", "F": "أجنبي (F)"}


class CustomerDialog(QDialog):
    def __init__(self, parent=None, cid=None, readonly=False):
        super().__init__(parent); self.cid = cid; self.setWindowTitle("معاينة العميل / الوكيل" if readonly else "عميل"); self.setMinimumWidth(440)
        f = QFormLayout(self)
        self.nick = QLineEdit(); self.name = QLineEdit(); self.tax = QLineEdit(); self.gov = QLineEdit(); self.addr = QLineEdit(); self.phone = QLineEdit(); self.notes = QLineEdit()
        self.type = QComboBox()
        for k, v in TYPES.items(): self.type.addItem(v, k)
        for lbl, w in (("الاسم", self.name), ("اسم الشهرة", self.nick), ("الرقم الضريبي / القومي", self.tax), ("نوع المستلم (للفاتورة الإلكترونية)", self.type),
                       ("المحافظة", self.gov), ("العنوان", self.addr), ("التليفون", self.phone), ("ملاحظات", self.notes)):
            f.addRow(lbl, w)
        self.limit = QDoubleSpinBox(); self.limit.setRange(0, 1e11); self.limit.setDecimals(2); self.limit.setSuffix(" ج.م"); self.limit.setSpecialValueText("مفيش حد")
        f.addRow("حد الائتمان", self.limit)
        self.since = QLineEdit(); self.since.setPlaceholderText("مثلاً 2023"); f.addRow("عميل منذ سنة", self.since)
        self.active = QCheckBox("نشط"); self.active.setChecked(True); f.addRow("", self.active)
        # الحقول الإضافية اللي عرّفها المستخدم
        from .. import custom_fields as _cf
        self._cf = {}
        for _lbl in _cf.get_defs("customer"):
            _w = QLineEdit(); self._cf[_lbl] = _w; f.addRow(_lbl, _w)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED}"); f.addRow(self.err)
        if readonly:
            f.addRow(theme.btn("إغلاق", "primary", self.reject))
        else:
            f.addRow(theme.btn("حفظ", "primary", self.save), theme.btn("إلغاء", "", self.reject))
        if cid:
            with db.session() as s:
                c = s.get(Customer, cid)
                self.name.setText(c.name); self.tax.setText(c.tax_id); self.gov.setText(c.governorate); self.addr.setText(c.address)
                self.phone.setText(c.phone); self.notes.setText(c.notes); self.active.setChecked(c.active)
                self.type.setCurrentIndex(max(0, self.type.findData(c.receiver_type)))
                self.limit.setValue(c.credit_limit or 0); self.since.setText(c.since or ""); self.nick.setText(c.nickname or "")
                from .. import custom_fields as _cf
                _ex = _cf.read(c)
                for _lbl, _w in self._cf.items():
                    _w.setText(str(_ex.get(_lbl, "")))
        if readonly:                       # معاينة: كل الحقول للقراءة بس
            for _w in (self.name, self.nick, self.tax, self.gov, self.addr, self.phone, self.notes, self.type, self.limit, self.since, self.active):
                _w.setEnabled(False)
            for _w in self._cf.values(): _w.setEnabled(False)

    def save(self):
        if not self.name.text().strip(): self.err.setText("الاسم مطلوب"); return
        with db.session() as s:
            c = s.get(Customer, self.cid) if self.cid else Customer(name="")
            if not self.cid: s.add(c)
            c.name = self.name.text().strip(); c.tax_id = self.tax.text().strip(); c.receiver_type = self.type.currentData()
            c.governorate = self.gov.text().strip(); c.address = self.addr.text().strip(); c.phone = self.phone.text().strip()
            c.notes = self.notes.text().strip(); c.active = self.active.isChecked()
            c.credit_limit = self.limit.value(); c.since = self.since.text().strip(); c.nickname = self.nick.text().strip()
            from .. import custom_fields as _cf
            c.extra = _cf.dump({_lbl: _w.text().strip() for _lbl, _w in self._cf.items()})
            s.commit()
        self.accept()


class CustomersPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user; v = QVBoxLayout(self); self.can_edit = sv.can(user, "customers")
        from . import cycle_widgets as cw
        v.addWidget(cw.banner("الوكلاء محلي (العملاء)", "دليل الوكلاء والعملاء المحليين بالرقم الضريبي والمحافظة والتليفون (للواتساب)"))
        bar = QHBoxLayout(); self.q = QLineEdit(); self.q.setPlaceholderText("بحث بالاسم / اسم الشهرة / الرقم الضريبي / المحافظة / الكود القديم ..."); bar.addWidget(self.q, 1)
        self.only = QCheckBox("النشط بس"); self.only.setChecked(True); bar.addWidget(self.only)
        if self.can_edit:
            bar.addWidget(theme.btn("＋ إضافة عميل / وكيل", "", self.new)); bar.addWidget(theme.btn("✎ تعديل", "", self.edit))
            bar.addWidget(theme.btn("⚡ حد ائتمان جماعي", "", self.bulk_credit))
        v.addLayout(bar)
        self.k = cw.Kpis(4); v.addWidget(self.k)                 # عدّاد: إجمالي/نشطين/موقوفين/المعروض
        self.t = cw.table(["الاسم", "اسم الشهرة", "الرقم الضريبي", "النوع", "المحافظة", "العنوان", "التليفون", "الكود القديم", "إجراءات"],
                          (240, 140, 120, 90, 100, 240, 110, 100))
        tt.bar_buttons(bar, self, self.t, "العملاء", self.imp, self.can_edit)
        if self.can_edit: bar.addWidget(theme.btn("نموذج الاستيراد", "", self.template))
        v.addWidget(self.t, 1); self.q.textChanged.connect(self.reload); self.only.toggled.connect(self.reload)
        self.t.doubleClicked.connect(lambda *_: self.edit()); self._pw_ok = False; self.reload()

    def reload(self, *_):
        q = self.q.text().strip()
        with db.session() as s:
            base = select(Customer).where(Customer.kind != "export")
            sel = base.order_by(Customer.name)
            if self.only.isChecked(): sel = sel.where(Customer.active == True)  # noqa
            if q: sel = sel.where((Customer.name.contains(q)) | (Customer.tax_id.contains(q)) | (Customer.governorate.contains(q)) | (Customer.nickname.contains(q)) | (Customer.old_code == q))
            objs = list(s.scalars(sel.limit(2000)))
            total = s.query(Customer).filter(Customer.kind != "export").count()
            active = s.query(Customer).filter(Customer.kind != "export", Customer.active == True).count()  # noqa
            rows = [dict(id=c.id, name=c.name, nickname=c.nickname, tax_id=c.tax_id, rtype=TYPES.get(c.receiver_type, ""),
                         gov=c.governorate, address=c.address, phone=c.phone, old_code=c.old_code) for c in objs]
        cw.fill(self.t, rows, [("name", "r"), ("nickname", "r"), ("tax_id", ""), ("rtype", ""), ("gov", ""), ("address", "r"), ("phone", ""), ("old_code", "")])
        cw.add_actions(self.t, rows, lambda r: [("view", (lambda cid=r["id"]: self._preview(cid))),
                                                ("edit", cw.on_row(self.t, r["id"], self.edit)) if self.can_edit else ("edit", None),
                                                ("delete", (lambda cid=r["id"]: self._delete(cid))) if self.can_edit else ("delete", None)])
        from . import cf_widgets as _cfw
        _cfw.fill_grid(self.t, "customer", Customer, [r["id"] for r in rows], 9, has_actions=True)
        self.k.set([("إجمالي الوكلاء", total, "#0F172A"), ("وكلاء نشطين", active, theme.GREEN),
                    ("موقوفين", total - active, theme.RED), ("المعروض الآن", len(rows), "#1D4ED8")])

    def _check_pw(self):
        if self._pw_ok: return True
        from .items_page import ask_password
        if ask_password(self, self.user, "تأكيد كلمة السر للتعديل/الحذف"):
            self._pw_ok = True; return True
        return False

    def _preview(self, cid):
        CustomerDialog(self, cid, readonly=True).exec()      # معاينة كاملة بكل البيانات (زي وكلاء التصدير)

    def _delete(self, cid):
        if not self.can_edit: return
        if not self._check_pw(): return
        if not theme.ask(self, "متأكد إنك عايز تمسح العميل ده؟\n(لو عليه حركات هيتعمل «غير نشط» بدل الحذف)"): return
        d, sk = sv.delete_customers([cid])
        theme.info(self, (f"اتمسح {d} عميل" if d else "") + (f" — و{sk} اتعمل غير نشط (عليه حركات)" if sk else ""), "تم"); self.reload()

    def new(self):
        if CustomerDialog(self).exec(): self.reload()

    def edit(self):
        if not self.can_edit: return
        if not self._check_pw(): return
        cid = None
        for r in range(self.t.rowCount()):                     # الصنف المعلَّم بالتشيك بوكس الأول
            if self.t.item(r, 0) and self.t.item(r, 0).checkState() == Qt.Checked:
                cid = self.t.item(r, 0).data(Qt.UserRole); break
        if cid is None:
            r = self.t.currentRow()
            if r < 0: theme.info(self, "علّم عميل بالمربع (أو اختر سطر) وبعدين «تعديل»"); return
            cid = self.t.item(r, 0).data(Qt.UserRole)
        if CustomerDialog(self, cid).exec(): self.reload()

    def bulk_credit(self):
        if not self.can_edit:
            return
        from .bulk_dialogs import ask_bulk
        r = ask_bulk(self, "⚡ تحديد حد ائتمان جماعي",
                     [("governorate", "المحافظة (سيبها فاضية = كل العملاء)", "text", None),
                      ("limit", "حد الائتمان الجديد", "num", None)],
                     "بيحط نفس حد الائتمان لكل العملاء، أو لمحافظة معيّنة.")
        if not r:
            return
        try:
            n = sv.bulk_customer_credit(r["governorate"], float(r["limit"] or 0))
        except Exception as e:
            theme.warn(self, str(e)[:200], "خطأ"); return
        theme.info(self, f"تم تحديد حد الائتمان لـ {n} عميل", "تم"); self.reload()

    def imp(self):
        from . import import_dialog as imp
        if imp.run(self, self.user, "الوكلاء محلي (العملاء)", sv.import_customers): self.reload()

    def template(self):
        from . import import_dialog as imp
        head = ["اسم العميل", "اسم الشهرة", "الرقم الضريبي", "نوع المستلم", "المحافظة", "العنوان", "التليفون", "الكود القديم"]
        ex = [["شركة المهندس للتجارة والتوكيلات", "المهندس", "123456789", "شركة (B)", "القاهرة", "15 ش التحرير - الدقي", "01001234567", "2045"]]
        imp.save_template(self, "الوكلاء محلي", head, ex, notes=(
            "اسم العميل إجباري.",
            "لو الرقم الضريبي موجود قبل كده العميل بيتحدّث (ولو مفيش رقم ضريبي بيدوّر بالاسم).",
            "الرقم الضريبي أرقام بس — 9 أرقام للشركة، والرقم القومي 14 رقم للفرد.",
            "نوع المستلم: «شركة (B)» أو «فرد (P)».",
            "التليفون موبايل 11 رقم عشان رسايل الواتساب.",
            "الخانات الفاضية في عميل موجود مش بتمسح بياناته القديمة."), choices={"نوع المستلم": ["شركة (B)", "فرد (P)"]})