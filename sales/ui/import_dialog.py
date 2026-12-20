"""استيراد Excel المحمي (نفس الخطوات في كل صفحة):
صلاحية ← اختيار الملف ← باسورد المستخدم + باسورد الاستيراد ← معاينة وتأكيد ← حفظ ← تسجيل في السجل بالجهاز."""
import os, datetime as dt
from ..table_reader import FILE_FILTER
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QLineEdit, QLabel, QHBoxLayout, QFileDialog, QListWidget)
from .. import import_guard as ig
from . import theme


class PasswordsDialog(QDialog):
    def __init__(self, parent, user, page, file_name):
        super().__init__(parent); self.setWindowTitle("تأكيد الاستيراد — باسوردين"); self.setMinimumWidth(460)
        v = QVBoxLayout(self)
        t = QLabel(f"استيراد ملف في «{page}»"); t.setStyleSheet("font-size:13pt;font-weight:bold"); v.addWidget(t)
        v.addWidget(theme.hint(f"الملف: {os.path.basename(file_name)}\nالعملية هتتسجل باسمك ومن الجهاز ده ({ig.device_info()['computer']})."))
        f = QFormLayout(); v.addLayout(f)
        self.upw = QLineEdit(); self.upw.setEchoMode(QLineEdit.Password); self.upw.setPlaceholderText(f"باسورد {user.username}")
        self.ipw = QLineEdit(); self.ipw.setEchoMode(QLineEdit.Password); self.ipw.setPlaceholderText("الباسورد اللي إداهولك مدير النظام")
        f.addRow("باسورد المستخدم", self.upw); f.addRow("باسورد الاستيراد", self.ipw)
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("إلغاء", "", self.reject))
        ok = theme.btn("متابعة", "primary", self.accept); ok.setDefault(True); h.addWidget(ok); v.addLayout(h)


class PreviewDialog(QDialog):
    def __init__(self, parent, page, res):
        super().__init__(parent); self.setWindowTitle("معاينة قبل الحفظ"); self.resize(620, 480)
        v = QVBoxLayout(self)
        t = QLabel(f"«{page}»: هيتضاف {res.get('new', 0):,} جديد — وهيتحدّث {res.get('updated', 0):,}")
        t.setStyleSheet("font-size:12.5pt;font-weight:bold"); v.addWidget(t)
        errs = res.get("errors") or []
        if errs:
            e = QLabel(f"⚠ فيه {len(errs)} سطر مش هيتاخد:"); e.setStyleSheet(f"color:{theme.RED};font-weight:bold"); v.addWidget(e)
        lst = QListWidget(); v.addWidget(lst, 1)
        for x in errs[:300]: lst.addItem("✗ " + x)
        for kind, *rest in (res.get("preview") or [])[:500]: lst.addItem(f"{'＋' if kind == 'جديد' else '✎'} {kind}: " + " — ".join(str(r) for r in rest if r))
        h = QHBoxLayout(); h.addStretch(); h.addWidget(theme.btn("إلغاء", "", self.reject))
        ok = theme.btn("حفظ الاستيراد", "primary", self.accept); h.addWidget(ok); v.addLayout(h)
        if not (res.get("new") or res.get("updated")): ok.setEnabled(False)


def run(parent, user, page, importer):
    """importer(path, apply: bool) -> dict(new, updated, errors, preview)"""
    ok, why = ig.can_import(user)
    if not ok: theme.warn(parent, why, "الاستيراد مقفول"); return None
    p, _ = QFileDialog.getOpenFileName(parent, f"استيراد Excel — {page}", "", FILE_FILTER)
    if not p: return None
    d = PasswordsDialog(parent, user, page, p)
    if not d.exec(): return None
    ok, why = ig.verify(user, d.upw.text(), d.ipw.text(), page)
    if not ok: theme.warn(parent, why, "باسورد غلط"); return None
    src = p; p = open_file(parent, p)
    if not p: ig.log(user.username, page, src, result="إلغاء", note="ملف متقفل بباسورد ومتفتحش"); return None
    try:
        return _run(parent, user, page, importer, p)
    finally:
        if p != src:
            try: os.remove(p)                  # النسخة المفكوكة المؤقتة
            except OSError: pass


def open_file(parent, p):
    """لو الملف متقفل بباسورد فتح: بيسأل عن الباسورد (3 محاولات) ويرجّع نسخة مفكوكة مؤقتة — الباسورد مش بيتحفظ"""
    from PySide6.QtWidgets import QInputDialog, QLineEdit
    from .. import table_reader as tr
    if not tr.is_encrypted(p): return p
    try: return tr.decrypt_to_temp(p, "VelvetSweatshop")
    except ValueError: pass
    for k in range(3):
        pw, ok = QInputDialog.getText(parent, "ملف متقفل بباسورد", ("الباسورد غلط — جرّب تاني.\n" if k else "") +
                                      f"الملف «{os.path.basename(p)}» متقفل بباسورد.\nاكتب باسورد الملف (مش بيتحفظ):", QLineEdit.Password)
        if not ok: return None
        try: return tr.decrypt_to_temp(p, pw)
        except ValueError: continue
    theme.warn(parent, "باسورد الملف غلط 3 مرات."); return None


def _run(parent, user, page, importer, p):
    try:
        pre = importer(p, False)
    except Exception as e:
        ig.log(user.username, page, p, result="خطأ", note=str(e)); theme.warn(parent, f"الملف فيه مشكلة ومقدرتش أقراه:\n{e}"); return None
    if not PreviewDialog(parent, page, pre).exec():
        ig.log(user.username, page, p, result="إلغاء", note="اتلغى بعد المعاينة"); return None
    try:
        res = importer(p, True)
    except Exception as e:
        ig.log(user.username, page, p, result="خطأ", note=str(e)); theme.warn(parent, f"حصل خطأ أثناء الحفظ ومفيش حاجة اتغيرت:\n{e}"); return None
    ig.log(user.username, page, p, res.get("new", 0), res.get("updated", 0), "تم", f"{len(res.get('errors') or [])} سطر اتجاهل")
    theme.info(parent, f"تم الاستيراد ✓\nجديد: {res.get('new', 0):,}   —   اتحدّث: {res.get('updated', 0):,}", "تم")
    return res


def save_template(parent, title, head, example_rows, notes=(), choices=None):
    """نموذج إكسل فاضي للتحميل: صف مثال + شيت تعليمات + قوائم اختيار (choices: {اسم العمود: [القيم]})"""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.worksheet.datavalidation import DataValidation
    p, _ = QFileDialog.getSaveFileName(parent, "تحميل نموذج الاستيراد", f"نموذج استيراد - {title}.xlsx", "Excel (*.xlsx)")
    if not p: return
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "البيانات"[:31]; ws.sheet_view.rightToLeft = True
    ws.append(head)
    for c in ws[1]: c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="0F766E"); c.alignment = Alignment(horizontal="center")
    # شيت «البيانات» فاضي (العناوين بس) — المثال في شيت لوحده عشان محدش يرفعه بالغلط
    for i in range(1, len(head) + 1): ws.column_dimensions[openpyxl.utils.get_column_letter(i)].width = 22
    ws.freeze_panes = "A2"
    if example_rows:
        exs = wb.create_sheet("مثال"); exs.sheet_view.rightToLeft = True; exs.append(head)
        for c in exs[1]: c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="64748B"); c.alignment = Alignment(horizontal="center")
        for r in example_rows:
            exs.append(list(r))
            for c in exs[exs.max_row]: c.fill = PatternFill("solid", fgColor="FFF7D6")
        for i in range(1, len(head) + 1): exs.column_dimensions[openpyxl.utils.get_column_letter(i)].width = 22
    if choices:
        ls = wb.create_sheet("قوائم"); col = 1
        for name, vals in choices.items():
            if name not in head: continue
            ls.cell(1, col, name)
            for j, v in enumerate(vals, 2): ls.cell(j, col, v)
            L = openpyxl.utils.get_column_letter(col); T = openpyxl.utils.get_column_letter(head.index(name) + 1)
            dv = DataValidation(type="list", formula1=f"='قوائم'!${L}$2:${L}${len(vals) + 1}", allow_blank=True); ws.add_data_validation(dv)
            dv.add(f"{T}2:{T}5000"); col += 1
        ls.sheet_state = "hidden"
    ins = wb.create_sheet("تعليمات"); ins.sheet_view.rightToLeft = True; ins.column_dimensions["A"].width = 110
    lines = [f"نموذج استيراد: {title}", "",
             "• اكتب البيانات في شيت «البيانات» من غير ما تغيّر أسماء الأعمدة.",
             "• شيت «البيانات» فاضي جاهز تبني عليه — وشيت «مثال» فيه سطر يوضّح شكل البيانات (مش بيترفع).",
             "• تقدر كمان ترفع أي ملف تاني بنفس أسماء الأعمدة: xlsx / xls / xlsb / ods / csv (أي فاصل وأي ترميز) / html.",
             "• الأرقام تتكتب عادي: 1,250.50 أو ١٢٥٠٫٥ أو «250 ج.م» — البرنامج بيفهمها.",
             "• الاستيراد محتاج صلاحية + باسورد المستخدم + باسورد الاستيراد، وبيتسجل باسمك ومن جهازك.",
             "• قبل الحفظ البرنامج هيوريك معاينة: كام جديد وكام هيتحدّث والسطور اللي فيها غلط."] + [f"• {n}" for n in notes]
    for i, l in enumerate(lines, 1):
        ins.cell(i, 1, l)
        if i == 1: ins.cell(i, 1).font = Font(bold=True, size=14, color="0F766E")
    try: wb.save(p)
    except PermissionError: theme.warn(parent, "الملف مفتوح في Excel — اقفله وجرّب تاني"); return
    theme.info(parent, f"اتحفظ النموذج:\n{p}", "تم")
