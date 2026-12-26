"""تصاريح البيع (المبيعات) + اعتماد التصاريح (الحسابات)."""
import datetime as dt
from PySide6.QtCore import Qt, QDate, QTimer
from PySide6.QtGui import QColor, QBrush, QShortcut, QKeySequence
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, QLineEdit, QDialog, QComboBox,
                               QDateEdit, QAbstractItemView, QLabel, QHeaderView, QGridLayout, QFrame, QInputDialog, QDoubleSpinBox)
from sqlalchemy import select, func
from .. import db, services as sv, cycle as cy
from ..models import Customer, Item, Permit
from . import theme, table_tools as tt
from . import cycle_widgets as cw
from .icons import icon
from .items_page import ItemPicker
from .invoices_page import num, fmt
from .customers_page import CustomerDialog

H = ["م", "كود الصنف", "الصنف", "المقاس", "الفرز", "اللون", "التون", "م/كرتونة", "الكراتين", "الأمتار م2", "سعر المتر", "خصم %", "الإجمالي"]
C_CODE, C_DESC, C_SIZE, C_SORT, C_COLOR, C_TONE, C_MPB, C_BOX, C_QTY, C_PRICE, C_DISC, C_TOT = range(1, 13)
EDITABLE = {C_CODE, C_TONE, C_BOX, C_PRICE, C_DISC}


class PermitEditor(QDialog):
    def __init__(self, user, permit_id=None, parent=None, channel="local", readonly=False):
        super().__init__(parent); self.user = user; self.pid = permit_id; self.channel = channel; self.rows = []; self._busy = False
        self.status = cy.P_DRAFT; self.number = ""; self.vat_rate = float(sv.get_setting("vat_rate", "14") or 14)
        self.export = channel == "export"; self.cur = "$" if self.export else "ج.م"
        if self.export:
            from .. import export_sales as ex
            self.vat_rate = 0.0; self.rate = ex.current_rate()["rate"]
        else: self.rate = 1.0
        self.can_price = sv.can(user, "price_edit")
        self.setWindowTitle("تصريح بيع"); self.resize(1420, 860)
        root = QVBoxLayout(self); root.setContentsMargins(24, 18, 24, 18); root.setSpacing(12)

        hd = QHBoxLayout(); tc = QVBoxLayout(); tc.setSpacing(2)
        cr = QLabel(f"المبيعات {cy.CHANNELS.get(channel, '')}  /  تصاريح البيع  /  تصريح"); cr.setObjectName("crumb"); tc.addWidget(cr)
        tr = QHBoxLayout(); self.hdr = theme.title("تصريح بيع جديد"); tr.addWidget(self.hdr)
        self.badge = QLabel("مسودة"); tr.addWidget(self.badge); tr.addStretch(); tc.addLayout(tr); hd.addLayout(tc); hd.addStretch()
        self.b_print = theme.btn("طباعة التصريح", "", self.do_print); self.b_print.setIcon(icon("print", "#334155"))
        self.b_save = theme.btn("حفظ كمسودة", "", lambda: self.save(False))
        self.b_submit = theme.btn("حفظ وإرسال للاعتماد", "primary", lambda: self.save(True)); self.b_submit.setIcon(icon("send", "white"))
        if self.export:
            self.b_submit.setText("حفظ واعتماد تصريح التصدير"); self.b_submit.setIcon(icon("check", "white"))
            self.setWindowTitle("تصريح مبيعات تصدير"); self.hdr.setText("تصريح تصدير جديد")
        if channel == "cash":
            self.b_submit.setText("اعتماد فوري (جاهز للصرف بالمخزن)"); self.b_submit.setIcon(icon("check", "white"))
            self.setWindowTitle("تصريح مبيعات نقدي"); self.hdr.setText("تصريح مبيعات نقدي جديد")
        for b in (self.b_print, self.b_save, self.b_submit): b.setMinimumHeight(44); hd.addWidget(b)
        root.addLayout(hd)

        self.reject_box, rl = theme.card("warnnote"); self.reject_lbl = QLabel(""); self.reject_lbl.setWordWrap(True); rl.addWidget(self.reject_lbl)
        self.reject_box.hide(); root.addWidget(self.reject_box)

        body = QHBoxLayout(); body.setSpacing(16); root.addLayout(body, 1)
        main = QVBoxLayout(); main.setSpacing(14); body.addLayout(main, 3)
        sidew = QWidget(); sidew.setFixedWidth(330); side = QVBoxLayout(sidew); side.setContentsMargins(0, 0, 0, 0); side.setSpacing(14); body.addWidget(sidew)

        df, dl = theme.card(); dl.addWidget(theme.h2("بيانات التصريح"))
        g = QGridLayout(); g.setHorizontalSpacing(14); g.setVerticalSpacing(6)
        self.cust = QComboBox(); self.cust.setEditable(True); self.cust.setInsertPolicy(QComboBox.NoInsert)
        self.cust.completer().setFilterMode(Qt.MatchContains); self.cust.completer().setCaseSensitivity(Qt.CaseInsensitive)
        self.cust.lineEdit().setPlaceholderText("اكتب اسم العميل أو الوكيل للبحث…"); self.load_customers()
        self.pick_cust = theme.btn("🔍 اختيار (F2)", "", self.choose_customer)   # قائمة بكل العملاء زي بحث الصنف
        self.add_cust = theme.btn("+ عميل", "", self.new_customer)
        self.date = QDateEdit(QDate.currentDate()); self.date.setCalendarPopup(True); self.date.setDisplayFormat("yyyy-MM-dd")
        self.pay = QComboBox(); self.pay.addItems(["آجل", "نقدي"] if channel != "cash" else ["نقدي"])
        self.stype = QComboBox()
        if self.export:
            from ..export_sales import EXPORT_TYPES
            self.stype.addItems(EXPORT_TYPES); self.pay.clear(); self.pay.addItems(["تحويل بنكي", "مقدم", "آجل"])
        else: self.stype.addItems(cy.SALE_TYPES)
        self.notes = QLineEdit(); self.notes.setPlaceholderText("ملاحظات (مكان التسليم، رقم التليفون…)")
        lab = lambda t: (lambda l: (l.setStyleSheet("color:#334155;font-weight:600"), l)[1])(QLabel(t))
        ch = QHBoxLayout(); ch.addWidget(self.cust, 1); ch.addWidget(self.pick_cust); ch.addWidget(self.add_cust)
        g.addWidget(lab("العميل / الوكيل"), 0, 0, 1, 2); g.addLayout(ch, 1, 0, 1, 2); g.addWidget(lab("التاريخ"), 0, 2); g.addWidget(self.date, 1, 2)
        if channel in ("cash", "export"):
            pw = QHBoxLayout(); pw.addWidget(self.pay); pw.addWidget(self.stype, 1)
            g.addWidget(lab("الدفع / نوع التصريح" if self.export else "الدفع / نوع البيع"), 2, 0); g.addLayout(pw, 3, 0)
        else:
            g.addWidget(lab("الدفع"), 2, 0); g.addWidget(self.pay, 3, 0)
        g.addWidget(lab("ملاحظات"), 2, 1, 1, 2); g.addWidget(self.notes, 3, 1, 1, 2)
        dl.addLayout(g)
        # الحقول الإضافية اللي عرّفها المستخدم للتصريح
        from .. import custom_fields as _cf
        self._cf = {}
        _defs = _cf.get_defs("permit")
        if _defs:
            cg = QGridLayout(); cg.setHorizontalSpacing(14); cg.setVerticalSpacing(6)
            for _i, _lbl in enumerate(_defs):
                _w = QLineEdit(); self._cf[_lbl] = _w
                cg.addWidget(lab(_lbl), (_i // 2) * 2, _i % 2); cg.addWidget(_w, (_i // 2) * 2 + 1, _i % 2)
            dl.addLayout(cg)
        main.addWidget(df)

        itf, il = theme.card(); ih = QHBoxLayout(); self.items_title = theme.h2("الأصناف"); ih.addWidget(self.items_title); ih.addStretch()
        self.scan = QLineEdit(); self.scan.setObjectName("scan"); self.scan.setPlaceholderText("اكتب كود الصنف أو امسح الباركود… (F2 للبحث)")
        self.scan.setMinimumWidth(340); self.scan.setMinimumHeight(40); self.scan.returnPressed.connect(self.scan_add); ih.addWidget(self.scan); il.addLayout(ih)
        bar = QHBoxLayout()
        self.b_add = theme.btn("+ سطر", "", lambda: self.add_row()); self.b_find = theme.btn("بحث عن صنف (F2)", "", self.find_item)
        self.b_edit = theme.btn("✎ تعديل السطر", "", self.edit_row); self.b_del = theme.btn("حذف السطر", "danger", self.del_row)
        for b in (self.b_add, self.b_find, self.b_edit, self.b_del): bar.addWidget(b)
        if self.export:        # زرار مخصّص لأصناف التصدير (أول وتاني بالدولار) في تصريح التصدير
            self.b_export_items = theme.btn("📦 أصناف التصدير (F2)", "blue", self.find_item); bar.addWidget(self.b_export_items)
        bar.addStretch(); bar.addWidget(theme.hint("اكتب عدد الكراتين والأمتار بتتحسب لوحدها (الكراتين × متر الكرتونة).")); il.addLayout(bar)
        self.t = QTableWidget(0, len(H)); self.t.setHorizontalHeaderLabels(H); self.t.setAlternatingRowColors(True)
        self.t.verticalHeader().setVisible(False); self.t.setSelectionBehavior(QAbstractItemView.SelectRows); self.t.verticalHeader().setDefaultSectionSize(38)
        for i, w in enumerate((30, 128, 200, 66, 52, 62, 60, 62, 68, 80, 76, 50, 92)): self.t.setColumnWidth(i, w)
        self.t.horizontalHeader().setSectionResizeMode(C_DESC, QHeaderView.Stretch)
        self.t.itemChanged.connect(self.changed); il.addWidget(self.t, 1); main.addWidget(itf, 1)
        QShortcut(QKeySequence("F2"), self, self.f2)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED};font-weight:600"); self.err.setWordWrap(True); main.addWidget(self.err)

        sf, sl = theme.card(); sl.addWidget(theme.h2("ملخص التصريح")); self.lbl = {}
        for k, t in (("boxes", "إجمالي الكراتين"), ("meters", "إجمالي الأمتار م2"), ("sub", "الإجمالي قبل الخصم"), ("disc", "الخصم"),
                     ("net", "قبل الضريبة"), ("vat", f"الضريبة {self.vat_rate:g}%")):
            r = QHBoxLayout(); a = QLabel(t); a.setStyleSheet("color:#475569"); r.addWidget(a); r.addStretch()
            l = QLabel("0"); l.setStyleSheet("font-weight:600"); r.addWidget(l); self.lbl[k] = l; sl.addLayout(r)
        ln = QFrame(); ln.setFixedHeight(1); ln.setStyleSheet("background:#CBD5E1"); sl.addWidget(ln)
        r = QHBoxLayout(); a = QLabel("الإجمالي"); a.setStyleSheet("font-weight:bold"); r.addWidget(a); r.addStretch()
        self.lbl["tot"] = QLabel("0.00"); self.lbl["tot"].setStyleSheet(f"font-weight:bold;font-size:15pt;color:{theme.PRIMARY}"); r.addWidget(self.lbl["tot"]); sl.addLayout(r)
        if self.export:
            r = QHBoxLayout(); a = QLabel("سعر الصرف (سعر الشهر)"); a.setStyleSheet("color:#475569"); r.addWidget(a); r.addStretch()
            self.rate_lbl = QLabel(""); self.rate_lbl.setStyleSheet("font-weight:bold;color:#1D4ED8")
            self.rate_lbl.setToolTip("بيتاخد تلقائي من «سعر صرف العملة (الدولار)» — مش بيتغيّر من التصريح"); r.addWidget(self.rate_lbl); sl.addLayout(r)
            self.rate_note = QLabel(""); self.rate_note.setWordWrap(True); self.rate_note.setStyleSheet("color:#64748B;font-size:8.5pt"); sl.addWidget(self.rate_note)
            r = QHBoxLayout(); a = QLabel("الإجمالي المعادل (ج.م)"); a.setStyleSheet("color:#475569"); r.addWidget(a); r.addStretch()
            l = QLabel(""); l.setStyleSheet("font-weight:bold;color:#1D4ED8"); r.addWidget(l); self.lbl["egp"] = l; sl.addLayout(r)
            nt = QLabel("ملاحظة نظام التصدير: الشحنة معفاة بالكامل من ضريبة القيمة المضافة (VAT 14%) وفقًا لقوانين التجارة الخارجية والتصدير.")
            nt.setWordWrap(True); nt.setStyleSheet("background:#ECFDF5;color:#065F46;border-radius:8px;padding:8px;font-size:9pt"); sl.addWidget(nt)
        side.addWidget(sf)

        cf, cl = theme.card(); self.c_name = QLabel("اختار العميل"); self.c_name.setStyleSheet("font-weight:bold"); self.c_name.setWordWrap(True); cl.addWidget(self.c_name)
        self.c_gov = theme.hint(""); cl.addWidget(self.c_gov); self.c_bal = QLabel("—"); self.c_lim = QLabel("—")
        for t, l in ((("الدولة (Destination)", self.c_bal), ("كود الوكيل", self.c_lim)) if self.export else (("الرصيد الحالي (آجل)", self.c_bal), ("حد الائتمان", self.c_lim))):
            r = QHBoxLayout(); a = QLabel(t); a.setStyleSheet("color:#475569"); r.addWidget(a); r.addStretch(); l.setStyleSheet("font-weight:600"); r.addWidget(l); cl.addLayout(r)
        self.c_warn = QLabel(""); self.c_warn.setWordWrap(True); self.c_warn.setStyleSheet(f"color:{theme.RED};font-size:9pt"); cl.addWidget(self.c_warn)
        side.addWidget(cf)
        self.flow = theme.hint("الدورة: المبيعات تعمل التصريح ← الحسابات تعتمد ← المخزن يصرف (إذن مخزن + إذن تسليم) ← بوابة الأمن ← المراجعة ← الفاتورة")
        if self.export:
            self.flow.setText("الدورة: التصدير يعمل التصريح ويعتمده ← مخزن التصدير يعمل إذن CPS ← مكتب الأمن ← فواتير التصدير"); self.add_cust.hide()
        elif channel == "cash":
            self.flow.setText("الدورة: التصريح النقدي بيتعتمد فوري ← المخزن يصرف ← مكتب الأمن ← المراجعة ← الفاتورة")
        side.addWidget(self.flow); side.addStretch()
        self.cust.currentIndexChanged.connect(self.update_customer)
        if self.export: self.date.dateChanged.connect(self._date_changed); self._date_changed()

        if permit_id: self.load(permit_id)
        else: self.add_row(); self.b_print.setEnabled(False)
        perm = {"cash": "cash_sales", "export": "export_sales"}.get(channel, "permits")
        if readonly or not (sv.can(user, perm) or sv.can(user, "permits")) or self.status not in (cy.P_DRAFT, cy.P_REJECTED): self.set_readonly()
        self.set_badge(); self.update_customer()

    # ---------------- بيانات
    def load_customers(self, select_id=None):
        self.cust.clear()
        with db.session() as s:
            if self.export:
                from ..export_sales import agent_label
                rows = list(s.scalars(select(Customer).where(Customer.active == True, Customer.kind == "export")))  # noqa
                rows.sort(key=lambda c: (len(c.old_code or ""), c.old_code or ""))
                for c in rows: self.cust.addItem(agent_label(c), c.id)
                rows = []
            else:
                rows = s.scalars(select(Customer).where(Customer.active == True, Customer.kind != "export").order_by(Customer.name))  # noqa
            for c in rows:
                self.cust.addItem(c.name + (f"  ({c.nickname})" if c.nickname and c.nickname != c.name else "") + (f"  — {c.governorate}" if c.governorate else ""), c.id)
        self.cust.setCurrentIndex(-1)
        if select_id: self.cust.setCurrentIndex(self.cust.findData(select_id))

    def new_customer(self):
        if CustomerDialog(self).exec():
            with db.session() as s: cid = s.scalar(select(func.max(Customer.id)))
            self.load_customers(cid)

    def load(self, pid):
        p = cy.get_permit(pid); self.number, self.status = p.number, p.status
        self.hdr.setText(f"{'تصريح تصدير' if self.export else 'تصريح بيع'} {p.number}"); self.cust.setCurrentIndex(self.cust.findData(p.customer_id))
        if self.cust.currentIndex() < 0: self.cust.addItem(p.customer.name, p.customer_id); self.cust.setCurrentIndex(self.cust.count() - 1)
        self.date.setDate(QDate(p.date.year, p.date.month, p.date.day)); self.pay.setCurrentText(p.payment); self.notes.setText(p.notes)
        self.stype.setCurrentText(p.sale_type or "بيع عادي")
        if self._cf:
            from .. import custom_fields as _cf
            _ex = _cf.read(p)
            for _lbl, _w in self._cf.items(): _w.setText(str(_ex.get(_lbl, "")))
        for l in p.lines:
            r = self.add_row(blocked=True); self.rows[r] = dict(item_id=l.item_id, mpb=l.m_per_box)
            for c, v in ((C_CODE, l.code), (C_DESC, l.description), (C_SIZE, l.size), (C_SORT, l.sorting), (C_COLOR, l.color), (C_TONE, l.tone),
                         (C_MPB, fmt(l.m_per_box, 3)), (C_BOX, fmt(l.boxes, 3)), (C_QTY, fmt(l.qty)), (C_PRICE, fmt(l.unit_price)),
                         (C_DISC, fmt(l.discount_pct, 3)), (C_TOT, fmt(l.total))):
                self.put(r, c, v)
        if self.export and getattr(p, "rate", 0):                      # التصريح بيفتح بالسعر اللي اتحفظ بيه
            self._set_rate(p.rate); self.rate_note.setText("السعر المحفوظ مع التصريح")
        if p.status == cy.P_REJECTED and p.reject_reason:
            self.reject_lbl.setText(f"⚠ التصريح مرفوض من الحسابات ({p.approved_by}): {p.reject_reason}\nعدّله واحفظه وابعته للاعتماد تاني."); self.reject_box.show()
        if p.status in (cy.P_DRAFT, cy.P_REJECTED): self.add_row(blocked=True)
        self.totals()

    def _usd_price(self, it):
        """سعر التصدير: سعر الصنف بالدولار لو متسجّل، وإلا من «قائمة أسعار التصدير» (مقاس + مواصفات + فرز + لون)"""
        if it.price_usd: return it.price_usd
        from .. import export_sales as ex
        p, _ = ex.export_price_for(it)
        return p

    def _set_rate(self, v):
        self.rate = v; self.rate_lbl.setText(f"{v:,.2f} ج.م / $"); self.totals()

    def _date_changed(self, *_):
        """تصريح جديد: لما التاريخ يتغيّر لشهر تاني ياخد سعر الشهر ده"""
        if not self.export or self.pid: return
        from .. import export_sales as ex
        m = ex.current_rate(self.date.date().toPython()); self._set_rate(m["rate"])
        self.rate_note.setText(f"سعر شهر {ex.month_label(m['month'])}" if m["month_ok"] else
                               f"⚠ لسه متسجلش سعر لشهر {ex.month_label(m['month'])} — ده آخر سعر متسجل؛ المسؤول يسجّل سعر الشهر من «سعر صرف العملة»")

    def set_readonly(self):
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        for w in (self.cust, self.pick_cust, self.add_cust, self.date, self.pay, self.stype, self.notes, self.scan, self.b_add, self.b_find, self.b_edit, self.b_del, self.b_save, self.b_submit):
            w.setEnabled(False)
        self.b_save.hide(); self.b_submit.hide()

    def set_badge(self):
        bg, fg = cw.STATUS_STYLE.get(self.status, ("#F1F5F9", "#334155"))
        self.badge.setText(f"{self.number}  ·  {self.status}" if self.number else self.status)
        self.badge.setStyleSheet(f"background:{bg};color:{fg};border-radius:11px;padding:4px 12px;font-weight:600")

    # ---------------- السطور
    def add_row(self, blocked=False):
        r = self.t.rowCount(); self._busy = True; self.t.insertRow(r)
        for c in range(len(H)):
            it = QTableWidgetItem(""); it.setTextAlignment(Qt.AlignCenter if c != C_DESC else Qt.AlignVCenter | Qt.AlignRight)
            if c not in EDITABLE: it.setFlags(it.flags() & ~Qt.ItemIsEditable); it.setBackground(QBrush(QColor("#F3F4F8")))
            self.t.setItem(r, c, it)
        self.t.item(r, 0).setText(str(r + 1)); self.rows.append(dict(item_id=None, mpb=0)); self._busy = False
        if not blocked: self.t.setCurrentCell(r, C_CODE)
        return r

    def edit_row(self):
        r = self.t.currentRow()
        if r < 0: theme.info(self, "اختار السطر اللي عايز تعدّله الأول"); return
        d = ItemPicker(self, "", export=self.export)
        if d.exec() and d.picked: self.fill_item(r, d.picked)   # يستبدل صنف السطر الحالي

    def del_row(self):
        r = self.t.currentRow()
        if r < 0: return
        self.t.removeRow(r); self.rows.pop(r)
        for i in range(self.t.rowCount()): self.t.item(i, 0).setText(str(i + 1))
        if not self.rows: self.add_row()
        self.totals()

    def put(self, r, c, text):
        self._busy = True; self.t.item(r, c).setText(str(text)); self._busy = False

    def fill_item(self, r, item_id):
        with db.session() as s:
            it = s.get(Item, item_id)
            if self.export and sv.canon_sorting(it.sorting) not in ("أول", "ثاني"):
                theme.warn(self, f"الصنف {it.code} فرزه «{it.sorting}».\nالتصدير فرز أول وثاني بس — مفيش تجاري ولا رابع."); return False
            self.rows[r] = dict(item_id=it.id, mpb=it.meters_per_box or 0)
            for c, v in ((C_CODE, it.code), (C_DESC, " ".join(x for x in (it.kind, it.name) if x)), (C_SIZE, it.size), (C_SORT, it.sorting),
                         (C_COLOR, it.color), (C_MPB, fmt(it.meters_per_box or 0, 3)),
                         (C_PRICE, fmt(self._usd_price(it) if self.export else (it.price or 0))), (C_DISC, "0")):
                self.put(r, c, v)
            f = self.t.item(r, C_PRICE).flags(); ok = self.can_price or self.export or not it.price
            self._busy = True; self.t.item(r, C_PRICE).setFlags(f | Qt.ItemIsEditable if ok else f & ~Qt.ItemIsEditable); self._busy = False
        if not num(self.t.item(r, C_BOX).text()): self.put(r, C_BOX, "1")
        self.recalc(r); self.t.setCurrentCell(r, C_BOX)
        if r == self.t.rowCount() - 1: self.add_row(blocked=True)

    def choose_customer(self):
        from .cycle_widgets import PickFromList
        items = [(self.cust.itemText(i), self.cust.itemData(i)) for i in range(self.cust.count())]
        d = PickFromList(self, "اختار العميل / الوكيل", items, "ابحث باسم العميل / الوكيل…")
        if d.exec() and d.picked is not None:
            idx = self.cust.findData(d.picked)
            if idx >= 0: self.cust.setCurrentIndex(idx)

    def f2(self):
        """F2: لو التركيز على خانة العميل → قائمة العملاء، غير كده → بحث الصنف."""
        if self.cust.hasFocus() or self.cust.lineEdit().hasFocus(): self.choose_customer()
        else: self.find_item()

    def find_item(self, text=""):
        d = ItemPicker(self, text if isinstance(text, str) else "", export=self.export)
        if not d.exec(): return
        ids = d.picked_ids or ([d.picked] if d.picked else [])
        for iid in ids:                               # ينزّل كل الأصناف المحدّدة في أسطر فاضية
            r = next((i for i in range(self.t.rowCount()) if not self.t.item(i, C_CODE).text().strip()), None)
            if r is None: r = self.add_row()
            self.fill_item(r, iid)

    def scan_add(self):
        text = self.scan.text().strip()
        if not text: return
        with db.session() as s:
            found = s.scalar(select(Item.id).where((func.upper(Item.code) == text.upper()) | (Item.gs1 == text)))
        r = next((i for i in range(self.t.rowCount()) if not self.t.item(i, C_CODE).text().strip()), None)
        if r is None: r = self.add_row()
        if found: self.fill_item(r, found)
        else:
            d = ItemPicker(self, text, export=self.export)
            if d.exec() and d.picked: self.fill_item(r, d.picked)
        self.scan.clear(); self.scan.setFocus()

    def changed(self, it):
        if self._busy: return
        r, c = it.row(), it.column()
        if c == C_CODE:
            code = it.text().strip()
            if not code: return
            with db.session() as s: found = s.scalar(select(Item.id).where(func.upper(Item.code) == code.upper()))
            def later():
                if found: self.fill_item(r, found)
                else:
                    d = ItemPicker(self, code, export=self.export)
                    if d.exec() and d.picked: self.fill_item(r, d.picked)
                    else: self.put(r, C_CODE, "")
            QTimer.singleShot(0, later); return
        self.recalc(r)

    def recalc(self, r):
        qty = cy.m2(num(self.t.item(r, C_BOX).text()), self.rows[r]["mpb"])
        self.put(r, C_QTY, fmt(qty))
        c = sv.calc_line(qty, num(self.t.item(r, C_PRICE).text()), num(self.t.item(r, C_DISC).text()), self.vat_rate)
        self.put(r, C_TOT, fmt(c["total"])); self.totals()

    def line_data(self):
        out = []
        for r in range(self.t.rowCount()):
            g = lambda c: self.t.item(r, c).text()
            if not g(C_CODE).strip(): continue
            out.append(dict(item_id=self.rows[r]["item_id"], code=g(C_CODE), description=g(C_DESC), size=g(C_SIZE), sorting=g(C_SORT),
                            color=g(C_COLOR), tone=g(C_TONE), m_per_box=self.rows[r]["mpb"], boxes=num(g(C_BOX)),
                            qty=num(g(C_QTY)), unit_price=num(g(C_PRICE)), discount_pct=num(g(C_DISC)), vat_rate=self.vat_rate))
        return out

    def totals(self):
        ls = self.line_data(); calc = [sv.calc_line(l["qty"], l["unit_price"], l["discount_pct"], l["vat_rate"]) for l in ls if l["qty"] > 0]
        t = sv.calc_totals(calc)
        self.lbl["boxes"].setText(fmt(sum(l["boxes"] for l in ls), 3) or "0"); self.lbl["meters"].setText(fmt(sum(l["qty"] for l in ls)))
        self.lbl["sub"].setText(fmt(t["subtotal"])); self.lbl["disc"].setText(fmt(t["discount"])); self.lbl["net"].setText(fmt(t["net"]))
        self.lbl["vat"].setText(fmt(t["vat"])); self.lbl["tot"].setText(fmt(t["total"]) + " " + self.cur)
        if self.export: self.lbl["egp"].setText(fmt(t["total"] * self.rate) + " ج.م")
        self.items_title.setText(f"الأصناف  ({len(ls)} صنف)"); self.total = t["total"]; self.check_credit()

    def update_customer(self, *_):
        cid = self.cust.currentData()
        if not cid: self.c_name.setText("اختار العميل"); self.c_gov.setText(""); self.c_bal.setText("—"); self.c_lim.setText("—"); self.c_warn.setText(""); self.ci = None; return
        if self.export:
            with db.session() as s: c = s.get(Customer, cid)
            self.c_name.setText(c.name); self.c_gov.setText(" · ".join(x for x in (c.country, c.address) if x))
            self.c_bal.setText(c.country or "—"); self.c_lim.setText(f"#{c.old_code}"); self.c_warn.setText(""); self.ci = None; return
        self.ci = sv.customer_balance(cid)
        with db.session() as s: gov = (s.get(Customer, cid).governorate or "")
        self.c_name.setText(self.ci["name"]); self.c_gov.setText(" · ".join(x for x in (gov, self.ci["tax_id"]) if x))
        self.c_bal.setText(f"{self.ci['balance']:,.2f} ج.م"); self.c_lim.setText(f"{self.ci['limit']:,.2f} ج.م" if self.ci["limit"] else "مفيش حد")
        self.check_credit()

    def check_credit(self):
        ci = getattr(self, "ci", None)
        if not ci or not ci["limit"] or self.pay.currentText() != "آجل": self.c_warn.setText(""); return
        after = ci["balance"] + getattr(self, "total", 0)
        self.c_warn.setText(f"⚠ بعد التصريح ده الرصيد ({after:,.0f}) هيعدّي حد الائتمان ({ci['limit']:,.0f})" if after > ci["limit"] else "")

    # ---------------- حفظ
    def save(self, submit):
        self.err.setText("")
        try:
            pid = cy.save_permit(dict(date=self.date.date().toPython(), customer_id=self.cust.currentData(), payment=self.pay.currentText(),
                                      notes=self.notes.text().strip(), channel=self.channel, sale_type=self.stype.currentText(),
                                      currency="USD" if self.export else "EGP", rate=self.rate),
                                 self.line_data(), self.user.username, self.pid, submit and self.channel not in ("cash", "export"))
            if submit and self.channel in ("cash", "export"): cy.instant_approve(pid, self.user.username)
        except ValueError as e:
            self.err.setText(str(e)); return
        if self._cf:
            from .. import custom_fields as _cf
            with db.session() as _s:
                _p = _s.get(Permit, pid)
                if _p is not None:
                    _p.extra = _cf.dump({_lbl: _w.text().strip() for _lbl, _w in self._cf.items()}); _s.commit()
        self.pid = pid; p = cy.get_permit(pid); self.number, self.status = p.number, p.status
        if self.channel in ("cash", "export"):
            msg = " واتعتمد — جاهز للصرف في المخزن." if submit else " كمسودة."
        else:
            msg = " واتبعت للحسابات للاعتماد." if submit else " كمسودة."
        theme.info(self, f"اتحفظ التصريح {p.number}" + msg, "تم")
        self.accept()

    def do_print(self):
        if self.pid: print_permit(self, self.pid)


def print_permit(parent, pid):
    p = cy.get_permit(pid); c = p.customer
    rows = [(l.line_no, l.code, l.description, l.size, l.sorting, l.tone, fmt(l.m_per_box, 3), fmt(l.boxes, 3), fmt(l.qty), fmt(l.unit_price),
             fmt(l.discount_pct, 3), fmt(l.total)) for l in p.lines]
    meta = [("العميل / الوكيل", c.name), ("المحافظة", c.governorate), ("الرقم الضريبي", c.tax_id), ("التاريخ", f"{p.date:%Y-%m-%d}"),
            ("الدفع", p.payment), ("الحالة", p.status), ("أنشأه", p.created_by),
            ("الاعتماد", f"{p.approved_by}  {p.approved_at:%Y-%m-%d %H:%M}" if p.approved_at else "—"), ("ملاحظات", p.notes)]
    tots = [("إجمالي الكراتين", fmt(p.boxes, 3)), ("إجمالي الأمتار", fmt(p.meters)), ("قبل الضريبة", fmt(p.subtotal - p.discount)),
            ("الضريبة", fmt(p.vat)), ("الإجمالي", fmt(p.total) + " ج.م")]
    h = cw.document_html("تصريح بيع", p.number, meta, ["م", "الكود", "الصنف", "المقاس", "الفرز", "التون", "م/كرتونة", "كراتين", "م2", "السعر", "خصم%", "الإجمالي"],
                         rows, tots, ("المبيعات", "الحسابات", "مدير المبيعات"))
    tt.print_html(parent, f"تصريح {p.number}", h, landscape=False)


PERMIT_COLS = [("number", "b"), ("date", "d"), ("customer", "r"), ("governorate", ""), ("boxes", "n"), ("meters", "n"), ("before_tax", "m"),
               ("total", "m"), ("status", "s"), ("created_by", ""), ("approved_by", ""), ("reject_reason", "r")]
PERMIT_HEAD = ["رقم التصريح", "التاريخ", "العميل / الوكيل", "المحافظة", "الكراتين", "الأمتار م2", "قبل الضريبة", "الإجمالي", "الحالة",
               "المسؤول", "اعتمده / رفضه", "ملاحظة الرفض", "إجراءات"]


class PermitsPage(QWidget):
    """تصاريح البيع — صفحة المبيعات"""
    CHANNEL = "local"; TITLE = "تصاريح مبيعات آجل"; COLOR = None
    SUB = "التصريح بيتعمل من المبيعات ويروح للحسابات تعتمده قبل ما المخزن يصرف"

    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        self.can_edit = sv.can(user, "permits") or sv.can(user, {"cash": "cash_sales", "export": "export_sales"}.get(self.CHANNEL, "permits"))
        self.b_new = theme.btn("+ إنشاء تصريح", "primary", self.new) if self.can_edit else None
        v.addWidget(cw.banner(self.TITLE, self.SUB, [self.b_new, theme.btn("تحديث", "", self.reload)], self.COLOR))
        self.k = cw.Kpis(6); v.addWidget(self.k)
        bar = QHBoxLayout(); self.q = cw.search_box("بحث برقم التصريح / اسم العميل…", self.reload); bar.addWidget(self.q, 1)
        self.dr = cw.DateRange(30, on_change=self.reload); bar.addWidget(self.dr)
        self.st = cw.combo([cy.P_DRAFT, cy.P_PENDING, cy.P_APPROVED, cy.P_REJECTED, cy.P_PARTIAL, cy.P_DONE, cy.P_CANCEL], "كل الحالات")
        self.st.currentIndexChanged.connect(self.reload); bar.addWidget(self.st)
        bar.addWidget(theme.btn("اليوم", "", self.dr.today)); v.addLayout(bar)
        b2 = QHBoxLayout()
        b2.addWidget(theme.btn("فتح / تعديل", "", self.open))
        if self.can_edit:
            b2.addWidget(theme.btn("إرسال للاعتماد", "green", self.submit)); b2.addWidget(theme.btn("حذف مسودة", "", self.delete))
            b2.addWidget(theme.btn("إلغاء / إقفال الباقي", "danger", self.cancel))
        b2.addWidget(theme.btn("طباعة التصريح", "", self.print_one)); b2.addStretch()
        self.sum = theme.hint(""); b2.addWidget(self.sum)
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, self.TITLE)))
        b2.addWidget(theme.btn("طباعة القائمة", "", lambda: tt.print_view(self, self.t, self.TITLE, self.dr.text()))); v.addLayout(b2)
        self.t = cw.table(PERMIT_HEAD, (110, 100, 260, 100, 80, 90, 120, 120, 140, 100, 110)); v.addWidget(self.t, 1)
        self.t.doubleClicked.connect(lambda *_: self.open()); self.reload()

    def reload(self, *_):
        d1, d2 = self.dr.range()
        rows = cy.permits_list(d1, d2, self.st.currentData(), self.q.text(), self.CHANNEL)
        cw.fill(self.t, rows, PERMIT_COLS); cw.add_actions(self.t, rows, self.row_actions)
        s = cy.permit_stats(self.CHANNEL)
        self.k.set([("إجمالي التصاريح", s["total"], "#0F172A"), ("مسودات", s["draft"], "#475569"), ("بانتظار الاعتماد", s["pending"], theme.AMBER),
                    ("معتمدة ماليًا", s["approved"], theme.GREEN), ("كراتين النهارده", s["today_boxes"], "#1D4ED8"), ("أمتار النهارده م2", s["today_meters"], theme.PRIMARY)])
        self.sum.setText(f"{len(rows)} تصريح — {sum(r['total'] for r in rows if r['status'] != cy.P_CANCEL):,.2f} ج.م")

    def new(self):
        PermitEditor(self.user, None, self, self.CHANNEL).exec(); self.reload()

    def open(self, pid=None):
        pid = pid or cw.current_id(self.t)
        if not pid: theme.info(self, "اختار تصريح الأول"); return
        PermitEditor(self.user, pid, self, self.CHANNEL).exec(); self.reload()

    def view(self, pid):
        PermitEditor(self.user, pid, self, self.CHANNEL, readonly=True).exec()

    def row_actions(self, r):
        """👁 معاينة دايمًا — ✏️ تعديل للمسودة والمرفوض بس — 🖨 طباعة"""
        editable = self.can_edit and r["status"] in (cy.P_DRAFT, cy.P_REJECTED)
        return [("view", lambda: self.view(r["id"])), ("edit", (lambda: self.open(r["id"])) if editable else None),
                ("print", lambda: print_permit(self, r["id"]))]

    def submit(self):
        ids = cw.selected_ids(self.t)
        if not ids: theme.info(self, "اختار تصريح أو أكتر"); return
        n = cy.submit_permits(ids, self.user.username); theme.info(self, f"اتبعت {n} تصريح للحسابات للاعتماد.", "تم"); self.reload()

    def delete(self):
        pid = cw.current_id(self.t)
        if pid and theme.ask(self, "حذف التصريح ده نهائي؟"):
            try: cy.delete_permit(pid)
            except ValueError as e: theme.warn(self, str(e))
            self.reload()

    def cancel(self):
        pid = cw.current_id(self.t)
        if not pid: return
        if not theme.ask(self, "إلغاء التصريح؟\n(لو اتصرف منه جزء، الباقي بس اللي هيتقفل)"): return
        try:
            r = cy.cancel_permit(pid, self.user.username)
            theme.info(self, "اتقفل الباقي من التصريح." if r == "closed" else "التصريح اتلغى.", "تم")
        except ValueError as e: theme.warn(self, str(e))
        self.reload()

    def print_one(self):
        pid = cw.current_id(self.t)
        if pid: print_permit(self, pid)

    def refresh(self): self.reload()


# ====================================================================== اعتماد التصاريح (الحسابات)
class ApprovalPage(QWidget):
    CHANNEL = "local"; TITLE = "اعتماد تصاريح البيع المحلي"

    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        v.addWidget(cw.banner(self.TITLE, "مراجعة مالية: رصيد العميل وحد الائتمان قبل الاعتماد — والوردية المسائية = اللي اتبعت بعد الساعة 3",
                              [theme.btn("تحديث", "", self.reload)], color="#1E3A8A"))
        self.k = cw.Kpis(6); v.addWidget(self.k)
        # تبويبات الحالة بعدّادات
        self.STATUSES = [cy.P_PENDING, cy.P_APPROVED, cy.P_REJECTED, "الكل"]
        self._status = cy.P_PENDING; self.tabs = {}
        tb = QHBoxLayout(); tb.setSpacing(6)
        for stt in self.STATUSES:
            btn = theme.btn(stt, "", lambda _=False, s=stt: self._set_status(s)); btn.setMinimumHeight(38)
            self.tabs[stt] = btn; tb.addWidget(btn)
        tb.addStretch(); v.addLayout(tb)
        bar = QHBoxLayout(); self.q = cw.search_box("بحث برقم التصريح / العميل…", self.reload); bar.addWidget(self.q, 1)
        self.shift = QComboBox(); self.shift.addItems(["كل الورديات", "الوردية الصباحية", "الوردية المسائية (بعد 3)"]); self.shift.currentIndexChanged.connect(self.reload)
        self.dr = cw.DateRange(0, all_dates=True, on_change=self.reload)
        for w in (self.shift, self.dr): bar.addWidget(w)
        v.addLayout(bar)
        b2 = QHBoxLayout()
        b2.addWidget(theme.btn("🔍 فحص", "", self.inspect))
        self.b_ok = theme.btn("✓ اعتماد المحدد", "green", self.approve); b2.addWidget(self.b_ok)
        self.b_all = theme.btn("اعتماد كل الظاهر", "", self.approve_all); b2.addWidget(self.b_all)
        self.b_rej = theme.btn("✗ رفض", "danger", self.reject); b2.addWidget(self.b_rej)
        b2.addWidget(theme.btn("طباعة التصريح", "", lambda: cw.current_id(self.t) and print_permit(self, cw.current_id(self.t))))
        b2.addStretch(); self.sum = theme.hint(""); b2.addWidget(self.sum)
        b2.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, self.TITLE)))
        b2.addWidget(theme.btn("طباعة القائمة", "", lambda: tt.print_view(self, self.t, self.TITLE, self.shift.currentText()))); v.addLayout(b2)
        self.t = cw.table(["رقم التصريح", "وقت الإرسال", "العميل / الوكيل", "العنوان / المحافظة", "الكراتين", "الأمتار م2", "الإجمالي", "رصيد العميل",
                           "حد الائتمان", "الرصيد بعد التصريح", "حالة وسجل الاعتماد", "المسؤول", "إجراءات"], (110, 135, 215, 140, 75, 85, 115, 115, 105, 135, 175, 90))
        v.addWidget(self.t, 1); self.t.doubleClicked.connect(lambda *_: self.inspect()); self._set_status(cy.P_PENDING)

    def _set_status(self, s):
        self._status = s
        for stt, btn in self.tabs.items():
            on = stt == s
            btn.setStyleSheet("QPushButton{background:#1E3A8A;color:white;font-weight:700;border-radius:8px;padding:6px 14px}" if on
                              else "QPushButton{background:#EEF2FF;color:#1E3A8A;border:1px solid #C7D2FE;border-radius:8px;padding:6px 14px}")
        self.reload()

    def reload(self, *_):
        ev = {0: None, 1: False, 2: True}[self.shift.currentIndex()]
        d1, d2 = self.dr.range()
        allr = cy.permits_list(d1, d2, "", self.q.text(), self.CHANNEL, evening=ev)
        # عدّادات التبويبات
        cnt = {}
        for r in allr: cnt[r["status"]] = cnt.get(r["status"], 0) + 1
        for stt, btn in self.tabs.items():
            n = len(allr) if stt == "الكل" else cnt.get(stt, 0)
            btn.setText(f"{stt} ({n})")
        rows = allr if self._status == "الكل" else [r for r in allr if r["status"] == self._status]
        cache = {}
        for r in rows:
            if r["customer_id"] not in cache: cache[r["customer_id"]] = sv.customer_balance(r["customer_id"])
            ci = cache[r["customer_id"]]; r["bal"] = ci["balance"]; r["lim"] = ci["limit"]
            r["after"] = ci["balance"] + (r["total"] if r["payment"] == "آجل" and r["status"] == cy.P_PENDING else 0)
        def _rec(r):  # حالة + سجل الاعتماد في عمود واحد
            if r["status"] == cy.P_APPROVED and r["approved_by"]:
                return f"● {r['status']} — {r['approved_by']}" + (f"  {r['approved_at']:%Y-%m-%d %H:%M}" if r.get("approved_at") else "")
            if r["status"] == cy.P_REJECTED:
                return f"● {r['status']}" + (f" — {r['reject_reason']}" if r.get("reject_reason") else "")
            return "● " + r["status"]
        cw.fill(self.t, rows, [("number", "b"), (lambda r: r["submitted_at"] or r["created_at"], "t"), ("customer", "r"),
                               (lambda r: r.get("governorate") or "—", ""), ("boxes", "n"),
                               ("meters", "n"), ("total", "m"), ("bal", "m"), (lambda r: f"{r['lim']:,.2f}" if r["lim"] else "مفيش حد", ""),
                               ("after", "m"), ("status", "s"), ("created_by", "")])
        # عمود «حالة وسجل الاعتماد» (العمود 10) بنص مجمّع
        for i, r in enumerate(rows):
            self.t.item(i, 10).setText(_rec(r))
        cw.add_actions(self.t, rows, lambda r: [("view", lambda: PermitEditor(self.user, r["id"], self, self.CHANNEL, readonly=True).exec()),
                                                ("print", lambda: print_permit(self, r["id"]))])
        for i, r in enumerate(rows):
            if r["lim"] and r["after"] > r["lim"]:
                self.t.item(i, 9).setForeground(QBrush(QColor(theme.RED))); self.t.item(i, 9).setToolTip("هيعدّي حد الائتمان")
        pend = [r for r in allr if r["status"] == cy.P_PENDING]
        ev_n = sum(1 for r in pend if (r["submitted_at"] or r["created_at"]).hour >= cy.EVENING_HOUR)
        self.k.set([("بانتظار الاعتماد", len(pend), theme.AMBER), ("الوردية الصباحية", len(pend) - ev_n, "#1D4ED8"),
                    ("الوردية المسائية (بعد 3)", ev_n, "#7C3AED"), ("قيمة المنتظر ج.م", sum(r["total"] for r in pend), theme.PRIMARY),
                    ("كراتين المنتظر", sum(r["boxes"] for r in pend), "#0F172A"), ("أمتار المنتظر م2", sum(r["meters"] for r in pend), theme.GREEN)])
        pending = self._status == cy.P_PENDING
        for b in (self.b_ok, self.b_all): b.setEnabled(pending)
        self.sum.setText(f"{len(rows)} تصريح — {sum(r['total'] for r in rows):,.2f} ج.م")

    def inspect(self):
        pid = cw.current_id(self.t)
        if pid: PermitEditor(self.user, pid, self, self.CHANNEL, readonly=True).exec()
        elif self.t.rowCount() == 0: theme.info(self, "مفيش تصاريح معروضة دلوقتي — غيّر الفلتر/التاريخ أو اعمل تصريح جديد الأول.")
        else: theme.info(self, "اختار تصريح من القائمة الأول (أو استخدم زر 👁 جنب الصف).")

    def _approve(self, ids):
        if not ids: theme.info(self, "اختار تصريح أو أكتر"); return
        over = [self.t.item(r, 0).text() for r in range(self.t.rowCount())
                if self.t.item(r, 0).data(Qt.UserRole) in ids and self.t.item(r, 8).toolTip()]
        over_l = cy.over_credit(ids); can_ov = sv.can(self.user, "credit_override")
        if over_l and not can_ov:
            theme.warn(self, "مينفعش تتعتمد — بتعدّي حد ائتمان العميل:\n" + "\n".join(f"• {o['number']} — {o['customer']}: الحد {o['limit']:,.2f} والرصيد هيبقى {o['after']:,.2f}" for o in over_l)
                       + "\n\nاعتمد الباقي من غيرها، أو اطلب من صاحب صلاحية «اعتماد تصريح بيعدّي حد الائتمان».", "حد الائتمان"); return
        msg = f"اعتماد {len(ids)} تصريح؟" + (f"\n\n⚠ التصاريح دي هتعدّي حد الائتمان (وهتتسجل باسمك): {'، '.join(o['number'] for o in over_l)}" if over_l else "")
        if not theme.ask(self, msg): return
        n = cy.approve_permits(ids, self.user.username, override=bool(over_l)); theme.info(self, f"اتعتمد {n} تصريح ✓ — روح «توجيه إذن الصرف للمخزن» توجّههم للمخزن وتطبع إذن التسليم.", "تم"); self.reload()

    def approve(self): self._approve(cw.selected_ids(self.t))

    def approve_all(self): self._approve(cw.all_ids(self.t))

    def reject(self):
        pid = cw.current_id(self.t)
        if not pid: return
        reason, ok = QInputDialog.getText(self, "رفض التصريح", "سبب الرفض (هيظهر للمبيعات):")
        if not ok: return
        try: cy.reject_permit(pid, reason.strip(), self.user.username)
        except ValueError as e: theme.warn(self, str(e))
        self.reload()

    def refresh(self): self.reload()


# ====================================================================== المبيعات النقدية
CASH_COLS = [("number", "b"), ("date", "d"), ("customer", "r"), ("sale_type", ""), ("boxes", "n"), ("meters", "n"), ("total", "m"),
             ("status", "s"), ("created_by", ""), ("approved_by", ""), ("approved_at", "t")]
CASH_HEAD = ["رقم التصريح", "التاريخ", "العميل", "نوع البيع", "الكراتين", "الأمتار م2", "الإجمالي (ج.م)", "الحالة", "المسؤول", "اعتمده", "وقت الاعتماد", "إجراءات"]


class CashPermitsPage(PermitsPage):
    CHANNEL = "cash"; TITLE = "تصاريح مبيعات نقدي"; COLOR = "#065F46"
    SUB = "بيع نقدي: التصريح بيتعتمد فوري ويروح للمخزن يصرف على طول ← مكتب الأمن ← المراجعة ← الفاتورة"

    def __init__(self, user):
        super().__init__(user)
        if self.b_new: self.b_new.setText("+ إنشاء تصريح نقدي جديد")
        for b in self.findChildren(type(self.b_new or theme.btn("", "", None))):
            if b.text() == "إرسال للاعتماد": b.setText("اعتماد فوري للعميل"); b.clicked.disconnect(); b.clicked.connect(self.approve_now)
        self.t.setColumnCount(len(CASH_HEAD)); self.t.setHorizontalHeaderLabels(CASH_HEAD)
        for i, w in enumerate((110, 100, 260, 110, 80, 90, 130, 140, 100, 100)): self.t.setColumnWidth(i, w)
        self.reload()

    def reload(self, *_):
        if not hasattr(self, "t") or self.t.columnCount() != len(CASH_HEAD): return super().reload()
        d1, d2 = self.dr.range()
        rows = cy.permits_list(d1, d2, self.st.currentData(), self.q.text(), self.CHANNEL)
        cw.fill(self.t, rows, CASH_COLS); cw.add_actions(self.t, rows, self.row_actions)
        s = cy.permit_stats(self.CHANNEL)
        done = len([r for r in cy.permits_list(None, None, "", "", self.CHANNEL) if r["status"] == cy.P_DONE])
        self.k.set([("إجمالي التصاريح النقدية", s["total"], "#0F172A"), ("مسودات", s["draft"], "#475569"),
                    ("معتمدة وجاهزة للصرف", s["approved"] - done, theme.GREEN), ("تم الصرف والتسليم", done, "#1D4ED8"),
                    ("كراتين النهارده", s["today_boxes"], "#1D4ED8"), ("أمتار النهارده م2", s["today_meters"], theme.PRIMARY)])
        self.sum.setText(f"{len(rows)} تصريح — {sum(r['total'] for r in rows if r['status'] != cy.P_CANCEL):,.2f} ج.م")

    def approve_now(self):
        ids = cw.selected_ids(self.t)
        if not ids: theme.info(self, "اختار تصريح أو أكتر"); return
        n = 0
        for i in ids:
            try: cy.instant_approve(i, self.user.username); n += 1
            except ValueError: pass
        theme.info(self, f"اتعتمد {n} تصريح — جاهزين للصرف في المخزن.", "تم"); self.reload()
