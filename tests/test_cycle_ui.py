import os, sys
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from sales import db, services as sv, cycle as cy
from sales.models import Customer, Item
from sales.ui import theme

app = QApplication.instance() or QApplication([])
app.setLayoutDirection(Qt.RightToLeft); app.setStyleSheet(theme.QSS)


@pytest.fixture()
def boss(tmp_path, monkeypatch):
    db.init("sqlite:///" + str(tmp_path / "u.db"))
    with db.session() as s:
        s.add(Customer(name="سيراميك ستورز", governorate="أسيوط", credit_limit=10000))
        s.add(Item(code="F31", name="فاشون 106", size="60.5x60.5", sorting="تجاري", kind="أرضيات", meters_per_box=1.46, price=100)); s.commit()
    sv.add_stock_move(1, 1, 5000, 3000, kind="رصيد افتتاحي")
    for n in ("info", "warn"): monkeypatch.setattr(theme, n, lambda *a, **k: None)
    monkeypatch.setattr(theme, "ask", lambda *a, **k: False)
    sv.create_user("boss", "1234", full_name="محمد حازم", is_admin=True)
    return sv.login("boss", "1234")


def test_cycle_screens(boss):
    from sales.ui.main_window import MainWindow
    from sales.ui.permits_page import PermitEditor
    from sales.ui.deliveries_page import DeliveryDialog
    w = MainWindow(boss)
    pg = lambda n: (w.go(n), w.pages[n])[1]   # تحميل كسول: الشاشة تتبني أول ما تتفتح
    for name in ("تصاريح مبيعات آجل", "اعتماد تصاريح البيع المحلي", "إذون تسليم مبيعات محلي", "اعتماد خروج الشحنات", "مراجعة إذون تسليم المبيعات آجل",
                 "استعلام منصرف الأصناف بإذون", "إذون تسليم محلي (الأرشيف)", "تصاريح مبيعات نقدي", "مراجعة وفوترة النقدي", "إذون مخزن التصدير (CPS)", "مراجعة وفوترة التصدير", "تصاريح مبيعات التصدير", "سعر صرف العملة (الدولار)", "الوكلاء تصدير (العملاء)",
                 "تعديل أسعار الأصناف", "دليل أصناف المبيعات", "دليل أصناف المبيعات (GS1)", "الوكلاء محلي (العملاء)"):
        assert name in w.pages, name
        w.go(name)
    e = PermitEditor(boss); e.cust.setCurrentIndex(0); e.scan.setText("F31"); e.scan_add()
    e.t.item(0, 8).setText("315"); e.t.item(0, 6).setText("A56")
    assert e.t.item(0, 9).text() == "459.90"
    e.save(True)
    p = cy.get_permit(e.pid); assert p.status == cy.P_PENDING and p.lines[0].tone == "A56" and p.meters == 459.9
    ap = pg("اعتماد تصاريح البيع المحلي"); ap.reload(); assert ap.t.rowCount() == 1
    assert ap.t.item(0, 9).toolTip()      # فوق حد الائتمان (عمود «الرصيد بعد التصريح» بعد إضافة عمود العنوان)
    cy.approve_permits([p.id], "boss", override=True)
    cy.direct_to_warehouse([p.id], "sales")       # المبيعات توجّه التصريح للمخزن الأول (خطوة 3 الجديدة)
    wh = pg("إذون تسليم مبيعات محلي"); wh.reload(); assert wh.t1.rowCount() == 1
    d = DeliveryDialog(boss, p.id); d.car.setText("ن ب 123"); d.t.item(0, 11).setText("100"); assert d.t.item(0, 12).text() == "146.00"
    d.save(); assert d.did
    theme.ask = lambda *a, **k: True; theme.info = lambda *a, **k: None
    si = pg("إصدار إذن التسليم والفاتورة"); si.reload(); assert si.t.rowCount() == 1
    si._print_both = lambda ids: None
    si.t.setCurrentCell(0, 0); si.issue(); assert cy.get_delivery(d.did).status == cy.D_WAIT and cy.get_delivery(d.did).invoice_id
    sec = pg("بوابة الأمن"); sec.reload(); assert sec.t.rowCount() == 1
    sec.t.setCurrentCell(0, 0); monkeypatch_ask = lambda *a, **k: True
    theme.ask = monkeypatch_ask; sec.do_exit(); assert cy.get_delivery(d.did).status == cy.D_OUT
    rv = pg("مراجعة إذون تسليم المبيعات آجل"); rv.reload(); assert rv.t.rowCount() == 1
    rv.t.setCurrentCell(0, 0); rv.approve(); assert cy.get_delivery(d.did).status == cy.D_APPROVED   # المراجعة بتعتمد بس
    cy.issue_invoices([d.did], "inv")                        # الفاتورة النهائية خطوة منفصلة
    assert cy.get_delivery(d.did).status == cy.D_INVOICED and cy.get_delivery(d.did).invoice.status == "نهائية"
    inq = pg("استعلام منصرف الأصناف بإذون"); inq.item.setText("F31"); inq.run(); assert inq.t.rowCount() == 1
    pr = pg("تعديل أسعار الأصناف"); pr.show_items(); assert pr.t.rowCount() == 1
    from sales.ui.extra_pages import SmartPriceDialog
    _rows = [{"id": r["id"], "code": r["code"], "name": r["name"], "old": r["old"]} for r in pr._live]
    _d = SmartPriceDialog(pr, _rows, "inc", 5.0); _d._apply_method(); _d._save()
    assert _d.apply(pr.user.username) == 1
    pr.load_log(); assert pr.lt.rowCount() == 1
