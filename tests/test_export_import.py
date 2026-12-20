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
        s.add(Item(code="E1", name="تصدير", size="60x60", sorting="أول", meters_per_box=1.44, price=300, price_usd=4.5)); s.commit()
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
        it = Item(code="E1", name="تصدير", size="60x60", sorting="أول", meters_per_box=1.44, price=300, price_usd=4.5); s.add(it); s.commit(); iid = it.id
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
    assert g["cps"] == "CPS-1" and g["boxes"] == 200 and g["total"] == 1296.0 and g["status"] == cy.D_ISSUED and len(g["customers"]) == 2
    assert all(cy.get_permit(p).status == cy.P_DONE for p in pids)
    nums = cy.export_issue_invoices(dids, "exp")                     # موظف التصدير: إذن التسليم + الفاتورة
    assert nums == ["E-1", "E-2"] and cy.cps_list()[0]["status"] == cy.D_WAIT
    cy.gate_exit(dids, "gate"); assert cy.cps_list()[0]["status"] == cy.D_INVOICED      # التصدير مبيروحش مراجعة
    from sales.models import Invoice
    from sqlalchemy import select
    with db.session() as s:
        inv = s.scalar(select(Invoice).where(Invoice.number == "E-1"))
        assert inv.currency == "USD" and inv.rate == 54.5 and inv.vat == 0 and inv.channel == "export"


def test_export_eta_doc(fresh):
    from sales import services as sv, export_sales as ex, cycle as cy, db, eta_bridge
    from sales.models import Item, Invoice
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    sv.seed_export_agents_if_empty(); ex.set_rate(54.5, user="h")
    with db.session() as s:
        it = Item(code="روما3", name="روما3", size="50×50", sorting="أول", meters_per_box=1.44, price=300, price_usd=2.6, gs1="6221261014542"); s.add(it); s.commit(); iid = it.id
    sv.add_stock_move(iid, 1, 10000, 7000, kind="رصيد افتتاحي")
    aid = ex.agents_list("الساجد")[0]["id"]
    pid = cy.save_permit(dict(customer_id=aid, channel="export", currency="USD", rate=54.5), [dict(code="روما3", boxes=400, unit_price=2.6, vat_rate=0)], "e")
    cy.instant_approve(pid, "e"); cps, dids = cy.create_cps([pid], "s", car="1", driver="d")
    num = cy.export_issue_invoices(dids, "b")[0]; cy.gate_exit(dids, "g")
    from eta.settings import Settings
    st = Settings(name="x", env="preprod", client_id="c", issuer_rin="200315234", issuer_name="فينيسيا", activity_code="2393")
    with db.session() as ss:
        inv = ss.scalar(select(Invoice).where(Invoice.number == num).options(selectinload(Invoice.lines), selectinload(Invoice.customer), selectinload(Invoice.ref_invoice)))
    doc, probs = eta_bridge.build_doc(inv, st)
    assert not probs, probs
    r = doc["receiver"]; assert r["type"] == "F" and r["address"]["country"] == "LY" and r["id"] == "1000413"
    l = doc["invoiceLines"][0]
    assert l["unitValue"]["currencySold"] == "USD" and float(l["unitValue"]["amountSold"]) == 2.6 and float(l["unitValue"]["currencyExchangeRate"]) == 54.5
    assert float(l["unitValue"]["amountEGP"]) == 141.7 and l["taxableItems"][0]["subType"] == "V001" and float(l["taxableItems"][0]["amount"]) == 0
    assert doc["purchaseOrderReference"].startswith("De-") and doc["internalID"].startswith("E-")
    assert float(doc["totalAmount"]) == round(576 * 141.7, 2)


def test_items_import_preview_and_usd(fresh, tmp_path):
    import openpyxl
    from sales import db, services as sv
    from sqlalchemy import select
    from sales.models import Item
    p = tmp_path / "items.xlsx"; wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["كود الصنف", "اسم الصنف", "السعر", "السعر بالدولار", "المتر"])
    ws.append(["ZZ1", "صنف تجربة", 300, 6.25, 1.44]); ws.append(["", "من غير كود", 10, 0, 1]); ws.append(["ZZ2", "", 0, 0, 0])
    wb.save(p)
    pre = sv.import_items(str(p), apply=False)
    assert pre["new"] == 1 and len(pre["errors"]) == 2
    with db.session() as s: assert s.scalar(select(Item).where(Item.code == "ZZ1")) is None   # المعاينة ما بتحفظش
    r = sv.import_items(str(p))
    with db.session() as s:
        it = s.scalar(select(Item).where(Item.code == "ZZ1")); assert it.price_usd == 6.25 and it.price == 300


def test_monthly_manual_rate_vs_market(fresh):
    import datetime as dt
    from sales import export_sales as ex
    ex.set_rate(50.0, dt.date(2026, 11, 7), "h")                      # سعر نوفمبر
    r = ex.current_rate(dt.date(2026, 12, 20)); assert r["rate"] == 50.0 and not r["month_ok"]   # ديسمبر لسه مالوش سعر
    ex.set_rate(54.5, dt.date(2026, 12, 3), "h")
    r = ex.current_rate(dt.date(2026, 12, 20)); assert r["rate"] == 54.5 and r["month_ok"] and r["date"] == dt.date(2026, 12, 1)
    assert ex.current_rate(dt.date(2026, 11, 30))["rate"] == 50.0       # شهر قديم بياخد سعره
    ex.set_rate(49.8, None, "h", ex.MARKET)                              # سعر السوق مش بيأثر على الفواتير
    assert ex.current_rate(dt.date(2026, 12, 20))["rate"] == 54.5 and ex.market_rate()["rate"] == 49.8
    assert [x["rate"] for x in ex.rate_history()] == [54.5, 50.0] and ex.rate_history(market=True)[0]["rate"] == 49.8


def test_export_price_list(fresh):
    from types import SimpleNamespace as N
    from sales import export_sales as ex
    assert ex.seed_price_rules_if_empty() == 8
    it = lambda size, spec, sort, color="بيج": N(size=size, pricing_spec=spec, name="", sorting=sort, color=color)
    assert ex.export_price_for(it("60×30", "لامع", "أول"))[0] == 2.50
    assert ex.export_price_for(it("30*60", "ديكور فلات لامع", "ثانى"))[0] == 2.30
    assert ex.export_price_for(it("60×60", "قطع ليزر", "أول"))[0] == 2.60
    assert ex.export_price_for(it("60×60", "H.D", "ثاني"))[0] == 2.60
    assert ex.export_price_for(it("60×20", "شرائح", "أول"))[0] == 2.90
    assert ex.export_price_for(it("50×50", "لامع", "أول", "اسود"))[0] == pytest.approx(3.10)
    assert ex.export_price_for(it("50×50", "لامع", "أول", "موف"))[0] == pytest.approx(3.45)
    assert ex.export_price_for(it("50×50", "قطع ليزر", "أول"))[0] == pytest.approx(2.80)      # مفيش سطر ليزر للمقاس ده
    assert ex.export_price_for(it("50×50", "لامع", "تجاري"))[0] == 0                  # التجاري مش في القايمة
    assert ex.export_price_for(it("50×25", "لامع", "أول"))[0] == 0


def test_export_only_first_second(fresh):
    import pytest
    from sqlalchemy import select
    from sales import db, services as sv, cycle as cy
    from sales.models import Item, Customer
    sv.seed_items_if_empty(); sv.seed_export_agents_if_empty()
    with db.session() as s:
        bad = s.scalar(select(Item).where(Item.sorting == "تجاري", Item.meters_per_box > 0))
        ag = s.scalar(select(Customer).where(Customer.kind == "export"))
    with pytest.raises(ValueError):
        cy.save_permit(dict(customer_id=ag.id, channel="export", currency="USD", rate=54.5), [dict(code=bad.code, boxes=10)], "x")


def test_shipping_and_packing(tmp_path):
    import os, tempfile
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from sales import db, services as sv, cycle as cy, export_sales as ex
    db.init("sqlite:///" + str(tmp_path / "s.db"))
    sv.seed_items_if_empty(); sv.seed_export_agents_if_empty(); ex.set_rate(54.4, None, "t")
    from sqlalchemy import select
    from sales.models import Item, Customer
    with db.session() as s:
        it = s.scalar(select(Item).where(Item.meters_per_box > 0, Item.sorting == "أول"))
        ag = s.scalar(select(Customer).where(Customer.kind == "export"))
    sv.add_stock_move(it.id, 1, 9000, 6000, kind="رصيد")
    pe = cy.save_permit(dict(customer_id=ag.id, channel="export", currency="USD", rate=54.4), [dict(code=it.code, boxes=100, unit_price=2.6, vat_rate=0)], "t")
    cy.instant_approve(pe, "t"); _, dids = cy.create_cps([pe], "t", car="x", driver="y", country="السودان")
    cy.save_shipping(dids[0], dict(container="عدد 1 سياره برى", gross_weight="74.000", pallets="68"))
    assert cy.shipping(dids[0])["pallets"] == "68"
    cy.export_issue_invoices(dids, "t")
    from sales.ui.print_invoice import invoice_html
    d = cy.get_delivery(dids[0])
    h = invoice_html(d.invoice_id); p = invoice_html(d.invoice_id, packing=True)
    assert "F.O.B" in h and "68" in h and "صناعة مصرية" in h and "سعر المتر" in h
    assert "بيان التعبئة" in p and "سعر المتر" not in p
    cy.gate_exit(dids, "الأمن")
    import pytest
    with pytest.raises(ValueError): cy.save_shipping(dids[0], dict(pallets="1"))


def test_export_post_review_and_dates(tmp_path):
    import os, datetime as dt
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from sales import db, services as sv, cycle as cy, export_sales as ex
    db.init("sqlite:///" + str(tmp_path / "s.db"))
    sv.seed_items_if_empty(); sv.seed_export_agents_if_empty(); ex.set_rate(54.4, None, "t")
    from sqlalchemy import select
    from sales.models import Item, Customer, Invoice
    with db.session() as s:
        it = s.scalar(select(Item).where(Item.meters_per_box > 0, Item.sorting == "أول"))
        ag = s.scalar(select(Customer).where(Customer.kind == "export"))
    sv.add_stock_move(it.id, 1, 9000, 6000, kind="رصيد")
    pe = cy.save_permit(dict(customer_id=ag.id, channel="export", currency="USD", rate=54.4), [dict(code=it.code, boxes=100, unit_price=2.6, vat_rate=0)], "t")
    cy.instant_approve(pe, "t"); _, dids = cy.create_cps([pe], "t", car="x", driver="y", country="السودان")
    cy.export_issue_invoices(dids, "t")
    d = cy.get_delivery(dids[0])
    with db.session() as s:                       # الفاتورة اتعملت امبارح (وردية)
        s.get(Invoice, d.invoice_id).date = dt.date.today() - dt.timedelta(days=1); s.commit()
    cy.gate_exit(dids, "الأمن")
    with db.session() as s: inv = s.get(Invoice, d.invoice_id); assert inv.status == "نهائية" and inv.date == dt.date.today()
    assert cy.alert_counts()["review_export"] == 1
    import pytest
    with pytest.raises(ValueError): cy.export_post_flag(dids, "", "m")
    assert cy.export_post_flag(dids, "سعر الصرف غلط", "m") == 1 and cy.alert_counts()["review_export"] == 1
    assert cy.export_post_review(dids, "m") == 1 and cy.alert_counts()["review_export"] == 0
    from sales import eta_bridge
    assert eta_bridge._now_utc()[:10] in (dt.datetime.utcnow().strftime("%Y-%m-%d"), (dt.datetime.utcnow() - dt.timedelta(minutes=3)).strftime("%Y-%m-%d"))


def test_eta_date_mode(tmp_path):
    import sys, os, datetime as dt
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eta_legacy"))
    import eta.engine as en
    from sales import db, services as sv, eta_bridge
    db.init("sqlite:///" + str(tmp_path / "s.db"))
    old = (dt.date.today() - dt.timedelta(days=2)).isoformat()
    assert eta_bridge.apply_date_mode() == "today"
    assert en._prep(None, {"dateTimeIssued": old + "T00:00:00Z"})["dateTimeIssued"][:10] != old
    sv.set_settings({"eta_send_doc_date": "1"}); assert eta_bridge.apply_date_mode() == "doc"
    assert en._prep(None, {"dateTimeIssued": old + "T00:00:00Z"})["dateTimeIssued"] == old + "T10:00:00Z"
    en.DATE_MODE = "today"
