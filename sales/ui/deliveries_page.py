"""المخزن (إذن مخزن + إذن تسليم) — بوابة الأمن (خروج العربية) — مراجعة إذون التسليم — إصدار الفواتير."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QBrush
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidgetItem, QLineEdit, QDialog, QLabel, QGridLayout,
                               QTabWidget, QAbstractItemView, QComboBox, QInputDialog)
from .. import services as sv, cycle as cy
from . import theme, table_tools as tt
from . import cycle_widgets as cw
from .invoices_page import num, fmt


# ---------------------------------------------------------------- عرض / طباعة إذن
def print_delivery(parent, did, which="تسليم"):
    d = cy.get_delivery(did); c = d.customer
    with_price = which == "تسليم"
    head = ["م", "الكود", "الصنف", "المقاس", "الفرز", "اللون / التون", "م/كرتونة", "الكراتين", "الأمتار م2"] + (["السعر", "الإجمالي"] if with_price else [])
    rows = [[l.line_no, l.code, l.description, l.size, l.sorting, " / ".join(x for x in (l.color, l.tone) if x), fmt(l.m_per_box, 3),
             fmt(l.boxes, 3), fmt(l.qty)] + ([fmt(l.unit_price), fmt(l.total)] if with_price else []) for l in d.lines]
    meta = [("العميل / الوكيل", c.name), ("المحافظة", c.governorate), ("التصريح", d.permit.number if d.permit else ""),
            ("إذن المخزن", d.cp_number), ("إذن التسليم", d.number), ("التاريخ", f"{d.date:%Y-%m-%d}"),
            ("العربية", d.car), ("السائق", f"{d.driver}  {d.driver_phone}".strip()), ("الحالة", d.status), ("ملاحظات", d.notes)]
    tots = [("إجمالي الكراتين", fmt(d.boxes, 3)), ("إجمالي الأمتار", fmt(d.meters))]
    if with_price: tots += [("قبل الضريبة", fmt(d.subtotal - d.discount)), ("الضريبة", fmt(d.vat)), ("الإجمالي", fmt(d.total) + " ج.م")]
    title = "إذن تسليم مبيعات" if which == "تسليم" else "إذن صرف مخزن"
    h = cw.document_html(title, d.number if which == "تسليم" else d.cp_number, meta, head, rows, tots, ("أمين المخزن", "السائق", "المستلم", "الأمن"))
    tt.print_html(parent, f"{title} {d.number}", h, landscape=with_price)


class DeliveryView(QDialog):
    """فحص إذن التسليم (للقراءة بس)"""
    def __init__(self, did, parent=None, actions=()):
        super().__init__(parent); d = cy.get_delivery(did); self.did = did
        self.setWindowTitle(f"إذن تسليم {d.number}"); self.resize(1250, 680)
        self.setStyleSheet("QDialog{background:#F8FAFC}")      # خلفية فاتحة مضمونة (منع الشاشة السودا على وضع ويندوز الداكن)
        v = QVBoxLayout(self); v.setSpacing(10)
        bg, fg = cw.STATUS_STYLE.get(d.status, ("#F1F5F9", "#334155"))
        top = QHBoxLayout(); top.addWidget(theme.title(f"إذن تسليم {d.number}")); st = QLabel(d.status)
        st.setStyleSheet(f"background:{bg};color:{fg};border-radius:11px;padding:4px 12px;font-weight:600"); top.addWidget(st); top.addStretch()
        for txt, kind, fn in actions: b = theme.btn(txt, kind, lambda _=False, f=fn: (f(), self.accept())); b.setMinimumHeight(42); top.addWidget(b)
        top.addWidget(theme.btn("طباعة A4", "", lambda: print_delivery(self, did))); v.addLayout(top)
        cf, cl = theme.card(); g = QGridLayout(); g.setHorizontalSpacing(24)
        info = [("العميل", d.customer.name), ("المحافظة", d.customer.governorate), ("التصريح", d.permit.number if d.permit else ""),
                ("إذن المخزن", d.cp_number), ("التاريخ", f"{d.date:%Y-%m-%d}"), ("العربية", d.car), ("السائق", f"{d.driver} {d.driver_phone}"),
                ("صرفه", d.created_by), ("خروج", f"{d.exit_by}  {d.exit_at:%Y-%m-%d %H:%M}" if d.exit_at else "—"),
                ("المراجعة", f"{d.reviewed_by}  {d.reviewed_at:%Y-%m-%d %H:%M}" if d.reviewed_at else "—"),
                ("الفاتورة", d.invoice.number if d.invoice else "—"), ("ملاحظات", d.notes)]
        for i, (a, b) in enumerate(info):
            la = QLabel(a); la.setStyleSheet("color:#64748B"); lb = QLabel(str(b or "")); lb.setStyleSheet("font-weight:600")
            g.addWidget(la, i // 4, (i % 4) * 2); g.addWidget(lb, i // 4, (i % 4) * 2 + 1)
        cl.addLayout(g); v.addWidget(cf)
        # رحلة المستند (سجل الاعتماد والتحركات)
        pm = d.permit
        trail = [("📝 التصريح", pm.created_by if pm else "", pm.created_at if pm else None),
                 ("✅ الاعتماد", pm.approved_by if pm else "", getattr(pm, "approved_at", None) if pm else None),
                 ("📦 توجيه للمخزن", getattr(pm, "released_by", "") if pm else "", getattr(pm, "released_at", None) if pm else None),
                 ("🏭 صرف المخزن", d.created_by, d.date),
                 ("🚪 الخروج", d.exit_by, d.exit_at),
                 ("🔍 المراجعة", d.reviewed_by, d.reviewed_at),
                 ("🧾 الفاتورة", (d.invoice.number if d.invoice else ""), getattr(d.invoice, "date", None) if d.invoice else None)]
        tf, tl = theme.card(); trow = QHBoxLayout()
        for i, (lbl, who, when) in enumerate(trail):
            done = bool(who)
            box = QVBoxLayout(); t1 = QLabel(lbl); t1.setStyleSheet(f"font-weight:700;color:{'#166534' if done else '#94A3B8'}")
            t2 = QLabel(who or "—"); t2.setStyleSheet(f"color:{'#0F172A' if done else '#CBD5E1'};font-size:8pt")
            wtxt = (f"{when:%Y-%m-%d}" if hasattr(when, "year") else "") if done else ""
            t3 = QLabel(wtxt); t3.setStyleSheet("color:#64748B;font-size:7.5pt")
            box.addWidget(t1); box.addWidget(t2); box.addWidget(t3); trow.addLayout(box)
            if i < len(trail) - 1:
                ar = QLabel("←"); ar.setStyleSheet(f"color:{'#16A34A' if done else '#E2E8F0'};font-size:14pt"); trow.addWidget(ar)
        tl.addLayout(trow); v.addWidget(tf)
        t = cw.table(["م", "الكود", "الصنف", "المقاس", "الفرز", "اللون", "التون", "م/كرتونة", "الكراتين", "الأمتار م2", "السعر", "الإجمالي"],
                     (34, 140, 230, 80, 60, 90, 80, 70, 80, 90, 90))
        cw.fill(t, [dict(n=l.line_no, code=l.code, d=l.description, s=l.size, so=l.sorting, c=l.color, tn=l.tone, m=l.m_per_box, b=l.boxes,
                         q=l.qty, p=l.unit_price, tot=l.total) for l in d.lines],
                [("n", ""), ("code", "b"), ("d", "r"), ("s", ""), ("so", ""), ("c", ""), ("tn", ""), ("m", "n"), ("b", "n"), ("q", "n"), ("p", "m"), ("tot", "m")])
        v.addWidget(t, 1)
        v.addWidget(QLabel(f"إجمالي الكراتين: {fmt(d.boxes, 3)}    ·    الأمتار: {fmt(d.meters)} م2    ·    قبل الضريبة: {fmt(d.subtotal - d.discount)}"
                           f"    ·    الإجمالي: {fmt(d.total)} ج.م"))


# ====================================================================== المخزن
class DeliveryDialog(QDialog):
    """صرف من تصريح معتمد: إذن صرف مخازن إنتاج تام (CP) — وبعدها المبيعات تطلّع إذن التسليم والفاتورة"""
    def __init__(self, user, permit_id, parent=None):
        super().__init__(parent); self.user = user; self.pid = permit_id; self.did = None
        p, self.lines = cy.permit_remaining(permit_id)
        self.setWindowTitle(f"صرف تصريح {p.number}"); self.resize(1300, 720); v = QVBoxLayout(self); v.setSpacing(10)
        v.addWidget(cw.banner(f"صرف تصريح {p.number} — {p.customer.name}",
                              f"{p.customer.governorate or ''}  ·  الدفع: {p.payment}  ·  اعتمده: {p.approved_by}   —   اكتب الكراتين اللي هتتحمل على العربية دي (الافتراضي = الباقي كله)"))
        g = QGridLayout(); self.car = QLineEdit(); self.car.setPlaceholderText("مثلاً: ن ب ط 1234")
        self.driver = QLineEdit(); self.phone = QLineEdit(); self.notes = QLineEdit()
        for i, (a, w) in enumerate((("رقم العربية", self.car), ("السائق", self.driver), ("تليفون السائق", self.phone), ("ملاحظات", self.notes))):
            g.addWidget(QLabel(a), 0, i); g.addWidget(w, 1, i)
        v.addLayout(g)
        H = ["م", "الكود", "الصنف", "المقاس", "الفرز", "اللون", "التون", "م/كرتونة", "المطلوب كراتين", "اتصرف قبل كده", "الباقي", "صرف دلوقتي (كراتين)", "أمتار م2", "الرصيد في المخزن م2"]
        self.t = cw.table(H, (34, 130, 200, 70, 60, 80, 80, 70, 100, 100, 80, 130, 80), multi=False)
        self.t.setEditTriggers(QAbstractItemView.AllEditTriggers)
        self.t.setRowCount(len(self.lines)); self._busy = True
        for r, l in enumerate(self.lines):
            with_bal = sv.item_balance(l["item_id"]) if l["item_id"] else None
            vals = [r + 1, l["code"], l["description"], l["size"], l["sorting"], l["color"], l["tone"], fmt(l["m_per_box"], 3), fmt(l["boxes"], 3),
                    fmt(l["boxes"] - l["rem_boxes"], 3), fmt(l["rem_boxes"], 3), fmt(l["rem_boxes"], 3), fmt(cy.m2(l["rem_boxes"], l["m_per_box"])),
                    "" if with_bal is None else fmt(with_bal)]
            for c, val in enumerate(vals):
                it = cw.cell(val)
                if c not in (6, 11): it.setFlags(it.flags() & ~Qt.ItemIsEditable); it.setBackground(QBrush(QColor("#F3F4F8")))
                else: it.setBackground(QBrush(QColor("#F0FDFA")))
                self.t.setItem(r, c, it)
        self._busy = False; self.t.itemChanged.connect(self.changed); v.addWidget(self.t, 1)
        self.err = QLabel(""); self.err.setStyleSheet(f"color:{theme.RED};font-weight:600"); v.addWidget(self.err)
        b = QHBoxLayout(); self.tot = theme.hint(""); b.addWidget(self.tot); b.addStretch()
        b.addWidget(theme.btn("إلغاء", "", self.reject))
        ok = theme.btn("عمل إذن المخزن وإذن التسليم", "primary", self.save); ok.setMinimumHeight(44); b.addWidget(ok); v.addLayout(b)
        self.update_tot()

    def changed(self, it):
        if self._busy or it.column() != 11: return
        r = it.row(); l = self.lines[r]
        self._busy = True; self.t.item(r, 12).setText(fmt(cy.m2(num(it.text()), l["m_per_box"]))); self._busy = False
        self.update_tot()

    def update_tot(self):
        b = sum(num(self.t.item(r, 11).text()) for r in range(self.t.rowCount())); m = sum(num(self.t.item(r, 12).text()) for r in range(self.t.rowCount()))
        self.tot.setText(f"هيتصرف: {fmt(b, 3)} كرتونة  ·  {fmt(m)} م2")

    def save(self):
        boxes = {l["id"]: num(self.t.item(r, 11).text()) for r, l in enumerate(self.lines)}
        tones = {l["id"]: self.t.item(r, 6).text() for r, l in enumerate(self.lines)}
        short = [l["code"] for r, l in enumerate(self.lines)
                 if self.t.item(r, 13).text() and num(self.t.item(r, 12).text()) > num(self.t.item(r, 13).text()) + 1e-6]
        if short and not theme.ask(self, "⚠ الكمية أكبر من الرصيد المسجّل في المخزن للأصناف دي:\n" + "، ".join(short) +
                                   "\n\nتكمّل الصرف برضه؟"): return
        try:
            self.did = cy.create_delivery(self.pid, boxes, self.user.username, self.car.text().strip(), self.driver.text().strip(),
                                          self.phone.text().strip(), self.notes.text().strip(), tones=tones)
        except ValueError as e:
            self.err.setText(str(e)); return
        d = cy.get_delivery(self.did)
        if theme.ask(self, f"اتعمل إذن المخزن {d.cp_number} وإذن التسليم {d.number}.\nتطبع إذن التسليم دلوقتي؟", "تم"):
            print_delivery(self, self.did)
        self.accept()


DELIV_HEAD = ["إذن التسليم", "إذن المخزن", "التصريح", "النوع", "التاريخ", "العميل / الوكيل", "المحافظة", "العربية", "السائق", "الكراتين", "الأمتار م2",
              "القيمة الإجمالية", "الحالة", "صرفه", "خروج", "الفاتورة", "إجراءات"]
DELIV_COLS = [("number", "b"), ("cp_number", ""), ("permit", ""), ("channel_name", ""), ("date", "d"), ("customer", "r"), ("governorate", ""), ("car", ""), ("driver", ""),
              ("boxes", "n"), ("meters", "n"), ("total", "m"), ("status", "s"), ("created_by", ""), ("exit_at", "t"), ("invoice", "")]


class WarehousePage(QWidget):
    CHANNEL = None; TITLE = "المخزن: إذون الصرف والتسليم (محلي + نقدي + تصدير)"

    def __init__(self, user):
        super().__init__(); self.user = user; self.can_issue = sv.can(user, "warehouse_issue"); v = cw.page_layout(self)
        v.addWidget(cw.banner(self.TITLE, "التصاريح اللي المبيعات وجّهتها للمخزن بتظهر هنا — الصرف بيعمل إذن صرف مخازن إنتاج تام (CP) ويخصم الفعلي من المخزون (لو ناقص يبقى مصروف جزئي)، وبعدها الإذن يروح للمبيعات",
                              [theme.btn("تحديث", "", self.reload)], color="#14532D"))
        self.k = cw.Kpis(6); v.addWidget(self.k)
        self.tabs = QTabWidget(); v.addWidget(self.tabs, 1)
        self.tabs.setStyleSheet(                      # تابات على شكل صناديق ملوّنة متفرقة عن بعض
            "QTabBar::tab{padding:9px 22px;margin-left:8px;border-radius:9px 9px 0 0;font-weight:bold;"
            "background:#E2E8F0;color:#334155;border:1px solid #CBD5E1;}"
            "QTabBar::tab:selected{background:#0D9488;color:white;border-color:#0D9488;}"
            "QTabWidget::pane{border:1px solid #CBD5E1;border-radius:8px;top:-1px;}")
        # ---- تصاريح جاهزة للصرف
        w1 = QWidget(); w1.setObjectName("tabpage"); w1.setStyleSheet("QWidget#tabpage{background:white}"); l1 = QVBoxLayout(w1)
        b = QHBoxLayout(); self.q1 = cw.search_box("بحث برقم التصريح / العميل…", self.reload); b.addWidget(self.q1, 1)
        if self.can_issue: b.addWidget(theme.btn("صرف التصريح (إذن صرف مخازن إنتاج تام)", "primary", self.issue))
        b.addWidget(theme.btn("عرض التصريح", "", self.view_permit)); l1.addLayout(b)
        self.t1 = cw.table(["رقم التصريح", "النوع", "التاريخ", "العميل / الوكيل", "المحافظة", "الكراتين", "الأمتار م2", "الإجمالي", "الحالة", "اعتمده", "وقت الاعتماد", "إجراءات"],
                           (110, 70, 100, 260, 110, 80, 90, 120, 130, 100), multi=False)
        self.t1.doubleClicked.connect(lambda *_: self.issue() if self.can_issue else self.view_permit()); l1.addWidget(self.t1)
        self.tabs.addTab(w1, "تصاريح جاهزة للصرف")
        # ---- إذون التسليم
        w2 = QWidget(); w2.setObjectName("tabpage"); w2.setStyleSheet("QWidget#tabpage{background:white}"); l2 = QVBoxLayout(w2)
        b = QHBoxLayout(); self.q2 = cw.search_box("بحث برقم الإذن / المخزن / التصريح / العميل / العربية…", self.reload); b.addWidget(self.q2, 1)
        self.dr = cw.DateRange(0, on_change=self.reload); b.addWidget(self.dr)
        self.st = cw.combo([cy.D_WAIT, cy.D_OUT, cy.D_APPROVED, cy.D_INVOICED, cy.D_CANCEL], "كل الحالات"); self.st.currentIndexChanged.connect(self.reload); b.addWidget(self.st)
        l2.addLayout(b)
        b = QHBoxLayout()
        b.addWidget(theme.btn("🔍 فحص", "", self.inspect)); b.addWidget(theme.btn("طباعة إذن التسليم (A4)", "", lambda: self._print("تسليم")))
        b.addWidget(theme.btn("طباعة إذن المخزن", "", lambda: self._print("مخزن")))
        if self.can_issue: b.addWidget(theme.btn("إلغاء الإذن (قبل الخروج)", "danger", self.cancel))
        b.addStretch(); self.sum = theme.hint(""); b.addWidget(self.sum)
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t2, "إذون التسليم")))
        b.addWidget(theme.btn("طباعة القائمة", "", lambda: tt.print_view(self, self.t2, "إذون التسليم", self.dr.text()))); l2.addLayout(b)
        self.t2 = cw.table(DELIV_HEAD, (82, 72, 72, 48, 98, 180, 75, 92, 82, 60, 72, 100, 165, 70, 118, 70)); l2.addWidget(self.t2)
        self.t2.doubleClicked.connect(lambda *_: self.inspect())
        self.tabs.addTab(w2, "إذون التسليم"); self.reload()

    def reload(self, *_):
        ready = cy.permits_list(None, None, "", self.q1.text(), self.CHANNEL, statuses=[cy.P_APPROVED, cy.P_PARTIAL], released=True)
        cw.fill(self.t1, ready, [("number", "b"), ("channel_name", ""), ("date", "d"), ("customer", "r"), ("governorate", ""), ("boxes", "n"), ("meters", "n"), ("total", "m"),
                                 ("status", "s"), ("approved_by", ""), ("approved_at", "t")])
        from .permits_page import print_permit
        cw.add_actions(self.t1, ready, lambda r: [("view", cw.on_row(self.t1, r["id"], self.view_permit)),
                                                  (("truck", "#0D9488", "صرف التصريح"), cw.on_row(self.t1, r["id"], self.issue) if self.can_issue else None),
                                                  ("print", lambda: print_permit(self, r["id"]))])
        d1, d2 = self.dr.range()
        rows = cy.deliveries_list(d1, d2, self.st.currentData(), self.q2.text(), channel=self.CHANNEL); cw.fill(self.t2, rows, DELIV_COLS)
        cw.add_actions(self.t2, rows, lambda r: [("view", cw.on_row(self.t2, r["id"], self.inspect)), ("print", lambda: print_delivery(self, r["id"]))])
        today = cy.deliveries_list(*(2 * [__import__("datetime").date.today()]), channel=self.CHANNEL)
        today = [r for r in today if r["status"] != cy.D_CANCEL]
        st = cy.delivery_stats(channel=self.CHANNEL)
        self.k.set([("تصاريح جاهزة للصرف", len(ready), theme.AMBER), ("إذون النهارده", len(today), "#0F172A"),
                    ("بانتظار الخروج من البوابة", st["wait"], "#B45309"), ("خرجت النهارده", sum(1 for r in today if r["exit_at"]), theme.GREEN),
                    ("كراتين النهارده", sum(r["boxes"] for r in today), "#1D4ED8"), ("أمتار النهارده م2", sum(r["meters"] for r in today), theme.PRIMARY)])
        self.tabs.setTabText(0, f"تصاريح جاهزة للصرف ({len(ready)})")
        self.sum.setText(f"{len(rows)} إذن — {sum(r['boxes'] for r in rows if r['status'] != cy.D_CANCEL):,.0f} كرتونة")

    def issue(self):
        pid = cw.current_id(self.t1)
        if not pid: theme.info(self, "اختار تصريح من القائمة"); return
        if DeliveryDialog(self.user, pid, self).exec(): self.tabs.setCurrentIndex(1)
        self.reload()

    def view_permit(self):
        from .permits_page import PermitEditor
        pid = cw.current_id(self.t1)
        if pid: PermitEditor(self.user, pid, self, self.CHANNEL, readonly=True).exec()
        elif self.t1.rowCount() == 0: theme.info(self, "مفيش تصاريح معتمدة للصرف دلوقتي.")
        else: theme.info(self, "اختار تصريح من القائمة الأول (أو استخدم زر 👁 جنب الصف).")

    def inspect(self):
        did = cw.current_id(self.t2)
        if did: DeliveryView(did, self).exec()

    def _print(self, which):
        did = cw.current_id(self.t2)
        if did: print_delivery(self, did, which)

    def cancel(self):
        did = cw.current_id(self.t2)
        if not did or not theme.ask(self, "إلغاء إذن التسليم ده؟ الكميات هترجع للمخزون وللتصريح."): return
        try: cy.cancel_delivery(did, self.user.username)
        except ValueError as e: theme.warn(self, str(e))
        self.reload()

    def refresh(self): self.reload()


# ====================================================================== بوابة الأمن
class SecurityPage(QWidget):
    CHANNEL = None; TITLE = "مكتب الأمن — اعتماد خروج الشحنات والعربيات"

    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        v.addWidget(cw.banner(self.TITLE, "إذن التسليم والفاتورة بيوصلوا من المبيعات (والتصدير): راجع الورق على العربية، ولو مطابقة دوس «مطابقة — تم التصريح بالخروج»",
                              [theme.btn("تحديث", "", self.reload)], color="#7C2D12"))
        self.k = cw.Kpis(4); v.addWidget(self.k)
        b = QHBoxLayout(); self.q = cw.search_box("اكتب رقم إذن التسليم أو رقم العربية أو اسم العميل…", self.reload); self.q.setMinimumHeight(46)
        self.q.setStyleSheet("font-size:13pt"); b.addWidget(self.q, 1)
        self.view = QComboBox(); self.view.addItems(["مستنية خروج", "خرجت النهارده"]); self.view.currentIndexChanged.connect(self.reload); b.addWidget(self.view)
        v.addLayout(b)
        b = QHBoxLayout()
        self.b_exit = theme.btn("✓ مطابقة — تم التصريح بالخروج", "primary", self.do_exit); self.b_exit.setMinimumHeight(50)
        self.b_exit.setStyleSheet(f"QPushButton{{background:{theme.GREEN};color:white;font-size:13pt;border:none;border-radius:12px;padding:8px 26px}}")
        b.addWidget(self.b_exit); b.addWidget(theme.btn("🔍 فحص الإذن (الأصناف)", "", self.inspect))
        self.b_wa = theme.btn("واتساب للعميل", "", self.whatsapp)
        self.b_wa.setStyleSheet("QPushButton{background:#25D366;color:white;border:none;border-radius:10px;padding:8px 18px;font-weight:bold}")
        b.addWidget(self.b_wa); b.addWidget(theme.btn("🖨 بيان المنصرف اليومي", "", self.daily)); b.addStretch()
        self.sum = theme.hint(""); b.addWidget(self.sum)
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "اعتماد خروج الشحنات"))); v.addLayout(b)
        self.t = cw.table(["إذن التسليم", "النوع", "إذن المخزن", "التصريح", "العميل / الوكيل", "العربية", "السائق", "الكراتين", "الأمتار م2", "وقت الإذن",
                           "الحالة", "خروج", "موظف الأمن", "إجراءات"], (100, 60, 90, 90, 240, 110, 130, 80, 90, 140, 150, 140))
        self.t.doubleClicked.connect(lambda *_: self.inspect()); v.addWidget(self.t, 1); self.reload()

    def reload(self, *_):
        import datetime as dt
        if self.view.currentIndex() == 0: rows = cy.deliveries_list(None, None, cy.D_WAIT, self.q.text(), channel=self.CHANNEL)
        else:
            rows = [r for r in cy.deliveries_list(None, None, "", self.q.text(), channel=self.CHANNEL) if r["exit_at"] and r["exit_at"].date() == dt.date.today()]
        cw.fill(self.t, rows, [("number", "b"), ("channel_name", ""), ("cp_number", ""), ("permit", ""), ("customer", "r"), ("car", "b"), ("driver", ""), ("boxes", "n"),
                               ("meters", "n"), ("created_at", "t"), ("status", "s"), ("exit_at", "t"), ("exit_by", "")])
        cw.add_actions(self.t, rows, lambda r: [("view", cw.on_row(self.t, r["id"], self.inspect)), ("print", lambda: print_delivery(self, r["id"]))])
        st = cy.delivery_stats(channel=self.CHANNEL)
        out_today = [r for r in cy.deliveries_list(None, None, "", "", channel=self.CHANNEL) if r["exit_at"] and r["exit_at"].date() == dt.date.today()]
        self.k.set([("عربيات مستنية خروج", st["wait"], theme.AMBER), ("خرجت النهارده", len(out_today), theme.GREEN),
                    ("كراتين خرجت النهارده", sum(r["boxes"] for r in out_today), "#1D4ED8"), ("أمتار خرجت النهارده م2", sum(r["meters"] for r in out_today), theme.PRIMARY)])
        self.b_exit.setEnabled(self.view.currentIndex() == 0)
        self.sum.setText(f"{len(rows)} إذن")
        if self.view.currentIndex() == 0 and len(rows) == 1: self.t.setCurrentCell(0, 0)

    def do_exit(self):
        ids = cw.selected_ids(self.t)
        if not ids: theme.info(self, "اختار إذن التسليم الأول"); return
        names = [self.t.item(r, 0).text() + "  (" + self.t.item(r, 4).text() + ")" for r in range(self.t.rowCount()) if self.t.item(r, 0).data(Qt.UserRole) in ids]
        if not theme.ask(self, "تأكيد إن العربية مطابقة للورق وتخرج:\n\n" + "\n".join(names)): return
        exp = sum(1 for r in range(self.t.rowCount()) if self.t.item(r, 0).data(Qt.UserRole) in ids and self.t.item(r, 1).text() == "تصدير")
        n = cy.gate_exit(ids, self.user.username); self.q.clear(); self.reload()
        if len(ids) == 1 and cy.whatsapp_link(ids[0])[0]:
            if theme.ask(self, f"تم التصريح بالخروج ✓\nتبعت رسالة واتساب للعميل إن الشحنة خرجت؟", "واتساب"): self.whatsapp(ids[0])
        else:
            msg = f"تم التصريح بخروج {n} إذن ✓"
            if n - exp: msg += f"\n{n - exp} محلي/نقدي راحوا للمراجعة في المالية."
            if exp: msg += f"\n{exp} تصدير خلصوا (التصدير مبيروحش مراجعة)."
            theme.info(self, msg, "تم التصريح")

    def whatsapp(self, did=None):
        from PySide6.QtGui import QDesktopServices
        from PySide6.QtCore import QUrl
        did = did or cw.current_id(self.t)
        if not did: theme.info(self, "اختار إذن التسليم الأول"); return
        url, phone = cy.whatsapp_link(did)
        if not url: theme.warn(self, "العميل ده مالوش رقم موبايل في بياناته.\nضيف الرقم من «الوكلاء محلي (العملاء)» وجرّب تاني."); return
        QDesktopServices.openUrl(QUrl(url))

    def daily(self):
        DailyDispatchDialog(self, self.CHANNEL).exec()

    def inspect(self):
        did = cw.current_id(self.t)
        if not did: return
        acts = [("✓ مطابقة — خروج", "primary", lambda: (cy.gate_exit([did], self.user.username)))] if self.view.currentIndex() == 0 else []
        DeliveryView(did, self, acts).exec(); self.reload()

    def refresh(self): self.reload()


# ====================================================================== مراجعة إذون التسليم
class ReviewPage(QWidget):
    """المراجعة في المالية (خطوة 9): مطابقة إذن التسليم والفاتورة بعد خروج العربية — اعتماد / رجوع للمبيعات / إلغاء الفاتورة / إشعار"""
    CHANNEL = "local"; TITLE = "مراجعة إذون تسليم المبيعات آجل"
    VIEWS = [("بانتظار المراجعة", "out"), ("مرتجع للمبيعات للتعديل", "fix"), ("معتمد — مستني الفاتورة النهائية", "approved"), ("اتفوترت ✓", "done"), ("الكل", "all")]

    def __init__(self, user):
        super().__init__(); self.user = user; self.can_review = sv.has_perm(user, "delivery_review"); self.can_inv = sv.can(user, "invoice_issue")
        v = cw.page_layout(self)
        self.b_issue = theme.btn("📄 إصدار الفاتورة النهائية للمعتمد", "primary", self.issue) if self.can_inv else None
        v.addWidget(cw.banner(self.TITLE, "بعد خروج العربية من الأمن: طابق إذن التسليم والفاتورة على الورق — اعتمد (الإذن يتعتمد للفوترة، والفاتورة النهائية خطوة بعدها في «فواتير المبيعات المحلية») أو رجّعها للمبيعات تتعدّل",
                              [self.b_issue, theme.btn("تحديث", "", self.reload)], color="#312E81"))
        self.k = cw.Kpis(4); v.addWidget(self.k)
        b = QHBoxLayout(); self.q = cw.search_box("بحث برقم إذن التسليم / المخزن / التصريح / العميل / الفاتورة…", self.reload); b.addWidget(self.q, 1)
        self.dr = cw.DateRange(0, all_dates=True, on_change=self.reload); b.addWidget(self.dr)
        self.st = QComboBox()
        for t, k in self.VIEWS: self.st.addItem(t, k)
        self.st.currentIndexChanged.connect(self.reload); b.addWidget(self.st); v.addLayout(b)
        b = QHBoxLayout(); b.addWidget(theme.btn("🔍 فحص", "", self.inspect))
        if self.can_review:
            b.addWidget(theme.btn("✓ مطابق — اعتماد", "green", self.approve)); b.addWidget(theme.btn("اعتماد كل الظاهر", "", self.approve_all))
            b.addWidget(theme.btn("↩ رجوع للمبيعات للتعديل", "", self.send_back))
            b.addWidget(theme.btn("✗ إلغاء الفاتورة", "danger", self.cancel_inv))
            b.addWidget(theme.btn("إشعار خصم (مرتجع)", "", self.credit_note))
        b.addWidget(theme.btn("⚖ كشف الفروق (تصريح/منصرف)", "gold", self.show_diff))
        b.addWidget(theme.btn("طباعة إذن التسليم", "", lambda: cw.current_id(self.t) and print_delivery(self, cw.current_id(self.t))))
        b.addWidget(theme.btn("طباعة الفاتورة", "", self.print_inv))
        b.addStretch(); self.sum = theme.hint(""); b.addWidget(self.sum)
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, self.TITLE)))
        b.addWidget(theme.btn("طباعة القائمة", "", lambda: tt.print_view(self, self.t, self.TITLE, self.st.currentText()))); v.addLayout(b)
        self.t = cw.table(["رقم الإذن", "التاريخ", "إذن المخزن", "التصريح", "اسم العميل", "الفاتورة", "الكراتين", "المتر م2", "بعد الضريبة (ج.م)",
                           "الحالة", "خروج", "راجعه", "ملاحظة المراجعة", "إجراءات"], (85, 95, 75, 75, 210, 75, 70, 80, 120, 180, 130, 80, 160))
        self.t.doubleClicked.connect(lambda *_: self.inspect()); v.addWidget(self.t, 1)
        from PySide6.QtGui import QShortcut, QKeySequence
        self._f2 = QShortcut(QKeySequence("F2"), self)      # F2 = تركيز خانة البحث وتحديد النص
        self._f2.activated.connect(lambda: (self.q.setFocus(), self.q.selectAll()))
        self.reload()

    def _guard(self) -> bool:
        """صلاحية المراجعة ممكن تكون مقفولة على ورديات معيّنة — بتتشيك وقت التنفيذ"""
        if sv.can(self.user, "delivery_review"): return True
        theme.warn(self, sv.shift_block_msg(self.user)); return False

    def _statuses(self):
        return {"out": [cy.D_OUT], "fix": [cy.D_FIX], "approved": [cy.D_APPROVED], "done": [cy.D_INVOICED],
                "all": [cy.D_WAIT, cy.D_OUT, cy.D_FIX, cy.D_APPROVED, cy.D_INVOICED]}[self.st.currentData()]

    def reload(self, *_):
        d1, d2 = self.dr.range()
        rows = cy.deliveries_list(d1, d2, "", self.q.text(), statuses=self._statuses(), channel=self.CHANNEL)
        for r in rows:
            r["shown"] = {cy.D_OUT: "بانتظار المراجعة", cy.D_APPROVED: "معتمد — مستني الفاتورة النهائية", cy.D_INVOICED: "اتفوترت ✓"}.get(r["status"], r["status"])
        cw.fill(self.t, rows, [("number", "b"), ("date", "d"), ("cp_number", ""), ("permit", ""), ("customer", "r"), ("invoice", "b"), ("boxes", "n"),
                               ("meters", "n"), ("total", "m"), ("shown", "s"), ("exit_at", "t"), ("reviewed_by", ""), ("review_notes", "r")])
        cw.add_actions(self.t, rows, lambda r: [("view", cw.on_row(self.t, r["id"], self.inspect)), ("print", lambda: print_delivery(self, r["id"]))])
        st = cy.delivery_stats(d1, d2, channel=self.CHANNEL)
        self.k.set([("بانتظار المراجعة", st["out"], theme.AMBER), ("مرتجع للمبيعات للتعديل", st["fix"], theme.RED),
                    ("معتمد — مستني الفاتورة", st["approved"], "#0D9488"), ("اتفوترت ✓", st["invoiced"], theme.GREEN)])
        old = cy.delivery_stats(channel=self.CHANNEL)["approved"]
        if self.b_issue: self.b_issue.setVisible(old > 0); self.b_issue.setText(f"📄 إصدار الفاتورة النهائية للمعتمد ({old})")
        self.sum.setText(f"عدد الإذون المعروضة: {len(rows)} — {sum(r['total'] for r in rows):,.2f} ج.م")

    def _row(self):
        did = cw.current_id(self.t)
        return next((r for r in cy.deliveries_list(None, None, "", "", channel=self.CHANNEL) if r["id"] == did), None) if did else None

    def inspect(self):
        did = cw.current_id(self.t)
        if not did: return
        r = self._row(); acts = []
        if self.can_review and r and r["status"] == cy.D_OUT:
            acts = [("✓ مطابق — اعتماد", "primary", lambda: self._guard() and cy.review_approve([did], self.user.username))]
        DeliveryView(did, self, acts).exec(); self.reload()

    def _approve(self, ids):
        if not self._guard(): return
        if not ids: theme.info(self, "اختار إذن أو أكتر"); return
        if not theme.ask(self, f"اعتماد {len(ids)} إذن (الورق مطابق)؟\nالإذن بيتعتمد للفوترة، وبعدها تطلّع الفاتورة النهائية من «فواتير المبيعات المحلية» (خطوة الفاتورة النهائية)."): return
        n = cy.review_approve(ids, self.user.username); theme.info(self, f"اتعتمد {n} إذن للفوترة ✓ — روح «فواتير المبيعات المحلية» تطلّع الفاتورة النهائية.", "تم"); self.reload()

    def approve(self): self._approve(cw.selected_ids(self.t))

    def approve_all(self): self._approve(cw.all_ids(self.t))

    def send_back(self):
        if not self._guard(): return
        ids = cw.selected_ids(self.t)
        if not ids: theme.info(self, "اختار الإذن الأول"); return
        reason, ok = QInputDialog.getText(self, "رجوع للمبيعات", "إيه اللي مش مطابق؟ (هيظهر للمبيعات عشان تعدّل):")
        if not ok: return
        try: n = cy.review_return(ids, reason, self.user.username)
        except ValueError as e: theme.warn(self, str(e)); return
        theme.info(self, f"رجع {n} إذن للمبيعات للتعديل — هيظهر عندهم في «إصدار إذن التسليم والفاتورة».", "تم"); self.reload()

    def cancel_inv(self):
        if not self._guard(): return
        r = self._row()
        if not r or not r["invoice_id"]: theme.info(self, "اختار إذن عليه فاتورة"); return
        if not theme.ask(self, f"إلغاء الفاتورة {r['invoice']}؟\nالإذن هيرجع للمبيعات تطلّع فاتورة جديدة، وبعدها يرجع للمراجعة."): return
        try: sv.set_status(r["invoice_id"], "ملغاة", self.user.username)
        except ValueError as e: theme.warn(self, str(e)); return
        theme.info(self, f"اتلغت الفاتورة {r['invoice']}.", "تم"); self.reload()

    def credit_note(self):
        if not self._guard(): return
        r = self._row()
        if not r or not r["invoice"]: theme.info(self, "اختار إذن عليه فاتورة"); return
        if r["status"] != cy.D_INVOICED:
            theme.info(self, "الإشعار بيتعمل على فاتورة نهائية (بعد الاعتماد). لو لسه بانتظار المراجعة: رجّعها للمبيعات تتعدّل أو ألغيها."); return
        from .returns_page import ReturnDialog
        ReturnDialog(self.user, self, r["invoice"]).exec(); self.reload()

    def show_diff(self):
        did = cw.current_id(self.t)
        if not did: theme.info(self, "اختار إذن تسليم الأول"); return
        DiffDialog(did, self).exec()

    def print_inv(self):
        r = self._row()
        if not r or not r["invoice_id"]: theme.info(self, "اختار إذن عليه فاتورة"); return
        from .print_invoice import print_invoice
        try: print_invoice(r["invoice_id"])
        except Exception as e: theme.warn(self, f"مقدرتش أعمل PDF: {e}")

    def issue(self):
        issue_invoices(self, self.user, self.CHANNEL); self.reload()

    def refresh(self): self.reload()


def issue_invoices(parent, user, channel="local"):
    """إذون قديمة اتعتمدت قبل الدورة الجديدة ومن غير فاتورة"""
    n = cy.delivery_stats(channel=channel)["approved"]
    if not n:
        theme.info(parent, "مفيش إذون معتمدة من المراجعة مستنية الفاتورة النهائية.\n\n"
                           "ده آخر خطوة في الدورة: بعد ما المراجعة تعتمد الإذن، من هنا تطلع الفاتورة النهائية "
                           "وتبقى جاهزة للضرائب.\n\n"
                           "عشان يظهر إذن هنا: تصريح بيع ← اعتماد ← إذن تسليم (مبيعات) ← صرف المخزن ← "
                           "البوابة ← مراجعة (اعتماد).", "مفيش إذون مستنية الفاتورة النهائية")
        return []
    if not theme.ask(parent, f"إصدار الفاتورة النهائية لـ{n} إذن معتمد من المراجعة؟\nالفواتير بتبقى نهائية وجاهزة للإرسال للضرائب."): return []
    ids = [r["id"] for r in cy.deliveries_list(None, None, cy.D_APPROVED, channel=channel)]
    nums = cy.issue_invoices(ids, user.username)
    theme.info(parent, f"اتعملت {len(nums)} فاتورة: {'، '.join(nums[:15])}{' …' if len(nums) > 15 else ''}", "تم")
    return nums


class CashReviewPage(ReviewPage):
    CHANNEL = "cash"; TITLE = "مراجعة وفوترة إذون التسليم النقدي"


# ====================================================================== المبيعات: إذن التسليم + الفاتورة (خطوة 6)
class SalesIssuePage(QWidget):
    """بعد ما المخزن يعمل إذن صرف مخازن إنتاج تام: المبيعات تطلّع إذن التسليم + الفاتورة وتطبعهم ← الأمن.
    والفواتير اللي المراجعة رجّعتها بتتعدّل هنا وترجع للمراجعة."""
    CHANNEL = "local"; TITLE = "إصدار إذن التسليم والفاتورة"; COLOR = None

    def __init__(self, user):
        super().__init__(); self.user = user; v = cw.page_layout(self)
        self.can = sv.can(user, "permits") or sv.can(user, "cash_sales") or sv.can(user, "invoice_issue")
        v.addWidget(cw.banner(self.TITLE, "إذون الصرف اللي المخزن عملها بتوصل هنا: اطبع إذن التسليم + الفاتورة للعميل، والعربية تروح للأمن — "
                                          "والفواتير اللي المراجعة رجّعتها بتتعدّل هنا وترجع لها تاني", [theme.btn("تحديث", "", self.reload)], self.COLOR))
        self.k = cw.Kpis(3); v.addWidget(self.k)
        b = QHBoxLayout(); self.q = cw.search_box("بحث برقم إذن المخزن / التصريح / العميل…", self.reload); b.addWidget(self.q, 1)
        self.view = QComboBox(); self.view.addItems(["مستنية إذن التسليم والفاتورة", "راجعة من المراجعة للتعديل", "اتطبعت (بانتظار الخروج)"])
        self.view.currentIndexChanged.connect(self.reload); b.addWidget(self.view); v.addLayout(b)
        b = QHBoxLayout()
        self.b_issue = theme.btn("🖨 طباعة إذن التسليم + الفاتورة للعميل", "primary", self.issue); b.addWidget(self.b_issue)
        self.b_edit = theme.btn("✏️ تعديل الفاتورة", "", self.edit_inv); b.addWidget(self.b_edit)
        self.b_back = theme.btn("↩ إرسال للمراجعة تاني", "green", self.resend); b.addWidget(self.b_back)
        self.b_print = theme.btn("🖨 إعادة طباعة", "", self.reprint); b.addWidget(self.b_print)
        for x in (self.b_issue, self.b_edit, self.b_back): x.setEnabled(self.can)
        b.addStretch(); self.sum = theme.hint(""); b.addWidget(self.sum)
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, self.TITLE))); v.addLayout(b)
        self.t = cw.table(["إذن المخزن", "إذن التسليم", "التصريح", "التاريخ", "العميل / الوكيل", "الكراتين", "الأمتار م2", "الإجمالي",
                           "الحالة", "الفاتورة", "ملاحظة المراجعة", "إجراءات"], (85, 80, 80, 95, 220, 70, 80, 110, 240, 75, 220))
        v.addWidget(self.t, 1); self.reload()

    def refresh(self): self.reload()

    def reload(self, *_):
        i = self.view.currentIndex()
        st = [[cy.D_ISSUED], [cy.D_FIX], [cy.D_WAIT]][i]
        rows = cy.deliveries_list(None, None, "", self.q.text(), statuses=st, channel=self.CHANNEL)
        cw.fill(self.t, rows, [("cp_number", "b"), ("number", ""), ("permit", ""), ("date", "d"), ("customer", "r"), ("boxes", "n"), ("meters", "n"),
                               ("total", "m"), ("status", "s"), ("invoice", "b"), ("review_notes", "r")])
        for r_, row in enumerate(rows):
            if row["review_notes"] and row["status"] == cy.D_FIX: self.t.item(r_, 10).setForeground(QBrush(QColor(theme.RED)))
        cw.add_actions(self.t, rows, lambda r: [("view", lambda: DeliveryView(r["id"], self).exec()), ("print", lambda: print_delivery(self, r["id"]))])
        self.b_issue.setVisible(i == 0); self.b_edit.setVisible(i == 1); self.b_back.setVisible(i == 1); self.b_print.setVisible(i == 2)
        stt = cy.delivery_stats(channel=self.CHANNEL)
        self.k.set([("مستنية إذن التسليم والفاتورة", stt["issued"], theme.AMBER), ("راجعة للتعديل", stt["fix"], theme.RED),
                    ("اتطبعت ومستنية الخروج", stt["wait"], "#1D4ED8")])
        if rows:
            self.sum.setText(f"{len(rows)} إذن")
        else:                                            # رسالة واضحة إن الشاشة فاضية (مش معطّلة)
            self.sum.setText("مفيش إذون في التبويب ده دلوقتي — أول ما المخزن يعمل إذن صرف إنتاج تام هيظهر هنا تلقائياً.")

    def _print_both(self, ids):
        from .print_invoice import print_invoice
        for did in ids:
            print_delivery(self, did)
            d = cy.get_delivery(did)
            if d and d.invoice_id:
                try: print_invoice(d.invoice_id)
                except Exception as e: theme.warn(self, f"مقدرتش أعمل PDF للفاتورة: {e}")

    def issue(self):
        ids = cw.selected_ids(self.t)
        if not ids: theme.info(self, "اختار إذن صرف أو أكتر"); return
        if not theme.ask(self, f"إصدار إذن التسليم + الفاتورة لـ {len(ids)} إذن وطباعتهم؟\nبعدها العربية تظهر في مكتب الأمن."): return
        nums = cy.sales_issue(ids, self.user.username)
        self._print_both(ids)
        theme.info(self, "اتعملت الفواتير: " + "، ".join(n for n in nums if n) + "\n(الفاتورة بتبقى نهائية بعد ما المراجعة تطابقها)", "تم"); self.reload()

    def edit_inv(self):
        did = cw.current_id(self.t)
        d = cy.get_delivery(did) if did else None
        if not d or not d.invoice_id: theme.info(self, "اختار الإذن الراجع الأول"); return
        from .invoices_page import InvoiceEditor
        InvoiceEditor(self.user, d.invoice_id, self).exec(); self.reload()

    def resend(self):
        ids = cw.selected_ids(self.t)
        if not ids: theme.info(self, "اختار الإذن الأول"); return
        if not theme.ask(self, f"اتعدّل؟ ترجّع {len(ids)} إذن للمراجعة تاني؟"): return
        cy.sales_issue(ids, self.user.username); self.reload()

    def reprint(self):
        ids = cw.selected_ids(self.t)
        if ids: self._print_both(ids)


class CashSalesIssuePage(SalesIssuePage):
    CHANNEL = "cash"; TITLE = "إصدار إذن التسليم والفاتورة نقدي"; COLOR = "#065F46"


class DailyDispatchDialog(QDialog):
    """بيان المنصرف اليومي بمكتب الأمن — بالمقاس والسعة والفرز (م2)"""
    def __init__(self, parent=None, channel=None):
        super().__init__(parent); self.channel = channel; self.setWindowTitle("بيان المنصرف اليومي — مكتب الأمن"); self.resize(1100, 640)
        from PySide6.QtWidgets import QDateEdit
        from PySide6.QtCore import QDate
        v = QVBoxLayout(self)
        h = QHBoxLayout(); t = QLabel("بيان المنصرف اليومي بمكتب الأمن"); t.setStyleSheet("font-size:15pt;font-weight:bold"); h.addWidget(t); h.addStretch()
        self.d = QDateEdit(QDate.currentDate()); self.d.setCalendarPopup(True); self.d.setDisplayFormat("yyyy-MM-dd"); self.d.setMinimumHeight(38)
        self.d.dateChanged.connect(self.reload); h.addWidget(QLabel("التاريخ:")); h.addWidget(self.d)
        for txt, dd in (("أمس", -1), ("النهارده", 0)):
            h.addWidget(theme.btn(txt, "", lambda _=False, x=dd: self.d.setDate(QDate.currentDate().addDays(x))))
        v.addLayout(h)
        self.info = theme.hint(""); v.addWidget(self.info)
        self.t = cw.table(["المقاس", "السعة (م2/كرتونة)", "الكراتين"] + [f"فرز {c} (م2)" for c in cy.SORT_COLS] + ["الإجمالي (م2)"],
                          (140, 150, 100, 120, 120, 130, 120, 140))
        v.addWidget(self.t, 1)
        h = QHBoxLayout(); h.addWidget(theme.btn("🖨 طباعة A4", "primary", self.print_)); h.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, "بيان المنصرف اليومي")))
        h.addStretch(); h.addWidget(theme.btn("إغلاق", "", self.accept)); v.addLayout(h); self.reload()

    def reload(self, *_):
        self.data = cy.daily_dispatch(self.d.date().toPython(), self.channel)
        rows = self.data["rows"] + ([self.data["total"]] if self.data["rows"] else [])
        f2 = lambda k: (lambda r: f"{r[k]:,.2f}" if r[k] else "—")
        cols = [("size", "b"), ("mpb", ""), (lambda r: f"{r['boxes']:,.0f}", "")] + [(f2(c), "") for c in cy.SORT_COLS] + [(f2("total"), "b")]
        cw.fill(self.t, [dict(r, id=i) for i, r in enumerate(rows)], cols)
        if self.data["rows"]:
            for c in range(self.t.columnCount()):
                it = self.t.item(len(rows) - 1, c)
                if it: it.setBackground(Qt.lightGray); f = it.font(); f.setBold(True); it.setFont(f)
        self.info.setText(f"{self.data['deliveries']} إذن خرج — {self.data['total']['boxes']:,.0f} كرتونة — {self.data['total']['total']:,.2f} م2"
                          if self.data["rows"] else "مفيش حاجة خرجت في اليوم ده")

    def print_(self):
        rows = [[r["size"], r["mpb"], f"{r['boxes']:,.0f}"] + [f"{r[c]:,.2f}" if r[c] else "" for c in cy.SORT_COLS] + [f"{r['total']:,.2f}"]
                for r in self.data["rows"]]
        tot = self.data["total"]
        rows.append(["الإجمالي", "", f"{tot['boxes']:,.0f}"] + [f"{tot[c]:,.2f}" for c in cy.SORT_COLS] + [f"{tot['total']:,.2f}"])
        h = cw.document_html("بيان المنصرف اليومي بمكتب الأمن", f"{self.data['day']:%Y-%m-%d}",
                             [("التاريخ", f"{self.data['day']:%Y-%m-%d}"), ("عدد الإذون", str(self.data["deliveries"]))],
                             ["المقاس", "السعة", "الكراتين"] + [f"فرز {c}" for c in cy.SORT_COLS] + ["الإجمالي م2"], rows, [],
                             ("مسئول الأمن", "مدير الأمن", "المخازن"))
        tt.print_html(self, "بيان المنصرف اليومي", h, landscape=False)


# ====================================================================== مراجعة التصدير اللاحقة (المالية)
class ExportReviewPage(ReviewPage):
    """فواتير التصدير مبتستناش المراجعة (عشان الجمارك) — المالية بتراجعها بعد «تم التصريح» من غير ما توقف الشحنة"""
    CHANNEL = "export"; TITLE = "مراجعة التصدير (المالية)"
    VIEWS = [("مستنية مراجعة", "todo"), ("عليها ملاحظة ⚠", "flag"), ("تمت المراجعة ✓", "ok"), ("الكل", "all")]

    def __init__(self, user):
        QWidget.__init__(self); self.user = user; self.can_review = sv.has_perm(user, "delivery_review")
        v = cw.page_layout(self)
        v.addWidget(cw.banner(self.TITLE, "التصدير بيخرج من غير ما يستنى المراجعة (عشان الجمارك) — هنا المالية بتطابق الفاتورة (السعر بالدولار، سعر الصرف، الكميات، الوكيل) بعد الخروج. "
                              "لو فيها غلط: سجّل ملاحظة واعمل إشعار خصم", [theme.btn("تحديث", "", self.reload)], color="#0E7490"))
        self.k = cw.Kpis(4); v.addWidget(self.k)
        b = QHBoxLayout(); self.q = cw.search_box("بحث برقم إذن التسليم / CPS / التصريح / الوكيل / الفاتورة…", self.reload); b.addWidget(self.q, 1)
        self.dr = cw.DateRange(0, all_dates=True, on_change=self.reload); b.addWidget(self.dr)
        self.st = QComboBox()
        for t, k in self.VIEWS: self.st.addItem(t, k)
        self.st.currentIndexChanged.connect(self.reload); b.addWidget(self.st); v.addLayout(b)
        b = QHBoxLayout(); b.addWidget(theme.btn("🔍 فحص", "", self.inspect))
        if self.can_review:
            b.addWidget(theme.btn("✓ مطابقة", "green", self.ok)); b.addWidget(theme.btn("مطابقة كل الظاهر", "", self.ok_all))
            b.addWidget(theme.btn("⚠ تسجيل ملاحظة", "", self.flag))
            b.addWidget(theme.btn("إشعار خصم (مرتجع)", "", self.credit_note))
        b.addWidget(theme.btn("طباعة الفاتورة", "", self.print_inv))
        b.addStretch(); self.sum = theme.hint(""); b.addWidget(self.sum)
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, self.TITLE)))
        b.addWidget(theme.btn("طباعة القائمة", "", lambda: tt.print_view(self, self.t, self.TITLE, self.st.currentText()))); v.addLayout(b)
        self.t = cw.table(["إذن التسليم", "التاريخ", "CPS", "التصريح", "الوكيل", "الدولة", "الفاتورة", "الكراتين", "المتر م2", "القيمة ($)", "سعر الصرف",
                           "خرجت", "الحالة", "راجعه", "الملاحظة", "إجراءات"], (85, 95, 75, 75, 200, 80, 75, 70, 80, 100, 70, 130, 130, 80, 200))
        self.t.doubleClicked.connect(lambda *_: self.inspect()); v.addWidget(self.t, 1); self.reload()

    def _rows(self):
        d1, d2 = self.dr.range()
        rows = cy.deliveries_list(d1, d2, "", self.q.text(), statuses=[cy.D_INVOICED], channel="export")
        for r in rows:
            r["flag"] = (r.get("review_notes") or "").startswith("⚠") and not r.get("reviewed_by")
            r["shown"] = "تمت المراجعة ✓" if r.get("reviewed_by") else ("عليها ملاحظة ⚠" if r["flag"] else "مستنية مراجعة")
        return rows

    def reload(self, *_):
        allr = self._rows(); k = self.st.currentData()
        rows = [r for r in allr if k == "all" or (k == "ok" and r.get("reviewed_by")) or (k == "flag" and r["flag"])
                or (k == "todo" and not r.get("reviewed_by") and not r["flag"])]
        cw.fill(self.t, rows, [("number", "b"), ("date", "d"), ("cp_number", ""), ("permit", ""), ("customer", "r"), ("country", ""), ("invoice", "b"),
                               ("boxes", "n"), ("meters", "n"), (lambda r: f"$ {r['total']:,.2f}", ""), ("rate", "n"), ("exit_at", "t"),
                               ("shown", "s"), ("reviewed_by", ""), ("review_notes", "r")])
        cw.add_actions(self.t, rows, lambda r: [("view", cw.on_row(self.t, r["id"], self.inspect)), ("print", lambda: self._print(r["invoice_id"]))])
        todo = [r for r in allr if not r.get("reviewed_by") and not r["flag"]]; fl = [r for r in allr if r["flag"]]; ok = [r for r in allr if r.get("reviewed_by")]
        self.k.set([("مستنية مراجعة", len(todo), theme.AMBER), ("عليها ملاحظة ⚠", len(fl), theme.RED),
                    ("تمت المراجعة ✓", len(ok), theme.GREEN), ("قيمة المستني ($)", f"{sum(r['total'] for r in todo + fl):,.2f}", theme.PRIMARY)])
        self.sum.setText(f"المعروض: {len(rows)} — $ {sum(r['total'] for r in rows):,.2f}")

    def _print(self, iid):
        if not iid: return
        from .print_invoice import print_invoice
        try: print_invoice(iid)
        except Exception as e: theme.warn(self, f"مقدرتش أعمل PDF: {e}")

    def inspect(self):
        did = cw.current_id(self.t)
        if not did: return
        acts = [("✓ مطابقة", "primary", lambda: self._guard() and cy.export_post_review([did], self.user.username))] if self.can_review else []
        DeliveryView(did, self, acts).exec(); self.reload()

    def _ok(self, ids):
        if not self._guard(): return
        if not ids: theme.info(self, "اختار فاتورة أو أكتر"); return
        if not theme.ask(self, f"تعليم {len(ids)} فاتورة تصدير إنها مطابقة؟"): return
        n = cy.export_post_review(ids, self.user.username); theme.info(self, f"اتراجعت {n} ✓", "تم"); self.reload()

    def ok(self): self._ok(cw.selected_ids(self.t))

    def ok_all(self): self._ok(cw.all_ids(self.t))

    def flag(self):
        if not self._guard(): return
        ids = cw.selected_ids(self.t)
        if not ids: theme.info(self, "اختار الفاتورة الأول"); return
        note, okk = QInputDialog.getText(self, "ملاحظة المراجعة", "إيه اللي مش مطابق؟ (سعر / كمية / سعر صرف / وكيل…):")
        if not okk: return
        try: n = cy.export_post_flag(ids, note, self.user.username)
        except ValueError as e: theme.warn(self, str(e)); return
        theme.info(self, f"اتسجلت الملاحظة على {n} فاتورة — بتفضل في «عليها ملاحظة» لحد ما تتحل وتتعلّم مطابقة.", "تم"); self.reload()

    def _row(self):
        did = cw.current_id(self.t)
        return next((r for r in self._rows() if r["id"] == did), None) if did else None


# ====================================================================== المبيعات: توجيه إذن الصرف للمخزن (خطوة 3)
class SalesDirectPage(QWidget):
    """المبيعات بتطلّع إذن التسليم من التصريح المعتمد وتوجّهه للمخزن + تطبعه (الراجل ياخد الورق للمخزن).
    المخزن مايشوفش التصريح في «صرف وتسليم المبيعات» غير بعد التوجيه ده — وبيصرف الفعلي ويعدّل الناقص."""
    CHANNEL = "local"; TITLE = "توجيه إذن الصرف للمخزن"

    def __init__(self, user):
        super().__init__(); self.user = user
        self.can = sv.can(user, "permits") or sv.can(user, "cash_sales") or sv.can(user, "warehouse_issue")
        v = cw.page_layout(self)
        v.addWidget(cw.banner(self.TITLE, "بعد اعتماد الحسابات: المبيعات توجّه التصريح للمخزن وتطبع إذن التسليم — بعدها يظهر عند المخزن للصرف. "
                              "المخزن يصرف الكمية الفعلية (لو ناقص يبقى مصروف جزئي)، والفاتورة تطلع بالمصروف فعلًا.",
                              [theme.btn("تحديث", "", self.reload)], color="#115E59"))
        self.k = cw.Kpis(3); v.addWidget(self.k)
        b = QHBoxLayout(); self.q = cw.search_box("بحث برقم التصريح / العميل…", self.reload); b.addWidget(self.q, 1)
        self.view = QComboBox(); self.view.addItems(["مستنية التوجيه", "موجّهة للمخزن", "مصروف جزئي (مفتوح)"])
        self.view.currentIndexChanged.connect(self.reload); b.addWidget(self.view); v.addLayout(b)
        b = QHBoxLayout(); b.addWidget(theme.btn("🔍 فحص", "", self.inspect))
        if self.can:
            b.addWidget(theme.btn("➡ توجيه للمخزن + طباعة إذن التسليم", "primary", self.direct))
            b.addWidget(theme.btn("🔒 قفل الباقي (إقفال جزئي)", "", self.close_rem))
        b.addWidget(theme.btn("طباعة التصريح", "", lambda: cw.current_id(self.t) and self._print()))
        b.addStretch(); self.sum = theme.hint(""); b.addWidget(self.sum)
        b.addWidget(theme.btn("تصدير Excel", "excel", lambda: tt.export_view(self, self.t, self.TITLE))); v.addLayout(b)
        self.t = cw.table(["رقم التصريح", "التاريخ", "العميل / الوكيل", "الكراتين", "الأمتار م2", "الإجمالي", "الحالة", "التوجيه", "وجّهه", "إجراءات"],
                          (110, 95, 250, 80, 90, 120, 120, 150, 90), multi=False)
        self.t.doubleClicked.connect(lambda *_: self.inspect()); v.addWidget(self.t, 1); self.reload()

    def _query(self):
        k = self.view.currentIndex()
        if k == 0: return cy.permits_list(None, None, "", self.q.text(), self.CHANNEL, statuses=[cy.P_APPROVED], released=False)
        if k == 1: return cy.permits_list(None, None, "", self.q.text(), self.CHANNEL, statuses=[cy.P_APPROVED, cy.P_PARTIAL], released=True)
        return cy.permits_list(None, None, cy.P_PARTIAL, self.q.text(), self.CHANNEL)

    def reload(self, *_):
        rows = self._query()
        for r in rows: r["dir"] = ("✓ موجّه للمخزن" if r.get("wh_released") else "— مستني التوجيه")
        cw.fill(self.t, rows, [("number", "b"), ("date", "d"), ("customer", "r"), ("boxes", "n"), ("meters", "n"),
                               ("total", "m"), ("status", "s"), ("dir", ""), ("released_by", "")])
        from .permits_page import print_permit
        cw.add_actions(self.t, rows, lambda r: [("view", cw.on_row(self.t, r["id"], self.inspect)),
                                                ("print", lambda: print_permit(self, r["id"]))])
        waiting = cy.permits_list(None, None, cy.P_APPROVED, "", self.CHANNEL, released=False)
        directed = cy.permits_list(None, None, "", "", self.CHANNEL, statuses=[cy.P_APPROVED, cy.P_PARTIAL], released=True)
        partial = cy.permits_list(None, None, cy.P_PARTIAL, "", self.CHANNEL)
        self.k.set([("مستنية التوجيه", len(waiting), theme.AMBER), ("موجّهة للمخزن", len(directed), "#0D9488"),
                    ("مصروف جزئي (مفتوح)", len(partial), "#7C3AED")])
        self.sum.setText(f"{len(rows)} تصريح — {sum(r['total'] for r in rows):,.2f} ج.م")

    def inspect(self):
        pid = cw.current_id(self.t)
        if not pid: theme.info(self, "اختار تصريح الأول"); return
        from .permits_page import PermitEditor
        PermitEditor(self.user, pid, self, self.CHANNEL, readonly=True).exec(); self.reload()

    def _print(self):
        from .permits_page import print_permit
        print_permit(self, cw.current_id(self.t))

    def direct(self):
        if not self.can: theme.warn(self, "مفيش صلاحية"); return
        ids = cw.selected_ids(self.t) or ([cw.current_id(self.t)] if cw.current_id(self.t) else [])
        ids = [i for i in ids if i]
        if not ids: theme.info(self, "اختار تصريح معتمد (من تبويب «مستنية التوجيه»)"); return
        if not theme.ask(self, f"توجيه {len(ids)} تصريح للمخزن وطباعة إذن التسليم؟\nبعد كده هيظهروا عند المخزن في «صرف وتسليم المبيعات» للصرف."): return
        n = cy.direct_to_warehouse(ids, self.user.username)
        from .permits_page import print_permit
        for i in ids:
            try: print_permit(self, i)
            except Exception: pass
        theme.info(self, f"اتوجّه {n} تصريح للمخزن ✓ — ظهروا عند المخزن للصرف، واتطبع إذن التسليم.", "تم"); self.reload()

    def close_rem(self):
        pid = cw.current_id(self.t)
        if not pid: theme.info(self, "اختار تصريح مصروف جزئي"); return
        if not theme.ask(self, "قفل باقي التصريح؟\nالتصريح هيتقفل على اللي اتصرف فعلًا، والباقي مش هيتصرف."): return
        try:
            if cy.cancel_permit(pid, self.user.username) == "closed":
                theme.info(self, "اتقفل التصريح على المصروف ✓", "تم")
            else: theme.info(self, "التصريح اتلغى (مكنش اتصرف منه حاجة).", "تم")
        except ValueError as e: theme.warn(self, str(e))
        self.reload()


class CashSalesDirectPage(SalesDirectPage):
    CHANNEL = "cash"; TITLE = "توجيه إذن الصرف للمخزن (نقدي)"


# ====================================================================== كشف مقارنة الفروق (تصريح مقابل منصرف)
class DiffDialog(QDialog):
    """كشف مقارنة الفروق بين تصريح المبيعات الأصلي وإذن مخزن الإنتاج التام (المنصرف الفعلي)."""
    def __init__(self, delivery_id, parent=None):
        super().__init__(parent); self.setLayoutDirection(Qt.RightToLeft)
        self.setWindowTitle("كشف مقارنة الفروق — تصريح أصلي مقابل منصرف المخزن"); self.setMinimumSize(1100, 620)
        c = cy.delivery_vs_permit(delivery_id); v = QVBoxLayout(self)
        if not c:
            v.addWidget(theme.title("مفيش بيانات للمقارنة")); return
        v.addWidget(cw.banner(f"كشف الفروق — إذن {c['number']} / مخزن {c['cp_number']} / تصريح {c['permit']}",
                              "مقارنة الكميات والقيمة بين التصريح الأصلي والمنصرف الفعلي من المخزن", [], "#92400E"))
        if c["has_diff"]:
            w = QLabel("⚠ تنبيه: توجد فروقات بين تصريح المبيعات الأصلي والمنصرف الفعلي من المخزن — راجع الجدول قبل الاعتماد النهائي.")
            w.setWordWrap(True); w.setStyleSheet("background:#FEF3C7;color:#92400E;font-weight:bold;padding:10px;border-radius:8px"); v.addWidget(w)
        else:
            w = QLabel("✓ كل الأصناف مطابقة — مفيش فروق بين التصريح والمنصرف.")
            w.setStyleSheet("background:#DCFCE7;color:#166534;font-weight:bold;padding:10px;border-radius:8px"); v.addWidget(w)
        sm = c["sum"]; k = cw.Kpis(3); v.addWidget(k)
        def trio(label, p, d, f, unit):
            return (f"{label}\nتصريح {p:,.0f} ← مخزن {d:,.0f} {unit}", f, (theme.RED if f < 0 else (theme.GREEN if f == 0 else "#7C3AED")))
        k.set([("عدد الكراتين — الفارق", float(sm["f_boxes"]), theme.RED if sm["f_boxes"] < 0 else theme.GREEN),
               ("الأمتار المربعة — الفارق", float(sm["f_qty"]), theme.RED if sm["f_qty"] < 0 else theme.GREEN),
               ("القيمة المالية — الفارق", float(sm["f_value"]), theme.RED if sm["f_value"] < 0 else theme.GREEN)])
        info = QLabel(f"التصريح: {sm['p_boxes']:,.0f} ك / {sm['p_qty']:,.2f} م²   ←   المخزن: {sm['d_boxes']:,.0f} ك / {sm['d_qty']:,.2f} م²")
        info.setStyleSheet("color:#334155;font-weight:600"); v.addWidget(info)
        t = cw.table(["كود الصنف", "المواصفات (مقاس/لون/فرز)", "تصريح كراتين", "تصريح م²", "منصرف كراتين", "منصرف م²",
                      "فرق كراتين", "فرق م²", "فرق مالي (ج.م)", "حالة الصنف"],
                     (110, 230, 95, 95, 95, 95, 90, 90, 110, 150), multi=False)
        rows = []
        for r in c["rows"]:
            rows.append(dict(code=r["code"], spec=f"{r['size']} / {r['color']} / {r['sorting']}",
                             pb=r["p_boxes"], pq=r["p_qty"], db=r["d_boxes"], dq=r["d_qty"],
                             fb=r["f_boxes"], fq=r["f_qty"], fv=r["f_value"], status=r["status"]))
        cw.fill(t, rows, [("code", "b"), ("spec", "r"), ("pb", "m"), ("pq", "m"), ("db", "m"), ("dq", "m"),
                          ("fb", "m"), ("fq", "m"), ("fv", "m"), ("status", "s")])
        v.addWidget(t, 1)
        bar = QHBoxLayout(); bar.addStretch(); bar.addWidget(theme.btn("إغلاق", "", self.accept)); v.addLayout(bar)
