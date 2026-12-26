import datetime as dt
from sales import db, services as sv, cycle as cy, warehouses as wh
import sales.models as M


def _setup():
    db.init("sqlite:///:memory:")
    sv.create_user("ad", "x1234", "مدير", is_admin=True)
    with db.session() as s:
        for c, srt in [("A1", "اول"), ("A2", "تاني"), ("A3", "تجاري"), ("A4", "رابع")]:
            s.add(M.Item(code=c, name="سيراميك " + c, size="60x60", sorting=srt, price=100, meters_per_box=1.44, active=True))
        s.add(M.Customer(name="عميل تجريبي"))
        s.commit()
        items = {i.code: i.id for i in s.query(M.Item).all()}
        cid = s.query(M.Customer).first().id
    fin = wh.wh_by_kind("finished")
    for c in items:
        wh.set_opening(items[c], fin["id"], 5000, 0, date=dt.date(2026, 1, 1), user_name="ad")
    return items, cid


def test_sales_statement_m2():
    items, cid = _setup()
    lines = [{"code": c, "item_id": items[c], "boxes": 10, "unit_price": 100} for c in items]
    pid = cy.save_permit({"customer_id": cid, "payment": "آجل", "channel": "local"}, lines, "ad", submit=True)
    cy.approve_permits([pid], "ad"); cy.direct_to_warehouse([pid], "m")
    p = cy.get_permit(pid); did = cy.create_delivery(pid, {l.id: 10 for l in p.lines}, "m")
    cy.sales_issue([did], "m"); cy.gate_exit([did], "a")
    r = sv.sales_statement_m2(day=dt.date.today(), cum_from=dt.date(2026, 1, 1), q="", channel="local")
    assert r["rows"], "no rows"
    row = r["rows"][0]
    # each sort 10 boxes * 1.44 = 14.4 m2
    for srt in r["sorts"]:
        assert abs(row["today"][srt] - 14.4) < 0.01
    assert abs(row["today_total"] - 57.6) < 0.01
    # prior + today == cumulative
    assert abs(row["prior"] + row["today_total"] - row["cum_total"]) < 0.01


def test_delivery_vs_permit_diff():
    items, cid = _setup()
    lines = [{"code": c, "item_id": items[c], "boxes": 20, "unit_price": 100} for c in items]
    pid = cy.save_permit({"customer_id": cid, "payment": "آجل", "channel": "local"}, lines, "ad", submit=True)
    cy.approve_permits([pid], "ad"); cy.direct_to_warehouse([pid], "m")
    p = cy.get_permit(pid)
    # partial: give 15 of A1, 20 of rest
    qmap = {l.id: (15 if l.code == "A1" else 20) for l in p.lines}
    did = cy.create_delivery(pid, qmap, "m")
    c = cy.delivery_vs_permit(did)
    assert c["has_diff"] is True
    assert abs(c["sum"]["f_boxes"] - (-5)) < 1e-6
    a1 = [r for r in c["rows"] if r["code"] == "A1"][0]
    assert a1["status"] != "مطابق" and abs(a1["f_boxes"] - (-5)) < 1e-6
    for r in c["rows"]:
        if r["code"] != "A1":
            assert r["status"] == "مطابق"
