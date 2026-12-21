# -*- coding: utf-8 -*-
"""خدمات شؤون العاملين (HR): استيراد التسكين، دليل الموظفين، الإحصائيات."""
from __future__ import annotations
import datetime as dt
from sqlalchemy import select, func, or_
from . import db
from .models import Employee

STATUSES = {"active": "على رأس العمل", "suspended_temp": "موقوف مؤقتًا", "suspended_final": "موقوف نهائي"}


def _d(v):
    """تحويل أي قيمة تاريخ من الإكسل إلى date."""
    if v is None or v == "":
        return None
    if isinstance(v, dt.datetime):
        return v.date()
    if isinstance(v, dt.date):
        return v
    s = str(v).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def _s(v):
    return "" if v is None else str(v).strip()


def _norm(s):
    """تطبيع نص العنوان: شيل التطويل (ـ) والمسافات عشان المطابقة تظبط."""
    return (s or "").replace("\u0640", "").replace(" ", "")


FACTORIES = ("فينيسيا 1", "فينيسيا 2", "فينيسيا 3", "فينسيا 1", "فينسيا 2", "فينسيا 3")


def _factory_of(text):
    """استخراج المصنع (فينيسيا 1/2/3) من اسم القسم لو مذكور."""
    t = (text or "").replace("فينسيا", "فينيسيا")
    for n in ("1", "2", "3"):
        if f"فينيسيا {n}" in t or f"فينيسيا{n}" in t:
            return f"فينيسيا {n}"
    return ""


def import_tasqeen(path: str, sheet: str = "التسكين 2026م", deleted_sheet: str = "المحذوفين"):
    """استيراد ملف التسكين: ماستر الموظفين + شيت المحذوفين (موقوف نهائي).
    يرجّع (مضاف, محدَّث)."""
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    added = updated = 0

    def rows(ws, header_row):
        hdr = None
        for i, r in enumerate(ws.iter_rows(values_only=True), start=1):
            if i < header_row:
                continue
            if i == header_row:
                hdr = [_s(c) for c in r]
                continue
            if not any(c not in (None, "") for c in r):
                continue
            yield dict(zip(hdr, r))

    def col(d, *names):
        for n in names:
            nn = _norm(n)
            for k, v in d.items():
                if k and _norm(k).startswith(nn):
                    return v
        return None

    with db.session() as s:
        # الشيت الأساسي: التسكين
        ws = wb[sheet]
        for d in rows(ws, header_row=1):
            code = _s(col(d, "الكود", "الكـــود"))
            name = _s(col(d, "الاسم", "الاســــم"))
            if not code or not name:
                continue
            emp = s.scalar(select(Employee).where(Employee.code == code))
            new = emp is None
            if new:
                emp = Employee(code=code, name=name)
                s.add(emp)
            emp.name = name
            dept = _s(col(d, "القسم"))
            emp.form_emp = dept
            emp.factory = _s(col(d, "المصنع")) or _factory_of(dept)
            emp.sub_form_emp = _s(col(d, "القسم الفرعي")) or dept
            emp.job = _s(col(d, "الوظيفه بالمصنع", "الوظيفه", "الوظيفة"))
            emp.hire_date = _d(col(d, "تاريــــخ التعيين  بالمصنع", "تاريخ التعيين"))
            emp.hire_date_old = _d(col(d, "تاريخ التعيين القديم"))
            emp.national_id = _s(col(d, "الرقم القومى", "الرقم القومي"))
            emp.insurance_no = _s(col(d, "الرقم التامينى", "الرقم التاميني"))
            emp.insurance_job = _s(col(d, "الوظيفة بالتأمينات", "الوظيفه بالتامينات"))
            emp.education = _s(col(d, "المؤهل"))
            emp.marital = _s(col(d, "الحالة الاجتماعية"))
            emp.address = _s(col(d, "العنــــوان", "العنوان"))
            emp.box_no = _s(col(d, "رقم البوكس"))
            emp.contract = _s(col(d, "عقد")) or "عقد"
            if emp.status != "suspended_final":
                emp.status = "active"
            added += new
            updated += (not new)

        # شيت المحذوفين: موقوف نهائي
        if deleted_sheet in wb.sheetnames:
            wsd = wb[deleted_sheet]
            for d in rows(wsd, header_row=1):
                code = _s(col(d, "الكود", "الكـــود"))
                name = _s(col(d, "الاسم", "الاســــم"))
                if not code or not name:
                    continue
                emp = s.scalar(select(Employee).where(Employee.code == code))
                new = emp is None
                if new:
                    emp = Employee(code=code, name=name)
                    s.add(emp)
                    added += 1
                emp.status = "suspended_final"
                emp.status_note = _s(col(d, "ملاحظات")) or "استقالة"
                if not emp.form_emp:
                    emp.form_emp = _s(col(d, "القسم"))
                    emp.job = _s(col(d, "الوظيفه بالمصنع", "الوظيفه"))
        s.commit()
    wb.close()
    return added, updated


def stats():
    with db.session() as s:
        total = s.scalar(select(func.count(Employee.id))) or 0
        active = s.scalar(select(func.count(Employee.id)).where(Employee.status == "active")) or 0
        temp = s.scalar(select(func.count(Employee.id)).where(Employee.status == "suspended_temp")) or 0
        final = s.scalar(select(func.count(Employee.id)).where(Employee.status == "suspended_final")) or 0
    return {"total": total, "active": active, "temp": temp, "final": final}


def factories():
    with db.session() as s:
        return [r[0] for r in s.execute(select(Employee.factory).distinct()).all() if r[0]]


def directory(status=None, factory=None, search=None, limit=400):
    with db.session() as s:
        q = select(Employee)
        if status and status != "all":
            q = q.where(Employee.status == status)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        if search:
            like = f"%{search.strip()}%"
            q = q.where(or_(Employee.name.like(like), Employee.code.like(like),
                            Employee.national_id.like(like), Employee.phone.like(like),
                            Employee.sub_form_emp.like(like)))
        q = q.order_by(Employee.code).limit(limit)
        return s.scalars(q).all()


def set_status(emp_id, status, note=""):
    with db.session() as s:
        emp = s.get(Employee, emp_id)
        if emp:
            emp.status = status
            if note:
                emp.status_note = note
            s.commit()
