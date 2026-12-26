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


def test_opening_moves_preview_count():
    """رصيد أول المدة وحركات المخزن لازم يعرضوا العدد الصح في المعاينة (apply=False) —
    مش 0 (قبل الإصلاح كان new بيتحسب في الحفظ بس، فزرار الحفظ في نافذة الاستيراد كان يتعطّل)."""
    import tempfile, openpyxl
    from sales import warehouses as wh
    _, _ = _setup()
    # صنف في مخزن الإنتاج التام
    import sales.models as M
    with db.session() as s:
        s.add(M.Item(code="WX-1", name="صنف مخزن", size="60x60", sorting="اول", meters_per_box=1.44, price=100, active=True)); s.commit()
    fin = wh.wh_by_kind("finished")

    def mk(head, *rows):
        p = tempfile.mktemp(suffix=".xlsx"); wb = openpyxl.Workbook(); ws = wb.active
        ws.append(head); [ws.append(r) for r in rows]; wb.save(p); return p

    r = wh.import_opening(fin["id"])(mk(["كود الصنف", "الكمية", "م²", "التاريخ"], ["WX-1", 500, 720, "2026-01-01"]), False)
    assert r["new"] == 1 and len(r["preview"]) == 1, f"رصيد أول المدة معاينة غلط: {r['new']}"

    r2 = wh.import_moves(fin["id"])(mk(["كود الصنف", "نوع الحركة", "الكمية", "التاريخ", "البيان"], ["WX-1", "وارد", 100, "2026-01-05", "ت"]), False)
    assert r2["new"] == 1 and len(r2["preview"]) == 1, f"حركات المخزن معاينة غلط: {r2['new']}"


def test_items_import_upsert_no_dup():
    """استيراد نفس الكود مرتين = تحديث مش تكرار، ومايمسحش السعر لو العمود مش موجود."""
    import tempfile, openpyxl
    import sales.models as M
    db.init("sqlite:///:memory:")
    from sales import services as sv

    def mk(head, *rows):
        p = tempfile.mktemp(suffix=".xlsx"); wb = openpyxl.Workbook(); ws = wb.active
        ws.append(head); [ws.append(r) for r in rows]; wb.save(p); return p

    H = ["كود الصنف", "اسم الصنف", "المقاس", "الفرز", "المتر", "السعر", "الحالة"]
    sv.import_items(mk(H, ["UP-1", "صنف", "60x60", "اول", "1.44", "100", "مفعل"]), True)
    r = sv.import_items(mk(H, ["UP-1", "صنف محدّث", "60x60", "اول", "1.44", "150", "مفعل"]), True)
    with db.session() as s:
        rows = s.query(M.Item).filter(M.Item.code == "UP-1").all()
    assert len(rows) == 1 and r["updated"] == 1 and r["new"] == 0 and rows[0].price == 150
    # استيراد من غير عمود السعر — مايمسحش السعر
    sv.import_items(mk(["كود الصنف", "اسم الصنف", "المقاس"], ["UP-1", "صنف", "60x60"]), True)
    with db.session() as s:
        assert s.query(M.Item).filter(M.Item.code == "UP-1").first().price == 150
