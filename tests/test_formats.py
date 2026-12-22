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


def _encrypt(src, dst, pw):
    from msoffcrypto.format.ooxml import OOXMLFile
    with open(src, "rb") as f, open(dst, "wb") as o:
        OOXMLFile(f).encrypt(pw, o)


def test_password_protected_xlsx(tmp_path):
    from sales.ui.table_tools import write_any
    from sales import table_reader as tr
    p = str(tmp_path / "plain.xlsx"); write_any(p, "x", HEAD, ROWS)
    q = str(tmp_path / "locked.xlsx"); _encrypt(p, q, "Ab123")
    assert tr.is_encrypted(q) and not tr.is_encrypted(p)
    with pytest.raises(tr.EncryptedFile): tr.read_rows(q, HEAD)
    with pytest.raises(ValueError): tr.decrypt_to_temp(q, "wrong")
    t = tr.decrypt_to_temp(q, "Ab123")
    assert len(tr.read_rows(t, HEAD)) == 2


def test_pdf_table(tmp_path):
    """PDF فيه جدول (زي اللي بيطلع من أي سيستم) — بنعمله من HTML بـ Qt"""
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from PySide6.QtGui import QTextDocument, QPdfWriter, QPageSize
    from sales.ui.table_tools import table_html
    from sales.table_reader import read_rows, to_number
    p = str(tmp_path / "t.pdf")
    w = QPdfWriter(p); w.setPageSize(QPageSize(QPageSize.A4)); w.setResolution(96)
    d = QTextDocument(); d.setHtml(table_html("الأصناف", HEAD, ROWS).replace("<table", "<table border='1'", 1)); d.print_(w)
    try:
        rows = read_rows(p, HEAD)
    except ValueError as e:
        # على بعض بيئات ويندوز بتاعة CI الـ Qt بيطلّع PDF من غير طبقة نص (صورة)،
        # فقراية الجدول مش ممكنة — نتخطّى الاختبار بدل ما نفشله (القراية نفسها بتتختبر على باقي البيئات).
        import pytest
        if "صورة" in str(e) or "نص" in str(e):
            pytest.skip(f"Qt لم ينتج PDF نصّي على هذه البيئة: {e}")
        raise
    assert len(rows) >= 2, rows
    codes = {str(r.get("كود الصنف")).strip() for r in rows}
    assert {"F1", "F2"} <= codes
    r1 = next(r for r in rows if str(r.get("كود الصنف")).strip() == "F1")
    assert to_number(r1["السعر"]) == 285.5 and "بورسلين" in str(r1["اسم الصنف"])
