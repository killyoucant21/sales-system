"""استيراد أي صيغة: xlsx / xls / ods / csv (فواصل وترميزات مختلفة) / html / ملف «xls» وهو HTML"""
import os, sys, zipfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from sales.table_reader import read_rows, to_number, norm

HEAD = ["كود الصنف", "اسم الصنف", "السعر"]
DATA = [["A1", "بورسلين أبيض", 250.5], ["B2", "سيراميك ة", 99]]


def _check(rows):
    assert len(rows) == 2
    assert rows[0]["كود الصنف"] == "A1" and to_number(rows[0]["السعر"]) == 250.5
    assert rows[1]["اسم الصنف"] == "سيراميك ة"
    assert rows[0]["كود الصنف "] == "A1" and "اسم الصنف" in rows[0] and rows[0].get("الاسم الغلط") is None


def test_xlsx_with_title_rows_and_instructions_sheet(tmp_path):
    import openpyxl
    wb = openpyxl.Workbook(); ins = wb.active; ins.title = "تعليمات"; ins.append(["اكتب في شيت البيانات", "x"])
    ws = wb.create_sheet("Sheet2"); ws.append(["تقرير الأصناف"]); ws.append([]); ws.append(HEAD)
    for r in DATA: ws.append(r)
    p = tmp_path / "a.xlsx"; wb.save(p); _check(read_rows(str(p), HEAD))


def test_csv_variants(tmp_path):
    for i, (enc, sep) in enumerate([("utf-8-sig", ","), ("cp1256", ";"), ("utf-16", "\t"), ("utf-8", "|")]):
        p = tmp_path / f"f{i}.csv"
        txt = "\n".join(sep.join(str(x) for x in r) for r in [HEAD] + DATA)
        p.write_bytes(txt.encode(enc)); _check(read_rows(str(p), HEAD))


def test_html_disguised_as_xls(tmp_path):
    rows = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in DATA)
    p = tmp_path / "export.xls"
    p.write_text(f"<html><body><table><tr>{''.join(f'<th>{h}</th>' for h in HEAD)}</tr>{rows}</table></body></html>", encoding="utf-8")
    _check(read_rows(str(p), HEAD))


def test_real_xls(tmp_path):
    import pytest
    xlwt = pytest.importorskip("xlwt")
    wb = xlwt.Workbook(); ws = wb.add_sheet("s")
    for r, row in enumerate([HEAD] + DATA):
        for c, v in enumerate(row): ws.write(r, c, v)
    p = tmp_path / "old.xls"; wb.save(str(p)); _check(read_rows(str(p), HEAD))


def test_ods(tmp_path):
    def cell(v):
        if isinstance(v, (int, float)): return f'<table:table-cell office:value-type="float" office:value="{v}"><text:p>{v}</text:p></table:table-cell>'
        return f'<table:table-cell office:value-type="string"><text:p>{v}</text:p></table:table-cell>'
    body = "".join("<table:table-row>" + "".join(cell(c) for c in r) + "</table:table-row>" for r in [HEAD] + DATA)
    xml = ('<?xml version="1.0" encoding="UTF-8"?><office:document-content xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
           'xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0" xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0">'
           f'<office:body><office:spreadsheet><table:table table:name="البيانات">{body}</table:table></office:spreadsheet></office:body></office:document-content>')
    p = tmp_path / "a.ods"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet"); z.writestr("content.xml", xml)
    _check(read_rows(str(p), HEAD))


def test_numbers_and_names():
    assert to_number("1,250.50") == 1250.5 and to_number("١٢٥٠٫٥") == 1250.5 and to_number("250 ج.م") == 250
    assert to_number("$ 6.5") == 6.5 and to_number("(100)") == -100 and to_number("12,5") == 12.5 and to_number("") == 0
    assert norm("السعة المترية") == norm("السعه المتريه") and norm("إسم  الصنف:") == norm("اسم الصنف")
