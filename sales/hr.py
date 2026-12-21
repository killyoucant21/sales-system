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


# ====== المؤثرات (الدورة الشهرية 21 → 20) ======
import calendar as _cal
from .models import EmployeeEffect, EmployeeBalance

# أنواع المؤثرات (من نظام الشركة) + علامتها في الحساب
EFFECTS = ["حضور", "غياب", "راحة", "يوم سنوي", "نصف يوم سنوي", "عارضة", "مرضى", "إصابة",
           "بدون أجر", "نصف يوم بدون أجر", "يوم مجموعة الأجر", "عيادة", "بدل راحة",
           "بدل إصابي", "مأمورية", "غير مكلف", "لا تغيير"]

# اللي بيخصم من الرصيد السنوي / العارض
ANNUAL_EFFECTS = {"يوم سنوي": 1.0, "نصف يوم سنوي": 0.5}
CASUAL_EFFECTS = {"عارضة": 1.0}


def cycle_bounds(year, month):
    """حدود الدورة الشهرية: من 21 الشهر السابق لـ 20 الشهر ده.
    دورة «شهر/سنة» = (21 من الشهر السابق) → (20 من الشهر)."""
    import datetime as _dt
    end = _dt.date(year, month, 20)
    pm = month - 1 or 12
    py = year if month > 1 else year - 1
    start = _dt.date(py, pm, 21)
    return start, end


def cycle_label(year, month):
    AR = ["", "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]
    pm = month - 1 or 12
    return f"{AR[month]} {year} (21 {AR[pm]} – 20 {AR[month]})"


def _balance(s, emp_id):
    b = s.scalar(select(EmployeeBalance).where(EmployeeBalance.employee_id == emp_id))
    if not b:
        b = EmployeeBalance(employee_id=emp_id, annual_total=0, casual_total=0, year=dt.date.today().year)
        s.add(b); s.flush()
    return b


def effects_summary(emp_id):
    """ملخص الموظف: الرصيد، المخصوم، المتبقي، إجمالي التأخيرات (من كل السجل)."""
    with db.session() as s:
        b = _balance(s, emp_id)
        logs = s.scalars(select(EmployeeEffect).where(EmployeeEffect.employee_id == emp_id)).all()
        annual_used = sum(ANNUAL_EFFECTS.get(l.effect, 0) for l in logs)
        casual_used = sum(CASUAL_EFFECTS.get(l.effect, 0) for l in logs)
        late = sum(l.late_minutes for l in logs)
        return {"annual_total": b.annual_total, "casual_total": b.casual_total,
                "annual_used": annual_used, "casual_used": casual_used,
                "annual_left": b.annual_total - annual_used, "casual_left": b.casual_total - casual_used,
                "late_total": late}


def cycle_rows(emp_id, year, month):
    """صفوف الدورة الشهرية: يوم بيوم مع المؤثر المسجّل (أو «حضور» افتراضي)."""
    start, end = cycle_bounds(year, month)
    with db.session() as s:
        logs = {l.date: l for l in s.scalars(
            select(EmployeeEffect).where(EmployeeEffect.employee_id == emp_id,
                                         EmployeeEffect.date >= start, EmployeeEffect.date <= end)).all()}
    rows = []
    d = start
    while d <= end:
        l = logs.get(d)
        rows.append({"date": d, "effect": l.effect if l else "", "shift": l.shift if l else "",
                     "late": l.late_minutes if l else 0, "id": l.id if l else None})
        d += dt.timedelta(days=1)
    return rows


def set_effect(emp_id, date, effect, shift="", late=0, user=""):
    with db.session() as s:
        l = s.scalar(select(EmployeeEffect).where(EmployeeEffect.employee_id == emp_id, EmployeeEffect.date == date))
        if effect in ("", "لا تغيير"):
            if l: s.delete(l)
        else:
            if not l:
                l = EmployeeEffect(employee_id=emp_id, date=date); s.add(l)
            l.effect = effect; l.shift = shift; l.late_minutes = int(late or 0); l.created_by = user
        s.commit()


def add_balance(emp_id, annual=0, casual=0):
    with db.session() as s:
        b = _balance(s, emp_id)
        b.annual_total += float(annual or 0)
        b.casual_total += float(casual or 0)
        s.commit()


def set_balance(emp_id, annual=None, casual=None):
    with db.session() as s:
        b = _balance(s, emp_id)
        if annual is not None: b.annual_total = float(annual)
        if casual is not None: b.casual_total = float(casual)
        s.commit()


def find_employees(q, limit=30):
    """بحث سريع للموظف بالكود أو الاسم (للـ مؤثرات)."""
    with db.session() as s:
        like = f"%{q.strip()}%"
        return [(e.id, e.code, e.name, e.form_emp, e.sub_form_emp)
                for e in s.scalars(select(Employee).where(
                    or_(Employee.name.like(like), Employee.code.like(like))).order_by(Employee.code).limit(limit)).all()]


# ====== المرتب والاستحقاقات (سرّي — الاستحقاقات فقط) ======
import random as _rnd
from .models import (EmployeeSalary, SalaryEditLog, SalaryEditPermit, CardSwipe, Station,
                     ITCustody, ClinicVisit, PostalLetter)


def get_salary(emp_id):
    with db.session() as s:
        sal = s.scalar(select(EmployeeSalary).where(EmployeeSalary.employee_id == emp_id))
        if not sal:
            return None
        return {"shamel": sal.shamel, "adaa": sal.adaa, "arbah": sal.arbah, "tamayoz": sal.tamayoz,
                "shahri": sal.shahri, "total": sal.total, "locked": sal.locked,
                "tamayoz1": sal.tamayoz1, "tamayoz2": sal.tamayoz2, "tamayoz3": sal.tamayoz3, "tamayoz20": sal.tamayoz20}


def save_salary(emp_id, vals, user="", is_admin=False, first_time=False):
    """حفظ/تعديل المرتب. أول حفظ حر. بعد كده أي تعديل:
    - لازم أدمن أو تصريح معتمد.
    - بيتسجّل في SalaryEditLog (تنبيه للمدير).
    يرجّع (تم؟, رسالة)."""
    with db.session() as s:
        emp = s.get(Employee, emp_id)
        if not emp:
            return False, "الموظف غير موجود"
        sal = s.scalar(select(EmployeeSalary).where(EmployeeSalary.employee_id == emp_id))
        new = sal is None
        if new:
            sal = EmployeeSalary(employee_id=emp_id, created_by=user); s.add(sal); first_time = True
        # صلاحية التعديل (مش أول مرة)
        if not first_time and sal.locked and not is_admin:
            permit = s.scalar(select(SalaryEditPermit).where(
                SalaryEditPermit.employee_id == emp_id, SalaryEditPermit.status == "approved"))
            if not permit:
                return False, "المرتب متقفل — محتاج تصريح من المدير (قسم الاستحقاقات)."
            permit.status = "used"
        # سجّل التغييرات للتنبيه
        FIELDS = ["shamel", "adaa", "arbah", "tamayoz", "shahri", "tamayoz1", "tamayoz2", "tamayoz3", "tamayoz20"]
        for f in FIELDS:
            if f in vals:
                old = getattr(sal, f) or 0
                nv = float(vals[f] or 0)
                if abs(old - nv) > 0.001 and not first_time:
                    s.add(SalaryEditLog(employee_id=emp_id, emp_code=emp.code, emp_name=emp.name,
                                        field=f, old_value=old, new_value=nv, by_user=user))
                setattr(sal, f, nv)
        sal.locked = True
        s.commit()
        return True, "اتسجّل المرتب" if first_time else "اتعدّل المرتب (اتبعت تنبيه للمدير)"


def salary_alerts(unseen_only=True):
    with db.session() as s:
        q = select(SalaryEditLog).order_by(SalaryEditLog.created_at.desc())
        if unseen_only:
            q = q.where(SalaryEditLog.seen == False)
        return [{"id": l.id, "code": l.emp_code, "name": l.emp_name, "field": l.field,
                 "old": l.old_value, "new": l.new_value, "by": l.by_user, "at": l.created_at}
                for l in s.scalars(q.limit(200)).all()]


def mark_alerts_seen():
    with db.session() as s:
        for l in s.scalars(select(SalaryEditLog).where(SalaryEditLog.seen == False)).all():
            l.seen = True
        s.commit()


def request_salary_permit(emp_id, user, reason=""):
    with db.session() as s:
        emp = s.get(Employee, emp_id)
        s.add(SalaryEditPermit(employee_id=emp_id, emp_code=emp.code if emp else "", requested_by=user, reason=reason))
        s.commit()


def approve_salary_permit(permit_id, admin):
    with db.session() as s:
        p = s.get(SalaryEditPermit, permit_id)
        if p:
            p.status = "approved"; p.approved_by = admin; p.approved_at = dt.datetime.now()
            s.commit()


def salary_permits(status="pending"):
    with db.session() as s:
        q = select(SalaryEditPermit, Employee).join(Employee, Employee.id == SalaryEditPermit.employee_id)
        if status:
            q = q.where(SalaryEditPermit.status == status)
        return [{"id": p.id, "code": p.emp_code, "name": e.name, "by": p.requested_by,
                 "reason": p.reason, "status": p.status, "at": p.created_at}
                for p, e in s.execute(q.order_by(SalaryEditPermit.created_at.desc())).all()]


def entitlements(search=None, factory=None, limit=500):
    """قائمة الاستحقاقات (المرتبات) — سرّية. الإجمالي = شامل+أداء+أرباح+تميز."""
    with db.session() as s:
        q = select(Employee, EmployeeSalary).join(EmployeeSalary, EmployeeSalary.employee_id == Employee.id)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        if search:
            like = f"%{search.strip()}%"
            q = q.where(or_(Employee.name.like(like), Employee.code.like(like)))
        rows = []
        for e, sal in s.execute(q.order_by(Employee.code).limit(limit)).all():
            rows.append({"id": e.id, "code": e.code, "name": e.name, "dept": e.form_emp, "sub": e.sub_form_emp,
                         "shamel": sal.shamel, "adaa": sal.adaa, "arbah": sal.arbah, "tamayoz": sal.tamayoz,
                         "shahri": sal.shahri, "total": sal.total})
        return rows


# ====== كروت الموظفين ======
def gen_card_code():
    return f"{_rnd.randint(0, 9999999999):010d}"


def set_card(emp_id, card_code, user=""):
    with db.session() as s:
        emp = s.get(Employee, emp_id)
        if not emp:
            return False, "الموظف غير موجود"
        clash = s.scalar(select(Employee).where(Employee.card_code == card_code, Employee.id != emp_id))
        if card_code and clash:
            return False, f"كود الكارت ده متسجّل للموظف {clash.name} ({clash.code})"
        emp.card_code = card_code
        s.commit()
        return True, "اتحفظ كود الكارت"


def employee_by_card(card_code):
    with db.session() as s:
        e = s.scalar(select(Employee).where(Employee.card_code == card_code))
        if not e:
            return None
        return {"id": e.id, "code": e.code, "name": e.name, "dept": e.form_emp, "sub": e.sub_form_emp,
                "factory": e.factory, "card_code": e.card_code, "shift": e.shift}


# ====== محطات الحضور + ضرب الكارت ======
def stations():
    with db.session() as s:
        return [{"id": st.id, "code": st.code, "name": st.name, "factory": st.factory, "active": st.active}
                for st in s.scalars(select(Station).order_by(Station.code)).all()]


def save_station(code, name, factory="", sid=None):
    with db.session() as s:
        st = s.get(Station, sid) if sid else s.scalar(select(Station).where(Station.code == code))
        if not st:
            st = Station(code=code, name=name, factory=factory); s.add(st)
        else:
            st.code = code; st.name = name; st.factory = factory
        s.commit()


def swipe_card(card_code, station="", kind="حضور"):
    """ضربة كارت: تربط بالموظف وتسجّل الحركة. يرجّع بيانات الموظف أو None."""
    emp = employee_by_card(card_code)
    with db.session() as s:
        sw = CardSwipe(card_code=card_code, station=station, kind=kind,
                       employee_id=emp["id"] if emp else None, shift=emp["shift"] if emp else "")
        s.add(sw)
        # سجّل حضور في المؤثرات لو عرفنا الموظف
        if emp and kind == "حضور":
            today = dt.date.today()
            ex = s.scalar(select(EmployeeEffect).where(
                EmployeeEffect.employee_id == emp["id"], EmployeeEffect.date == today))
            if not ex:
                s.add(EmployeeEffect(employee_id=emp["id"], date=today, effect="حضور",
                                     shift=emp["shift"], log_in=dt.datetime.now().strftime("%H:%M")))
        s.commit()
    return emp


def recent_swipes(limit=50, station=None):
    with db.session() as s:
        q = select(CardSwipe, Employee).outerjoin(Employee, Employee.id == CardSwipe.employee_id)
        if station:
            q = q.where(CardSwipe.station == station)
        rows = []
        for sw, e in s.execute(q.order_by(CardSwipe.swipe_at.desc()).limit(limit)).all():
            rows.append({"card": sw.card_code, "name": e.name if e else "— غير معروف —",
                         "code": e.code if e else "", "station": sw.station, "kind": sw.kind, "at": sw.swipe_at})
        return rows


# ====== الورديات ======
SHIFTS = {
    "الوردية الأولى": ("07:00", "15:00", 0),      # صباحية
    "الوردية الثانية": ("15:00", "22:00", 0),     # مسائية
    "الوردية الثالثة": ("22:30", "07:30", 1),     # ليلية — ساعة واحدة تتحسب للعامل
}
NIGHT_HOURS_PER_SHIFT = 1.0   # ساعة واحدة لكل ليلة تالتة (مش ساعتين)


def assign_shift(emp_id, shift):
    with db.session() as s:
        emp = s.get(Employee, emp_id)
        if emp:
            emp.shift = shift; s.commit()


def shifts_list(factory=None, shift=None, search=None, limit=500):
    with db.session() as s:
        q = select(Employee)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        if shift and shift != "all":
            q = q.where(Employee.shift == shift)
        if search:
            like = f"%{search.strip()}%"
            q = q.where(or_(Employee.name.like(like), Employee.code.like(like)))
        return [{"id": e.id, "code": e.code, "name": e.name, "factory": e.factory,
                 "dept": e.form_emp, "sub": e.sub_form_emp, "shift": e.shift}
                for e in s.scalars(q.order_by(Employee.code).limit(limit)).all()]


def third_shift_report(year, month):
    """تقرير الوردية الثالثة (الليلية): ساعة واحدة لكل ليلة. يرجّع إجمالي الساعات لكل موظف خلال الدورة."""
    start, end = cycle_bounds(year, month)
    with db.session() as s:
        logs = s.scalars(select(EmployeeEffect).where(
            EmployeeEffect.shift == "الوردية الثالثة",
            EmployeeEffect.effect == "حضور",
            EmployeeEffect.date >= start, EmployeeEffect.date <= end)).all()
        by_emp = {}
        for l in logs:
            by_emp.setdefault(l.employee_id, 0)
            by_emp[l.employee_id] += 1
        rows = []
        for eid, nights in by_emp.items():
            e = s.get(Employee, eid)
            if e:
                rows.append({"code": e.code, "name": e.name, "factory": e.factory,
                             "nights": nights, "hours": nights * NIGHT_HOURS_PER_SHIFT})
        rows.sort(key=lambda r: -r["hours"])
        total_hours = sum(r["hours"] for r in rows)
        return {"rows": rows, "total_nights": sum(r["nights"] for r in rows),
                "total_hours": total_hours, "employees": len(rows),
                "avg": round(sum(r["nights"] for r in rows) / len(rows), 1) if rows else 0}


# ====== التأخيرات ======
def delays(year=None, month=None, factory=None, search=None):
    with db.session() as s:
        q = select(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id).where(
            EmployeeEffect.late_minutes > 0)
        if year and month:
            start, end = cycle_bounds(year, month)
            q = q.where(EmployeeEffect.date >= start, EmployeeEffect.date <= end)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        if search:
            like = f"%{search.strip()}%"
            q = q.where(or_(Employee.name.like(like), Employee.code.like(like)))
        rows = []
        for l, e in s.execute(q.order_by(EmployeeEffect.date.desc()).limit(500)).all():
            rows.append({"code": e.code, "name": e.name, "dept": e.form_emp, "date": l.date,
                         "shift": l.shift, "late": l.late_minutes, "log_in": l.log_in})
        return rows


def set_delay(emp_id, date, minutes, user=""):
    with db.session() as s:
        l = s.scalar(select(EmployeeEffect).where(EmployeeEffect.employee_id == emp_id, EmployeeEffect.date == date))
        if not l:
            l = EmployeeEffect(employee_id=emp_id, date=date, effect="حضور"); s.add(l)
        l.late_minutes = int(minutes or 0); l.created_by = user
        s.commit()


# ====== إحصائيات المؤثرات ======
def effects_stats(year, month, factory=None):
    start, end = cycle_bounds(year, month)
    with db.session() as s:
        q = select(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id).where(
            EmployeeEffect.date >= start, EmployeeEffect.date <= end)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        counts = {e: 0 for e in EFFECTS}
        late_total = late_emps = 0
        emps = set()
        for l, e in s.execute(q).all():
            counts[l.effect] = counts.get(l.effect, 0) + 1
            emps.add(l.employee_id)
            if l.late_minutes > 0:
                late_total += l.late_minutes; late_emps += 1
        return {"counts": counts, "employees": len(emps), "late_total": late_total,
                "late_emps": late_emps, "total_moves": sum(counts.values())}


# ====== عهد تكنولوجيا المعلومات ======
def it_custody_list(status=None):
    with db.session() as s:
        q = select(ITCustody, Employee).join(Employee, Employee.id == ITCustody.employee_id)
        if status:
            q = q.where(ITCustody.status == status)
        return [{"id": c.id, "code": e.code, "name": e.name, "item": c.item, "serial": c.serial,
                 "qty": c.qty, "given": c.given_at, "returned": c.returned_at, "status": c.status, "note": c.note}
                for c, e in s.execute(q.order_by(ITCustody.given_at.desc())).all()]


def save_custody(emp_id, item, serial="", qty=1, note="", cid=None):
    with db.session() as s:
        c = s.get(ITCustody, cid) if cid else None
        if not c:
            c = ITCustody(employee_id=emp_id); s.add(c)
        c.item = item; c.serial = serial; c.qty = qty; c.note = note
        s.commit()


def return_custody(cid):
    with db.session() as s:
        c = s.get(ITCustody, cid)
        if c:
            c.status = "مرتجعة"; c.returned_at = dt.date.today(); s.commit()


# ====== العيادة ======
def clinic_list(search=None, limit=300):
    with db.session() as s:
        q = select(ClinicVisit, Employee).join(Employee, Employee.id == ClinicVisit.employee_id)
        if search:
            like = f"%{search.strip()}%"
            q = q.where(or_(Employee.name.like(like), Employee.code.like(like)))
        return [{"id": v.id, "code": e.code, "name": e.name, "date": v.date, "complaint": v.complaint,
                 "diagnosis": v.diagnosis, "treatment": v.treatment, "rest": v.rest_days}
                for v, e in s.execute(q.order_by(ClinicVisit.date.desc()).limit(limit)).all()]


def save_clinic(emp_id, complaint, diagnosis="", treatment="", rest_days=0, date=None, user=""):
    with db.session() as s:
        s.add(ClinicVisit(employee_id=emp_id, date=date or dt.date.today(), complaint=complaint,
                          diagnosis=diagnosis, treatment=treatment, rest_days=int(rest_days or 0), by_user=user))
        s.commit()


def employee_brief(emp_id):
    with db.session() as s:
        e = s.get(Employee, emp_id)
        if not e:
            return None
        return {"id": e.id, "code": e.code, "name": e.name, "dept": e.form_emp,
                "sub": e.sub_form_emp, "factory": e.factory, "job": e.job, "shift": e.shift}


# ====== حفظ/تعديل موظف ======
GOVERNORATES = ["القاهرة", "الجيزة", "القليوبية", "الإسكندرية", "الشرقية", "المنوفية", "الغربية",
                "الدقهلية", "البحيرة", "كفر الشيخ", "دمياط", "بورسعيد", "الإسماعيلية", "السويس",
                "الفيوم", "بني سويف", "المنيا", "أسيوط", "سوهاج", "قنا", "الأقصر", "أسوان",
                "مطروح", "شمال سيناء", "جنوب سيناء", "البحر الأحمر", "الوادي الجديد", "دمنهور"]
MARITAL = ["أعزب", "متزوج", "مطلق", "أرمل"]


def get_employee(emp_id):
    with db.session() as s:
        e = s.get(Employee, emp_id)
        if not e:
            return None
        return {c: getattr(e, c) for c in ("id", "code", "name", "factory", "form_emp", "sub_form_emp", "job",
                "hire_date", "hire_date_old", "national_id", "insurance_no", "insurance_job", "education",
                "marital", "address", "box_no", "phone", "card_code", "contract", "shift", "status", "status_note", "photo")}


def save_employee(data, emp_id=None):
    """حفظ موظف جديد أو تعديل. يرجّع id."""
    with db.session() as s:
        if emp_id:
            e = s.get(Employee, emp_id)
        else:
            code = _s(data.get("code"))
            if not code:
                raise ValueError("لازم كود الموظف")
            if s.scalar(select(Employee).where(Employee.code == code)):
                raise ValueError(f"الكود {code} متسجّل قبل كده")
            e = Employee(code=code); s.add(e)
        for k in ("name", "factory", "form_emp", "sub_form_emp", "job", "national_id", "insurance_no",
                  "insurance_job", "education", "marital", "address", "box_no", "phone", "contract", "shift", "photo"):
            if k in data:
                setattr(e, k, _s(data[k]))
        if "code" in data and not emp_id:
            pass  # الكود اتحط فوق
        elif "code" in data:
            e.code = _s(data["code"])
        if "hire_date" in data:
            e.hire_date = _d(data["hire_date"])
        if not e.factory and e.form_emp:
            e.factory = _factory_of(e.form_emp)
        s.commit()
        return e.id


# ====== استيراد ملفات الاستحقاقات (إجمالي الدخل + التميز) ======
def _rows_of(path, header_row=1):
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.active
    hdr = None; out = []
    for i, r in enumerate(ws.iter_rows(values_only=True), start=1):
        if i < header_row:
            continue
        if i == header_row:
            hdr = [_s(c) for c in r]; continue
        if not any(c not in (None, "") for c in r):
            continue
        out.append(dict(zip(hdr, r)))
    wb.close()
    return out


def _pick(d, *names):
    for n in names:
        nn = _norm(n)
        for k, v in d.items():
            if k and _norm(k).startswith(nn):
                return v
    return None


def _f(v):
    try:
        return float(str(v).replace(",", "").strip() or 0)
    except (ValueError, TypeError):
        return 0.0


def import_income(path):
    """ملف إجمالي الدخل: كود + قسم + اسم + كم يقبض. يحدّث مرتب الموظف.
    لو فيه أعمدة (شامل/أداء/أرباح/تميز) يستخدمها؛ غير كده يحط الإجمالي في الشامل."""
    rows = _rows_of(path)
    n = 0
    with db.session() as s:
        for d in rows:
            code = _s(_pick(d, "الكود", "كود"))
            if not code:
                continue
            e = s.scalar(select(Employee).where(Employee.code == code))
            if not e:
                continue
            sal = s.scalar(select(EmployeeSalary).where(EmployeeSalary.employee_id == e.id))
            if not sal:
                sal = EmployeeSalary(employee_id=e.id); s.add(sal)
            shamel = _pick(d, "الشامل"); adaa = _pick(d, "الأداء", "الاداء"); arbah = _pick(d, "الأرباح", "الارباح")
            tam = _pick(d, "التميز"); total = _pick(d, "الإجمالي", "الاجمالي", "الدخل", "صافي", "المرتب", "القيمة")
            shahri = _pick(d, "الشهري")
            if shamel is not None or adaa is not None or arbah is not None or tam is not None:
                sal.shamel = _f(shamel); sal.adaa = _f(adaa); sal.arbah = _f(arbah); sal.tamayoz = _f(tam)
            elif total is not None:
                sal.shamel = _f(total); sal.adaa = sal.arbah = sal.tamayoz = 0
            if shahri is not None:
                sal.shahri = _f(shahri)
            sal.locked = True
            n += 1
        s.commit()
    return n


def import_tamayoz(path):
    """ملف التميز: كود + مرتب + تميز 1/2/3/20. يحدّث حقول التميز."""
    rows = _rows_of(path)
    n = 0
    with db.session() as s:
        for d in rows:
            code = _s(_pick(d, "الكود", "كود"))
            if not code:
                continue
            e = s.scalar(select(Employee).where(Employee.code == code))
            if not e:
                continue
            sal = s.scalar(select(EmployeeSalary).where(EmployeeSalary.employee_id == e.id))
            if not sal:
                sal = EmployeeSalary(employee_id=e.id); s.add(sal)
            t1 = _pick(d, "تميز 1", "تميز1"); t2 = _pick(d, "تميز 2", "تميز2")
            t3 = _pick(d, "تميز 3", "تميز3"); t20 = _pick(d, "تميز 20", "تميز20")
            base = _pick(d, "المرتب", "مرتب")
            if t1 is not None: sal.tamayoz1 = _f(t1)
            if t2 is not None: sal.tamayoz2 = _f(t2)
            if t3 is not None: sal.tamayoz3 = _f(t3)
            if t20 is not None: sal.tamayoz20 = _f(t20)
            tsum = sal.tamayoz1 + sal.tamayoz2 + sal.tamayoz3 + sal.tamayoz20
            if tsum:
                sal.tamayoz = tsum
            sal.locked = True
            n += 1
        s.commit()
    return n


# ====== أرصدة الإجازات ======
def leave_balances(search=None, limit=600):
    from .models import EmployeeBalance
    with db.session() as s:
        q = select(Employee, EmployeeBalance).outerjoin(EmployeeBalance, EmployeeBalance.employee_id == Employee.id).where(
            Employee.status == "active")
        if search:
            like = f"%{search.strip()}%"
            q = q.where(or_(Employee.name.like(like), Employee.code.like(like)))
        rows = []
        for e, b in s.execute(q.order_by(Employee.code).limit(limit)).all():
            at = b.annual_total if b else 0
            ct = b.casual_total if b else 0
            logs = s.scalars(select(EmployeeEffect).where(EmployeeEffect.employee_id == e.id)).all()
            au = sum(ANNUAL_EFFECTS.get(l.effect, 0) for l in logs)
            cu = sum(CASUAL_EFFECTS.get(l.effect, 0) for l in logs)
            rows.append({"code": e.code, "name": e.name, "dept": e.sub_form_emp,
                         "annual_total": at, "annual_left": at - au, "casual_total": ct, "casual_left": ct - cu})
        return rows


# ====== إذن خروج وعودة ======
def save_exit(emp_id, reason, out_time="", back_time="", kind="مهمة عمل", date=None, user=""):
    from .models import EmployeeExit
    with db.session() as s:
        s.add(EmployeeExit(employee_id=emp_id, date=date or dt.date.today(), reason=reason,
                           out_time=out_time, back_time=back_time, kind=kind, by_user=user))
        s.commit()


def exits_list(date=None, limit=300):
    from .models import EmployeeExit
    with db.session() as s:
        q = select(EmployeeExit, Employee).join(Employee, Employee.id == EmployeeExit.employee_id)
        if date:
            q = q.where(EmployeeExit.date == date)
        return [{"id": x.id, "code": e.code, "name": e.name, "dept": e.sub_form_emp, "date": x.date,
                 "reason": x.reason, "kind": x.kind, "out": x.out_time, "back": x.back_time}
                for x, e in s.execute(q.order_by(EmployeeExit.created_at.desc()).limit(limit)).all()]


def mark_return(exit_id, back_time):
    from .models import EmployeeExit
    with db.session() as s:
        x = s.get(EmployeeExit, exit_id)
        if x:
            x.back_time = back_time; s.commit()


# ====== التقرير الشامل ======
def comprehensive(day, factory=None, kind=None):
    with db.session() as s:
        q = select(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id).where(
            EmployeeEffect.date == day)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        if kind and kind != "all":
            q = q.where(EmployeeEffect.effect == kind)
        rows = []
        for l, e in s.execute(q.order_by(Employee.code)).all():
            rows.append({"code": e.code, "name": e.name, "dept": e.form_emp, "sub": e.sub_form_emp,
                         "factory": e.factory, "shift": l.shift, "effect": l.effect, "log_in": l.log_in, "late": l.late_minutes})
        pres = sum(1 for r in rows if r["effect"] == "حضور")
        absent = sum(1 for r in rows if r["effect"] == "غياب")
        return {"rows": rows, "total": len(rows), "present": pres, "absent": absent}


# ====== استعلام المؤثرات (مصفوفة) ======
def effects_matrix(year, month, factory=None, limit=600):
    start, end = cycle_bounds(year, month)
    with db.session() as s:
        q = select(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id).where(
            EmployeeEffect.date >= start, EmployeeEffect.date <= end)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        by_emp = {}
        for l, e in s.execute(q).all():
            d = by_emp.setdefault(e.id, {"code": e.code, "name": e.name, "dept": e.sub_form_emp,
                                         "counts": {x: 0 for x in EFFECTS}, "late": 0})
            d["counts"][l.effect] = d["counts"].get(l.effect, 0) + 1
            d["late"] += l.late_minutes
        return list(by_emp.values())[:limit]


# ====== مراسلات البريد (QR) ======
def save_letter(to_name, governorate="", gov_no="", address="", phone=""):
    with db.session() as s:
        s.add(PostalLetter(to_name=to_name, governorate=governorate, gov_no=gov_no, address=address, phone=phone))
        s.commit()


def letters_list(limit=300):
    with db.session() as s:
        return [{"id": l.id, "to": l.to_name, "gov": l.governorate, "gov_no": l.gov_no,
                 "address": l.address, "phone": l.phone}
                for l in s.scalars(select(PostalLetter).order_by(PostalLetter.created_at.desc()).limit(limit)).all()]
