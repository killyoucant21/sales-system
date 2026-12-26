import datetime as dt
import pytest


def _base(tmp_path):
    from sales import db, services as sv, cycle as cy
    db.init("sqlite:///" + str(tmp_path / "s.db"))
    sv.seed_items_if_empty(); sv.seed_customers_if_empty()
    from sqlalchemy import select
    from sales.models import Item, Customer
    with db.session() as s:
        it = s.scalar(select(Item).where(Item.meters_per_box > 0, Item.price > 0)); c = s.scalar(select(Customer).where(Customer.kind != "export"))
    sv.add_stock_move(it.id, 1, 5000, 3000, kind="رصيد")
    return sv, cy, it, c


def test_reports_and_credit(tmp_path):
    sv, cy, it, c = _base(tmp_path)
    from sales import db
    from sales.models import Customer, Item
    pid = cy.save_permit(dict(customer_id=c.id), [dict(code=it.code, boxes=10)], "خالد", submit=True)
    with db.session() as s: s.get(Customer, c.id).credit_limit = 1.0; s.commit()
    assert cy.over_credit([pid])
    with pytest.raises(ValueError): cy.approve_permits([pid], "حسام")
    assert cy.approve_permits([pid], "حسام", override=True) == 1
    _, rem = cy.permit_remaining(pid)
    d = cy.create_delivery(pid, {l["id"]: l["rem_boxes"] for l in rem}, "أمين"); cy.sales_issue([d], "خ"); cy.gate_exit([d], "أمن"); cy.review_approve([d], "م"); cy.issue_invoices([d], "م")
    today = dt.date.today()
    for name in sv.REPORTS[:4] + [sv.REPORTS[5]]:
        head, rows, tot = sv.report(name, today.replace(day=1), today)
        assert head
    head, rows, tot = sv.report("تقرير آخر اليوم (بالوردية)", today, today); assert tot[4] == 1
    head, rows, tot = sv.report("مقارنة شهرية", today, today); assert len(rows) == 12 and rows[-1][1] == 1
    head, rows, tot = sv.report("كشف حساب عميل", today.replace(day=1), today, item_code=c.name); assert tot[5] > 0
    with pytest.raises(ValueError): sv.report("كشف حساب عميل", today, today, item_code="")
    with db.session() as s: s.get(Item, it.id).min_stock = 999999; s.commit()
    assert sv.low_stock()[0]["code"] == it.code and cy.alert_counts()["low_stock"] == 1


def test_price_rules_import(tmp_path):
    from sales import db, export_sales as ex
    db.init("sqlite:///" + str(tmp_path / "s.db")); ex.seed_price_rules_if_empty()
    import openpyxl
    p = str(tmp_path / "p.xlsx"); wb = openpyxl.Workbook(); ws = wb.active
    ws.append(ex.PRICE_COLS); ws.append(["60×30", "ديجيتال", "", 2.75, 2.55]); ws.append(["50*25", "ديجيتال", "", 2.4, None]); ws.append(["abc", "x", "", 1, 1]); wb.save(p)
    n = len(ex.price_rules())
    r = ex.import_price_rules(p, True); assert r["updated"] == 1 and r["new"] == 1 and len(r["errors"]) == 1
    rules = ex.price_rules(); assert len(rules) == n + 1
    assert any(x["sizes"] == "60*30" and x["first"] == 2.75 for x in rules)
