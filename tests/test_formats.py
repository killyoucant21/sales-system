import pytest

HEAD = ["كود الصنف", "اسم الصنف", "السعر"]
ROWS = [["F1", "بورسلين أبيض", 285.5], ["F2", "سيراميك رمادي", 120.0]]


@pytest.mark.parametrize("ext", [".xlsx", ".xls", ".csv", ".ar.csv", ".txt", ".ods", ".html", ".xml"])
def test_export_import_roundtrip(tmp_path, ext):
    from sales.ui.table_tools import write_any
    from sales.table_reader import read_rows, to_number
    p = str(tmp_path / ("t" + ext)); write_any(p, "الأصناف", HEAD, ROWS)
    rows = read_rows(p, HEAD)
    assert len(rows) == 2, ext
    assert rows[0]["كود الصنف"] == "F1" and rows[1]["اسم الصنف"] == "سيراميك رمادي"
    assert to_number(rows[0]["السعر"]) == 285.5


def test_erp_xls_that_is_xml(tmp_path):
    """ملف ERP بامتداد .xls وجواه XML Spreadsheet 2003"""
    from sales.ui.table_tools import write_any
    from sales.table_reader import read_rows
    p = str(tmp_path / "erp.xml"); write_any(p, "x", HEAD, ROWS)
    q = tmp_path / "erp.xls"; q.write_bytes(open(p, "rb").read())
    assert len(read_rows(str(q), HEAD)) == 2
