import sys, os, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from sqlalchemy import select, func
from sales import db, services as sv
from sales.models import Item, Invoice, Customer

CAT = os.environ.get("CATALOG", "/mnt/user-data/uploads/0530ede0-New_Microsoft_Excel_Worksheet.xlsx")
OLD = "/mnt/user-data/uploads/4a347eb3-___________________.2024.xlsx"


@pytest.fixture(autouse=True)
def fresh():
    db.init("sqlite:///:memory:")
    with db.session() as s:
        from sales.models import Base
        for t in reversed(Base.metadata.sorted_tables):
            s.execute(t.delete())
        s.commit()
    db.init("sqlite:///:memory:")


def test_users_and_perms():
    uid = sv.create_user("admin", "1234", "المدير", is_admin=True)
    sv.create_user("ali", "abcd", "علي", perms=["inv_view", "inv_edit"])
    u = sv.login("ali", "abcd"); assert u and sv.can(u, "inv_edit") and not sv.can(u, "users")
    assert sv.login("ali", "wrong") is None
    assert sv.can(sv.login("admin", "1234"), "users")
    with pytest.raises(ValueError): sv.create_user("ali", "xxxx")
    with pytest.raises(ValueError): sv.update_user(uid, active=False)      # آخر مدير


@pytest.mark.skipif(not os.path.exists(CAT), reason="no catalog")
def test_catalog_import():
    r = sv.import_items(CAT)
    assert r["new"] == 12931 and set(r["duplicates"]) == {"W603063023F", "W603163123F"}
    with db.session() as s:
        it = s.scalar(select(Item).where(Item.code == "F5050529313V"))
        assert it.gs1 == "6221261123763" and it.price == 131.77 and it.meters_per_box == 1.5 and it.tiles_per_box == 6
        assert s.scalar(select(func.count(Item.id)).where(Item.active == False)) == 269  # noqa
    r2 = sv.import_items(CAT); assert r2["new"] == 0 and r2["updated"] >= 12931


@pytest.mark.skipif(not os.path.exists(OLD), reason="no old catalog")
def test_old_format_keeps_price():
    sv.import_items(CAT); sv.import_items(OLD)
    with db.session() as s:
        assert s.scalar(select(Item).where(Item.code == "F5050529313V")).price == 131.77


def test_invoice_flow_and_totals():
    with db.session() as s:
        c = Customer(name="عميل تجريبي", tax_id="648592049"); s.add(c); s.commit(); cid = c.id
    sv.set_settings({"inv_prefix": "A-", "inv_next": "80001"})
    lines = [dict(code="F6565605612V", qty=25, unit_price=148.5, description="6056"),
             dict(code="F6060SE41V", qty=40, unit_price=152.25, discount_pct=10),
             dict(code="", qty=5, unit_price=1)]                      # صف فاضي يتجاهل
    iid = sv.save_invoice(dict(date=dt.date(2026, 12, 19), customer_id=cid, payment="آجل"), lines, "t")
    with db.session() as s:
        inv = s.get(Invoice, iid)
        assert inv.number == "A-80001" and len(inv.lines) == 2
        assert inv.lines[0].net == 3712.5 and inv.lines[0].vat == 519.75
        assert inv.lines[1].net == 5481.0 and inv.lines[1].vat == 767.34
        assert inv.subtotal == 9802.5 and inv.discount == 609.0 and inv.vat == 1287.09 and inv.total == 10480.59
    assert sv.get_setting("inv_next") == "80002"
    iid2 = sv.save_invoice(dict(date=dt.date(2026, 12, 19), customer_id=cid), lines, "t")
    with db.session() as s: assert s.get(Invoice, iid2).number == "A-80002"
    sv.save_invoice(dict(date=dt.date(2026, 12, 20), customer_id=cid, status="نهائية"), lines[:1], "t", invoice_id=iid)
    with pytest.raises(ValueError): sv.save_invoice(dict(date=dt.date(2026, 12, 20), customer_id=cid), lines, "t", invoice_id=iid)
    with pytest.raises(ValueError): sv.delete_draft(iid)
    sv.set_status(iid, "ملغاة")
    sv.delete_draft(iid2)
    with pytest.raises(ValueError): sv.save_invoice(dict(date=dt.date.today(), customer_id=None), lines, "t")
    with pytest.raises(ValueError): sv.save_invoice(dict(date=dt.date.today(), customer_id=cid), [dict(code="", qty=0)], "t")


def test_customers_import(tmp_path):
    import openpyxl
    p = tmp_path / "c.xlsx"; wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["اسم العميل", "الرقم الضريبي/القومي", "المحافظة", "العنوان", "نوع المستلم"])
    ws.append(["شركة أ", "376462264", "الجيزة", "شارع 1", "شركة (B)"]); ws.append(["محمد", "", "اسيوط", "", "P"])
    wb.save(p)
    pre = sv.import_customers(str(p), apply=False); assert (pre["new"], pre["updated"]) == (2, 0)
    r = sv.import_customers(str(p)); assert (r["new"], r["updated"]) == (2, 0)
    r = sv.import_customers(str(p)); assert (r["new"], r["updated"]) == (0, 2)


def test_seed_customers():
    from sales import db, services as sv
    from sales.models import Customer
    from sqlalchemy import select
    db.init("sqlite:///:memory:")
    assert sv.seed_customers_if_empty() == 116
    assert sv.seed_customers_if_empty() == 0
    with db.session() as s:
        c = s.scalar(select(Customer).where(Customer.tax_id == "542874024"))
        assert c.name.startswith("احمد عبد العزيز") and c.governorate == "الجيزة"
