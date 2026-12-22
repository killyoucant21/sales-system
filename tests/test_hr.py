# -*- coding: utf-8 -*-
"""اختبارات الشؤون الإدارية (HR)."""
import datetime as dt, tempfile, os
import pytest
from sales import db, hr


@pytest.fixture
def freshdb(tmp_path):
    db.init(f"sqlite:///{tmp_path}/hr.db")
    uploads = "/mnt/user-data/uploads/766dcfa5-______2026_.xlsx"
    if os.path.exists(uploads):
        hr.import_tasqeen(uploads)
    return db


def test_cycle_bounds():
    # دورة 1/2027 = 21 ديسمبر 2026 → 20 يناير 2027
    s, e = hr.cycle_bounds(2027, 1)
    assert s == dt.date(2026, 12, 21) and e == dt.date(2027, 1, 20)


def test_salary_total_and_lock(freshdb):
    eid = hr.save_employee({"code": "T001", "name": "تجريبي", "form_emp": "الإدارة"})
    ok, _ = hr.save_salary(eid, {"shamel": 3000, "adaa": 500, "arbah": 400, "tamayoz": 600, "shahri": 200},
                           user="u", is_admin=False)
    assert ok
    sal = hr.get_salary(eid)
    assert sal["total"] == 4500.0 and sal["shahri"] == 200.0   # الشهري مش في الإجمالي
    # تعديل بدون تصريح يترفض
    ok2, _ = hr.save_salary(eid, {"shamel": 3500}, user="u", is_admin=False)
    assert not ok2
    # تنبيه مفيش لسه (اترفض)
    # تصريح واعتماد
    hr.request_salary_permit(eid, "u")
    pid = hr.salary_permits("pending")[0]["id"]
    hr.approve_salary_permit(pid, "admin")
    ok3, _ = hr.save_salary(eid, {"shamel": 3500}, user="u", is_admin=False)
    assert ok3
    assert any(a["new"] == 3500.0 for a in hr.salary_alerts())


def test_third_shift_one_hour(freshdb):
    # الوردية الثالثة = إضافي بالدورة التقويمية (1 → 30/31)
    eid = hr.save_employee({"code": "T002", "name": "ليلي", "form_emp": "كهرباء فينيسيا 1"})
    for d in range(5):
        hr.set_effect(eid, dt.date(2026, 12, 1 + d), "حضور", shift="الوردية الثالثة")
    r = hr.third_shift_report(2026, 12)  # ديسمبر التقويمي 1 → 31
    row = [x for x in r["rows"] if x["code"] == "T002"][0]
    assert row["nights"] == 5 and row["hours"] == 5.0   # ساعة لكل ليلة


def test_lateness_calc(freshdb):
    from sales.models import EmployeeEffect
    eid = hr.save_employee({"code": "T010", "name": "متأخر", "form_emp": "الإدارة"})
    with db.session() as s:
        # بدء احتساب التأخير للوردية الأولى = 08:15 (مطلق، من ضبط الماكينة)
        s.add(EmployeeEffect(employee_id=eid, date=dt.date(2026, 12, 1), effect="حضور", shift="الوردية الأولى", log_in="08:40"))
        s.add(EmployeeEffect(employee_id=eid, date=dt.date(2026, 12, 2), effect="حضور", shift="الوردية الأولى", log_in="08:05"))
        s.commit()
    hr.compute_lateness(2026, 12)
    with db.session() as s:
        from sqlalchemy import select
        rows = {l.date: l.late_minutes for l in s.scalars(select(EmployeeEffect).where(EmployeeEffect.employee_id == eid)).all()}
    assert rows[dt.date(2026, 12, 1)] == 25   # 8:40 - 8:15 = 25
    assert rows[dt.date(2026, 12, 2)] == 0    # 8:05 قبل بداية الاحتساب


def test_gate_and_late_from(freshdb):
    # تعديل مواعيد وردية والتأكد إن التأخير بيتحسب من الساعة الجديدة + البوابة بتقفل
    hr.set_gate_settings({"الوردية الأولى": {"entry_open": "07:00", "late_from": "08:00",
                                              "entry_close": "09:00", "exit_open": "14:00", "exit_close": "16:00"}})
    assert hr.late_from_times()["الوردية الأولى"] == "08:00"
    assert hr.gate_open_for("الوردية الأولى", "08:30")[0] is True
    assert hr.gate_open_for("الوردية الأولى", "12:00")[0] is False


def test_card_swipe(freshdb):
    eid = hr.save_employee({"code": "T003", "name": "كارت", "form_emp": "الإدارة"})
    cc = hr.gen_card_code()
    ok, _ = hr.set_card(eid, cc)
    assert ok and len(cc) == 10
    emp = hr.swipe_card(cc, "ST-1", "حضور")
    assert emp and emp["code"] == "T003"
    assert len(hr.recent_swipes()) >= 1


def test_shift_matrix_import_and_report(freshdb, tmp_path):
    import openpyxl
    from sqlalchemy import select as _sel
    from sales.models import Employee
    with db.session() as s:
        s.add(Employee(code="700", name="عامل ليلي", factory="فينيسيا 1")); s.commit()
    # مصفوفة شهرية: كود + أيام (3,3,ر,1 = أربع خلايا صالحة)
    p = tmp_path / "m.xlsx"; wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["كود الموظف"] + [str(i) for i in range(1, 32)])
    ws.append(["700"] + ["3", "3", "ر", "1"] + [""] * 27)
    wb.save(p)
    n = hr.import_shifts(str(p), mode="replace", fmt="auto", year=2026, month=12)
    assert n == 4
    st = hr.shift_stats()
    assert st["total"] == 4
    # replace مايكررش
    hr.import_shifts(str(p), mode="replace", fmt="matrix", year=2026, month=12)
    assert hr.shift_stats()["total"] == 4
    # معاينة الحذف بتجمّع الأنواع
    import datetime as dt2
    mm = hr.shifts_matching(dt2.date(2026, 12, 1), dt2.date(2026, 12, 31))
    assert sum(mm["counts"].values()) == len(mm["rows"])


def test_bulk_effect_scope(freshdb):
    import datetime as dt2
    from sales.models import Employee
    DEPT = "قسم_اختبار_التحريك"
    with db.session() as s:
        for i in range(6):
            s.add(Employee(code=f"BK{i}", name=f"ع{i}", factory="فينيسيا 1", form_emp=DEPT, status="active"))
        s.commit()
    ids = hr.employees_in_scope("dept", DEPT)
    assert len(ids) == 6
    day = dt2.date(2026, 12, 25)
    hr.set_effect(ids[0], day, "حضور", user="t")   # واحد حضر
    prev = hr.preview_bulk_effect(day, "dept", DEPT, only_empty=True)
    assert len(prev) == 5
    n = hr.bulk_set_effect(day, "غير مكلف", "dept", DEPT, only_empty=True, user="t")
    assert n == 5
    from sqlalchemy import select as _s2
    from sales.models import EmployeeEffect
    with db.session() as s:
        l = s.scalar(_s2(EmployeeEffect).where(EmployeeEffect.employee_id == ids[0], EmployeeEffect.date == day))
        assert l.effect == "حضور"   # اللي حضر فضل زي ما هو


def test_excel_import_framework(freshdb):
    import openpyxl, tempfile, os
    from sales.models import Employee
    with db.session() as s:
        s.add(Employee(code="IMP1", name="موجود", factory="ف1", form_emp="قسم", status="active")); s.commit()
    # ملف مؤثرات: صف سليم + كود مش موجود + حركة غلط
    head, ex, val = hr.import_template_data("effects")
    wb = openpyxl.Workbook(); ws = wb.active; ws.append(head)
    ws.append(["IMP1", "2026-12-20", "حضور", "الوردية الأولى", "0"])
    ws.append(["NOPE", "2026-12-20", "حضور", "", "0"])
    ws.append(["IMP1", "2026-12-21", "طيران", "", "0"])
    p = os.path.join(tempfile.mkdtemp(), "e.xlsx"); wb.save(p)
    parsed = hr.parse_import(p, "effects")
    assert [r["ok"] for r in parsed] == [True, False, False]
    assert "مش موجود" in parsed[1]["error"]
    assert "مش من القيم المسموحة" in parsed[2]["error"]
    res = hr.apply_import("effects", parsed, "both", "t")
    assert res["added"] == 1 and res["skipped"] == 2 and len(res["errors"]) == 2
    # موظفين: تحديث الموجود + إضافة جديد
    head2, _ex2, _v2 = hr.import_template_data("employees")
    wb2 = openpyxl.Workbook(); ws2 = wb2.active; ws2.append(head2)
    ws2.append(["IMP1", "اسم جديد"] + [""] * (len(head2) - 2))
    ws2.append(["IMP2", "موظف تاني", "ف1", "قسم"] + [""] * (len(head2) - 4))
    p2 = os.path.join(tempfile.mkdtemp(), "emp.xlsx"); wb2.save(p2)
    r2 = hr.apply_import("employees", hr.parse_import(p2, "employees"), "both", "t")
    assert r2["added"] == 1 and r2["updated"] == 1
