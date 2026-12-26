import datetime as dt
import pytest


def test_collections_balance_statement(tmp_path):
    from sales import db, services as sv, cycle as cy, collections as col
    db.init("sqlite:///" + str(tmp_path / "s.db"))
    sv.seed_items_if_empty(); sv.seed_customers_if_empty()
    from sqlalchemy import select
    from sales.models import Item, Customer
    with db.session() as s:
        it = s.scalar(select(Item).where(Item.meters_per_box > 0, Item.price > 0)); c = s.scalar(select(Customer).where(Customer.kind != "export"))
    sv.add_stock_move(it.id, 1, 5000, 3000)
    pid = cy.save_permit(dict(customer_id=c.id), [dict(code=it.code, boxes=10)], "خ", submit=True); cy.approve_permits([pid], "ح", override=True)
    _, rem = cy.permit_remaining(pid); d = cy.create_delivery(pid, {l["id"]: l["rem_boxes"] for l in rem}, "أ")
    cy.sales_issue([d], "خ"); cy.gate_exit([d], "أ"); cy.review_approve([d], "م"); cy.issue_invoices([d], "م")
    before = sv.customer_balance(c.id)["balance"]; assert before > 0
    with pytest.raises(ValueError): col.add_payment(c.id, 0, "mh")
    with pytest.raises(ValueError): col.add_payment(c.id, 100, "mh", method="شيك")      # من غير رقم شيك
    n = col.add_payment(c.id, 1000, "mh", method="شيك", ref="555", due_date=dt.date.today() + dt.timedelta(days=10))
    assert n == "RC-1" and abs(sv.customer_balance(c.id)["balance"] - (before - 1000)) < 0.01
    t = dt.date.today()
    head, rows, tot = sv.report("كشف حساب عميل", t.replace(day=1), t, item_code=c.name)
    assert any("تحصيل شيك" in str(r[2]) for r in rows) and abs(tot[5] - (before - 1000)) < 0.01
    pid_ = col.payments_list()[0]["id"]
    with pytest.raises(ValueError): col.cancel_payment(pid_, "", "mh")
    col.cancel_payment(pid_, "الشيك ارتد", "mh"); assert abs(sv.customer_balance(c.id)["balance"] - before) < 0.01
    import openpyxl
    p = str(tmp_path / "p.xlsx"); wb = openpyxl.Workbook(); ws = wb.active; ws.append(col.COLS)
    ws.append(["", t.isoformat(), "", c.name, 500, "تحويل", "TR1", "", "", ""]); ws.append(["", "", "", "مش موجود", 5, "", "", "", "", ""]); wb.save(p)
    r = col.import_payments(p, True); assert r["new"] == 1 and len(r["errors"]) == 1
    assert abs(sv.customer_balance(c.id)["balance"] - (before - 500)) < 0.01


def test_lock_import(tmp_path):
    from sales import db, services as sv, import_guard as ig
    db.init("sqlite:///" + str(tmp_path / "s.db"))
    sv.create_user("mh", "1234", is_admin=True); u = sv.login("mh", "1234")
    ig.set_import_password(u, "secret1"); assert ig.can_import(u)[0]
    ig.lock_import(u); assert not ig.import_password_set() and not ig.can_import(u)[0]
    ig.set_import_password(u, "newsecret"); assert ig.can_import(u)[0]
