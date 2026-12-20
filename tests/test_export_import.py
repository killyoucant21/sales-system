import os, sys, pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


@pytest.fixture()
def fresh(tmp_path, monkeypatch):
    from sales import db
    db.init(f"sqlite:///{tmp_path/'t.db'}")
    return tmp_path


def test_seed_and_crud(fresh):
    from sales import services as sv, export_sales as ex
    n = sv.seed_export_agents_if_empty(); assert n == 247
    assert sv.seed_export_agents_if_empty() == 0
    st = ex.agent_stats(); assert st["total"] == 247 and st["active"] == 247 and st["review"] >= 10
    rows = ex.agents_list("KARMA"); assert rows and rows[0]["code"] == "10005"
    assert all(r["country"] == "السودان" for r in ex.agents_list(country="السودان"))
    aid = ex.save_agent(dict(name="شركة تجربة", country="السعودية")); a = ex.get_agent(aid)
    assert a["cc"] == "SA" and a["code"] == "1000414"
    with pytest.raises(ValueError): ex.save_agent(dict(name="تاني", country="مصر", code="10005"))
    ex.set_active([aid], False); assert ex.agent_stats()["inactive"] == 1
    # الوكلاء مش بيظهروا في العملاء المحليين
    from sqlalchemy import select, func
    from sales import db
    from sales.models import Customer
    with db.session() as s:
        assert s.scalar(select(func.count(Customer.id)).where(Customer.kind != "export")) == 0


def test_import_agents_preview_and_apply(fresh, tmp_path):
    from sales import services as sv, export_sales as ex
    import openpyxl
    sv.seed_export_agents_if_empty()
    p = tmp_path / "a.xlsx"; wb = openpyxl.Workbook(); ws = wb.active; ws.append(ex.AGENT_COLS)
    ws.append(["10005", "KARMA TRADING CO", "", "السودان", "", "", "", "", "", "", "نشط"])
    ws.append(["", "وكيل جديد", "", "ليبيا", "", "", "", "", "", "", "نشط"])
    ws.append(["", "من غير دولة", "", "", "", "", "", "", "", "", ""]); wb.save(p)
    pre = ex.import_agents(str(p), apply=False)
    assert pre["new"] == 1 and pre["updated"] == 1 and len(pre["errors"]) == 1
    assert ex.agent_stats()["total"] == 247          # المعاينة مش بتحفظ
    res = ex.import_agents(str(p)); assert res["new"] == 1
    assert ex.agents_list("10005")[0]["name"] == "KARMA TRADING CO"


def test_import_guard(fresh):
    from sales import import_guard as ig, db, security
    from sales.models import User
    with db.session() as s:
        boss = User(username="boss2", full_name="b", pw_hash=security.hash_password("bosspw"), is_admin=True)
        clerk = User(username="clerk", full_name="c", pw_hash=security.hash_password("clerkpw"), perms="customers")
        s.add_all([boss, clerk]); s.commit()
    ok, why = ig.can_import(clerk); assert not ok and "صلاحية" in why
    ok, why = ig.can_import(boss); assert not ok and "باسورد الاستيراد" in why
    with pytest.raises(PermissionError): ig.set_import_password(clerk, "123456")
    ig.set_import_password(boss, "imp-2026")
    assert ig.can_import(boss)[0]
    assert not ig.verify(boss, "bosspw", "wrong", "x")[0]
    assert not ig.verify(boss, "bad", "imp-2026", "x")[0]
    assert ig.verify(boss, "bosspw", "imp-2026", "x")[0]
    rows = ig.log_rows(); assert sum(r["result"] == "فشل الباسورد" for r in rows) == 2 and rows[0]["computer"]
    for _ in range(3): ig.verify(boss, "bosspw", "wrong", "x")
    assert not ig.can_import(boss)[0]                 # 5 محاولات غلط = قفل لحد بكرة


def test_rate_and_export_permit(fresh):
    from sales import services as sv, export_sales as ex, cycle as cy, db
    from sales.models import Item
    sv.seed_export_agents_if_empty()
    assert ex.current_rate()["date"] is None
    ex.set_rate(55.74, user="Hossam"); ex.set_rate(54.50, user="Hossam")
    assert ex.current_rate()["rate"] == 54.5
    h = ex.rate_history(); assert len(h) == 2 and h[0]["change"] == -1.24
    import pytest
    with pytest.raises(ValueError): ex.set_rate(0.5)
    with db.session() as s:
        s.add(Item(code="E1", name="تصدير", size="60x60", meters_per_box=1.44, price=300, price_usd=4.5)); s.commit()
    aid = ex.agents_list("KARMA")[0]["id"]
    pid = cy.save_permit(dict(customer_id=aid, channel="export", payment="تحويل بنكي", sale_type="تجاري عادي", currency="USD", rate=54.5),
                         [dict(code="E1", boxes=100, unit_price=4.5, vat_rate=0)], "exp")
    cy.instant_approve(pid, "exp")
    r = cy.permits_list(channel="export")[0]
    assert r["currency"] == "USD" and r["total"] == 648.0 and r["total_egp"] == 35316.0 and r["country"] == "السودان"
    assert r["agent_code"] == "10005" and r["status"] == cy.P_APPROVED


def test_cps_and_export_invoices(fresh):
    from sales import services as sv, export_sales as ex, cycle as cy, db
    from sales.models import Item
    sv.seed_export_agents_if_empty(); ex.set_rate(54.5, user="h")
    with db.session() as s:
        it = Item(code="E1", name="تصدير", size="60x60", meters_per_box=1.44, price=300, price_usd=4.5); s.add(it); s.commit(); iid = it.id
    sv.add_stock_move(iid, 1, 10000, 7000, kind="رصيد افتتاحي")
    a1, a2 = ex.agents_list("KARMA")[0]["id"], ex.agents_list("Shaker")[0]["id"]
    pids = []
    for a in (a1, a2):
        pid = cy.save_permit(dict(customer_id=a, channel="export", currency="USD", rate=54.5), [dict(code="E1", boxes=100, unit_price=4.5, vat_rate=0)], "exp")
        cy.instant_approve(pid, "exp"); pids.append(pid)
    import pytest
    loc = cy.save_permit(dict(customer_id=a1), [dict(code="E1", boxes=1)], "x")
    with pytest.raises(ValueError): cy.create_cps([loc], "store")
    cps, dids = cy.create_cps(pids, "store", car="ن ب 1", trailer="م 22", driver="سيد", rep="مندوب", country="السودان")
    assert cps == "CPS-1" and len(dids) == 2
    g = cy.cps_list()[0]
    assert g["cps"] == "CPS-1" and g["boxes"] == 200 and g["total"] == 1296.0 and g["status"] == cy.D_WAIT and len(g["customers"]) == 2
    assert all(cy.get_permit(p).status == cy.P_DONE for p in pids)
    cy.gate_exit(dids, "gate"); assert cy.cps_list()[0]["status"] == cy.D_OUT
    nums = cy.export_issue_invoices(dids, "boss")
    assert nums == ["EX-1", "EX-2"] and cy.cps_list()[0]["status"] == cy.D_INVOICED
    from sales.models import Invoice
    from sqlalchemy import select
    with db.session() as s:
        inv = s.scalar(select(Invoice).where(Invoice.number == "EX-1"))
        assert inv.currency == "USD" and inv.rate == 54.5 and inv.vat == 0 and inv.channel == "export"
