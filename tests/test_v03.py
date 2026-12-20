"""اختبارات: المخزون، المرتجعات، التقارير، طابور الضرائب، وبناء مستند المصلحة"""
import sys, os, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from decimal import Decimal
from sqlalchemy import select
from sales import db, services as sv, eta_bridge
from sales.models import Item, Customer, Invoice, Warehouse
from sqlalchemy.orm import selectinload


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    db.init(f"sqlite:///{tmp_path/'t.db'}")
    with db.session() as s:
        s.add_all([Item(code="P1", gs1="6224001234561", name="بورسلين", size="60x60", price=285, meters_per_box=1.44),
                   Item(code="P2", gs1="", name="وزرة", size="8x60", price=45),
                   Customer(name="شركة النور", tax_id="204587312", receiver_type="B", governorate="Giza", address="6 October")])
        s.commit()


def _ids():
    with db.session() as s:
        return ({i.code: i.id for i in s.scalars(select(Item))}, s.scalar(select(Customer.id)), sv.default_warehouse_id(s))


def make_invoice(status="نهائية", lines=(("P1", 100, 285, 0),)):
    items, cid, wid = _ids()
    return sv.save_invoice(dict(date=dt.date.today(), customer_id=cid, warehouse_id=wid, status=status),
                           [dict(item_id=items[c], code=c, qty=q, unit_price=p, discount_pct=d, gs1="6224001234561" if c == "P1" else "")
                            for c, q, p, d in lines], "admin")


def test_stock_flow_and_returns():
    items, cid, wid = _ids()
    sv.add_stock_move(items["P1"], wid, 500, kind="رصيد افتتاحي")
    inv = make_invoice()
    assert sv.item_balance(items["P1"]) == 400
    r = sv.returnable_lines(inv); assert r["lines"][0]["left"] == 100
    ret = sv.create_return(inv, {r["lines"][0]["line_id"]: 30}, "admin", status="نهائية")
    assert sv.item_balance(items["P1"]) == 430
    assert sv.returnable_lines(inv)["lines"][0]["left"] == 70
    with pytest.raises(ValueError): sv.create_return(inv, {r["lines"][0]["line_id"]: 80})
    with pytest.raises(ValueError): sv.set_status(inv, "ملغاة")          # عليها مرتجع
    sv.set_status(ret, "ملغاة"); assert sv.item_balance(items["P1"]) == 400
    sv.set_status(inv, "ملغاة"); assert sv.item_balance(items["P1"]) == 500
    with db.session() as s: assert s.get(Invoice, ret).number.startswith("R-") and s.get(Invoice, ret).kind == "return"
    draft = make_invoice("مسودة"); assert sv.item_balance(items["P1"]) == 500
    sv.set_status(draft, "نهائية", "admin"); assert sv.item_balance(items["P1"]) == 400


def test_reports():
    items, cid, wid = _ids()
    sv.add_stock_move(items["P1"], wid, 500, kind="رصيد افتتاحي")
    inv = make_invoice(lines=(("P1", 100, 285, 10), ("P2", 10, 45, 0)))
    r = sv.returnable_lines(inv); sv.create_return(inv, {r["lines"][0]["line_id"]: 10}, status="نهائية")
    d = dt.date.today()
    for name in [n for n in sv.REPORTS if n != "كشف حساب عميل"]:
        head, rows, tot = sv.report(name, d, d, None, "P1")
        assert head and isinstance(rows, list)
    head, rows, tot = sv.report("المبيعات اليومية", d, d)
    assert rows[0][1] == 1 and rows[0][4] == round((100 * 285 * 0.9 + 450) * 1.14, 2) and rows[0][5] > 0
    head, rows, tot = sv.report("حركة صنف", d, d, None, "P1")
    assert [r[6] for r in rows] == [500, 400, 410]
    head, rows, _ = sv.report("أرصدة المخزون", d, d)
    assert {(r[0], r[5]) for r in rows} == {("P1", 410), ("P2", -10)}


def test_eta_queue_and_doc():
    good = make_invoice(lines=(("P1", 100, 285, 10),))
    bad = make_invoice(lines=(("P2", 10, 45, 0),))
    draft = make_invoice("مسودة")
    r = sv.queue_eta([good, bad, draft]); assert r["queued"] == 1 and len(r["errors"]) == 2
    from eta.settings import Settings
    s = Settings(name="x", env="preprod", client_id="c", issuer_rin="244536392", issuer_name="فاروق", activity_code="5510")
    with db.session() as ss:
        inv = ss.scalar(select(Invoice).where(Invoice.id == good).options(selectinload(Invoice.lines), selectinload(Invoice.customer), selectinload(Invoice.ref_invoice)))
    doc, probs = eta_bridge.build_doc(inv, s)
    assert not probs and doc["documentType"] == "I" and doc["receiver"]["id"] == "204587312"
    l = doc["invoiceLines"][0]
    assert l["salesTotal"] == Decimal("28500") and l["discount"]["amount"] == Decimal("2850") and l["netTotal"] == Decimal("25650")
    assert doc["totalAmount"] == Decimal("25650") + Decimal("3591") and doc["taxTotals"][0]["amount"] == Decimal("3591")
    # الكنونيكال والتوقيع شغالين على المستند (من غير توكن: بمفتاح تجريبي)
    from eta.canon import canonical
    assert '"INTERNALID""' in canonical(doc).upper() or "INTERNALID" in canonical(doc).upper()
    # المرتجع: لازم الأصل يكون Valid
    rl = sv.returnable_lines(good); ret = sv.create_return(good, {rl["lines"][0]["line_id"]: 5}, status="نهائية")
    assert sv.queue_eta([ret])["queued"] == 0
    with db.session() as ss:
        g = ss.get(Invoice, good); g.eta_status = "Valid"; g.eta_uuid = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"; ss.commit()
    assert sv.queue_eta([ret])["queued"] == 1
    with db.session() as ss:
        rinv = ss.scalar(select(Invoice).where(Invoice.id == ret).options(selectinload(Invoice.lines), selectinload(Invoice.customer), selectinload(Invoice.ref_invoice)))
    doc, probs = eta_bridge.build_doc(rinv, s)
    assert doc["documentType"] == "C" and doc["references"] == ["ABCDEFGHIJKLMNOPQRSTUVWXYZ"]
    with pytest.raises(ValueError): sv.set_status(good, "ملغاة")       # Valid عند المصلحة


def test_agent_claim_and_save(monkeypatch):
    from sales import signer_agent as ag
    a = make_invoice(); sv.queue_eta([a])
    got = ag._claim(); assert [i.id for i in got] == [a] and ag._claim() == []
    ag._save({a: dict(status="Submitted", uuid="U1", sub="S1", err="")}, "preprod")
    with db.session() as s:
        i = s.get(Invoice, a); assert (i.eta_status, i.eta_uuid, i.eta_env) == ("Submitted", "U1", "preprod") and i.eta_sent_at


def test_migrate_old_database(tmp_path):
    import sqlite3
    p = tmp_path / "old.db"; con = sqlite3.connect(p)
    con.executescript("""CREATE TABLE invoices (id INTEGER PRIMARY KEY, number VARCHAR(40), date DATE, customer_id INT, warehouse_id INT,
      payment VARCHAR(10), status VARCHAR(10), notes VARCHAR(400), subtotal FLOAT, discount FLOAT, vat FLOAT, total FLOAT,
      created_by VARCHAR(60), created_at DATETIME);
      INSERT INTO invoices (number, date, customer_id, status, subtotal, discount, vat, total) VALUES ('A-1','2026-12-01',1,'نهائية',1,0,0,1);""")
    con.commit(); con.close()
    db.init(f"sqlite:///{p}")
    with db.session() as s:
        i = s.scalar(select(Invoice)); assert i.kind == "sale" and i.eta_status == ""


def test_gs1_fix_on_final_invoice():
    items, cid, wid = _ids()
    inv = sv.save_invoice(dict(date=dt.date.today(), customer_id=cid, warehouse_id=wid, status="نهائية"),
                          [dict(item_id=items["P2"], code="P2", qty=10, unit_price=45, gs1="")], "admin")
    assert sv.queue_eta([inv])["queued"] == 0                       # P2 مالوش GS1 لا في السطر ولا الكتالوج
    with db.session() as s: total = s.get(Invoice, inv).total
    assert sv.set_invoice_gs1(inv, {"P2": "6224001234608"}) == 1
    with db.session() as s:
        i = s.get(Invoice, inv); assert i.lines[0].gs1 == "6224001234608" and i.total == total and i.status == "نهائية"
        assert s.get(Item, items["P2"]).gs1 == "6224001234608"     # اتحفظ في الكتالوج
    assert sv.queue_eta([inv])["queued"] == 1
    with pytest.raises(ValueError): sv.set_invoice_gs1(inv, {"P2": "1"})   # في الطابور: مقفول


def test_gs1_autofill_from_catalog():
    items, cid, wid = _ids()
    inv = sv.save_invoice(dict(date=dt.date.today(), customer_id=cid, warehouse_id=wid, status="نهائية"),
                          [dict(item_id=items["P1"], code="P1", qty=5, unit_price=285, gs1="")], "admin")
    assert sv.queue_eta([inv])["queued"] == 1                       # اتكمّل من الكتالوج
    with db.session() as s: assert s.get(Invoice, inv).lines[0].gs1 == "6224001234561"


def test_missing_gs1_before_send():
    items, cid, wid = _ids()
    mk = lambda code, gs1="": sv.save_invoice(dict(date=dt.date.today(), customer_id=cid, warehouse_id=wid, status="نهائية"),
                                              [dict(item_id=items[code], code=code, qty=3, unit_price=10, gs1=gs1)], "admin")
    a, b, c = mk("P2"), mk("P2"), mk("P1")                        # P1 بيتكمّل من الكتالوج
    miss = sv.missing_gs1([a, b, c])
    assert list(miss) == ["P2"] and len(miss["P2"][1]) == 2
    sv.apply_gs1_to_invoices([a, b, c], {"P2": "6224001234608"})
    assert sv.missing_gs1([a, b, c]) == {} and sv.queue_eta([a, b, c])["queued"] == 3
