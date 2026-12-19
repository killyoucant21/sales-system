import datetime as dt
from PySide6.QtCore import Qt, QDate, QTimer
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget, QTableWidgetItem, QLineEdit, QDialog, QFormLayout, QComboBox,
                               QDateEdit, QAbstractItemView, QLabel, QGroupBox, QHeaderView, QCompleter, QGridLayout, QFileDialog)
from sqlalchemy import select, func
from sqlalchemy.orm import joinedload
from .. import db, services as sv
from ..models import Invoice, Customer, Item, Warehouse
from . import theme, table_tools as tt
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
        self.resize(1250, 720); self.setWindowTitle("فاتورة مبيعات")
        v = QVBoxLayout(self)
        self.hdr = theme.title("فاتورة مبيعات جديدة"); v.addWidget(self.hdr)

        top = QGroupBox("بيانات الفاتورة"); g = QGridLayout(top)
        self.cust = QComboBox(); self.cust.setEditable(True); self.cust.setInsertPolicy(QComboBox.NoInsert)
        self.cust.completer().setFilterMode(Qt.MatchContains); self.cust.completer().setCaseSensitivity(Qt.CaseInsensitive)
        self.cust.setMinimumWidth(320); self.load_customers()
        self.add_cust = theme.btn("+ عميل", "", self.new_customer)
        self.date = QDateEdit(QDate.currentDate()); self.date.setCalendarPopup(True); self.date.setDisplayFormat("yyyy-MM-dd")
        self.pay = QComboBox(); self.pay.addItems(["آجل", "نقدي"])
        self.wh = QComboBox()
        with db.session() as s:
            for w in s.scalars(select(Warehouse).where(Warehouse.active == True).order_by(Warehouse.id)): self.wh.addItem(w.name, w.id)  # noqa
        self.notes = QLineEdit(); self.notes.setPlaceholderText("ملاحظات")
        g.addWidget(QLabel("العميل"), 0, 0); g.addWidget(self.cust, 0, 1); g.addWidget(self.add_cust, 0, 2)
        g.addWidget(QLabel("التاريخ"), 0, 3); g.addWidget(self.date, 0, 4)
        g.addWidget(QLabel("الدفع"), 0, 5); g.addWidget(self.pay, 0, 6)
        g.addWidget(QLabel("المخزن"), 1, 0); g.addWidget(self.wh, 1, 1); g.addWidget(QLabel("ملاحظات"), 1, 3); g.addWidget(self.notes, 1, 4, 1, 3)
        v.addWidget(top)

        bar = QHBoxLayout()
        self.b_add = theme.btn("+ سطر", "", lambda: self.add_row()); self.b_find = theme.btn("بحث عن صنف (F2)", "", self.find_item)
        self.b_del = theme.btn("حذف السطر", "", self.del_row)
        for b in (self.b_add, self.b_find, self.b_del): bar.addWidget(b)
        bar.addStretch(); hl = QLabel("اكتب كود الصنف واضغط Enter — أو F2 للبحث. اكتب الكراتين أو المتر والتاني يتحسب لوحده."); hl.setObjectName("hint"); bar.addWidget(hl)
        v.addLayout(bar)

        self.t = QTableWidget(0, len(H)); self.t.setHorizontalHeaderLabels(H); self.t.setAlternatingRowColors(True)
        self.t.verticalHeader().setVisible(False); self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        for i, w in enumerate((40, 140, 240, 70, 70, 80, 95, 90, 70, 110, 100, 120)): self.t.setColumnWidth(i, w)
        self.t.horizontalHeader().setSectionResizeMode(C_DESC, QHeaderView.Stretch)
        self.t.itemChanged.connect(self.changed); v.addWidget(self.t, 1)
        from PySide6.QtGui import QShortcut, QKeySequence
        QShortcut(QKeySequence("F2"), self, self.find_item)

        foot = QHBoxLayout(); self.lbl = {}
        for k, t in (("sub", "الإجمالي قبل الخصم"), ("disc", "الخصم"), ("vat", f"الضريبة {self.vat_rate:g}%"), ("tot", "الإجمالي النهائي")):
            card = QGroupBox(t); cl = QVBoxLayout(card); l = QLabel("0.00"); l.setStyleSheet("font-size:14pt;font-weight:bold;color:#312e81"); l.setAlignment(Qt.AlignCenter)
            cl.addWidget(l); self.lbl[k] = l; foot.addWidget(card)
        foot.addStretch(); v.addLayout(foot)
        act = QHBoxLayout()
        self.b_save = theme.btn("حفظ كمسودة", "", lambda: self.save("مسودة")); self.b_final = theme.btn("اعتماد نهائي", "green", self.finalize)
        self.b_print = theme.btn("طباعة / PDF", "", self.do_print)
        self.b_xls = theme.btn("تصدير الفاتورة Excel", "excel", self.do_export)
        for b in (self.b_save, self.b_final, self.b_print, self.b_xls): act.addWidget(b)
        act.addStretch(); act.addWidget(theme.btn("إغلاق", "", self.close)); v.addLayout(act)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED}"); v.addWidget(self.err)

        if invoice_id: self.load(invoice_id)
        else: self.add_row(); self.b_print.setEnabled(False); self.b_xls.setEnabled(False)

    # ---------------- بيانات
    def load_customers(self, select_id=None):
        self.cust.clear()
        with db.session() as s:
            for c in s.scalars(select(Customer).where(Customer.active == True).order_by(Customer.name)):  # noqa
                self.cust.addItem(c.name + (f"  [{c.tax_id}]" if c.tax_id else ""), c.id)
        self.cust.setCurrentIndex(-1)
        if select_id: self.cust.setCurrentIndex(self.cust.findData(select_id))

    def new_customer(self):
        d = CustomerDialog(self)
        if d.exec():
            with db.session() as s: cid = s.scalar(select(func.max(Customer.id)))
            self.load_customers(cid)

    def load(self, inv_id):
        with db.session() as s:
            inv = s.scalar(select(Invoice).options(joinedload(Invoice.lines)).where(Invoice.id == inv_id))
            self.number, self.status = inv.number, inv.status
            self.hdr.setText(f"فاتورة مبيعات {inv.number} — {inv.status}")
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
        self.b_print.setEnabled(True)

    def set_readonly(self):
        for w in (self.cust, self.date, self.pay, self.wh, self.notes, self.add_cust, self.b_add, self.b_find, self.b_del, self.b_save, self.b_final):
            w.setEnabled(False)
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
        self.lbl["sub"].setText(fmt(t["subtotal"])); self.lbl["disc"].setText(fmt(t["discount"])); self.lbl["vat"].setText(fmt(t["vat"])); self.lbl["tot"].setText(fmt(t["total"]))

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
        self.hdr.setText(f"فاتورة مبيعات {self.number} — {self.status}"); self.b_print.setEnabled(True)
        if not quiet: theme.info(self, f"اتحفظت الفاتورة {self.number} ({self.status})", "تم")
        return True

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
    p, _ = QFileDialog.getSaveFileName(parent, "تصدير Excel", f"فواتير_{name}.xlsx", "Excel (*.xlsx)")
    if not p: return
    heads, lines = sv.invoices_export_data(ids)
    try: tt.write_xlsx(p, "", None, None, sheets=[("الفواتير", sv.INVOICE_HEAD, heads), ("البنود", sv.LINE_HEAD, lines)])
    except PermissionError: theme.warn(parent, "الملف مفتوح في Excel — اقفله وجرّب تاني"); return
    theme.info(parent, f"اتصدّر {len(heads)} فاتورة ({len(lines)} سطر) في:\n{p}", "تم التصدير")


ETA_COLOR = {"Valid": "#166534", "Submitted": "#1d4ed8", "في الانتظار": "#b45309", "Invalid": "#b91c1c", "Rejected": "#b91c1c", "Error": "#b91c1c"}


class InvoicesPage(QWidget):
    KIND = "sale"

    def __init__(self, user):
        super().__init__(); self.user = user; self.can_edit = sv.can(user, "inv_edit"); self.can_cancel = sv.can(user, "inv_cancel")
        v = QVBoxLayout(self); v.addWidget(theme.title("فواتير المبيعات"))
        bar = QHBoxLayout()
        self.q = QLineEdit(); self.q.setPlaceholderText("بحث: رقم الفاتورة / اسم العميل"); bar.addWidget(self.q, 1)
        today = QDate.currentDate()
        self.d1 = QDateEdit(QDate(today.year(), today.month(), 1)); self.d2 = QDateEdit(today)
        for d in (self.d1, self.d2): d.setCalendarPopup(True); d.setDisplayFormat("yyyy-MM-dd")
        bar.addWidget(QLabel("من")); bar.addWidget(self.d1); bar.addWidget(QLabel("إلى")); bar.addWidget(self.d2)
        self.st = QComboBox(); self.st.addItems(["كل الحالات", "مسودة", "نهائية", "ملغاة"]); bar.addWidget(self.st)
        v.addLayout(bar)
        bar2 = QHBoxLayout()
        if self.can_edit: bar2.addWidget(theme.btn("+ فاتورة جديدة", "primary", self.new))
        bar2.addWidget(theme.btn("فتح", "", self.open)); bar2.addWidget(theme.btn("طباعة الفاتورة / PDF", "", self.printit))
        if self.can_edit: bar2.addWidget(theme.btn("إرسال للضرائب", "green", self.send_eta))
        if self.can_cancel: bar2.addWidget(theme.btn("إلغاء الفاتورة", "danger", self.cancel))
        if self.can_edit: bar2.addWidget(theme.btn("حذف مسودة", "", self.delete))
        bar2.addStretch(); self.sum = QLabel(""); self.sum.setObjectName("hint"); bar2.addWidget(self.sum); v.addLayout(bar2)
        bar3 = QHBoxLayout()
        if self.can_edit:
            bar3.addWidget(theme.btn("استيراد فواتير Excel", "excel", self.imp)); bar3.addWidget(theme.btn("نموذج ملف الاستيراد", "", self.template))
        bar3.addWidget(theme.btn("تصدير الفاتورة Excel", "excel", self.export_one))
        bar3.addWidget(theme.btn("تصدير كل الظاهر Excel (بالبنود)", "excel", self.export_all))
        bar3.addWidget(theme.btn("طباعة القائمة", "", lambda: tt.print_view(self, self.t, "فواتير المبيعات",
                                                                          f"من {self.d1.date().toString('yyyy-MM-dd')} إلى {self.d2.date().toString('yyyy-MM-dd')}")))
        bar3.addStretch(); v.addLayout(bar3)
        self.t = QTableWidget(0, 8); self.t.setHorizontalHeaderLabels(["رقم الفاتورة", "التاريخ", "العميل", "الدفع", "الحالة", "الإجمالي قبل الضريبة", "الإجمالي", "حالة الضرائب"])
        self.t.setAlternatingRowColors(True); self.t.setSelectionBehavior(QAbstractItemView.SelectRows); self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.t.verticalHeader().setVisible(False); self.t.horizontalHeader().setStretchLastSection(True)
        for i, w in enumerate((130, 100, 300, 70, 80, 140, 120)): self.t.setColumnWidth(i, w)
        v.addWidget(self.t)
        for w in (self.q,): w.textChanged.connect(self.reload)
        self.st.currentIndexChanged.connect(self.reload); self.d1.dateChanged.connect(self.reload); self.d2.dateChanged.connect(self.reload)
        self.t.doubleClicked.connect(lambda *_: self.open()); self.reload()

    def reload(self, *_):
        q = self.q.text().strip()
        with db.session() as s:
            sel = select(Invoice).options(joinedload(Invoice.customer)).where(Invoice.kind == self.KIND, Invoice.date >= self.d1.date().toPython(), Invoice.date <= self.d2.date().toPython())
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
        self.sum.setText(f"{len(rows)} فاتورة — إجمالي (من غير الملغي): {total:,.2f} ج.م")

    def _id(self):
        r = self.t.currentRow()
        if r < 0: theme.info(self, "اختار فاتورة الأول"); return None
        return self.t.item(r, 0).data(Qt.UserRole)

    def new(self):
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
        p, _ = QFileDialog.getSaveFileName(self, "نموذج استيراد الفواتير", "نموذج_استيراد_الفواتير.xlsx", "Excel (*.xlsx)")
        if not p: return
        tt.write_xlsx(p, "الفواتير", sv.INVOICE_IMPORT_COLS, sv.invoice_template_rows())
        theme.info(self, "اتحفظ النموذج. كل صف = صنف واحد، والصفوف اللي ليها نفس «رقم الفاتورة في الملف» بتبقى فاتورة واحدة.\n\n" + p, "تم")

    def imp(self):
        p, _ = QFileDialog.getOpenFileName(self, "ملف الفواتير", "", "Excel (*.xlsx *.xlsm)")
        if not p: return
        try: r = sv.import_invoices(p, self.user.username)
        except Exception as e: theme.warn(self, f"الملف مش مفهوم: {e}"); return
        msg = f"اتعملت {r['created']} فاتورة (كمسودة — راجعها واعتمدها)."
        if r["errors"]: msg += f"\n\nمشاكل ({len(r['errors'])}):\n" + "\n".join(r["errors"][:15])
        theme.info(self, msg, "استيراد الفواتير"); self.reload()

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
