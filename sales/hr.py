# -*- coding: utf-8 -*-
"""خدمات شؤون العاملين (HR): استيراد التسكين، دليل الموظفين، الإحصائيات."""
from __future__ import annotations
import datetime as dt
from sqlalchemy import select, func, or_
from . import db
from .models import Employee

STATUSES = {"active": "على رأس العمل", "suspended_temp": "موقوف مؤقتًا", "suspended_final": "موقوف نهائي"}

CURRENT_USER = ""   # المستخدم الحالي — بيتظبط عند الدخول (لسجل التدقيق)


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

    def _find_master():
        # لو الاسم الافتراضي موجود استخدمه، وإلا دوّر على شيت فيه كود + اسم
        if sheet in wb.sheetnames:
            return wb[sheet]
        for cand in ("التسكين 2026م", "التسكين", "تسكين", "قاعدة العاملين"):
            if cand in wb.sheetnames:
                return wb[cand]
        for ws_ in wb.worksheets:
            try:
                hdr = [_norm(_s(c)) for c in next(ws_.iter_rows(values_only=True))]
            except StopIteration:
                continue
            has_code = any(h.startswith("الكود") or h.startswith("كود") for h in hdr)
            has_name = any(h.startswith("الاسم") for h in hdr)
            if has_code and has_name:
                return ws_
        return wb.active

    with db.session() as s:
        # الشيت الأساسي: التسكين (باكتشاف تلقائي للاسم)
        ws = _find_master()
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
            emp.specialty = _s(col(d, "التخصص", "الشعبة", "التخصص اوالشعبة"))
            emp.marital = _s(col(d, "الحالة الاجتماعية"))
            emp.address = _s(col(d, "العنــــوان", "العنوان"))
            emp.box_no = _s(col(d, "رقم البوكس"))
            emp.mobile = norm_mobile(col(d, "رقم الموبايل", "الموبايل", "موبايل", "رقم التليفون", "التليفون", "الموبايل (11 رقم)"))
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


def cycle_counts(emp_id, year=None, month=None):
    """عدّادات الموظف في الدورة الحالية: حضور / غياب / أيام تأخير / دقائق تأخير."""
    today = dt.date.today()
    rows = cycle_rows(emp_id, year or today.year, month or today.month)
    present = sum(1 for r in rows if r["effect"] == "حضور")
    absent = sum(1 for r in rows if r["effect"] == "غياب")
    late_days = sum(1 for r in rows if (r["late"] or 0) > 0)
    late_min = sum((r["late"] or 0) for r in rows)
    return {"present": present, "absent": absent, "late_days": late_days, "late_minutes": late_min}


LEAVE_BLOCK_TYPES = ("يوم سنوي", "نصف يوم سنوي", "عارضة")   # اللي بتتمنع لو الموظف موقوف صرف إجازات


def set_effect(emp_id, date, effect, shift="", late=0, user="", force=False, extra=""):
    with db.session() as s:
        if not force and effect in LEAVE_BLOCK_TYPES:
            e = s.get(Employee, emp_id)
            if e and e.leave_blocked:
                raise ValueError(f"الموظف «{e.name}» موقوف صرف إجازات (استنفد رصيده). لازم إعادة تفعيل من صحيفة الإجازات.")
        l = s.scalar(select(EmployeeEffect).where(EmployeeEffect.employee_id == emp_id, EmployeeEffect.date == date))
        if effect in ("", "لا تغيير"):
            if l: s.delete(l)
        else:
            if not l:
                l = EmployeeEffect(employee_id=emp_id, date=date); s.add(l)
            l.effect = effect; l.shift = shift; l.late_minutes = int(late or 0); l.created_by = user
            if extra: l.extra = extra
        s.commit()


def set_leave_block(emp_id, blocked, user=""):
    """إيقاف/تفعيل صرف الإجازات للموظف (استنفاد الرصيد)."""
    with db.session() as s:
        e = s.get(Employee, emp_id)
        if not e:
            raise ValueError("الموظف غير موجود")
        e.leave_blocked = bool(blocked); s.commit()
        try:
            log_action("إيقاف صرف إجازات" if blocked else "إعادة تفعيل صرف إجازات",
                       f"{e.code} - {e.name}", user=user or None)
        except Exception:
            pass


def is_leave_blocked(emp_id):
    with db.session() as s:
        e = s.get(Employee, emp_id)
        return bool(e and e.leave_blocked)


def leave_exhausted_ack_html(emp_id, date=None):
    """إقرار استنفاد رصيد الإجازات — للطباعة والتوقيع (بدون أي أرقام رصيد متبقٍّ)."""
    import html as _h
    date = date or dt.date.today()
    with db.session() as s:
        e = s.get(Employee, emp_id)
    name = _h.escape(e.name if e else "")
    code = _h.escape(e.code if e else "")
    dept = _h.escape((e.form_emp or "") if e else "")
    company = _company_name()
    return f"""<html dir="rtl"><body style="font-family:'Segoe UI',Tahoma;font-size:13pt;line-height:2.1;padding:16px 28px">
<div style="text-align:center"><b style="font-size:16pt">{_h.escape(company)}</b><br>
<span style="color:#555">إدارة الشؤون الإدارية والموارد البشرية</span></div>
<h2 style="text-align:center;color:#B45309;margin:20px 0;border:2px solid #B45309;border-radius:8px;padding:10px">
إقرار استنفاد رصيد الإجازات</h2>
<p style="text-align:left;color:#555">التاريخ: {date.strftime('%Y-%m-%d')}</p>
<p>أقر أنا الموظف / <b>{name}</b> — الكود <b>{code}</b> — قسم <b>{dept}</b></p>
<p>بأنني قد <b>استنفدت كامل رصيد إجازاتي</b> لدى الشركة، وأنه <b>لم يَعُد لديّ أي رصيد إجازات</b>.</p>
<p>وأتعهد بعدم المطالبة بأي إجازة بعد تاريخه إلا وفقًا للوائح الشركة وقانون العمل،
وأتحمّل ما يترتب على أي انقطاع عن العمل من جزاءات.</p>
<br><br>
<table width="100%" style="margin-top:30px"><tr>
<td style="text-align:center">توقيع الموظف<br><br>.............................</td>
<td style="text-align:center">مدير الشؤون الإدارية<br><br>.............................</td>
<td style="text-align:center">يعتمد ،، الإدارة<br><br>.............................</td>
</tr></table></body></html>"""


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
                     ITCustody, ClinicVisit, PostalLetter, Warning, Certificate)


def get_salary(emp_id):
    with db.session() as s:
        sal = s.scalar(select(EmployeeSalary).where(EmployeeSalary.employee_id == emp_id))
        if not sal:
            return None
        return {"shamel": sal.shamel, "adaa": sal.adaa, "arbah": sal.arbah, "tamayoz": sal.tamayoz,
                "taqyeem": sal.taqyeem, "shahri": sal.shahri, "total": sal.total, "locked": sal.locked,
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
        FIELDS = ["shamel", "adaa", "arbah", "tamayoz", "taqyeem", "shahri", "tamayoz1", "tamayoz2", "tamayoz3", "tamayoz20"]
        for f in FIELDS:
            if f in vals:
                old = getattr(sal, f) or 0
                nv = float(vals[f] or 0)
                if abs(old - nv) > 0.001 and not first_time:
                    s.add(SalaryEditLog(employee_id=emp_id, emp_code=emp.code, emp_name=emp.name,
                                        field=f, old_value=old, new_value=nv, by_user=user))
                setattr(sal, f, nv)
        sal.locked = True
        tgt = f"{emp.code} — {emp.name}"
        s.commit()
    log_action("تسجيل مرتب" if first_time else "تعديل مرتب", tgt, user=user or None)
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
        tgt = f"{emp.code} — {emp.name}"
        s.commit()
    log_action("تسجيل كارت", tgt, card_code, user=user or None)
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
    already = False
    with db.session() as s:
        sw = CardSwipe(card_code=card_code, station=station, kind=kind,
                       employee_id=emp["id"] if emp else None, shift=emp["shift"] if emp else "")
        s.add(sw)
        # سجّل حضور في المؤثرات لو عرفنا الموظف — ولو اتسجّل قبل كده النهارده: مسبقًا
        if emp and kind == "حضور":
            today = dt.date.today()
            ex = s.scalar(select(EmployeeEffect).where(
                EmployeeEffect.employee_id == emp["id"], EmployeeEffect.date == today))
            if not ex:
                s.add(EmployeeEffect(employee_id=emp["id"], date=today, effect="حضور",
                                     shift=emp["shift"], log_in=dt.datetime.now().strftime("%H:%M")))
            else:
                already = True
        s.commit()
    if emp:
        emp = dict(emp); emp["already"] = already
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
    "الوردية الأولى": ("07:30", "15:30", 0),      # صباحية — نافذة الحضور 7–9ص، الانصراف 2:05–4م
    "الوردية الثانية": ("15:00", "22:30", 0),     # مسائية — نافذة الحضور 2:30–4م، الانصراف 10:10–11م
    "الوردية الثالثة": ("22:00", "07:30", 1),     # ليلية — نافذة الحضور 10–11:10م — ساعة واحدة تتحسب للعامل
}
NIGHT_HOURS_PER_SHIFT = 1.0   # ساعة واحدة لكل ليلة تالتة (مش ساعتين)
DEFAULT_GRACE_MIN = 15        # فترة السماح الافتراضية (قابلة للتعديل من الإعدادات)

# ضبط ماكينة الحضور والانصراف (بوابة الأمن) — مواعيد لكل وردية، قابلة للتعديل:
#   entry_open / entry_close : نافذة الحضور (يفتح من / يقفل عند) — مفيش بصم بعد الإغلاق
#   late_from                : بدء احتساب التأخير من الساعة (أي بصمة بعدها = تأخير)
#   exit_open / exit_close   : نافذة الانصراف (يفتح من / يقفل عند)
SHIFT_KEYS = {"الوردية الأولى": "1", "الوردية الثانية": "2", "الوردية الثالثة": "3"}
GATE_DEFAULT = {
    "الوردية الأولى":  {"entry_open": "07:00", "late_from": "08:15", "entry_close": "09:00", "exit_open": "14:05", "exit_close": "16:00"},
    "الوردية الثانية": {"entry_open": "14:30", "late_from": "15:30", "entry_close": "16:00", "exit_open": "22:10", "exit_close": "23:00"},
    "الوردية الثالثة": {"entry_open": "22:00", "late_from": "23:10", "entry_close": "23:10", "exit_open": "07:45", "exit_close": "09:09"},
}
GATE_FIELDS = ("entry_open", "late_from", "entry_close", "exit_open", "exit_close")


def grace_minutes():
    """فترة السماح الحالية (دقائق) — من الإعدادات، افتراضي 15."""
    from . import services as sv
    try:
        v = sv.get_setting("late_grace_min")
        return int(v) if v else DEFAULT_GRACE_MIN
    except Exception:
        return DEFAULT_GRACE_MIN


def set_grace_minutes(minutes):
    from . import services as sv
    sv.set_settings({"late_grace_min": str(int(minutes))})


def _shift_start_min(shift):
    """بداية الوردية بالدقائق من منتصف الليل."""
    hm = SHIFTS.get(shift, SHIFTS["الوردية الأولى"])[0]
    h, m = hm.split(":")
    return int(h) * 60 + int(m)


def _hhmm_to_min(hm):
    try:
        h, m = str(hm).split(":")[:2]
        return int(h) * 60 + int(m)
    except (ValueError, IndexError):
        return 0


def gate_settings():
    """مواعيد ماكينة الحضور لكل وردية (من الإعدادات، وإلا الافتراضي)."""
    from . import services as sv
    out = {}
    for sh, default in GATE_DEFAULT.items():
        rec = dict(default)
        for f in GATE_FIELDS:
            try:
                v = sv.get_setting(f"gate_{SHIFT_KEYS[sh]}_{f}")
            except Exception:
                v = None
            if v:
                rec[f] = v
        out[sh] = rec
    return out


def set_gate_settings(mapping):
    """حفظ مواعيد الماكينة. mapping: {اسم الوردية: {entry_open, late_from, entry_close, exit_open, exit_close}}."""
    from . import services as sv
    data = {}
    for sh, rec in mapping.items():
        if sh not in SHIFT_KEYS:
            continue
        for f in GATE_FIELDS:
            if f in rec and rec[f]:
                data[f"gate_{SHIFT_KEYS[sh]}_{f}"] = rec[f]
    if data:
        sv.set_settings(data)


def late_from_times():
    """ساعة بدء احتساب التأخير لكل وردية."""
    g = gate_settings()
    return {sh: g[sh]["late_from"] for sh in g}


def set_late_from_times(mapping):
    """توافق خلفي: حفظ ساعة بدء التأخير فقط."""
    set_gate_settings({sh: {"late_from": v} for sh, v in mapping.items()})


LATE_TIER2_AFTER = 15   # دقائق بعد بدء التأخير تبدأ عندها «تأخير رقم 2»


def gate_attendance(date, shift=None, factory=None):
    """بيان دخول الموظفين الحاضرين بالبوابة فقط (حضور) — بأوقات الدخول وحالة التأخير."""
    lf = late_from_times()
    with db.session() as s:
        q = select(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id).where(
            EmployeeEffect.date == date, EmployeeEffect.effect == "حضور")
        if shift and shift != "all":
            q = q.where(EmployeeEffect.shift == shift)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        rows = []
        for l, e in s.execute(q.order_by(Employee.form_emp, Employee.code)).all():
            lin = l.log_in or ""
            sh = l.shift or e.shift or "الوردية الأولى"
            status, tier = "بدون تأخير", 0
            ls = lf.get(sh)
            if lin and ls:
                m = _hhmm_to_min(lin); t = _hhmm_to_min(ls)
                if m > t:
                    tier = 2 if m > t + LATE_TIER2_AFTER else 1
                    status = f"تأخير رقم {tier}"
            rows.append({"id": e.id, "code": e.code, "name": e.name, "sub": e.sub_form_emp or "",
                         "dept": e.form_emp or "", "factory": e.factory or "", "shift": sh,
                         "status": status, "tier": tier, "log_in": lin, "out_time": l.out_time or ""})
    return rows


def gate_attendance_by_dept(date, shift=None, factory=None):
    """بيان مجمع بالأقسام: عدد الحاضرين وعدد المتأخرين لكل قسم فرعي."""
    rows = gate_attendance(date, shift, factory)
    g = {}
    for r in rows:
        d = g.setdefault(r["sub"] or r["dept"] or "—", {"dept": r["sub"] or r["dept"] or "—",
                                                         "present": 0, "late1": 0, "late2": 0})
        d["present"] += 1
        if r["tier"] == 1:
            d["late1"] += 1
        elif r["tier"] == 2:
            d["late2"] += 1
    return sorted(g.values(), key=lambda x: -x["present"])


def gate_open_for(shift, now_hhmm=None):
    """هل البوابة مفتوحة للبصم (حضور/انصراف) دلوقتي للوردية دي؟
    يرجّع (مفتوحة؟, رسالة). البصم ممنوع خارج نافذتي الحضور والانصراف."""
    g = gate_settings().get(shift)
    if not g:
        return True, ""
    if now_hhmm is None:
        now_hhmm = dt.datetime.now().strftime("%H:%M")
    now = _hhmm_to_min(now_hhmm)

    def _in(a, b):
        lo, hi = _hhmm_to_min(g[a]), _hhmm_to_min(g[b])
        return (lo <= now <= hi) if lo <= hi else (now >= lo or now <= hi)  # يلفّ بعد منتصف الليل

    if _in("entry_open", "entry_close"):
        return True, "نافذة الحضور"
    if _in("exit_open", "exit_close"):
        return True, "نافذة الانصراف"
    return False, f"البوابة مغلقة حاليًا خارج مواعيد {shift} (حضور {g['entry_open']}–{g['entry_close']})"


def _ignored_day(s, emp_id, day):
    """اليوم يتجاهل في التأخير لو فيه إذن أو مأمورية."""
    from .models import EmployeeExit, EmployeeEffect
    if s.scalar(select(EmployeeExit).where(EmployeeExit.employee_id == emp_id, EmployeeExit.date == day)):
        return True
    l = s.scalar(select(EmployeeEffect).where(EmployeeEffect.employee_id == emp_id, EmployeeEffect.date == day))
    if l and l.effect == "مأمورية":
        return True
    return False


def compute_lateness(year, month):
    """احتساب التأخير التلقائي من البصمات خلال الدورة (مطابق لماكينة بوابة الأمن):
    تأخير = وقت البصمة − ساعة «بدء احتساب التأخير» للوردية. يتجاهل أيام الإذن والمأمورية.
    يحدّث late_minutes في المؤثرات. يرجّع عدد السجلات اللي اتحسبت."""
    start, end = cycle_bounds(year, month)
    late_from = late_from_times()
    n = 0
    with db.session() as s:
        logs = s.scalars(select(EmployeeEffect).where(
            EmployeeEffect.date >= start, EmployeeEffect.date <= end,
            EmployeeEffect.effect == "حضور", EmployeeEffect.log_in != "")).all()
        for l in logs:
            if _ignored_day(s, l.employee_id, l.date):
                l.late_minutes = 0
                continue
            try:
                h, m = l.log_in.split(":")[:2]
                in_min = int(h) * 60 + int(m)
            except (ValueError, IndexError):
                continue
            shift = l.shift if l.shift in late_from else "الوردية الأولى"
            thr = _hhmm_to_min(late_from[shift])
            # الوردية الثالثة ليلية: لو البصمة بعد منتصف الليل تُعامل كاليوم التالي
            if shift == "الوردية الثالثة" and in_min < 360 and thr > 720:
                in_min += 1440
            diff = in_min - thr
            l.late_minutes = diff if diff > 0 else 0
            n += 1
        s.commit()
    return n


def lateness_stats(year, month, factory=None):
    """إحصائيات التأخير: تصنيف الموظفين بعدد مرات التأخير (أول/تاني/3/4/5/بدون)."""
    start, end = cycle_bounds(year, month)
    with db.session() as s:
        q = select(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id).where(
            EmployeeEffect.date >= start, EmployeeEffect.date <= end)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        times = {}      # emp_id -> عدد مرات التأخير
        minutes = {}    # emp_id -> إجمالي الدقايق
        emps = set()
        for l, e in s.execute(q).all():
            emps.add(l.employee_id)
            if l.late_minutes > 0:
                times[l.employee_id] = times.get(l.employee_id, 0) + 1
                minutes[l.employee_id] = minutes.get(l.employee_id, 0) + l.late_minutes
        buckets = {"1": 0, "2": 0, "3": 0, "4": 0, "5+": 0}
        for eid, cnt in times.items():
            if cnt == 1: buckets["1"] += 1
            elif cnt == 2: buckets["2"] += 1
            elif cnt == 3: buckets["3"] += 1
            elif cnt == 4: buckets["4"] += 1
            else: buckets["5+"] += 1
        return {"total_emps": len(emps), "late_emps": len(times), "clean": len(emps) - len(times),
                "buckets": buckets, "total_minutes": sum(minutes.values()),
                "in_1_5": sum(1 for c in times.values() if 1 <= c <= 5)}


def reset_lateness(year, month):
    """تصفير تأخيرات الدورة."""
    start, end = cycle_bounds(year, month)
    with db.session() as s:
        for l in s.scalars(select(EmployeeEffect).where(
                EmployeeEffect.date >= start, EmployeeEffect.date <= end, EmployeeEffect.late_minutes > 0)).all():
            l.late_minutes = 0
        s.commit()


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


def calendar_bounds(year, month):
    """حدود الشهر التقويمي (دورة الإضافي): 1 → 30/31."""
    import calendar as _cal
    last = _cal.monthrange(year, month)[1]
    return dt.date(year, month, 1), dt.date(year, month, last)


def third_shift_report(year, month, d1=None, d2=None, exclude_fridays=False,
                       exclude_dates=None, emp_id=None, factory=None, detail=False):
    """تقرير الوردية الثالثة (الليلية) = إضافي: ساعة واحدة لكل ليلة. دورة تقويمية (1→30/31).
    فلاتر: مدى تواريخ، استبعاد الجُمَع، استبعاد تواريخ محددة، موظف، مصنع. detail=أسلوب تفصيلي يوم بيوم."""
    start, end = calendar_bounds(year, month)
    if d1:
        start = d1
    if d2:
        end = d2
    excl = set(exclude_dates or [])
    with db.session() as s:
        q = select(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id).where(
            EmployeeEffect.shift == "الوردية الثالثة", EmployeeEffect.effect == "حضور",
            EmployeeEffect.date >= start, EmployeeEffect.date <= end)
        if emp_id:
            q = q.where(EmployeeEffect.employee_id == emp_id)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        by_emp = {}; detail_rows = []; excluded = 0
        for l, e in s.execute(q.order_by(Employee.code, EmployeeEffect.date)).all():
            if (exclude_fridays and l.date.weekday() == 4) or (l.date in excl):
                excluded += 1
                continue
            d = by_emp.setdefault(l.employee_id, {"code": e.code, "name": e.name, "factory": e.factory,
                                                  "nights": 0, "first": l.date, "last": l.date})
            d["nights"] += 1; d["last"] = l.date
            if detail:
                detail_rows.append({"code": e.code, "name": e.name, "factory": e.factory,
                                    "date": l.date, "day": AR_DAYS[l.date.weekday()], "hours": NIGHT_HOURS_PER_SHIFT})
        rows = []
        for v in by_emp.values():
            v["hours"] = v["nights"] * NIGHT_HOURS_PER_SHIFT
            v["first_night"] = v["first"]; v["last_night"] = v["last"]
            rows.append(v)
        rows.sort(key=lambda r: -r["hours"])
        tot_nights = sum(r["nights"] for r in rows)
        return {"rows": rows, "detail_rows": detail_rows, "total_nights": tot_nights,
                "total_hours": tot_nights * NIGHT_HOURS_PER_SHIFT, "employees": len(rows),
                "excluded": excluded,
                "avg": round(tot_nights / len(rows), 1) if rows else 0}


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


def save_clinic(emp_id, complaint, diagnosis="", treatment="", rest_days=0, date=None, user="", vid=None):
    with db.session() as s:
        v = s.get(ClinicVisit, vid) if vid else None
        if not v:
            v = ClinicVisit(employee_id=emp_id, date=date or dt.date.today()); s.add(v)
        v.employee_id = emp_id; v.complaint = complaint; v.diagnosis = diagnosis
        v.treatment = treatment; v.rest_days = int(rest_days or 0); v.by_user = user
        if date:
            v.date = date
        s.commit()
        return v.id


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
                "hire_date", "hire_date_old", "national_id", "insurance_no", "insurance_job", "education", "specialty",
                "marital", "address", "box_no", "phone", "mobile", "card_code", "contract", "contract_end", "shift", "status", "status_note", "photo", "managers_gate")}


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
                  "insurance_job", "education", "specialty", "marital", "address", "box_no", "phone", "mobile", "contract", "shift", "photo", "status"):
            if k in data:
                setattr(e, k, norm_mobile(data[k]) if k == "mobile" else _s(data[k]))
        if "code" in data and not emp_id:
            pass  # الكود اتحط فوق
        elif "code" in data:
            e.code = _s(data["code"])
        if "hire_date" in data:
            e.hire_date = _d(data["hire_date"])
        if "contract_end" in data:
            e.contract_end = _d(data["contract_end"])
        if "managers_gate" in data:
            e.managers_gate = bool(data["managers_gate"])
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


# ============================================================ استيراد/تصدير موحّد + قوالب
AR_MARITAL = ["أعزب", "متزوج", "مطلق", "أرمل"]
CONTRACT_OPTS = ["عقد", "بدون"]
LEAVE_IMPORT = ["يوم سنوي", "نصف يوم سنوي", "عارضة", "مرضى", "إصابة"]


def _shift_names():
    return list(SHIFTS.keys())


IMPORT_SCHEMAS = {
    "employees": {
        "title": "الموظفين",
        "cols": [
            ("كود الموظف", "code", True), ("اسم الموظف", "name", True),
            ("المصنع", "factory", False), ("الإدارة / القسم", "form_emp", False),
            ("القسم الفرعي", "sub_form_emp", False), ("المسمى الوظيفي", "job", False),
            ("تاريخ التعيين", "hire_date", False), ("الوردية", "shift", False),
            ("عقد / بدون", "contract", False), ("تاريخ انتهاء العقد", "contract_end", False),
            ("الرقم القومي", "national_id", False),
            ("الرقم التأميني", "insurance_no", False), ("الوظيفة بالتأمينات", "insurance_job", False),
            ("المؤهل", "education", False), ("التخصص", "specialty", False),
            ("الحالة الاجتماعية", "marital", False), ("العنوان", "address", False),
            ("رقم البوكس", "box_no", False), ("رقم الموبايل", "mobile", False),
        ],
        "validations": {"الوردية": _shift_names(), "عقد / بدون": CONTRACT_OPTS, "الحالة الاجتماعية": AR_MARITAL},
        "example": ["100099", "محمد أحمد علي", "فينيسيا 1", "الإنتاج", "خط 1", "عامل",
                    "2020-01-15", "الوردية الأولى", "عقد", "2027-01-15", "29001010100010", "1234567",
                    "عامل", "دبلوم صنايع", "كهرباء", "متزوج", "القاهرة", "12", "01000000000"],
    },
    "effects": {
        "title": "المؤثرات",
        "cols": [("كود الموظف", "code", True), ("التاريخ", "date", True),
                 ("الحركة", "effect", True), ("الوردية", "shift", False), ("التأخير (دقيقة)", "late", False)],
        "validations": {"الحركة": [e for e in EFFECTS if e != "لا تغيير"], "الوردية": _shift_names()},
        "example": ["100099", "2026-12-20", "حضور", "الوردية الأولى", "0"],
    },
    "leaves": {
        "title": "الإجازات",
        "cols": [("كود الموظف", "code", True), ("التاريخ", "date", True), ("نوع الإجازة", "effect", True)],
        "validations": {"نوع الإجازة": LEAVE_IMPORT},
        "example": ["100099", "2026-12-20", "يوم سنوي"],
    },
}


def import_headers(kind):
    return [c[0] for c in IMPORT_SCHEMAS[kind]["cols"]]


def import_template_data(kind):
    """رؤوس الأعمدة + صف مثال + القوائم المنسدلة — لإنشاء قالب فاضي."""
    sch = IMPORT_SCHEMAS[kind]
    return import_headers(kind), [sch["example"]], sch["validations"]


def _emp_by_code(code):
    if not _s(code):
        return None
    with db.session() as s:
        return s.scalar(select(Employee.id).where(Employee.code == _s(code)))


def _has_effect(emp_id, date):
    if not emp_id or not date:
        return False
    with db.session() as s:
        return s.scalar(select(EmployeeEffect.id).where(
            EmployeeEffect.employee_id == emp_id, EmployeeEffect.date == date)) is not None


def parse_import(path, kind):
    """يقرأ الملف ويتحقق من كل صف. يرجّع [{row,data,emp_id,exists,ok,error}]."""
    sch = IMPORT_SCHEMAS[kind]
    allowed = {h: set(v) for h, v in sch["validations"].items()}
    raw = _rows_of(path)
    out = []
    for n, d in enumerate(raw, start=2):   # الصف 1 = الرؤوس
        rec = {key: _pick(d, header) for header, key, _req in sch["cols"]}
        errs = []
        for header, key, req in sch["cols"]:
            if req and not _s(rec.get(key)):
                errs.append(f"«{header}» فاضي")
        if "date" in rec and _s(rec.get("date")) and _d(rec["date"]) is None:
            errs.append("تاريخ غير مفهوم (استخدم 2026-12-20)")
        for header, key, _req in sch["cols"]:
            val = _s(rec.get(key))
            if val and header in allowed and val not in allowed[header]:
                errs.append(f"«{header}» = «{val}» مش من القيم المسموحة")
        if kind == "employees":
            nat = _s(rec.get("national_id"))
            if nat and (len(nat) != 14 or not nat.isdigit()):
                errs.append(f"الرقم القومي لازم 14 رقم (دخلت {len(nat)})")
            mob = norm_mobile(rec.get("mobile"))
            if mob and (len(mob) != 11 or not mob.isdigit()):
                errs.append(f"الموبايل لازم 11 رقم (دخلت {len(mob)})")
        code = _s(rec.get("code"))
        eid = _emp_by_code(code)
        exists = eid is not None
        if kind in ("effects", "leaves") and code and not exists:
            errs.append(f"كود «{code}» مش موجود في الموظفين")
        out.append({"row": n, "data": rec, "emp_id": eid, "exists": exists,
                    "ok": not errs, "error": "؛ ".join(errs)})
    return out


def apply_import(kind, parsed, mode="both", user=""):
    """mode: add=إضافة الجديد بس • update=تحديث الموجود بس • both=الاتنين.
    يرجّع {added, updated, skipped, errors}."""
    added = updated = skipped = 0
    errors = []
    for r in parsed:
        if not r["ok"]:
            skipped += 1; errors.append(r); continue
        d, exists, eid = r["data"], r["exists"], r["emp_id"]
        try:
            if kind == "employees":
                if (exists and mode == "add") or (not exists and mode == "update"):
                    skipped += 1; continue
                payload = {k: v for k, v in d.items() if _s(v) != ""}
                save_employee(payload, emp_id=eid)
                updated += 1 if exists else 0; added += 0 if exists else 1
            else:  # effects / leaves
                date = _d(d["date"]); had = _has_effect(eid, date)
                if (had and mode == "add") or (not had and mode == "update"):
                    skipped += 1; continue
                set_effect(eid, date, _s(d["effect"]), shift=_s(d.get("shift")),
                           late=int(_f(d.get("late"))), user=user, force=True)
                updated += 1 if had else 0; added += 0 if had else 1
        except Exception as ex:
            rr = dict(r); rr["error"] = str(ex); skipped += 1; errors.append(rr)
    return {"added": added, "updated": updated, "skipped": skipped, "errors": errors}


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
def save_exit(emp_id, reason, out_time="", back_time="", kind="مهمة عمل", date=None, user="", xid=None):
    from .models import EmployeeExit
    with db.session() as s:
        x = s.get(EmployeeExit, xid) if xid else None
        if not x:
            x = EmployeeExit(employee_id=emp_id, date=date or dt.date.today()); s.add(x)
        x.employee_id = emp_id; x.reason = reason; x.out_time = out_time
        x.back_time = back_time; x.kind = kind; x.by_user = user
        if date:
            x.date = date
        s.commit()
        return x.id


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
    from .models import EmployeeExit
    with db.session() as s:
        exits = {x.employee_id: x.reason for x in s.scalars(
            select(EmployeeExit).where(EmployeeExit.date == day)).all()}
        q = select(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id).where(
            EmployeeEffect.date == day)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        if kind and kind != "all":
            q = q.where(EmployeeEffect.effect == kind)
        rows = []
        grouped = {}
        for l, e in s.execute(q.order_by(Employee.code)).all():
            mission = exits.get(e.id, "") or ("مأمورية" if l.effect == "مأمورية" else "")
            rows.append({"code": e.code, "name": e.name, "dept": e.form_emp, "sub": e.sub_form_emp,
                         "factory": e.factory, "shift": l.shift, "effect": l.effect, "log_in": l.log_in,
                         "out_time": l.out_time, "mission": mission, "late": l.late_minutes})
            g = grouped.setdefault(e.form_emp or "—", {"c": {}, "late": 0, "total": 0})
            g["c"][l.effect] = g["c"].get(l.effect, 0) + 1
            g["late"] += l.late_minutes; g["total"] += 1
        pres = sum(1 for r in rows if r["effect"] == "حضور")
        absent = sum(1 for r in rows if r["effect"] == "غياب")
        missions = sum(1 for r in rows if r["effect"] == "مأمورية") + len(exits)
        leaves = sum(1 for r in rows if r["effect"] in ("يوم سنوي", "نصف يوم سنوي", "عارضة", "مرضى"))
        rests = sum(1 for r in rows if r["effect"] in ("راحة", "بدل راحة"))
        glist = [{"dept": k, "c": v["c"], "late": v["late"], "total": v["total"]} for k, v in sorted(grouped.items())]
        return {"rows": rows, "total": len(rows), "present": pres, "absent": absent,
                "missions": missions, "leaves": leaves, "rests": rests, "grouped": glist}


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


def absence_report(year, month, min_days=5, factory=None):
    """كشف الغياب في الدورة: كل موظف وعدد أيام غيابه، الأكثر غياباً أولاً.
    over=True لمن تعدّى min_days (للإنذار الأول). يحسب كل أنواع الغياب."""
    start, end = cycle_bounds(year, month)
    ABSENT = ("غياب",)
    with db.session() as s:
        q = select(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id).where(
            EmployeeEffect.date >= start, EmployeeEffect.date <= end, EmployeeEffect.effect.in_(ABSENT))
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        by_emp = {}
        for l, e in s.execute(q).all():
            d = by_emp.setdefault(e.id, {"emp_id": e.id, "code": e.code, "name": e.name, "dept": e.form_emp,
                                         "factory": e.factory, "mobile": e.mobile, "absences": 0, "days": []})
            d["absences"] += 1
            d["days"].append(l.date.strftime("%Y-%m-%d"))
    rows = sorted(by_emp.values(), key=lambda r: -r["absences"])
    for r in rows:
        r["over"] = r["absences"] > min_days
        r["days_text"] = "، ".join(sorted(r["days"]))
    return rows


PENSION_AGE = 60      # سن المعاش الحالي قبل بدء التدرّج (قانون 148/2019)

# جدول رفع سن المعاش التدريجي — قانون التأمينات 148 لسنة 2019:
# 60 حتى 30/6/2032 ثم +1 كل سنتين حتى 65 في يوليو 2040
PENSION_SCHEDULE = [(dt.date(2032, 7, 1), 61), (dt.date(2034, 7, 1), 62),
                    (dt.date(2036, 7, 1), 63), (dt.date(2038, 7, 1), 64),
                    (dt.date(2040, 7, 1), 65)]


def legal_pension_age(on_date):
    """سن المعاش المقرّر قانوناً في تاريخ معيّن."""
    age = 60
    for d, a in PENSION_SCHEDULE:
        if on_date >= d:
            age = a
    return age


def pension_for(birthdate):
    """سن وتاريخ خروج الموظف على المعاش حسب الجدول التدريجي (يعتمد على تاريخ بلوغه السن)."""
    if not birthdate:
        return None, None
    for age in range(60, 66):
        try:
            d = dt.date(birthdate.year + age, birthdate.month, min(birthdate.day, 28))
        except ValueError:
            d = birthdate + dt.timedelta(days=int(age * 365.25))
        if age >= legal_pension_age(d):
            return age, d
    d = dt.date(birthdate.year + 65, birthdate.month, min(birthdate.day, 28))
    return 65, d


def hr_alerts(factory=None, pension_within=1, contract_within=60, absence_min=5):
    """لوحة تنبيهات موحّدة: معاش قريب، بيانات ناقصة، كروت ناقصة، عقود قربت تنتهي، غياب كتير."""
    today = dt.date.today()
    with db.session() as s:
        q = select(Employee).where(Employee.status == "active")
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        emps = s.scalars(q).all()
    pension, missing, contracts = [], [], []
    for e in emps:
        base = {"id": e.id, "code": e.code, "name": e.name, "dept": e.form_emp, "factory": e.factory}
        age = age_from_nid(e.national_id)
        b = nid_birthdate(e.national_id)
        if b and age is not None and age <= 75:   # فوق 75 غالباً رقم قومي غلط
            p_age, p_date = pension_for(b)
            if p_date:
                days_left = (p_date - today).days
                if days_left <= pension_within * 365:   # قرب أو تعدّى
                    pension.append({**base, "age": age, "pension_age": p_age,
                                    "retire_on": p_date.strftime("%Y-%m-%d"),
                                    "overdue": p_date < today})
        gaps = []
        if _mobile_quality(e.mobile) != "سليم":
            gaps.append("الموبايل")
        if not _s(e.national_id) or len(_s(e.national_id)) != 14:
            gaps.append("الرقم القومي")
        if not _s(e.insurance_no):
            gaps.append("الرقم التأميني")
        if gaps:
            missing.append({**base, "gaps": "، ".join(gaps)})
        if e.contract == "عقد" and e.contract_end:
            left = (e.contract_end - today).days
            if left <= contract_within:
                contracts.append({**base, "end": e.contract_end.strftime("%Y-%m-%d"),
                                  "days_left": left, "expired": left < 0})
    pension.sort(key=lambda r: -r["age"])
    contracts.sort(key=lambda r: r["days_left"])
    cards = missing_cards(only_active=True)
    if factory and factory != "all":
        cards = [c for c in cards if c["factory"] == factory]
    absence = [r for r in absence_report(today.year, today.month, absence_min, factory) if r["over"]]
    return {
        "pension": pension, "missing_data": missing, "contracts": contracts,
        "missing_cards": cards, "absence": absence,
        "counts": {"pension": len(pension), "missing_data": len(missing), "contracts": len(contracts),
                   "missing_cards": len(cards), "absence": len(absence)},
    }


# ====== سجل الإنذارات والجزاءات ======
WARNING_KINDS = ["لفت نظر", "إنذار أول", "إنذار ثانٍ", "إنذار ثالث", "إنذار نهائي"]


def warning_count(emp_id):
    with db.session() as s:
        return s.scalar(select(func.count(Warning.id)).where(Warning.employee_id == emp_id)) or 0


def next_warning_kind(emp_id):
    """الدرجة المقترحة للإنذار الجديد حسب عدد الإنذارات السابقة."""
    n = warning_count(emp_id)
    order = ["إنذار أول", "إنذار ثانٍ", "إنذار ثالث", "إنذار نهائي"]
    return order[min(n, len(order) - 1)]


def save_warning(emp_id, kind, reason, date=None, penalty="", user="", wid=None):
    with db.session() as s:
        e = s.get(Employee, emp_id)
        if not e:
            raise ValueError("الموظف غير موجود")
        w = s.get(Warning, wid) if wid else None
        if not w:
            w = Warning(employee_id=emp_id, date=date or dt.date.today()); s.add(w)
        w.employee_id = emp_id; w.emp_code = e.code; w.emp_name = e.name; w.dept = e.form_emp
        w.factory = e.factory; w.kind = kind; w.reason = reason; w.penalty = penalty; w.by_user = user
        if date:
            w.date = date
        s.commit()
        try:
            log_action("تعديل إنذار" if wid else "إصدار إنذار", f"{e.code} - {e.name}", f"{kind}: {reason}")
        except Exception:
            pass
        return w.id
        return w.id


def warnings_list(emp_id=None, kind=None, factory=None, limit=500):
    with db.session() as s:
        q = select(Warning)
        if emp_id:
            q = q.where(Warning.employee_id == emp_id)
        if kind and kind != "الكل":
            q = q.where(Warning.kind == kind)
        if factory and factory != "all":
            q = q.where(Warning.factory == factory)
        return [{"id": w.id, "emp_id": w.employee_id, "code": w.emp_code, "name": w.emp_name,
                 "dept": w.dept, "factory": w.factory, "kind": w.kind, "reason": w.reason,
                 "date": w.date.strftime("%Y-%m-%d") if w.date else "", "penalty": w.penalty,
                 "by_user": w.by_user}
                for w in s.scalars(q.order_by(Warning.date.desc(), Warning.id.desc()).limit(limit)).all()]


def delete_warning(wid):
    with db.session() as s:
        w = s.get(Warning, wid)
        if w:
            s.delete(w); s.commit()


def warning_letter_html(emp_id, kind, reason, date=None, penalty=""):
    """خطاب إنذار جاهز للطباعة — يتملّى من بيانات الموظف وبيانات الشركة."""
    import html as _h
    date = date or dt.date.today()
    with db.session() as s:
        e = s.get(Employee, emp_id)
    company = ""
    try:
        from . import services as _sv
        company = _sv.get_setting("company_name_ar") or ""
    except Exception:
        pass
    seq = {"إنذار أول": "الأول", "إنذار ثانٍ": "الثاني", "إنذار ثالث": "الثالث", "إنذار نهائي": "النهائي"}.get(kind, "")
    name = _h.escape(e.name if e else "")
    code = _h.escape(e.code if e else "")
    dept = _h.escape((e.form_emp or "") if e else "")
    job = _h.escape((e.job or "") if e else "")
    nid = _h.escape((e.national_id or "") if e else "")
    reason_h = _h.escape(reason or "")
    pen = f"<p><b>الجزاء المقرّر:</b> {_h.escape(penalty)}</p>" if penalty else ""
    return f"""<html dir="rtl"><body style="font-family:'Segoe UI',Tahoma;font-size:12pt;line-height:1.9;padding:10px 24px">
<div style="text-align:center"><b style="font-size:16pt">{_h.escape(company)}</b><br>
<span style="color:#555">إدارة الشؤون الإدارية والموارد البشرية</span></div>
<h2 style="text-align:center;color:#7A1026;margin:18px 0;border:2px solid #7A1026;border-radius:8px;padding:8px">
{_h.escape(kind)}{(' (' + seq + ')') if seq else ''}</h2>
<p style="text-align:left;color:#555">التاريخ: {date.strftime('%Y-%m-%d')}</p>
<p>السيد / <b>{name}</b></p>
<table style="margin:6px 0"><tr><td style="padding:2px 18px">الكود الوظيفي: <b>{code}</b></td>
<td style="padding:2px 18px">القسم / الإدارة: <b>{dept}</b></td></tr>
<tr><td style="padding:2px 18px">الوظيفة: <b>{job}</b></td>
<td style="padding:2px 18px">الرقم القومي: <b>{nid}</b></td></tr></table>
<p>تحية طيبة وبعد،،،</p>
<p>نحيطكم علماً بأنه قد صدر بحقكم <b>{_h.escape(kind)}</b> وذلك للسبب التالي:</p>
<p style="background:#FEF2F2;border-right:4px solid #7A1026;padding:10px 14px;border-radius:6px">{reason_h}</p>
{pen}
<p>وعليه يُرجى الالتزام بتعليمات العمل ولوائح الشركة، وتفادي تكرار المخالفة، حيث إن التكرار يعرّضكم لتوقيع الجزاءات الأشد
وفقاً للائحة الجزاءات وقانون العمل.</p>
<br><br>
<table width="100%" style="margin-top:30px"><tr>
<td style="text-align:center">توقيع الموظف بالعلم<br><br>.............................</td>
<td style="text-align:center">مدير الشؤون الإدارية<br><br>.............................</td>
<td style="text-align:center">يعتمد ،، الإدارة<br><br>.............................</td>
</tr></table></body></html>"""


def roster(factory=None, dept=None, shift=None, only_active=True):
    """كشف العاملين لكشوف الطباعة (حضور يومي…)."""
    with db.session() as s:
        q = select(Employee)
        if only_active:
            q = q.where(Employee.status == "active")
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        if dept:
            q = q.where(Employee.form_emp == dept)
        if shift and shift != "all":
            q = q.where(Employee.shift == shift)
        return [{"id": e.id, "code": e.code, "name": e.name, "dept": e.form_emp,
                 "sub": e.sub_form_emp, "factory": e.factory, "shift": e.shift,
                 "card_code": e.card_code, "job": e.job}
                for e in s.scalars(q.order_by(Employee.form_emp, Employee.code)).all()]


# ====== الشهادات والمستخرجات ======
CERT_KINDS = ["شهادة خبرة", "إفادة تأمينية", "بيان حالة وظيفية"]


def _company_name():
    try:
        from . import services as _sv
        return _sv.get_setting("company_name_ar") or ""
    except Exception:
        return ""


def _cert_body(e, kind, to_whom):
    """نص الشهادة حسب نوعها (متملّى من بيانات الموظف)."""
    name = e.name or ""
    job = e.job or "—"
    ins_job = e.insurance_job or e.job or "—"   # الوظيفة التأمينية
    hire = e.hire_date.strftime("%Y-%m-%d") if e.hire_date else "—"
    svc = service_years(e.hire_date)
    svc_t = f"{svc} سنة" if svc else "—"
    nid = e.national_id or "—"
    ins = e.insurance_no or "—"
    status = {"active": "على رأس العمل", "suspended_temp": "موقوف مؤقتًا",
              "suspended_final": "انتهت خدمته"}.get(e.status, "على رأس العمل")
    jh = to_whom or "لمن يهمه الأمر"
    if kind == "شهادة خبرة":
        return (f"تشهد إدارة الشؤون الإدارية والموارد البشرية بأن السيد / <b>{name}</b> "
                f"يعمل لدينا منذ <b>{hire}</b> ويشغل وظيفة <b>{ins_job}</b>، "
                f"وقد أمضى في خدمة الشركة مدة قدرها <b>{svc_t}</b> حتى تاريخه، وكان خلالها حسن السير والسلوك. "
                f"وقد أُعطيت له هذه الشهادة بناءً على طلبه لتقديمها إلى <b>{jh}</b> دون أدنى مسؤولية على الشركة.")
    if kind == "إفادة تأمينية":
        return (f"تفيد إدارة الشؤون الإدارية والموارد البشرية بأن السيد / <b>{name}</b> "
                f"الرقم القومي <b>{nid}</b> والرقم التأميني <b>{ins}</b>، "
                f"مؤمَّن عليه لدى الشركة اعتبارًا من تاريخ تعيينه <b>{hire}</b> وما زال مستمرًا في عمله حتى تاريخه. "
                f"وقد أُعطيت له هذه الإفادة بناءً على طلبه لتقديمها إلى <b>{jh}</b>.")
    # بيان حالة وظيفية
    return (f"بيان بحالة السيد / <b>{name}</b> الوظيفية لدى الشركة كالتالي:"
            f"<ul style='line-height:2'>"
            f"<li>الكود الوظيفي: <b>{e.code}</b></li>"
            f"<li>الوظيفة التأمينية: <b>{ins_job}</b></li>"
            f"<li>تاريخ التعيين: <b>{hire}</b></li>"
            f"<li>مدة الخدمة: <b>{svc_t}</b></li>"
            f"<li>الحالة الوظيفية: <b>{status}</b></li>"
            f"<li>الرقم القومي: <b>{nid}</b> — الرقم التأميني: <b>{ins}</b></li>"
            f"</ul>وقد أُعطي هذا البيان بناءً على طلبه لتقديمه إلى <b>{jh}</b>.")


def certificate_html(emp_id, kind, to_whom="", date=None):
    """شهادة جاهزة للطباعة/PDF — متملّاة من بيانات الموظف."""
    date = date or dt.date.today()
    with db.session() as s:
        e = s.get(Employee, emp_id)
    company = _company_name()
    body = _cert_body(e, kind, to_whom) if e else ""
    return f"""<html dir="rtl"><body style="font-family:'Segoe UI',Tahoma;font-size:13pt;line-height:2;padding:16px 28px">
<div style="text-align:center"><b style="font-size:17pt">{company}</b><br>
<span style="color:#555">إدارة الشؤون الإدارية والموارد البشرية</span></div>
<h2 style="text-align:center;color:#0E7490;margin:22px 0;border:2px solid #0E7490;border-radius:8px;padding:10px">{kind}</h2>
<p style="text-align:left;color:#555">التاريخ: {date.strftime('%Y-%m-%d')}</p>
<p>{body}</p>
<br><br>
<table width="100%" style="margin-top:36px"><tr>
<td style="text-align:center">مدير الشؤون الإدارية<br><br>.............................</td>
<td style="text-align:center">يعتمد ،، الإدارة<br><br>.............................</td>
<td style="text-align:center">خاتم الشركة<br><br>.............................</td>
</tr></table></body></html>"""


def certificate_docx(path, emp_id, kind, to_whom="", date=None):
    """تصدير الشهادة كملف Word قابل للتعديل."""
    import re
    from docx import Document
    from docx.shared import Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    date = date or dt.date.today()
    with db.session() as s:
        e = s.get(Employee, emp_id)
    doc = Document()
    try:
        doc.sections[0].right_to_left = True
    except Exception:
        pass
    h = doc.add_paragraph(); h.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = h.add_run(_company_name()); r.bold = True; r.font.size = Pt(18)
    sub = doc.add_paragraph("إدارة الشؤون الإدارية والموارد البشرية"); sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t = doc.add_paragraph(); t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tr = t.add_run(kind); tr.bold = True; tr.font.size = Pt(15)
    dp = doc.add_paragraph(f"التاريخ: {date.strftime('%Y-%m-%d')}"); dp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    plain = re.sub(r"<[^>]+>", "", (_cert_body(e, kind, to_whom) if e else "").replace("</li>", "\n").replace("<li>", "• "))
    for line in [x for x in plain.split("\n") if x.strip()]:
        p = doc.add_paragraph(line.strip()); p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        for run in p.runs:
            run.font.size = Pt(13)
    doc.add_paragraph("\n\n")
    sig = doc.add_paragraph("مدير الشؤون الإدارية              يعتمد ،، الإدارة              خاتم الشركة")
    sig.alignment = WD_ALIGN_PARAGRAPH.CENTER
    doc.save(path)
    return path


def save_certificate(emp_id, kind, to_whom="", date=None, user="", cert_id=None):
    with db.session() as s:
        e = s.get(Employee, emp_id)
        if not e:
            raise ValueError("الموظف غير موجود")
        c = s.get(Certificate, cert_id) if cert_id else None
        if not c:
            c = Certificate(employee_id=emp_id, date=date or dt.date.today()); s.add(c)
        c.employee_id = emp_id; c.emp_code = e.code; c.emp_name = e.name; c.dept = e.form_emp
        c.kind = kind; c.to_whom = to_whom; c.by_user = user
        if date:
            c.date = date
        s.commit()
        try:
            log_action("تعديل شهادة" if cert_id else "إصدار شهادة", f"{e.code} - {e.name}", f"{kind} — إلى: {to_whom}")
        except Exception:
            pass
        return c.id


def certificates_list(emp_id=None, kind=None, limit=500):
    with db.session() as s:
        q = select(Certificate)
        if emp_id:
            q = q.where(Certificate.employee_id == emp_id)
        if kind and kind != "الكل":
            q = q.where(Certificate.kind == kind)
        return [{"id": c.id, "emp_id": c.employee_id, "code": c.emp_code, "name": c.emp_name,
                 "dept": c.dept, "kind": c.kind, "to_whom": c.to_whom,
                 "date": c.date.strftime("%Y-%m-%d") if c.date else "", "by_user": c.by_user}
                for c in s.scalars(q.order_by(Certificate.date.desc(), Certificate.id.desc()).limit(limit)).all()]


def delete_certificate(cid):
    with db.session() as s:
        c = s.get(Certificate, cid)
        if c:
            s.delete(c); s.commit()


# ====== مراسلات البريد (QR) ======
def save_letter(to_name, governorate="", gov_no="", address="", phone="", lid=None):
    with db.session() as s:
        l = s.get(PostalLetter, lid) if lid else None
        if not l:
            l = PostalLetter(); s.add(l)
        l.to_name = to_name; l.governorate = governorate; l.gov_no = gov_no; l.address = address; l.phone = phone
        s.commit()
        return l.id


def letters_list(limit=300):
    with db.session() as s:
        return [{"id": l.id, "to": l.to_name, "gov": l.governorate, "gov_no": l.gov_no,
                 "address": l.address, "phone": l.phone}
                for l in s.scalars(select(PostalLetter).order_by(PostalLetter.created_at.desc()).limit(limit)).all()]


def import_delays(path):
    """استيراد تأخيرات: كود + تاريخ + دقائق التأخير (أو عمود التأخيرات من مؤثرات المرتب)."""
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
            day = _d(_pick(d, "التاريخ", "تاريخ"))
            mins = _pick(d, "التأخير", "دقائق", "التأخيرات")
            if day is not None and mins is not None:
                l = s.scalar(select(EmployeeEffect).where(EmployeeEffect.employee_id == e.id, EmployeeEffect.date == day))
                if not l:
                    l = EmployeeEffect(employee_id=e.id, date=day, effect="حضور"); s.add(l)
                l.late_minutes = int(_f(mins)); n += 1
        s.commit()
    return n


# ====== الورديات اليومية (إدارة وتعيين) ======
AR_DAYS = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


def shift_days(d1, d2, factory=None, shift=None, search=None, limit=800):
    from .models import EmployeeShiftDay
    with db.session() as s:
        q = select(EmployeeShiftDay, Employee).join(Employee, Employee.id == EmployeeShiftDay.employee_id).where(
            EmployeeShiftDay.date >= d1, EmployeeShiftDay.date <= d2)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        if shift and shift != "all":
            q = q.where(EmployeeShiftDay.shift == shift)
        if search:
            like = f"%{search.strip()}%"
            q = q.where(or_(Employee.name.like(like), Employee.code.like(like)))
        rows = []
        for sd, e in s.execute(q.order_by(EmployeeShiftDay.date.desc(), Employee.code).limit(limit)).all():
            rows.append({"id": sd.id, "code": e.code, "name": e.name, "dept": e.form_emp, "sub": e.sub_form_emp,
                         "factory": e.factory, "date": sd.date, "day": AR_DAYS[sd.date.weekday()],
                         "shift": sd.shift, "modified_by": sd.modified_by, "modified_at": sd.modified_at})
        return rows


def update_shift_day(sd_id, new_shift, user=""):
    """تعديل وردية سجل واحد (تغيير وردية عامل في يوم) + تحديث آخر تعديل."""
    from .models import EmployeeShiftDay
    with db.session() as s:
        sd = s.get(EmployeeShiftDay, sd_id)
        if not sd:
            return False
        sd.shift = new_shift; sd.modified_by = user; sd.modified_at = dt.datetime.now()
        s.commit()
        return True


def add_shift_day(emp_id, date, shift, user=""):
    from .models import EmployeeShiftDay
    with db.session() as s:
        sd = s.scalar(select(EmployeeShiftDay).where(EmployeeShiftDay.employee_id == emp_id, EmployeeShiftDay.date == date))
        if not sd:
            sd = EmployeeShiftDay(employee_id=emp_id, date=date); s.add(sd)
        sd.shift = shift; sd.modified_by = user
        emp = s.get(Employee, emp_id)
        if emp:
            emp.shift = shift
        s.commit()


def assign_shift_range(emp_ids, d1, d2, shift, user=""):
    """تعيين وردية لمجموعة موظفين على مدى فترة."""
    n = 0; d = d1
    while d <= d2:
        for eid in emp_ids:
            add_shift_day(eid, d, shift, user); n += 1
        d += dt.timedelta(days=1)
    return n


SHIFT_ALIASES = {
    "1": "الوردية الأولى", "اولى": "الوردية الأولى", "الأولى": "الوردية الأولى", "الاولى": "الوردية الأولى",
    "ص": "الوردية الأولى", "صباحية": "الوردية الأولى", "صباحي": "الوردية الأولى",
    "2": "الوردية الثانية", "ثانية": "الوردية الثانية", "الثانية": "الوردية الثانية",
    "م": "الوردية الثانية", "مسائية": "الوردية الثانية", "مسائي": "الوردية الثانية",
    "3": "الوردية الثالثة", "ثالثة": "الوردية الثالثة", "الثالثة": "الوردية الثالثة",
    "ل": "الوردية الثالثة", "ليلية": "الوردية الثالثة", "ليلي": "الوردية الثالثة",
    "ر": "راحة", "راحة": "راحة", "off": "راحة", "o": "راحة",
}


def _norm_shift(v):
    t = _s(v).strip()
    if not t:
        return ""
    if t in SHIFTS or t == "راحة":
        return t
    return SHIFT_ALIASES.get(_norm(t), SHIFT_ALIASES.get(t, ""))


def _is_matrix(rows):
    """اكتشاف تلقائي: لو فيه أعمدة أرقام أيام (1..31) يبقى مصفوفة شهرية."""
    if not rows:
        return False
    keys = [str(k).strip() for k in rows[0].keys()]
    day_cols = [k for k in keys if k.isdigit() and 1 <= int(k) <= 31]
    return len(day_cols) >= 10


def import_shifts(path, mode="replace", year=None, month=None, fmt="auto"):
    """استيراد ورديات. fmt: auto/list/matrix. mode: replace (تحديث) / append (إضافة فقط).
    - list: أعمدة كود + تاريخ + الوردية.
    - matrix: عمود كود + أعمدة أيام 1..31 (قيمة الخلية = الوردية/1/2/3/ر)، مع السنة والشهر."""
    from .models import EmployeeShiftDay
    rows = _rows_of(path)
    if fmt == "auto":
        fmt = "matrix" if _is_matrix(rows) else "list"
    n = 0
    with db.session() as s:
        def _upsert(eid, day, shift):
            nonlocal n
            sd = s.scalar(select(EmployeeShiftDay).where(EmployeeShiftDay.employee_id == eid, EmployeeShiftDay.date == day))
            if sd and mode == "append":
                return
            if not sd:
                sd = EmployeeShiftDay(employee_id=eid, date=day); s.add(sd)
            sd.shift = shift; n += 1

        if fmt == "matrix":
            y = year or dt.date.today().year
            m = month or dt.date.today().month
            for d in rows:
                code = _s(_pick(d, "الكود", "كود", "كود الموظف"))
                if not code:
                    continue
                e = s.scalar(select(Employee).where(Employee.code == code))
                if not e:
                    continue
                for k, val in d.items():
                    kk = str(k).strip()
                    if not kk.isdigit():
                        continue
                    day_n = int(kk)
                    if not (1 <= day_n <= 31):
                        continue
                    sh = _norm_shift(val)
                    if not sh:
                        continue
                    try:
                        day = dt.date(y, m, day_n)
                    except ValueError:
                        continue
                    _upsert(e.id, day, sh)
        else:
            for d in rows:
                code = _s(_pick(d, "الكود", "كود", "كود الموظف"))
                day = _d(_pick(d, "التاريخ", "تاريخ"))
                sh = _norm_shift(_pick(d, "الوردية", "وردية"))
                if not code or day is None or not sh:
                    continue
                e = s.scalar(select(Employee).where(Employee.code == code))
                if not e:
                    continue
                _upsert(e.id, day, sh)
        s.commit()
    log_action("استيراد ورديات", f"{fmt} — {mode}", f"{n} سجل")
    return n


def shift_stats():
    """إحصائيات الورديات: الإجمالي + الشهر الحالي + أحدث تاريخ."""
    from .models import EmployeeShiftDay
    today = dt.date.today()
    m1, m2 = calendar_bounds(today.year, today.month)
    with db.session() as s:
        total = s.scalar(select(func.count(EmployeeShiftDay.id))) or 0
        cur = s.scalar(select(func.count(EmployeeShiftDay.id)).where(
            EmployeeShiftDay.date >= m1, EmployeeShiftDay.date <= m2)) or 0
        latest = s.scalar(select(func.max(EmployeeShiftDay.date)))
        return {"total": total, "current_month": cur, "latest": latest}


def shifts_matching(d1, d2, shift=None, factory=None, sub=None, emp_id=None, limit=1000):
    """قائمة الورديات المطابقة لمعايير الحذف (للمعاينة) + عدّاد لكل نوع."""
    from .models import EmployeeShiftDay
    with db.session() as s:
        q = select(EmployeeShiftDay, Employee).join(Employee, Employee.id == EmployeeShiftDay.employee_id).where(
            EmployeeShiftDay.date >= d1, EmployeeShiftDay.date <= d2)
        if shift and shift != "all":
            q = q.where(EmployeeShiftDay.shift == shift)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        if sub:
            q = q.where(Employee.sub_form_emp.like(f"%{sub}%"))
        if emp_id:
            q = q.where(EmployeeShiftDay.employee_id == emp_id)
        rows, counts = [], {}
        for sd, e in s.execute(q.order_by(EmployeeShiftDay.date.desc()).limit(limit)).all():
            rows.append({"code": e.code, "name": e.name, "dept": e.form_emp, "sub": e.sub_form_emp,
                         "date": sd.date, "day": AR_DAYS[sd.date.weekday()], "shift": sd.shift})
            counts[sd.shift] = counts.get(sd.shift, 0) + 1
        return {"rows": rows, "counts": counts}


def bulk_delete_shifts(d1, d2, shift=None, factory=None, sub=None, emp_id=None):
    """حذف ورديات مجمّع حسب المعايير. يرجّع عدد المحذوف."""
    from .models import EmployeeShiftDay
    with db.session() as s:
        q = select(EmployeeShiftDay).join(Employee, Employee.id == EmployeeShiftDay.employee_id).where(
            EmployeeShiftDay.date >= d1, EmployeeShiftDay.date <= d2)
        if shift and shift != "all":
            q = q.where(EmployeeShiftDay.shift == shift)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        if sub:
            q = q.where(Employee.sub_form_emp.like(f"%{sub}%"))
        if emp_id:
            q = q.where(EmployeeShiftDay.employee_id == emp_id)
        rows = s.scalars(q).all()
        n = len(rows)
        for sd in rows:
            s.delete(sd)
        s.commit()
    log_action("حذف ورديات", f"من {d1} إلى {d2}", f"{n} وردية — {shift or 'الكل'}")
    return n


def count_shift_days(d1, d2, shift=None, factory=None, sub=None, emp_id=None):
    from .models import EmployeeShiftDay
    with db.session() as s:
        q = select(func.count(EmployeeShiftDay.id)).select_from(EmployeeShiftDay).join(
            Employee, Employee.id == EmployeeShiftDay.employee_id).where(
            EmployeeShiftDay.date >= d1, EmployeeShiftDay.date <= d2)
        if shift and shift != "all":
            q = q.where(EmployeeShiftDay.shift == shift)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        if sub:
            q = q.where(Employee.sub_form_emp.like(f"%{sub}%"))
        if emp_id:
            q = q.where(EmployeeShiftDay.employee_id == emp_id)
        return s.scalar(q) or 0


def effects_dept_summary(year, month, factory=None):
    """ملخص المؤثرات بالإدارات/الأقسام."""
    start, end = cycle_bounds(year, month)
    with db.session() as s:
        q = select(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id).where(
            EmployeeEffect.date >= start, EmployeeEffect.date <= end)
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        by = {}
        for l, e in s.execute(q).all():
            d = by.setdefault(e.form_emp or "—", {x: 0 for x in EFFECTS})
            d[l.effect] = d.get(l.effect, 0) + 1
        return [{"dept": k, "counts": v, "total": sum(v.values())} for k, v in sorted(by.items())]


# ====== إحصائيات الدليل V2 + المستندات ======
def directory_stats():
    """كروت دليل الموظفين V2."""
    from .models import EmployeeDocument
    with db.session() as s:
        total = s.scalar(select(func.count(Employee.id))) or 0
        active = s.scalar(select(func.count(Employee.id)).where(Employee.status == "active")) or 0
        temp = s.scalar(select(func.count(Employee.id)).where(Employee.status == "suspended_temp")) or 0
        final = s.scalar(select(func.count(Employee.id)).where(Employee.status == "suspended_final")) or 0
        with_photo = s.scalar(select(func.count(Employee.id)).where(Employee.photo != "")) or 0
        gate = s.scalar(select(func.count(Employee.id)).where(Employee.managers_gate == True)) or 0
        return {"total": total, "active": active, "temp": temp, "final": final, "photos": with_photo, "gate": gate}


def employee_docs(emp_id):
    from .models import EmployeeDocument
    with db.session() as s:
        return [{"id": d.id, "type": d.doc_type, "path": d.file_path, "note": d.note,
                 "at": d.uploaded_at} for d in s.scalars(
            select(EmployeeDocument).where(EmployeeDocument.employee_id == emp_id).order_by(EmployeeDocument.uploaded_at.desc())).all()]


def add_document(emp_id, doc_type, file_path, note=""):
    from .models import EmployeeDocument
    with db.session() as s:
        emp = s.get(Employee, emp_id)
        tgt = f"{emp.code} — {emp.name}" if emp else str(emp_id)
        s.add(EmployeeDocument(employee_id=emp_id, doc_type=doc_type, file_path=file_path, note=note))
        s.commit()
    log_action("رفع مستند", tgt, doc_type)


def delete_document(doc_id):
    from .models import EmployeeDocument
    tgt = dtype = None
    with db.session() as s:
        d = s.get(EmployeeDocument, doc_id)
        if d:
            emp = s.get(Employee, d.employee_id); dtype = d.doc_type
            tgt = f"{emp.code} — {emp.name}" if emp else str(d.employee_id)
            s.delete(d); s.commit()
    if tgt is not None:
        log_action("حذف مستند", tgt, dtype)


def import_letters(path):
    """استيراد مراسلات: اسم المرسل إليه + المحافظة + العنوان + التليفون."""
    rows = _rows_of(path)
    n = 0
    with db.session() as s:
        for d in rows:
            to = _s(_pick(d, "اسم المرسل", "المرسل", "الاسم"))
            if not to:
                continue
            s.add(PostalLetter(to_name=to, governorate=_s(_pick(d, "المحافظة")),
                               gov_no=_s(_pick(d, "رقم المحافظة")), address=_s(_pick(d, "العنوان")),
                               phone=_s(_pick(d, "التليفون", "الهاتف", "رقم التليفون"))))
            n += 1
        s.commit()
    return n


# ====== الانصراف والخروج ======
def attendance_today(day, search=None):
    with db.session() as s:
        q = select(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id).where(
            EmployeeEffect.date == day, EmployeeEffect.effect == "حضور")
        if search:
            like = f"%{search.strip()}%"
            q = q.where(or_(Employee.name.like(like), Employee.code.like(like)))
        return [{"id": l.id, "code": e.code, "name": e.name, "dept": e.sub_form_emp, "shift": l.shift,
                 "log_in": l.log_in, "out_time": l.out_time} for l, e in s.execute(q.order_by(Employee.code)).all()]


def set_checkout(effect_id, out_time):
    tgt = None
    with db.session() as s:
        l = s.get(EmployeeEffect, effect_id)
        if l:
            emp = s.get(Employee, l.employee_id)
            tgt = f"{emp.code} — {emp.name}" if emp else ""
            l.out_time = out_time; s.commit()
    if tgt is not None:
        log_action("تسجيل خروج", tgt, out_time)


def absence_list(d1, d2, factory=None, limit=600):
    with db.session() as s:
        q = select(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id).where(
            EmployeeEffect.date >= d1, EmployeeEffect.date <= d2, EmployeeEffect.effect == "غياب")
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        return [{"emp_id": e.id, "code": e.code, "name": e.name, "dept": e.sub_form_emp,
                 "date": l.date, "effect": l.effect}
                for l, e in s.execute(q.order_by(EmployeeEffect.date.desc()).limit(limit)).all()]


# ====== سجل التدقيق (مين عمل إيه) + الحضور اللحظي + الكروت الناقصة ======
# أنواع إجراءات الشؤون الإدارية (للفلترة في سجل التدقيق)
HR_ACTIONS = ["رفع مستند", "حذف مستند", "تسجيل خروج", "تسجيل كارت", "تسجيل مرتب", "تعديل مرتب", "حذف ورديات"]


def log_action(action, target="", detail="", user=None):
    """بيسجّل إجراء في سجل الحركات الموحّد (audit) — best-effort."""
    try:
        from . import audit
        audit.log(user if user is not None else CURRENT_USER, action, target, details=detail)
    except Exception:
        pass


def audit_log(limit=400, action=None, search=None, hr_only=True):
    """قراءة سجل التدقيق من سجل الحركات الموحّد (AuditLog)."""
    from .models import AuditLog
    with db.session() as s:
        q = select(AuditLog).order_by(AuditLog.id.desc())
        if action and action not in ("الكل", ""):
            q = q.where(AuditLog.action == action)
        elif hr_only:
            q = q.where(AuditLog.action.in_(HR_ACTIONS))
        if search:
            like = f"%{search.strip()}%"
            q = q.where(or_(AuditLog.target.like(like), AuditLog.username.like(like), AuditLog.details.like(like)))
        return [{"id": a.id, "action": a.action, "target": a.target, "detail": a.details,
                 "by": a.username, "at": a.at} for a in s.scalars(q.limit(limit)).all()]


def audit_actions():
    return list(HR_ACTIONS)


def live_presence(day=None):
    """من بالداخل الآن: اللي حضر النهاردة وماسجّلش خروج — مجمّع لكل مصنع."""
    day = day or dt.date.today()
    with db.session() as s:
        q = select(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id).where(
            EmployeeEffect.date == day, EmployeeEffect.effect == "حضور")
        inside, left = [], []
        by_fac = {}
        for l, e in s.execute(q.order_by(Employee.factory, Employee.code)).all():
            fac = e.factory or "—"
            rec = {"code": e.code, "name": e.name, "factory": fac, "dept": e.sub_form_emp,
                   "shift": l.shift, "log_in": l.log_in, "out_time": l.out_time,
                   "state": "خرج" if l.out_time else "بالداخل"}
            d = by_fac.setdefault(fac, {"factory": fac, "inside": 0, "left": 0, "total": 0})
            d["total"] += 1
            if l.out_time:
                left.append(rec); d["left"] += 1
            else:
                inside.append(rec); d["inside"] += 1
        return {"day": day, "inside": inside, "left": left,
                "n_inside": len(inside), "n_left": len(left), "n_total": len(inside) + len(left),
                "factories": [by_fac[k] for k in sorted(by_fac)]}


def missing_cards(search=None, only_active=True):
    """الموظفين اللي لسه ماتسجّلّهمش كارت."""
    with db.session() as s:
        q = select(Employee).where(or_(Employee.card_code == "", Employee.card_code.is_(None)))
        if only_active:
            q = q.where(Employee.status == "active")
        if search:
            like = f"%{search.strip()}%"
            q = q.where(or_(Employee.name.like(like), Employee.code.like(like)))
        return [{"id": e.id, "code": e.code, "name": e.name, "factory": e.factory,
                 "dept": e.form_emp, "sub": e.sub_form_emp} for e in s.scalars(q.order_by(Employee.code)).all()]


def missing_cards_count(only_active=True):
    with db.session() as s:
        q = select(func.count(Employee.id)).where(or_(Employee.card_code == "", Employee.card_code.is_(None)))
        if only_active:
            q = q.where(Employee.status == "active")
        return s.scalar(q) or 0


# ====== صحيفة الإجازات ومطابقة الرصيد ======
DEFAULT_ANNUAL = 30.0   # الرصيد السنوي الافتراضي
DEFAULT_CASUAL = 7.0    # الرصيد العارض الافتراضي
LEAVE_TYPES = {"يوم سنوي": "annual", "نصف يوم سنوي": "annual", "عارضة": "casual",
               "مرضى": "sick", "إصابة": "injury", "بدون أجر": "unpaid", "نصف يوم بدون أجر": "unpaid"}


def _ar_day(d):
    return AR_DAYS[d.weekday()]


def leave_sheet(emp_id, year, scope="annual_casual"):
    """صحيفة إجازات موظف لسنة: الكروت + جدول الأيام (التاريخ/اليوم/النوع/الوردية/المسجّل)."""
    from .models import EmployeeBalance
    d1 = dt.date(year, 1, 1); d2 = dt.date(year, 12, 31)
    with db.session() as s:
        emp = s.get(Employee, emp_id)
        if not emp:
            return None
        b = s.scalar(select(EmployeeBalance).where(EmployeeBalance.employee_id == emp_id))
        annual_total = (b.annual_total if b and b.annual_total else DEFAULT_ANNUAL)
        casual_total = (b.casual_total if b and b.casual_total else DEFAULT_CASUAL)
        logs = s.scalars(select(EmployeeEffect).where(
            EmployeeEffect.employee_id == emp_id, EmployeeEffect.date >= d1, EmployeeEffect.date <= d2,
            EmployeeEffect.effect.in_(list(LEAVE_TYPES.keys()))).order_by(EmployeeEffect.date)).all()
        annual_used = sum(ANNUAL_EFFECTS.get(l.effect, 0) for l in logs)
        casual_used = sum(CASUAL_EFFECTS.get(l.effect, 0) for l in logs)
        half = sum(1 for l in logs if l.effect == "نصف يوم سنوي")
        rows = []
        for l in logs:
            kind = LEAVE_TYPES.get(l.effect, "")
            if scope == "annual_casual" and kind not in ("annual", "casual"):
                continue
            rows.append({"date": l.date, "day": _ar_day(l.date), "type": l.effect,
                         "shift": l.shift or "الوردية الأولى", "by": l.created_by or "System"})
        return {"id": emp.id, "code": emp.code, "name": emp.name, "dept": emp.form_emp, "sub": emp.sub_form_emp,
                "national_id": emp.national_id, "year": year,
                "annual_total": annual_total, "casual_total": casual_total,
                "annual_used": annual_used, "casual_used": casual_used, "half": half,
                "annual_left": annual_total - annual_used, "casual_left": casual_total - casual_used,
                "total_used": annual_used + casual_used, "rows": rows}


def leave_reconcile(emp_id, year, note="", user=""):
    """إقرار مطابقة وترحيل الرصيد — يسجّل الرصيد الحالي في سجل الإقرارات."""
    from .models import LeaveReconcile
    sheet = leave_sheet(emp_id, year, "all")
    if not sheet:
        return False
    with db.session() as s:
        s.add(LeaveReconcile(employee_id=emp_id, emp_code=sheet["code"], emp_name=sheet["name"],
                             dept=sheet["dept"], year=year, annual=sheet["annual_left"],
                             casual=sheet["casual_left"], note=note or "إقرار مطابقة الرصيد", by_user=user))
        s.commit()
    log_action("مطابقة إجازات", f"{sheet['code']} — {sheet['name']}", f"سنة {year}", user=user or None)
    return True


def leave_reconciles(year=None, search=None, limit=400):
    from .models import LeaveReconcile
    with db.session() as s:
        q = select(LeaveReconcile).order_by(LeaveReconcile.created_at.desc())
        if year:
            q = q.where(LeaveReconcile.year == year)
        if search:
            like = f"%{search.strip()}%"
            q = q.where(or_(LeaveReconcile.emp_name.like(like), LeaveReconcile.emp_code.like(like)))
        return [{"id": r.id, "code": r.emp_code, "name": r.emp_name, "dept": r.dept, "year": r.year,
                 "annual": r.annual, "casual": r.casual, "note": r.note, "by": r.by_user, "at": r.created_at}
                for r in s.scalars(q.limit(limit)).all()]


def delete_reconcile(rid):
    from .models import LeaveReconcile
    with db.session() as s:
        r = s.get(LeaveReconcile, rid)
        if r:
            s.delete(r); s.commit()


def leave_year_summary(emp_id, y1, y2):
    """ملخص السنوات: سنوي + عارض مستخدم لكل سنة في المدى."""
    out = []
    for y in range(y1, y2 + 1):
        sh = leave_sheet(emp_id, y, "all")
        if sh:
            out.append({"year": y, "annual_used": sh["annual_used"], "casual_used": sh["casual_used"],
                        "total": sh["annual_used"] + sh["casual_used"],
                        "annual_left": sh["annual_left"], "casual_left": sh["casual_left"]})
    return out


# ====== تحليل التسكين: مشتقّات الرقم القومي + الداش بورد ======
import re as _re


def nid_birthdate(nid):
    """تاريخ الميلاد من الرقم القومي المصري (14 رقم)."""
    s = _s(nid).strip()
    if len(s) < 7 or not s[:7].isdigit():
        return None
    cen = {"2": 1900, "3": 2000, "4": 2100}.get(s[0])
    if not cen:
        return None
    try:
        return dt.date(cen + int(s[1:3]), int(s[3:5]), int(s[5:7]))
    except ValueError:
        return None


def nid_gender(nid):
    """النوع من الرقم القومي: الرقم 13 فردي=ذكر، زوجي=أنثى."""
    s = _s(nid).strip()
    if len(s) >= 13 and s[12].isdigit():
        return "ذكر" if int(s[12]) % 2 == 1 else "أنثى"
    return ""


def age_from_nid(nid, ref=None):
    b = nid_birthdate(nid)
    if not b:
        return None
    ref = ref or dt.date.today()
    return (ref - b).days // 365


def service_years(hire_date, ref=None):
    if not hire_date:
        return None
    ref = ref or dt.date.today()
    return round((ref - hire_date).days / 365.25, 1)


def base_job(job):
    """الوظيفة الأساسية = قبل أي قوس توضيحي."""
    return _s(job).split("(")[0].strip()


QUAL_GROUPS = ["بدون مؤهل", "محو أمية", "ابتدائية", "إعدادية", "ثانوية عامة",
               "دبلوم / متوسط", "معهد فني", "بكالوريوس", "ليسانس", "أخرى / غير مكتوب"]


def qual_group(education):
    t = _norm(_s(education))
    if not t or "بدون" in t:
        return "بدون مؤهل"
    if "محو" in t:
        return "محو أمية"
    if "ابتدائ" in t:
        return "ابتدائية"
    if "اعداد" in t or "إعداد" in t:
        return "إعدادية"
    if "ثانوي" in t:
        return "ثانوية عامة"
    if "معهد" in t:
        return "معهد فني"
    if t.startswith("ب") and ("/" in _s(education)[:3] or "بكالوريوس" in t):
        return "بكالوريوس"
    if "ليسانس" in t or t.startswith("ل"):
        return "ليسانس"
    if t.startswith("د") or "دبلوم" in t or "متوسط" in t or "صنايع" in t or "تلمذة" in t:
        return "دبلوم / متوسط"
    return "أخرى / غير مكتوب"


def _nid_quality(nid, seen):
    s = _s(nid).strip()
    if not s:
        return "ناقص"
    if s in seen:
        return "مكرر"
    if len(s) == 14 and s.isdigit() and nid_birthdate(s):
        return "سليم"
    return "غلط"


def norm_mobile(m):
    """توحيد رقم الموبايل المصري: إكسل بيشيل الصفر الأول لأنه رقم.
    نرجّع الصفر: 1100873766 → 01100873766 ، ونشيل كود الدولة 20/+20."""
    s = _s(m).strip()
    s = "".join(ch for ch in s if ch.isdigit())  # أرقام بس
    if not s:
        return ""
    if s.startswith("0020"):
        s = s[4:]
    elif s.startswith("20") and len(s) >= 12:
        s = s[2:]
    if len(s) == 10 and s.startswith("1"):   # ناقص الصفر الأول (من إكسل)
        s = "0" + s
    return s


def normalize_all_mobiles():
    """إصلاح لمرة واحدة: يوحّد كل أرقام الموبايل المخزّنة (يرجّع الصفر الأول)."""
    with db.session() as s:
        n = 0
        for e in s.scalars(select(Employee)).all():
            fixed = norm_mobile(e.mobile)
            if fixed != _s(e.mobile):
                e.mobile = fixed; n += 1
        if n:
            s.commit()
        return n


def _mobile_quality(m):
    s = norm_mobile(m)
    if not s:
        return "ناقص"
    if len(s) == 11 and s.startswith("01") and s.isdigit():
        return "سليم"
    return "غلط"


def tasqeen_analysis(factory=None):
    """داش بورد تحليل التسكين — كل المقاييس من قاعدة الموظفين (مطابق لملف تسكين.xlsm)."""
    today = dt.date.today()
    with db.session() as s:
        q = select(Employee)
        emps = s.scalars(q).all()
    active = [e for e in emps if e.status != "suspended_final"]
    if factory and factory != "all":
        active = [e for e in active if e.factory == factory]
    deleted = sum(1 for e in emps if e.status == "suspended_final")

    ages, services = [], []
    males = females = aqd = bedoon = 0
    by_fac, by_dept, by_job, by_qual, by_qual_raw = {}, {}, {}, {}, {}
    nid_q = {"سليم": 0, "ناقص": 0, "غلط": 0, "مكرر": 0}
    mob_q = {"سليم": 0, "ناقص": 0, "غلط": 0}
    ins_q = {"سليم": 0, "ناقص": 0}
    seen_nid = set()

    for e in active:
        g = nid_gender(e.national_id)
        if g == "ذكر":
            males += 1
        elif g == "أنثى":
            females += 1
        is_aqd = "بدون" not in _s(e.contract)
        aqd += is_aqd; bedoon += (not is_aqd)
        a = age_from_nid(e.national_id, today)
        if a and 15 < a < 80:
            ages.append(a)
        sv = service_years(e.hire_date, today)
        if sv and 0 <= sv < 60:
            services.append(sv)
        grp = qual_group(e.education)
        bj = base_job(e.job) or "—"
        fac = e.factory or "مشترك"
        dept = e.form_emp or "—"

        f = by_fac.setdefault(fac, {"factory": fac, "total": 0, "aqd": 0, "bedoon": 0, "males": 0, "females": 0, "ages": [], "svc": []})
        f["total"] += 1; f["aqd"] += is_aqd; f["bedoon"] += (not is_aqd)
        f["males"] += (g == "ذكر"); f["females"] += (g == "أنثى")
        if a and 15 < a < 80: f["ages"].append(a)
        if sv and 0 <= sv < 60: f["svc"].append(sv)

        d = by_dept.setdefault(dept, {"dept": dept, "factory": fac, "total": 0, "aqd": 0, "bedoon": 0,
                                      "males": 0, "females": 0, "ages": [], "svc": [], "jobs": set()})
        d["total"] += 1; d["aqd"] += is_aqd; d["bedoon"] += (not is_aqd)
        d["males"] += (g == "ذكر"); d["females"] += (g == "أنثى"); d["jobs"].add(bj)
        if a and 15 < a < 80: d["ages"].append(a)
        if sv and 0 <= sv < 60: d["svc"].append(sv)

        j = by_job.setdefault(bj, {"job": bj, "total": 0, "depts": set(), "variants": {}})
        j["total"] += 1; j["depts"].add(dept)
        j["variants"][_s(e.job)] = j["variants"].get(_s(e.job), 0) + 1

        by_qual[grp] = by_qual.get(grp, 0) + 1
        raw = _s(e.education) or "غير مكتوب"
        by_qual_raw[raw] = by_qual_raw.get(raw, 0) + 1

        nq = _nid_quality(e.national_id, seen_nid); nid_q[nq] = nid_q.get(nq, 0) + 1
        if e.national_id.strip():
            seen_nid.add(e.national_id.strip())
        mob_q[_mobile_quality(e.mobile or e.phone)] += 1
        ins_q["سليم" if _s(e.insurance_no).strip() else "ناقص"] += 1

    n = len(active)
    _avg = lambda xs: round(sum(xs) / len(xs), 1) if xs else 0

    def _finish_group(dd, pct_base):
        out = []
        for v in dd.values():
            v["pct"] = round(v["total"] / pct_base * 100, 1) if pct_base else 0
            v["avg_age"] = _avg(v.pop("ages")); v["avg_svc"] = _avg(v.pop("svc"))
            if "jobs" in v:
                v["n_jobs"] = len(v.pop("jobs"))
            out.append(v)
        out.sort(key=lambda r: -r["total"])
        return out

    facs = _finish_group(by_fac, n)
    depts = _finish_group(by_dept, n)
    jobs = []
    for v in sorted(by_job.values(), key=lambda r: -r["total"]):
        variants = sorted(v["variants"].items(), key=lambda kv: -kv[1])
        jobs.append({"job": v["job"], "total": v["total"], "pct": round(v["total"] / n * 100, 1) if n else 0,
                     "n_depts": len(v["depts"]),
                     "variants": " | ".join(f"{k} ({c})" for k, c in variants[:6])})
    quals = [{"group": gname, "count": by_qual.get(gname, 0),
              "pct": round(by_qual.get(gname, 0) / n * 100, 1) if n else 0} for gname in QUAL_GROUPS if by_qual.get(gname)]
    quals_raw = [{"edu": k, "count": v, "pct": round(v / n * 100, 1) if n else 0}
                 for k, v in sorted(by_qual_raw.items(), key=lambda kv: -kv[1])]

    return {
        "total": n, "aqd": aqd, "bedoon": bedoon, "males": males, "females": females, "deleted": deleted,
        "avg_age": _avg(ages), "avg_svc": _avg(services),
        "n_depts": len(by_dept), "n_jobs": len(by_job),
        "nid_bad": nid_q["ناقص"] + nid_q["غلط"] + nid_q["مكرر"], "ins_bad": ins_q["ناقص"],
        "by_factory": facs, "by_dept": depts, "by_job": jobs, "by_qual": quals, "by_qual_raw": quals_raw,
        "quality": {"الرقم القومي": nid_q, "الموبايل": mob_q, "الرقم التأميني": ins_q},
    }


# ====== التغيير بالنطاق + التحريك الجماعي ======
def employees_in_scope(scope, value="", only_active=True):
    """قائمة معرّفات الموظفين حسب النطاق:
    all=الكل • factory=مصنع • dept=قسم • sub=قسم فرعي • code=كود • employee=id موظف."""
    with db.session() as s:
        q = select(Employee.id)
        if only_active:
            q = q.where(Employee.status == "active")
        v = _s(value).strip()
        if scope == "factory" and v and v != "all":
            q = q.where(Employee.factory == v)
        elif scope == "dept" and v:
            q = q.where(Employee.form_emp == v)
        elif scope == "sub" and v:
            q = q.where(Employee.sub_form_emp.like(f"%{v}%"))
        elif scope == "code" and v:
            q = q.where(Employee.code == v)
        elif scope == "codes" and v:
            import re as _re
            codes = [x.strip() for x in _re.split(r"[,،\s]+", v) if x.strip()]
            if codes:
                q = q.where(Employee.code.in_(codes))
        elif scope == "employee" and v:
            q = q.where(Employee.id == int(v))
        return [r[0] for r in s.execute(q).all()]


def departments(factory=None):
    with db.session() as s:
        q = select(Employee.form_emp).where(Employee.form_emp != "").distinct()
        if factory and factory != "all":
            q = q.where(Employee.factory == factory)
        return sorted(r[0] for r in s.execute(q).all() if r[0])


def preview_bulk_effect(day, scope, value, only_empty=True, only_active=True):
    """معاينة اللي هتتطبّق عليهم الحركة الجماعية في يوم."""
    ids = set(employees_in_scope(scope, value, only_active))
    with db.session() as s:
        have = {}
        if ids:
            for l in s.scalars(select(EmployeeEffect).where(
                    EmployeeEffect.date == day, EmployeeEffect.employee_id.in_(ids))).all():
                have[l.employee_id] = l.effect
        rows = []
        for e in s.scalars(select(Employee).where(Employee.id.in_(ids)).order_by(Employee.code)).all():
            cur = have.get(e.id, "")
            if only_empty and cur:
                continue
            rows.append({"id": e.id, "code": e.code, "name": e.name, "dept": e.form_emp,
                         "factory": e.factory, "current": cur or "— لا حركة —"})
        return rows


def bulk_employee_update(scope, value, changes, only_active=True):
    """تعديل جماعي لحقول الموظفين في نطاق. changes = dict اسم الحقل→القيمة. بيرجّع العدد."""
    ids = employees_in_scope(scope, value, only_active=only_active)
    allowed = {"factory", "form_emp", "sub_form_emp", "shift", "contract", "status"}
    changes = {k: v for k, v in (changes or {}).items() if k in allowed and v not in (None, "")}
    if not ids or not changes:
        return 0
    n = 0
    with db.session() as s:
        for obj in s.scalars(select(Employee).where(Employee.id.in_(ids))).all():
            for k, v in changes.items():
                setattr(obj, k, v)
            n += 1
        s.commit()
    try:
        log_action("تعديل جماعي للموظفين", f"{scope}={value}", str(changes))
    except Exception:
        pass
    return n


def bulk_set_effect(day, effect, scope, value, only_empty=True, shift="", user=""):
    """تطبيق حركة جماعية (غير مكلف/راحة/حضور/غياب…) على نطاق في يوم.
    only_empty=True يتجاهل اللي عندهم حركة (فالحضور بالكارت يفضل زي ما هو)."""
    rows = preview_bulk_effect(day, scope, value, only_empty)
    n = 0
    with db.session() as s:
        for r in rows:
            l = s.scalar(select(EmployeeEffect).where(
                EmployeeEffect.employee_id == r["id"], EmployeeEffect.date == day))
            if not l:
                l = EmployeeEffect(employee_id=r["id"], date=day, shift=shift or "الوردية الأولى"); s.add(l)
            elif only_empty:
                continue
            l.effect = effect; l.created_by = user
            n += 1
        s.commit()
    log_action("تحريك جماعي", f"{effect} — {scope}:{value or 'الكل'}", f"{day} — {n} موظف", user=user or None)
    return n


def assign_shift_scope(scope, value, d1, d2, shift, user="", only_active=True):
    """تعيين وردية لنطاق كامل (قسم/مصنع/قسم فرعي/كود) على فترة."""
    ids = employees_in_scope(scope, value, only_active)
    return assign_shift_range(ids, d1, d2, shift, user), len(ids)
