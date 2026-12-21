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
    eid = hr.save_employee({"code": "T002", "name": "ليلي", "form_emp": "كهرباء فينيسيا 1"})
    for d in range(5):
        hr.set_effect(eid, dt.date(2026, 11, 25 + d), "حضور", shift="الوردية الثالثة")
    r = hr.third_shift_report(2026, 12)  # 21 نوف - 20 ديس
    row = [x for x in r["rows"] if x["code"] == "T002"][0]
    assert row["nights"] == 5 and row["hours"] == 5.0   # ساعة لكل ليلة


def test_card_swipe(freshdb):
    eid = hr.save_employee({"code": "T003", "name": "كارت", "form_emp": "الإدارة"})
    cc = hr.gen_card_code()
    ok, _ = hr.set_card(eid, cc)
    assert ok and len(cc) == 10
    emp = hr.swipe_card(cc, "ST-1", "حضور")
    assert emp and emp["code"] == "T003"
    assert len(hr.recent_swipes()) >= 1
