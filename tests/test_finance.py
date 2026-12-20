import datetime as dt
import pytest


def _cust(tmp_path):
    from sales import db, services as sv
    db.init("sqlite:///" + str(tmp_path / "s.db")); sv.seed_customers_if_empty()
    from sqlalchemy import select
    from sales.models import Customer
    with db.session() as s: return s.scalar(select(Customer).where(Customer.kind != "export")).id


def test_checks_lifecycle(tmp_path):
    from sales import services as sv, collections as col, finance as fin
    cid = _cust(tmp_path)
    before = sv.customer_balance(cid)["balance"]
    n = col.add_payment(cid, 2000, "mh", method="شيك", ref="C1", due_date=dt.date.today() + dt.timedelta(days=3))
    assert abs(sv.customer_balance(cid)["balance"] - (before - 2000)) < .01
    due = fin.checks("due"); assert len(due) == 1 and due[0]["state"] == "تحت التحصيل" and due[0]["days"] == 3
    assert fin.checks_due_alert() == 1 and fin.checks_stats()["due_amount"] == 2000
    pid = due[0]["id"]
    fin.set_check(pid, "محصّل", "mh"); assert fin.checks("cashed") and not fin.checks("due")
    assert abs(sv.customer_balance(cid)["balance"] - (before - 2000)) < .01   # لسه مخصوم (اتحصّل فعلاً)
    n2 = col.add_payment(cid, 500, "mh", method="شيك", ref="C2", due_date=dt.date.today())
    pid2 = fin.checks("due")[0]["id"]; fin.set_check(pid2, "مرتد", "mh", "رصيد مش كفاية")
    assert fin.checks("bounced") and abs(sv.customer_balance(cid)["balance"] - (before - 2000)) < .01  # المرتد رجع


def test_cashbox_and_expenses(tmp_path):
    from sales import services as sv, collections as col, finance as fin
    cid = _cust(tmp_path)
    assert fin.cash_balance() == 0
    col.add_payment(cid, 10000, "mh", method="نقدي")          # وارد خزنة
    col.add_payment(cid, 5000, "mh", method="تحويل بنكي")     # مش بيدخل الخزنة
    assert fin.cash_balance() == 10000
    fin.add_expense("كهرباء ومياه", 1500, "mh", method="نقدي")
    fin.add_expense("إيجار", 8000, "mh", method="بنك")        # بنك مش بيأثر على الخزنة
    assert fin.cash_balance() == 8500
    fin.add_cash("منصرف", 3000, "إيداع في البنك", "mh")
    assert fin.cash_balance() == 5500
    with pytest.raises(ValueError): fin.add_expense("", 100, "mh")
    with pytest.raises(ValueError): fin.add_cash("وارد", 0, "x", "mh")
    led = fin.cash_ledger(dt.date.today(), dt.date.today())
    assert led[-1]["bal"] == 5500 and any("كهرباء" in r["desc"] for r in led)
    eid = fin.expenses_list()[0]["id"]; fin.cancel_expense(eid, "غلط", "mh")   # يلغي الإيجار (بنك) → الخزنة ما تتغيرش
    assert fin.cash_balance() == 5500
