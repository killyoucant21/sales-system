"""اختبارات الإصدار 0.2: استيراد/تصدير Excel لكل الأقسام + جاهزية الجداول لـ SQL Server"""
import sys, os, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest, openpyxl
from sqlalchemy import select, func, create_mock_engine
from sales import db, dbconfig, services as sv
from sales.models import Base, Item, Customer, Invoice, Warehouse
from sales.ui import table_tools as tt


@pytest.fixture(autouse=True)
def fresh(tmp_path):
    db.init(f"sqlite:///{tmp_path/'t.db'}")


def _xlsx(path, head, rows):
    tt.write_xlsx(str(path), "s", head, rows); return str(path)


def test_items_customers_warehouses_import(tmp_path):
    r = sv.import_items(_xlsx(tmp_path / "i.xlsx", ["كود الصنف", "اسم الصنف", "السعر", "المقاس"],
                              [["P1", "بورسلين ٦٠×٦٠", 285, "60x60"], ["P2", "وزرة", 45, "8x60"]]))
    assert r["new"] == 2
    r = sv.import_customers(_xlsx(tmp_path / "c.xlsx", ["اسم العميل", "الرقم الضريبي", "نوع المستلم"],
                                  [["شركة النور", "204587312", "B"]]))
    assert r["new"] == 1
    assert sv.import_warehouses(_xlsx(tmp_path / "w.xlsx", ["المخزن"], [["مخزن العبور"], ["مخزن الإنتاج التام"]]))["new"] == 1


def test_invoice_import_and_export(tmp_path):
    test_items_customers_warehouses_import(tmp_path)
    rows = [["1", "2026-12-19", "", "204587312", "مخزن العبور", "آجل", "P1", 10, 120, 285, 0, ""],
            ["1", "2026-12-19", "", "204587312", "مخزن العبور", "آجل", "P2", 2, 60, "", 0, ""],
            ["2", "19/12/2026", "شركة النور", "", "", "نقدي", "P1", 1, 10, 300, 5, "ملاحظة"],
            ["3", "2026-12-19", "عميل مش موجود", "", "", "", "P1", 1, 1, 1, 0, ""],
            ["4", "2026-12-19", "شركة النور", "", "", "", "XX", 1, 1, 1, 0, ""]]
    r = sv.import_invoices(_xlsx(tmp_path / "inv.xlsx", sv.INVOICE_IMPORT_COLS, rows), "admin")
    assert r["created"] == 2 and len(r["errors"]) == 2
    with db.session() as s:
        invs = list(s.scalars(select(Invoice).order_by(Invoice.id)))
        assert all(i.status == "مسودة" for i in invs)
        a = invs[0]; assert len(a.lines) == 2 and a.lines[1].unit_price == 45      # السعر الفاضي ياخد سعر الصنف
        assert a.subtotal == 120 * 285 + 60 * 45 and a.warehouse.name == "مخزن العبور"
        b = invs[1]; assert b.date == dt.date(2026, 12, 19) and b.discount == 150 and b.payment == "نقدي"
        ids = [i.id for i in invs]
    heads, lines = sv.invoices_export_data(ids)
    assert len(heads) == 2 and len(lines) == 3
    out = tmp_path / "out.xlsx"
    tt.write_xlsx(str(out), "", None, None, sheets=[("الفواتير", sv.INVOICE_HEAD, heads), ("البنود", sv.LINE_HEAD, lines)])
    wb = openpyxl.load_workbook(out); assert wb.sheetnames == ["الفواتير", "البنود"] and wb["البنود"].max_row == 4
    assert wb["الفواتير"].sheet_view.rightToLeft


def test_mssql_ddl_uses_nvarchar():
    out = []
    eng = create_mock_engine("mssql+pyodbc://", lambda sql, *a, **k: out.append(str(sql.compile(dialect=eng.dialect))))
    Base.metadata.create_all(eng, checkfirst=False)
    ddl = "\n".join(out)
    assert "NVARCHAR(200)" in ddl and "NVARCHAR(max)" in ddl and " VARCHAR(" not in ddl.replace("NVARCHAR(", "")


def test_connection_string(monkeypatch):
    monkeypatch.setattr(dbconfig, "pick_driver", lambda: "ODBC Driver 18 for SQL Server")
    c = dict(dbconfig.DEFAULT, backend="mssql", server=r"SRV\SQLEXPRESS", database="SalesDB", auth="sql", username="sales_app",
             password_enc=dbconfig.protect("p}w;d"), encrypt="trust")
    s = dbconfig.odbc_string(c)
    assert "SERVER=SRV\\SQLEXPRESS" in s and "UID=sales_app" in s and "PWD={p}}w;d}" in s and "TrustServerCertificate=yes" in s
    c.update(auth="windows"); s = dbconfig.odbc_string(c)
    assert "Trusted_Connection=yes" in s and "PWD" not in s
    assert dbconfig.url(c, "x.db").startswith("mssql+pyodbc:///?odbc_connect=")
    assert dbconfig.url(dict(c, backend="sqlite"), "x.db") == "sqlite:///x.db"
    assert "18456" not in dbconfig.explain(Exception("boom")) and "الباسورد" in dbconfig.explain(Exception("Login failed (18456)"))
