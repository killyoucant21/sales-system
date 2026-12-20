import datetime as dt


def _setup(tmp_path):
    from sales import db, services as sv, export_sales as ex
    db.init("sqlite:///" + str(tmp_path / "s.db"))
    sv.seed_items_if_empty(); sv.seed_customers_if_empty(); sv.seed_export_agents_if_empty(); ex.seed_price_rules_if_empty(); ex.set_rate(54.4, None, "t")
    from sqlalchemy import select
    from sales.models import Item, Customer
    with db.session() as s:
        it = s.scalar(select(Item).where(Item.meters_per_box > 0, Item.sorting == "أول", Item.price > 0))
        ag = s.scalar(select(Customer).where(Customer.kind == "export", Customer.old_code != ""))
        lc = s.scalar(select(Customer).where(Customer.kind != "export", Customer.tax_id != ""))
    return it.code, it.meters_per_box, ag, lc


def _fill(path, kind, num, code, party, boxes, price=None, sheet=0):
    import openpyxl
    from sales import invoice_form as F
    wb = openpyxl.load_workbook(path); ws = wb.worksheets[sheet]
    keys = [k for _, k in F.HEAD[kind]]
    ws.cell(4 + keys.index("number"), 3, num); ws.cell(4 + keys.index("date"), 3, dt.date.today()); ws.cell(4 + keys.index("code"), 3, party)
    hr = 4 + len(keys) + 1; lh = F.LINE_HEAD[kind]
    ws.cell(hr + 1, lh.index("كود الصنف") + 1, code); ws.cell(hr + 1, lh.index("الكراتين") + 1, boxes)
    if price: ws.cell(hr + 1, lh.index("سعر المتر $" if kind == "export" else "سعر المتر") + 1, price)
    wb.save(path)


def test_export_invoice_form(tmp_path):
    code, mpb, ag, _ = _setup(tmp_path)
    from sales import invoice_form as F, export_sales as ex, db
    from sales.models import Invoice
    from sqlalchemy import select
    p = str(tmp_path / "f.xlsx"); F.save_template(p, "export")
    _fill(p, "export", "EX-900", code, ag.old_code, 100, 2.6)
    _fill(p, "export", "EX-901", code, ag.old_code, 50, None, sheet=1)
    pre = ex.import_export_invoices(p, False); assert pre["new"] == 2, pre["errors"]
    res = ex.import_export_invoices(p, True); assert res["new"] == 2
    with db.session() as s:
        inv = s.scalar(select(Invoice).where(Invoice.number == "EX-900"))
        assert inv.status == "نهائية" and inv.currency == "USD" and inv.vat == 0 and abs(inv.total - 100 * mpb * 2.6) < 0.05 and inv.rate == 54.4
    again = ex.import_export_invoices(p, False); assert again["new"] == 0 and any("موجود" in e for e in again["errors"])


def test_local_invoice_form_and_flat(tmp_path):
    code, mpb, _, lc = _setup(tmp_path)
    from sales import invoice_form as F, invoice_import as II, db
    from sales.models import Invoice
    from sqlalchemy import select
    p = str(tmp_path / "l.xlsx"); F.save_template(p, "local")
    _fill(p, "local", "LX-1", code, lc.old_code or lc.name, 10)
    res = II.import_local_invoices(p, True); assert res["new"] == 1, res["errors"]
    with db.session() as s:
        inv = s.scalar(select(Invoice).where(Invoice.number == "LX-1")); assert inv.vat > 0 and inv.channel == "local"
    import openpyxl
    q = str(tmp_path / "flat.xlsx"); wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["رقم الفاتورة", "كود العميل", "اسم العميل", "كود الصنف", "الكراتين"]); ws.append(["LX-2", "", lc.name, code, 5]); ws.append(["LX-2", "", lc.name, code, 7]); wb.save(q)
    res = II.import_local_invoices(q, True); assert res["new"] == 1, res["errors"]
    with db.session() as s: assert len(s.scalar(select(Invoice).where(Invoice.number == "LX-2")).lines) == 2
