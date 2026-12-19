import os, sys, datetime as dt
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from sqlalchemy import select
from sales import db, services as sv
from sales.models import Customer, Item, Invoice
from sales.ui import theme

app = QApplication.instance() or QApplication([])
app.setLayoutDirection(Qt.RightToLeft); app.setStyleSheet(theme.QSS)


@pytest.fixture(autouse=True)
def fresh():
    db.init("sqlite:///:memory:")
    from sales.models import Base
    with db.session() as s:
        for t in reversed(Base.metadata.sorted_tables): s.execute(t.delete())
        s.commit()
    db.init("sqlite:///:memory:")
    with db.session() as s:
        s.add(Customer(name="عميل", tax_id="1")); s.add(Item(code="AB1", name="x", size="50×50", sorting="اول", meters_per_box=1.5, price=100, tiles_per_box=6)); s.commit()


def test_login_first_run_and_wrong_password():
    from sales.ui.login import LoginDialog
    d = LoginDialog(); assert d.first
    d.u.setText("a"); d.p.setText("1234"); d.p2.setText("9999"); d.go(); assert d.user is None and "مش زي بعض" in d.err.text()
    d.p2.setText("1234"); d.go(); assert d.user and d.user.is_admin
    d2 = LoginDialog(); assert not d2.first
    d2.u.setText("a"); d2.p.setText("bad"); d2.go(); assert d2.user is None


def test_permissions_hide_pages():
    from sales.ui.main_window import MainWindow
    sv.create_user("boss", "1234", is_admin=True); sv.create_user("emp", "1234", perms=["inv_view"])
    w1 = MainWindow(sv.login("boss", "1234")); w2 = MainWindow(sv.login("emp", "1234"))
    assert "المستخدمين والصلاحيات" in w1.pages and "الإعدادات" in w1.pages
    assert "المستخدمين والصلاحيات" not in w2.pages and "الإعدادات" not in w2.pages


def test_editor_roundtrip_and_lock():
    from sales.ui.invoices_page import InvoiceEditor
    sv.create_user("a", "1234", is_admin=True); u = sv.login("a", "1234")
    e = InvoiceEditor(u); e.cust.setCurrentIndex(0)
    with db.session() as s: iid = s.scalar(select(Item.id))
    e.fill_item(0, iid)
    e.t.item(0, 5).setText("10"); app.processEvents()                  # 10 كراتين → 15 م²
    assert e.t.item(0, 6).text() == "15" and e.t.item(0, 9).text() == "1,500.00" and e.t.item(0, 11).text() == "1,710.00"
    e.t.item(0, 6).setText("30"); assert e.t.item(0, 5).text() == "20"
    assert e.lbl["tot"].text() == "3,420.00 ج.م"
    assert e.save("مسودة", quiet=True) and e.number == "A-1"
    e2 = InvoiceEditor(u, e.inv_id); assert e2.t.item(0, 11).text() == "3,420.00" and e2.lbl["vat"].text() == "420.00"
    assert e2.save("نهائية", quiet=True) and e2.status == "نهائية"
    e3 = InvoiceEditor(u, e.inv_id); assert not e3.b_save.isEnabled() and not e3.b_final.isEnabled() and e3.b_print.isEnabled()


def test_user_without_price_perm_cannot_edit_price():
    from sales.ui.invoices_page import InvoiceEditor
    sv.create_user("emp", "1234", perms=["inv_edit"]); u = sv.login("emp", "1234")
    e = InvoiceEditor(u)
    with db.session() as s: iid = s.scalar(select(Item.id))
    e.fill_item(0, iid)
    assert not (e.t.item(0, 7).flags() & Qt.ItemIsEditable)


def test_pdf(tmp_path):
    from sales.ui.print_invoice import save_pdf
    with db.session() as s: cid = s.scalar(select(Customer.id))
    iid = sv.save_invoice(dict(date=dt.date(2026, 12, 19), customer_id=cid), [dict(code="AB1", qty=15, unit_price=100, description="x")], "t")
    p = save_pdf(iid, str(tmp_path / "a.pdf")); assert os.path.getsize(p) > 3000
