import datetime as dt
import openpyxl
import pytest
from sqlalchemy import select
from sales import db, services as sv, suppliers as sup, form41, cycle as cy
from sales.tafqeet import tafqeet
from sales.models import Item


@pytest.fixture
def app(tmp_path):
    db.init(f"sqlite:///{tmp_path}/s.db")
    with db.session() as s:
        s.add_all([Item(code="A1", name="بلاط 60", price=100, meters_per_box=1.44),
                   Item(code="A2", name="بلاط 30", price=50, meters_per_box=1)])
        s.commit()
    yield


def test_tafqeet_egp():
    assert tafqeet(0) == "فقط صفر جنيه لا غير"
    assert "ألف وتسعمائة وعشرون" in tafqeet(1920)
    assert "قرشاً" in tafqeet(43200.50)
    assert "دولار" in tafqeet(1500, "USD")


def test_supplier_save_and_stats(app):
    sid = sup.save_supplier(dict(name="المتحدة للتوريدات", tax_id="625800214", category="زيوت", governorate="القاهرة"))
    rows = sup.suppliers_list(q="المتحدة")
    assert rows and rows[0]["tax_id"] == "625800214" and rows[0]["code"]
    st = sup.supplier_stats()
    assert st["total"] == 1 and st["by"]["زيوت"] == 1


def test_purchase_vat_wht(app):
    sid = sup.save_supplier(dict(name="مورد زيوت", tax_id="111", category="زيوت"))
    sup.add_purchase(sid, [dict(code="A1", qty=1, unit_cost=8000)], date=dt.date(2026, 10, 3),
                     kind="زيوت", deal_type="زيوت ومحروقات")
    p = sup.purchases_list()[0]
    assert p["before_tax"] == 8000 and p["vat"] == 1120 and p["wht"] == 240       # 14% و 3%
    assert p["total"] == 8000 + 1120 - 240                                        # صافي المستحق


def test_form41_quarter(app):
    sid = sup.save_supplier(dict(name="المتحدة", tax_id="625800214", category="زيوت"))
    for d in ("2026-10-03", "2026-11-10", "2026-12-28"):
        sup.add_purchase(sid, [dict(code="A1", qty=1, unit_cost=8000)], date=dt.date.fromisoformat(d),
                         kind="زيوت", deal_type="زيوت ومحروقات")
    r = form41.report(2026, 4)
    assert r["count"] == 3 and r["base"] == 24000 and r["tax"] == 720
    assert r["rows"][0]["tax_no"] == "625800214"
    # الربع التالت فاضي
    assert form41.report(2026, 3)["count"] == 0


def test_monthly_purchases(app):
    sid = sup.save_supplier(dict(name="خامات", tax_id="222", category="خام"))
    sup.add_purchase(sid, [dict(code="A1", qty=2, unit_cost=1000)], date=dt.date(2026, 11, 5), kind="خام", deal_type="توريدات")
    m = form41.monthly(2026, 11)
    assert m["count"] == 1 and m["base"] == 2000 and m["wht"] == 20              # توريدات 1%


def test_price_import(app, tmp_path):
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["كود الصنف", "السعر الجديد"]); ws.append(["A1", 135]); ws.append(["A2", 55]); ws.append(["ZZ", 999])
    p = tmp_path / "prices.xlsx"; wb.save(p)
    prev = cy.import_prices(str(p), apply=False)
    assert len(prev["preview"]) == 2 and prev["missing"] == ["ZZ"]
    res = cy.import_prices(str(p), apply=True, user_name="mh")
    assert res["changed"] == 2
    with db.session() as s:
        assert s.scalar(select(Item.price).where(Item.code == "A1")) == 135
    assert any(r["method"] == "استيراد من Excel" for r in cy.price_log())
