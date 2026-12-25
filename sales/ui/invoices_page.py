import datetime as dt
from ..table_reader import FILE_FILTER
from PySide6.QtCore import Qt, QDate, QTimer
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, QLineEdit, QDialog, QFormLayout, QComboBox,
                               QDateEdit, QAbstractItemView, QLabel, QGroupBox, QHeaderView, QCompleter, QGridLayout, QFileDialog, QFrame)
from sqlalchemy import select, func
from sqlalchemy.orm import joinedload
from .. import db, services as sv
from ..models import Invoice, Customer, Item, Warehouse
from . import theme, table_tools as tt
from .icons import icon
from .items_page import ItemPicker
from .customers_page import CustomerDialog
from .print_invoice import print_invoice

H = ["م", "الكود", "الصنف", "المقاس", "الفرز", "الكراتين", "المتر المربع", "سعر المتر", "خصم %", "الصافي", "الضريبة", "الإجمالي"]
C_CODE, C_DESC, C_BOX, C_QTY, C_PRICE, C_DISC, C_NET, C_VAT, C_TOT = 1, 2, 5, 6, 7, 8, 9, 10, 11
STATUS_COLOR = {"مسودة": "#b45309", "نهائية": "#166534", "ملغاة": "#b91c1c"}


def num(text) -> float:
    t = str(text or "").strip().translate(str.maketrans("٠١٢٣٤٥٦٧٨٩٫٬", "0123456789.,")).replace(",", "")
    try: return float(t)
    except ValueError: return 0.0


def fmt(x, d=2):
    s = f"{x:,.{d}f}"
    return s.rstrip("0").rstrip(".") if d > 2 else s


class InvoiceEditor(QDialog):
    def __init__(self, user, invoice_id=None, parent=None):
        super().__init__(parent); self.user = user; self.inv_id = invoice_id; self.rows = []; self._busy = False
        self.vat_rate = float(sv.get_setting("vat_rate", "14") or 14)
        self.can_price = sv.can(user, "price_edit"); self.status = "مسودة"; self.number = ""
        self.resize(1400, 860); self.setWindowTitle("فاتورة مبيعات")
        root = QVBoxLayout(self); root.setContentsMargins(24, 18, 24, 18); root.setSpacing(14)

        # ---------- الهيدر: المسار + العنوان + الأزرار
        hd = QHBoxLayout(); tc = QVBoxLayout(); tc.setSpacing(2)
        cr = QLabel("لوحة التحكم  /  فواتير المبيعات  /  فاتورة"); cr.setObjectName("crumb"); tc.addWidget(cr)
        tr = QHBoxLayout(); self.hdr = theme.title("فاتورة مبيعات جديدة"); tr.addWidget(self.hdr)
        self.badge = QLabel("مسودة"); self.badge.setStyleSheet("background:#F1F5F9;color:#334155;border-radius:11px;padding:4px 12px;font-weight:600")
        tr.addWidget(self.badge); tr.addStretch(); tc.addLayout(tr); hd.addLayout(tc); hd.addStretch()
        self.b_xls = theme.btn("تصدير الفاتورة Excel", "excel", self.do_export); self.b_xls.setIcon(icon("download", "#15803D"))
        self.b_print = theme.btn("طباعة", "", self.do_print); self.b_print.setIcon(icon("print", "#334155"))
        self.b_save = theme.btn("حفظ كمسودة", "", lambda: self.save("مسودة"))
        self.b_final = theme.btn("اعتماد نهائي", "", self.finalize)
        self.b_send = theme.btn("حفظ وإرسال للضرائب", "primary", self.finalize_send); self.b_send.setIcon(icon("send", "white"))
        self.b_gs1h = theme.btn("تعديل GS1", "", self.edit_gs1_final); self.b_gs1h.hide()
        for b in (self.b_gs1h, self.b_xls, self.b_print, self.b_save, self.b_final, self.b_send): b.setMinimumHeight(44); hd.addWidget(b)
        root.addLayout(hd)

        body = QHBoxLayout(); body.setSpacing(18); root.addLayout(body, 1)
        main = QVBoxLayout(); main.setSpacing(16); body.addLayout(main, 3)
        sidew = QWidget(); sidew.setFixedWidth(340); side = QVBoxLayout(sidew); side.setContentsMargins(0, 0, 0, 0); side.setSpacing(16); body.addWidget(sidew)

        # ---------- بيانات الفاتورة
        df, dl = theme.card(); dh = QHBoxLayout(); dh.addWidget(theme.h2("بيانات الفاتورة")); dh.addStretch(); dl.addLayout(dh)
        g = QGridLayout(); g.setHorizontalSpacing(14); g.setVerticalSpacing(6)
        self.cust = QComboBox(); self.cust.setEditable(True); self.cust.setInsertPolicy(QComboBox.NoInsert)
        self.cust.completer().setFilterMode(Qt.MatchContains); self.cust.completer().setCaseSensitivity(Qt.CaseInsensitive)
        self.cust.setMinimumWidth(320); self.load_customers()
        self.pick_cust = theme.btn("🔍 اختيار العميل (F2)", "", self.choose_customer)
        self.add_cust = theme.btn("+ عميل", "", self.new_customer)
        self.date = QDateEdit(QDate.currentDate()); self.date.setCalendarPopup(True); self.date.setDisplayFormat("yyyy-MM-dd")
        self.pay = QComboBox(); self.pay.addItems(["آجل", "نقدي"])
        self.wh = QComboBox()
        with db.session() as s:
            for w in s.scalars(select(Warehouse).where(Warehouse.active == True).order_by(Warehouse.id)): self.wh.addItem(w.name, w.id)  # noqa
        self.notes = QLineEdit(); self.notes.setPlaceholderText("مثال: التسليم في موقع العميل…")
        lab = lambda t: (lambda l: (l.setStyleSheet("color:#334155;font-weight:600"), l)[1])(QLabel(t))
        ch = QHBoxLayout(); ch.addWidget(self.cust, 1); ch.addWidget(self.pick_cust); ch.addWidget(self.add_cust)
        g.addWidget(lab("العميل"), 0, 0, 1, 2); g.addLayout(ch, 1, 0, 1, 2)
        g.addWidget(lab("تاريخ الفاتورة"), 0, 2); g.addWidget(self.date, 1, 2)
        g.addWidget(lab("طريقة الدفع"), 2, 0); g.addWidget(self.pay, 3, 0)
        self.wh_lbl = lab("المخزن"); g.addWidget(self.wh_lbl, 2, 1); g.addWidget(self.wh, 3, 1)
        g.addWidget(lab("ملاحظات على الفاتورة"), 2, 2); g.addWidget(self.notes, 3, 2)
        if self.wh.count() <= 1: self.wh_lbl.hide(); self.wh.hide()
        dl.addLayout(g); main.addWidget(df)

        # ---------- الأصناف
        itf, il = theme.card(); ih = QHBoxLayout(); self.items_title = theme.h2("الأصناف"); ih.addWidget(self.items_title); ih.addStretch()
        self.b_imp_lines = theme.btn("استيراد أصناف Excel", "excel", self.import_lines); self.b_imp_lines.setIcon(icon("upload", "#15803D"))
        ih.addWidget(self.b_imp_lines)
        self.scan = QLineEdit(); self.scan.setObjectName("scan"); self.scan.setPlaceholderText("امسح الباركود أو اكتب كود الصنف… (F2 للبحث)")
        self.scan.addAction(icon("barcode", theme.PRIMARY), QLineEdit.LeadingPosition); self.scan.setMinimumWidth(340); self.scan.setMinimumHeight(40)
        self.scan.returnPressed.connect(self.scan_add); ih.addWidget(self.scan); il.addLayout(ih)
        bar = QHBoxLayout()
        self.b_add = theme.btn("+ سطر", "", lambda: self.add_row()); self.b_find = theme.btn("بحث عن صنف (F2)", "", self.find_item)
        self.b_del = theme.btn("حذف السطر", "danger", self.del_row)
        for b in (self.b_add, self.b_find, self.b_del): bar.addWidget(b)
        bar.addStretch(); hl = QLabel("اكتب الكراتين أو المتر والتاني يتحسب لوحده."); hl.setObjectName("hint"); bar.addWidget(hl); il.addLayout(bar)
        self.t = QTableWidget(0, len(H)); self.t.setHorizontalHeaderLabels(H); self.t.setAlternatingRowColors(True)
        self.t.verticalHeader().setVisible(False); self.t.setSelectionBehavior(QAbstractItemView.SelectRows); self.t.verticalHeader().setDefaultSectionSize(40)
        for i, w in enumerate((34, 140, 180, 58, 58, 66, 76, 76, 52, 92, 82, 98)): self.t.setColumnWidth(i, w)
        self.t.horizontalHeader().setSectionResizeMode(C_DESC, QHeaderView.Stretch); self.t.horizontalHeader().setMinimumSectionSize(34)
        self.t.itemChanged.connect(self.changed); il.addWidget(self.t, 1); main.addWidget(itf, 1)
        from PySide6.QtGui import QShortcut, QKeySequence
        QShortcut(QKeySequence("F2"), self, self.f2)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED};font-weight:600"); self.err.setWordWrap(True); main.addWidget(self.err)

        # ---------- ملخص الفاتورة
        sf, sl = theme.card(); sl.addWidget(theme.h2("ملخص الفاتورة")); self.lbl = {}
        for k, t in (("sub", "الإجمالي قبل الخصم"), ("disc", "الخصم"), ("net", "الصافي"), ("vat", f"ضريبة القيمة المضافة {self.vat_rate:g}%")):
            r = QHBoxLayout(); a = QLabel(t); a.setStyleSheet("color:#475569"); r.addWidget(a); r.addStretch()
            l = QLabel("0.00"); l.setStyleSheet("font-weight:600" + (f";color:{theme.RED}" if k == "disc" else "")); r.addWidget(l); self.lbl[k] = l; sl.addLayout(r)
        ln = QFrame(); ln.setFixedHeight(1); ln.setStyleSheet("background:#CBD5E1"); sl.addWidget(ln)
        r = QHBoxLayout(); a = QLabel("الإجمالي المستحق"); a.setStyleSheet("font-weight:bold;font-size:12pt"); r.addWidget(a); r.addStretch()
        self.lbl["tot"] = QLabel("0.00"); self.lbl["tot"].setStyleSheet(f"font-weight:bold;font-size:15pt;color:{theme.PRIMARY}"); r.addWidget(self.lbl["tot"]); sl.addLayout(r)
        self.b_send2 = theme.btn("حفظ وإرسال للضرائب", "primary", self.finalize_send); self.b_send2.setMinimumHeight(46); sl.addWidget(self.b_send2)
        side.addWidget(sf)

        # ---------- كارت العميل
        cf, cl = theme.card(); top = QHBoxLayout()
        self.c_av = QLabel(""); self.c_av.setFixedSize(44, 44); self.c_av.setAlignment(Qt.AlignCenter)
        self.c_av.setStyleSheet("background:#DBEAFE;color:#1D4ED8;border-radius:12px;font-weight:bold;font-size:13pt"); top.addWidget(self.c_av)
        nc = QVBoxLayout(); nc.setSpacing(0); self.c_name = QLabel("اختار العميل"); self.c_name.setStyleSheet("font-weight:bold")
        self.c_since = theme.hint(""); nc.addWidget(self.c_name); nc.addWidget(self.c_since); top.addLayout(nc, 1); cl.addLayout(top)
        self.c_bal = QLabel(""); self.c_lim = QLabel("")
        for t, l in (("الرصيد الحالي (آجل)", self.c_bal), ("حد الائتمان", self.c_lim)):
            r = QHBoxLayout(); a = QLabel(t); a.setStyleSheet("color:#475569"); r.addWidget(a); r.addStretch(); l.setStyleSheet("font-weight:600"); r.addWidget(l); cl.addLayout(r)
        from PySide6.QtWidgets import QProgressBar
        self.c_bar = QProgressBar(); self.c_bar.setTextVisible(False); self.c_bar.setRange(0, 1000); self.c_bar.setLayoutDirection(Qt.RightToLeft); cl.addWidget(self.c_bar)
        self.c_warn = QLabel(""); self.c_warn.setWordWrap(True); self.c_warn.setStyleSheet(f"color:{theme.RED};font-size:9pt"); cl.addWidget(self.c_warn)
        side.addWidget(cf)

        # ---------- ملاحظة GS1
        self.gs1_box, gl = theme.card("note"); self.gs1_lbl = QLabel(""); self.gs1_lbl.setWordWrap(True); gl.addWidget(self.gs1_lbl)
        self.b_gs1 = theme.btn("إضافة GS1 للأصناف الناقصة", "", self.fix_gs1); gl.addWidget(self.b_gs1); self.b_gs1.hide(); side.addWidget(self.gs1_box)
        side.addStretch()
        self.cust.currentIndexChanged.connect(self.update_customer)

        if invoice_id: self.load(invoice_id)
        else: self.add_row(); self.b_print.setEnabled(False); self.b_xls.setEnabled(False)
        self.update_customer()

    # ---------------- بيانات
    def load_customers(self, select_id=None):
        self.cust.clear()
        with db.session() as s:
            for c in s.scalars(select(Customer).where(Customer.active == True, Customer.kind != "export").order_by(Customer.name)):  # noqa
                self.cust.addItem(c.name + (f"  ({c.nickname})" if c.nickname and c.nickname != c.name else "") + (f"  [{c.tax_id}]" if c.tax_id else ""), c.id)
        self.cust.setCurrentIndex(-1)
        if select_id: self.cust.setCurrentIndex(self.cust.findData(select_id))

    def new_customer(self):
        d = CustomerDialog(self)
        if d.exec():
            with db.session() as s: cid = s.scalar(select(func.max(Customer.id)))
            self.load_customers(cid)

    def choose_customer(self):
        """بحث واختيار العميل بالاسم/الكود (زي إنشاء تصريح آجل)."""
        from .cycle_widgets import PickFromList
        items = [(self.cust.itemText(i), self.cust.itemData(i)) for i in range(self.cust.count())]
        d = PickFromList(self, "اختار العميل", items, "ابحث باسم العميل أو كوده…")
        if d.exec() and d.picked is not None:
            idx = self.cust.findData(d.picked)
            if idx >= 0: self.cust.setCurrentIndex(idx)

    def f2(self):
        """F2: لو التركيز على خانة العميل → بحث العملاء، غير كده → بحث الأصناف."""
        if self.cust.hasFocus() or (self.cust.lineEdit() and self.cust.lineEdit().hasFocus()):
            self.choose_customer()
        else:
            self.find_item()

    def load(self, inv_id):
        with db.session() as s:
            inv = s.scalar(select(Invoice).options(joinedload(Invoice.lines)).where(Invoice.id == inv_id))
            self.number, self.status = inv.number, inv.status
            self.hdr.setText(f"فاتورة مبيعات {inv.number}"); self.set_badge(inv.status, inv.eta_status)
            self.cust.setCurrentIndex(self.cust.findData(inv.customer_id))
            if self.cust.currentIndex() < 0:                                   # عميل متوقف
                c = s.get(Customer, inv.customer_id); self.cust.addItem(c.name, c.id); self.cust.setCurrentIndex(self.cust.count() - 1)
            self.date.setDate(QDate(inv.date.year, inv.date.month, inv.date.day)); self.pay.setCurrentText(inv.payment)
            self.wh.setCurrentIndex(max(0, self.wh.findData(inv.warehouse_id))); self.notes.setText(inv.notes)
            lines = list(inv.lines)
        self._busy = True
        for l in lines:
            r = self.add_row(blocked=True)
            self.rows[r] = dict(item_id=l.item_id, gs1=l.gs1, description=l.description, color=l.color, mpb=(l.qty / l.boxes if l.boxes else 0))
            vals = {C_CODE: l.code, C_DESC: l.description, 3: l.size, 4: l.sorting, C_BOX: fmt(l.boxes, 3), C_QTY: fmt(l.qty, 3),
                    C_PRICE: fmt(l.unit_price), C_DISC: fmt(l.discount_pct)}
            for c, val in vals.items(): self.t.item(r, c).setText(val)
        self._busy = False
        for r in range(len(self.rows)): self.recalc(r)
        self.totals()
        if self.status != "مسودة":
            self.set_readonly()
        self.b_print.setEnabled(True); self.b_xls.setEnabled(True)

    def set_readonly(self):
        for w in (self.cust, self.date, self.pay, self.wh, self.notes, self.add_cust, self.b_add, self.b_find, self.b_del, self.b_save, self.b_final,
                  self.scan, self.b_imp_lines):
            w.setEnabled(False)
        with db.session() as s: eta = s.get(Invoice, self.inv_id).eta_status if self.inv_id else ""
        can_send = self.status == "نهائية" and eta in ("", "Invalid", "Rejected", "Error")
        self.b_gs1h.setVisible(can_send)
        self.b_send.setEnabled(can_send); self.b_send2.setEnabled(can_send)
        if can_send: self.b_send.setText("إرسال للضرائب"); self.b_send2.setText("إرسال للضرائب")
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)

    # ---------------- الجدول
    def add_row(self, blocked=False):
        r = self.t.rowCount(); self._busy = True; self.t.insertRow(r)
        for c in range(len(H)):
            it = QTableWidgetItem(""); it.setTextAlignment(Qt.AlignCenter if c != C_DESC else Qt.AlignVCenter | Qt.AlignRight)
            ro = c in (0, C_DESC, 3, 4, C_NET, C_VAT, C_TOT)
            if ro: it.setFlags(it.flags() & ~Qt.ItemIsEditable); it.setBackground(QBrush(QColor("#f3f4f8")))
            self.t.setItem(r, c, it)
        self.t.item(r, 0).setText(str(r + 1)); self.rows.append(dict(item_id=None, gs1="", description="", color="", mpb=0))
        self._busy = False
        if not blocked: self.t.setCurrentCell(r, C_CODE)
        return r

    def del_row(self):
        r = self.t.currentRow()
        if r < 0: return
        self.t.removeRow(r); self.rows.pop(r)
        for i in range(self.t.rowCount()): self.t.item(i, 0).setText(str(i + 1))
        if not self.rows: self.add_row()
        self.totals()

    def put(self, r, c, text):
        self._busy = True; self.t.item(r, c).setText(text); self._busy = False

    def fill_item(self, r, item_id):
        with db.session() as s:
            it = s.get(Item, item_id)
            d = " ".join(x for x in (it.kind, it.name, it.color) if x)
            self.rows[r] = dict(item_id=it.id, gs1=it.gs1, description=d, color=it.color, mpb=it.meters_per_box)
            self.put(r, C_CODE, it.code); self.put(r, C_DESC, d); self.put(r, 3, it.size); self.put(r, 4, it.sorting)
            self.put(r, C_PRICE, fmt(it.price)); self.put(r, C_DISC, "0")
            price_ok = self.can_price or not it.price
            f = self.t.item(r, C_PRICE).flags()
            self._busy = True
            self.t.item(r, C_PRICE).setFlags(f | Qt.ItemIsEditable if price_ok else f & ~Qt.ItemIsEditable)
            self._busy = False
        if not num(self.t.item(r, C_QTY).text()): self.put(r, C_BOX, "1"); self.set_boxes(r, 1)
        self.recalc(r); self.t.setCurrentCell(r, C_BOX)
        if r == self.t.rowCount() - 1: self.add_row(blocked=True)

    def set_boxes(self, r, boxes):
        mpb = self.rows[r]["mpb"] or 0
        if mpb: self.put(r, C_QTY, fmt(boxes * mpb, 3))

    def find_item(self, text=""):
        r = self.t.currentRow()
        if r < 0: r = 0
        d = ItemPicker(self, text if isinstance(text, str) else "")
        if d.exec() and d.picked: self.fill_item(r, d.picked)

    def changed(self, it):
        if self._busy: return
        r, c = it.row(), it.column()
        if c == C_CODE:
            code = it.text().strip()
            if not code: return
            with db.session() as s:
                found = s.scalar(select(Item.id).where(func.upper(Item.code) == code.upper()))
            QTimer.singleShot(0, (lambda: self.fill_item(r, found)) if found else (lambda: self.pick_for(r, code)))
            return
        if c == C_BOX:
            self.set_boxes(r, num(it.text()))
        elif c == C_QTY:
            mpb = self.rows[r]["mpb"]
            if mpb: self.put(r, C_BOX, fmt(num(it.text()) / mpb, 3))
        self.recalc(r)

    def pick_for(self, r, text):
        d = ItemPicker(self, text)
        if d.exec() and d.picked: self.fill_item(r, d.picked)
        else: self.put(r, C_CODE, "")

    def recalc(self, r):
        c = sv.calc_line(num(self.t.item(r, C_QTY).text()), num(self.t.item(r, C_PRICE).text()), num(self.t.item(r, C_DISC).text()), self.vat_rate)
        self.put(r, C_NET, fmt(c["net"])); self.put(r, C_VAT, fmt(c["vat"])); self.put(r, C_TOT, fmt(c["total"]))
        self.totals()

    def line_data(self):
        out = []
        for r in range(self.t.rowCount()):
            d = self.rows[r]; g = lambda c: self.t.item(r, c).text()
            out.append(dict(item_id=d["item_id"], code=g(C_CODE), gs1=d["gs1"], description=d["description"], size=g(3), sorting=g(4), color=d["color"],
                            boxes=num(g(C_BOX)), qty=num(g(C_QTY)), unit_price=num(g(C_PRICE)), discount_pct=num(g(C_DISC)), vat_rate=self.vat_rate))
        return out

    def totals(self):
        calc = []
        for l in self.line_data():
            if l["code"].strip() and l["qty"] > 0: calc.append(sv.calc_line(l["qty"], l["unit_price"], l["discount_pct"], l["vat_rate"]))
        t = sv.calc_totals(calc)
        self.lbl["sub"].setText(fmt(t["subtotal"])); self.lbl["disc"].setText(("− " + fmt(t["discount"])) if t["discount"] else "0.00")
        self.lbl["net"].setText(fmt(t["net"])); self.lbl["vat"].setText(fmt(t["vat"])); self.lbl["tot"].setText(fmt(t["total"]) + " ج.م")
        n = sum(1 for l in self.line_data() if l["code"].strip()); miss = [l["code"] for l in self.line_data() if l["code"].strip() and not (l.get("gs1") or "").strip()]
        self.items_title.setText(f"الأصناف  ({n} صنف)")
        self.b_gs1.setVisible(bool(miss) and self.status in ("مسودة", "نهائية"))
        if miss:
            self.gs1_box.setObjectName("warnnote"); self.gs1_lbl.setText("⚠ أصناف من غير كود GS1: " + "، ".join(miss[:6]) + "\nتقدر تحفظ الفاتورة عادي، والكود يتكمّل قبل الإرسال للضرائب.")
        else:
            self.gs1_box.setObjectName("note"); self.gs1_lbl.setText("✓ كل الأصناف ليها كود GS1، والفاتورة جاهزة للإرسال لمنظومة الفاتورة الإلكترونية." if n else "ضيف الأصناف بالباركود أو بالكود.")
        self.gs1_box.style().unpolish(self.gs1_box); self.gs1_box.style().polish(self.gs1_box)
        self.check_credit(t["total"])

    # ---------------- حفظ
    def save(self, status="مسودة", quiet=False):
        self.err.setText("")
        try:
            iid = sv.save_invoice(dict(date=self.date.date().toPython(), customer_id=self.cust.currentData(), warehouse_id=self.wh.currentData(),
                                       payment=self.pay.currentText(), notes=self.notes.text().strip(), status=status),
                                  self.line_data(), self.user.username, self.inv_id)
        except ValueError as e:
            self.err.setText(str(e)); return False
        self.inv_id = iid
        with db.session() as s: inv = s.get(Invoice, iid); self.number, self.status = inv.number, inv.status
        self.hdr.setText(f"فاتورة مبيعات {self.number}"); self.set_badge(self.status); self.b_print.setEnabled(True); self.b_xls.setEnabled(True)
        if not quiet: theme.info(self, f"اتحفظت الفاتورة {self.number} ({self.status})", "تم")
        return True

    def set_badge(self, status, eta=""):
        txt, bg, fg = theme.PILL.get(status, (status, "#F1F5F9", "#334155"))
        extra = ("  ·  " + theme.PILL.get(eta, (eta,))[0]) if eta else ""
        self.badge.setText(f"{self.number}  ·  {txt}{extra}"); self.badge.setStyleSheet(f"background:{bg};color:{fg};border-radius:11px;padding:4px 12px;font-weight:600")

    def update_customer(self, *_):
        cid = self.cust.currentData()
        if not cid:
            self.c_name.setText("اختار العميل"); self.c_since.setText(""); self.c_av.setText(""); self.c_bal.setText("—"); self.c_lim.setText("—"); self.c_bar.setValue(0); self.c_warn.setText(""); return
        self.cinfo = sv.customer_balance(cid)
        self.c_name.setText(self.cinfo["name"]); w0 = (self.cinfo["name"].replace("شركة", "").replace("مؤسسة", "").strip().split() or [""])[0]; self.c_av.setText((w0[2:] if w0.startswith("ال") and len(w0) > 2 else w0)[:1])
        self.c_since.setText((f"عميل منذ {self.cinfo['since']}" if self.cinfo["since"] else "عميل جديد") + (f" · {self.cinfo['tax_id']}" if self.cinfo["tax_id"] else ""))
        self.c_bal.setText(f"{self.cinfo['balance']:,.2f} ج.م"); self.c_lim.setText(f"{self.cinfo['limit']:,.2f} ج.م" if self.cinfo["limit"] else "مفيش حد")
        self.totals() if self.t.rowCount() else None

    def check_credit(self, total):
        ci = getattr(self, "cinfo", None)
        if not ci or not ci["limit"]: self.c_bar.setValue(0); self.c_warn.setText(""); return
        after = ci["balance"] + (total if self.status == "مسودة" and self.pay.currentText() == "آجل" else 0)
        self.c_bar.setValue(int(min(1.0, ci["balance"] / ci["limit"]) * 1000))
        self.c_warn.setText(f"⚠ بعد الفاتورة دي الرصيد ({after:,.0f}) هيعدّي حد الائتمان" if after > ci["limit"] else "")

    def edit_gs1_final(self):
        from .eta_page import edit_invoice_gs1
        if edit_invoice_gs1(self, self.inv_id):
            info = sv.invoice_gs1_lines(self.inv_id); m = {c: g for c, _, g in info["lines"]}
            for r in range(self.t.rowCount()):
                c = self.t.item(r, C_CODE).text().strip()
                if c in m: self.rows[r]["gs1"] = m[c]
            self.set_badge(self.status, info["eta"]); self.set_readonly(); self.totals()

    def fix_gs1(self):
        if self.status != "مسودة": return self.edit_gs1_final()
        from .gs1_dialog import Gs1Dialog
        rows, seen = [], set()
        for l in self.line_data():
            if l["code"].strip() and not (l.get("gs1") or "").strip() and l["code"] not in seen:
                seen.add(l["code"]); rows.append((l["code"], l["description"], ""))
        d = Gs1Dialog(rows, self, "إضافة GS1 للأصناف الناقصة", "احفظ الكود في كتالوج الأصناف كمان (عشان يتفتكر في كل الفواتير)")
        if not d.exec() or not d.result: return
        for r in range(self.t.rowCount()):
            code = self.t.item(r, C_CODE).text().strip()
            if code in d.result: self.rows[r]["gs1"] = d.result[code]
        if d.extra_checked: sv.set_items_gs1(d.result)
        self.totals()

    def scan_add(self):
        text = self.scan.text().strip()
        if not text: return
        with db.session() as s:
            found = s.scalar(select(Item.id).where((func.upper(Item.code) == text.upper()) | (Item.gs1 == text)))
        r = next((i for i in range(self.t.rowCount()) if not self.t.item(i, C_CODE).text().strip()), None)
        if r is None: r = self.add_row()
        if found: self.fill_item(r, found)
        else: self.pick_for(r, text)
        self.scan.clear(); self.scan.setFocus()

    def import_lines(self):
        p, _ = QFileDialog.getOpenFileName(self, "ملف الأصناف (كود الصنف + الكمية + السعر اختياري)", "", FILE_FILTER)
        if not p: return
        try: rows = list(sv._rows(p))
        except Exception as e: theme.warn(self, f"الملف مش مفهوم: {e}"); return
        bad = []
        for row in rows:
            code = sv._t(row.get("كود الصنف") or row.get("الكود") or row.get("الباركود"))
            with db.session() as s:
                iid = s.scalar(select(Item.id).where((Item.code == code) | (Item.gs1 == code)))
            if not iid: bad.append(code); continue
            r = next((i for i in range(self.t.rowCount()) if not self.t.item(i, C_CODE).text().strip()), None)
            if r is None: r = self.add_row()
            self.fill_item(r, iid)
            q = row.get("الكمية م2") or row.get("الكمية"); pr = row.get("السعر")
            if q: self.t.item(r, C_QTY).setText(fmt(sv._f(q), 3))
            if pr and self.can_price: self.t.item(r, C_PRICE).setText(fmt(sv._f(pr)))
        self.totals()
        if bad: theme.warn(self, "أصناف مش موجودة: " + "، ".join(bad[:15]))

    def finalize_send(self):
        if self.status == "مسودة":
            if not theme.ask(self, "هتعتمد الفاتورة نهائياً وتتحط في طابور الإرسال للضرائب؟"): return
            if not self.save("نهائية", quiet=True): return
            self.set_readonly()
        from .eta_page import EtaPage
        if not EtaPage.check_gs1(self, [self.inv_id]): return
        info = sv.invoice_gs1_lines(self.inv_id); m = {c: g for c, _, g in info["lines"]}
        for r_ in range(self.t.rowCount()):
            c = self.t.item(r_, C_CODE).text().strip()
            if c in m: self.rows[r_]["gs1"] = m[c]
        self.totals()
        r = sv.queue_eta([self.inv_id])
        if r["queued"]:
            self.set_badge(self.status, "في الانتظار"); self.b_send.setEnabled(False); self.b_send2.setEnabled(False)
            theme.info(self, f"الفاتورة {self.number} اتعتمدت واتحطت في طابور الضرائب.\nوسيط التوقيع هيبعتها لوحده.", "تم")
        else:
            theme.warn(self, "اتعتمدت بس متبعتتش:\n" + "\n".join(r["errors"]))

    def finalize(self):
        if not theme.ask(self, "هتعتمد الفاتورة نهائياً؟ بعد كده مش هتقدر تعدّلها (تقدر تلغيها بس)."): return
        if self.save("نهائية", quiet=True):
            self.set_readonly(); theme.info(self, f"اتعتمدت الفاتورة {self.number}", "تم")

    def do_print(self):
        if self.status == "مسودة" and not self.save("مسودة", quiet=True): return
        try: p = print_invoice(self.inv_id); theme.info(self, "اتحفظ الـ PDF في:\n" + p, "تم")
        except Exception as e: theme.warn(self, f"مقدرتش أعمل PDF: {e}")

    def do_export(self):
        if self.status == "مسودة" and not self.save("مسودة", quiet=True): return
        export_invoices(self, [self.inv_id], self.number)


def export_invoices(parent, ids, name):
    heads, lines = sv.invoices_export_data(ids)
    tt.save_export(parent, f"فواتير_{name}.xlsx", "الفواتير", None, None, sheets=[("الفواتير", sv.INVOICE_HEAD, heads), ("البنود", sv.LINE_HEAD, lines)])


ETA_COLOR = {"Valid": "#166534", "Submitted": "#1d4ed8", "في الانتظار": "#b45309", "Invalid": "#b91c1c", "Rejected": "#b91c1c", "Error": "#b91c1c"}


class InvoicesPage(QWidget):
    KIND = "sale"; TITLE = "فواتير المبيعات المحلية"; SUB = "اعمل فاتورة + تسليم مباشرة من «+ فاتورة جديدة» (من غير دورة) وتخصم المخزون وتبعت للضرائب — أو استقبل الفواتير الجاية من إذون التسليم بعد المراجعة"

    def __init__(self, user):
        super().__init__(); self.user = user; self.can_edit = sv.can(user, "inv_edit"); self.can_cancel = sv.can(user, "inv_cancel")
        from . import cycle_widgets as cw
        v = QVBoxLayout(self); v.addWidget(cw.banner(self.TITLE, self.SUB))
        bar = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث: رقم الفاتورة / اسم العميل"); bar.addWidget(self.q, 1)
        from . import cycle_widgets as cw
        today = QDate.currentDate()
        self.dr = cw.DateRange(today.day() - 1); bar.addWidget(self.dr)          # من أول الشهر + أزرار أمس/السابق/التالي
        self.d1, self.d2 = self.dr.d1, self.dr.d2
        self.st = QComboBox(); self.st.addItems(["كل الحالات", "مسودة", "نهائية", "ملغاة"]); bar.addWidget(self.st)
        v.addLayout(bar)
        bar2 = QHBoxLayout()
        self.b_issue = None
        if self.KIND == "sale" and sv.can(user, "invoice_issue"):
            self.b_issue = theme.btn("إصدار فواتير إذون التسليم", "primary", self.issue_from_deliveries); bar2.addWidget(self.b_issue)
        self.can_manual = sv.can(user, "manual_invoice")      # فاتورة يدوية = صلاحية خاصة (مش أي حد)
        if self.can_edit and self.can_manual: bar2.addWidget(theme.btn("+ فاتورة جديدة", "" if self.b_issue else "primary", self.new))
        bar2.addWidget(theme.btn("فتح", "", self.open)); bar2.addWidget(theme.btn("طباعة الفاتورة / PDF", "", self.printit))
        if self.can_edit: bar2.addWidget(theme.btn("إرسال للضرائب", "green", self.send_eta))
        if self.can_cancel: bar2.addWidget(theme.btn("إلغاء الفاتورة", "danger", self.cancel))
        if self.can_edit: bar2.addWidget(theme.btn("حذف مسودة", "", self.delete))
        bar2.addStretch(); self.sum = QLabel(""); self.sum.setObjectName("hint"); bar2.addWidget(self.sum); v.addLayout(bar2)
        bar3 = QHBoxLayout()
        if self.can_edit:
            bar3.addWidget(theme.btn("استيراد فواتير Excel", "excel", self.imp)); bar3.addWidget(theme.btn("⬇ نموذج فاتورة Excel (فاضي)", "", self.template))
        bar3.addWidget(theme.btn("تصدير الفاتورة Excel", "excel", self.export_one))
        bar3.addWidget(theme.btn("تصدير كل الظاهر Excel (بالبنود)", "excel", self.export_all))
        bar3.addWidget(theme.btn("طباعة القائمة", "", lambda: tt.print_view(self, self.t, "فواتير المبيعات",
                                                                          self.dr.text())))
        bar3.addStretch(); v.addLayout(bar3)
        self.t = QTableWidget(0, 9); self.t.setHorizontalHeaderLabels(["رقم الفاتورة", "التاريخ", "العميل", "الدفع", "الحالة", "الإجمالي قبل الضريبة", "الإجمالي", "حالة الضرائب", "إجراءات"])
        self.t.verticalHeader().setDefaultSectionSize(36)
        self.t.setAlternatingRowColors(True); self.t.setSelectionBehavior(QAbstractItemView.SelectRows); self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.t.verticalHeader().setVisible(False); self.t.horizontalHeader().setStretchLastSection(True)
        for i, w in enumerate((130, 100, 300, 70, 80, 140, 120)): self.t.setColumnWidth(i, w)
        v.addWidget(self.t)
        for w in (self.q,): w.textChanged.connect(self.reload)
        self.st.currentIndexChanged.connect(self.reload); self.d1.dateChanged.connect(self.reload); self.d2.dateChanged.connect(self.reload); self.dr.all.toggled.connect(self.reload)
        self.t.doubleClicked.connect(lambda *_: self.open()); self.reload()

    def reload(self, *_):
        q = self.q.text().strip()
        with db.session() as s:
            a, b = self.dr.range()
            sel = select(Invoice).options(joinedload(Invoice.customer)).where(Invoice.kind == self.KIND)
            if a: sel = sel.where(Invoice.date >= a, Invoice.date <= b)
            if self.st.currentIndex() > 0: sel = sel.where(Invoice.status == self.st.currentText())
            if q: sel = sel.join(Customer).where((Invoice.number.contains(q)) | (Customer.name.contains(q)))
            rows = list(s.scalars(sel.order_by(Invoice.date.desc(), Invoice.id.desc()).limit(3000)))
        self.t.setRowCount(len(rows)); total = 0
        for r, i in enumerate(rows):
            vals = (i.number, f"{i.date:%Y-%m-%d}", i.customer.name, i.payment, i.status, f"{i.subtotal - i.discount:,.2f}", f"{i.total:,.2f}", i.eta_status or "—")
            for c, val in enumerate(vals):
                it = QTableWidgetItem(val); it.setTextAlignment(Qt.AlignCenter if c != 2 else Qt.AlignVCenter | Qt.AlignRight); self.t.setItem(r, c, it)
            self.t.item(r, 0).setData(Qt.UserRole, i.id); self.t.item(r, 4).setForeground(QBrush(QColor(STATUS_COLOR.get(i.status, "#000"))))
            self.t.item(r, 7).setForeground(QBrush(QColor(ETA_COLOR.get(i.eta_status, "#6b7280"))))
            if i.eta_error: self.t.item(r, 7).setToolTip(i.eta_error)
            if i.status != "ملغاة": total += i.total
        from . import cycle_widgets as cw
        cw.add_actions(self.t, [x.id for x in rows], lambda iid: [("view", cw.on_row(self.t, iid, self.open)), ("print", cw.on_row(self.t, iid, self.printit))])
        self.sum.setText(f"{len(rows)} فاتورة — إجمالي (من غير الملغي): {total:,.2f} ج.م")
        if getattr(self, "b_issue", None):
            from .. import cycle as cy
            n = cy.delivery_stats()["approved"]; self.b_issue.setText(f"إصدار فواتير إذون التسليم ({n})"); self.b_issue.setEnabled(n > 0)

    def issue_from_deliveries(self):
        from .deliveries_page import issue_invoices
        if issue_invoices(self, self.user):
            self.d2.setDate(QDate.currentDate())
        self.reload()

    def _id(self):
        r = self.t.currentRow()
        if r < 0: theme.info(self, "اختار فاتورة الأول"); return None
        return self.t.item(r, 0).data(Qt.UserRole)

    def new(self):
        if not sv.can(self.user, "manual_invoice"):
            theme.warn(self, "مش معاك صلاحية «فاتورة يدوية مباشرة»."); return
        InvoiceEditor(self.user, None, self).exec(); self.reload()

    def open(self):
        i = self._id()
        if i: InvoiceEditor(self.user, i, self).exec(); self.reload()

    def printit(self):
        i = self._id()
        if i:
            try: theme.info(self, "اتحفظ الـ PDF في:\n" + print_invoice(i), "تم")
            except Exception as e: theme.warn(self, f"مقدرتش أعمل PDF: {e}")

    def _selected_ids(self):
        rows = sorted({i.row() for i in self.t.selectedIndexes()})
        return [self.t.item(r, 0).data(Qt.UserRole) for r in rows]

    def send_eta(self):
        ids = self._selected_ids()
        if not ids: theme.info(self, "اختار فاتورة أو أكتر (Ctrl أو Shift للتحديد المتعدد)"); return
        from .eta_page import EtaPage
        if not EtaPage.check_gs1(self, ids): return
        r = sv.queue_eta(ids)
        msg = f"اتحطّت {r['queued']} في طابور الإرسال.\nوسيط التوقيع (على جهاز التوكن) هيمضيها ويبعتها ويحدّث حالتها لوحده."
        if r["errors"]: msg += "\n\nمتبعتتش:\n" + "\n".join(r["errors"][:15])
        theme.info(self, msg, "إرسال للضرائب"); self.reload()

    def _all_ids(self):
        return [self.t.item(r, 0).data(Qt.UserRole) for r in range(self.t.rowCount())]

    def export_one(self):
        i = self._id()
        if i: export_invoices(self, [i], self.t.item(self.t.currentRow(), 0).text())

    def export_all(self):
        ids = self._all_ids()
        if not ids: theme.info(self, "مفيش فواتير ظاهرة"); return
        export_invoices(self, ids, f"{self.d1.date().toString('yyyy-MM-dd')}_{self.d2.date().toString('yyyy-MM-dd')}")

    def template(self):
        from .. import invoice_form as F
        p, _ = QFileDialog.getSaveFileName(self, "نموذج فاتورة Excel", "نموذج فاتورة مبيعات.xlsx", "Excel (*.xlsx)")
        if not p: return
        try: F.save_template(p, "local", (sv.get_setting("company_name_ar") or "سيراميكا فينيسيا"))
        except PermissionError: theme.warn(self, "الملف مفتوح في Excel — اقفله وجرّب تاني"); return
        theme.info(self, "اتحفظ نموذج الفاتورة (فاضي — بنفس شكل الفاتورة):\n" + p + "\n\nكل شيت = فاتورة. اكتب فيه وارجع استورده من «استيراد فواتير Excel».", "تم")

    def imp(self):
        """محمي: صلاحية + باسورد المستخدم + باسورد الاستيراد، ومتسجل — والفواتير بتدخل نهائية"""
        from .. import invoice_import as II
        from . import import_dialog as imp_
        if imp_.run(self, self.user, "فواتير المبيعات المحلية", II.import_local_invoices): self.reload()

    def cancel(self):
        i = self._id()
        if i and theme.ask(self, "تلغي الفاتورة دي؟ الإلغاء مينفعش يترجع."):
            try: sv.set_status(i, "ملغاة", self.user.username)
            except ValueError as e: theme.warn(self, str(e))
            self.reload()

    def delete(self):
        i = self._id()
        if i and theme.ask(self, "تحذف المسودة؟"):
            try: sv.delete_draft(i)
            except ValueError as e: theme.warn(self, str(e))
            self.reload()
