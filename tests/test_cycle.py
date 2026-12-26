import datetime as dt
import pytest
from sales import db, services as sv, cycle as cy
from sales.models import Customer, Item


@pytest.fixture()
def env(tmp_path):
    db.init("sqlite:///" + str(tmp_path / "t.db"))
    with db.session() as s:
        c = Customer(name="احمد عبد العزيز", governorate="القاهرة", credit_limit=100000); s.add(c)
        i1 = Item(code="F31", name="فاشون 106", size="60.5x60.5", sorting="تجاري", kind="أرضيات", meters_per_box=1.46, price=100)
        i2 = Item(code="V11", name="6064", size="60x60", sorting="أول", kind="حوائط", meters_per_box=1.44, price=200)
        s.add_all([i1, i2]); s.commit()
        cid, a, b = c.id, i1.id, i2.id
    sv.add_stock_move(a, 1, 1000, 700, kind="رصيد افتتاحي")
    return cid, a, b


def test_full_cycle(env):
    cid, a, b = env
    pid = cy.save_permit(dict(customer_id=cid), [dict(code="F31", boxes=315, tone="A56"), dict(code="V11", boxes=10)], "sales")
    p = cy.get_permit(pid)
    assert p.number == "Pe-1" and p.lines[0].qty == 459.9 and p.meters == 474.3
    assert p.total == round((459.9 * 100 + 14.4 * 200) * 1.14, 2)
    with pytest.raises(ValueError): cy.create_delivery(pid, {p.lines[0].id: 5})   # لسه مش معتمد
    cy.submit_permits([pid]); assert cy.approve_permits([pid], "acc") == 1
    _, rem = cy.permit_remaining(pid)
    did = cy.create_delivery(pid, {rem[0]["id"]: 100}, "store", car="ن ب 123")
    d = cy.get_delivery(did)
    assert d.number == "De-1" and d.cp_number == "CP-1" and d.lines[0].qty == 146.0
    assert cy.get_permit(pid).status == cy.P_PARTIAL
    assert sv.item_balance(a) == pytest.approx(1000 - 146)
    with pytest.raises(ValueError): cy.create_delivery(pid, {rem[0]["id"]: 300})
    did2 = cy.create_delivery(pid, {rem[0]["id"]: 215, rem[1]["id"]: 10}, "store")
    assert cy.get_permit(pid).status == cy.P_DONE
    assert cy.get_delivery(did2).lines[0].qty == round(459.9 - 146, 2)
    cy.cancel_delivery(did2)
    assert cy.get_permit(pid).status == cy.P_PARTIAL and sv.item_balance(a) == pytest.approx(854)
    # المخزن ← المبيعات (إذن التسليم + الفاتورة) ← الأمن ← المراجعة
    assert cy.get_delivery(did).status == cy.D_ISSUED
    assert cy.gate_exit([did], "gate") == 0          # لسه المبيعات مطلّعتش إذن التسليم والفاتورة
    assert cy.sales_issue([did], "sales") == ["A-1"]
    d = cy.get_delivery(did); assert d.status == cy.D_WAIT and d.invoice.status == "مسودة"
    assert sv.queue_eta([d.invoice_id])["queued"] == 0       # مش بتتبعت للضرائب قبل المراجعة
    assert cy.review_approve([did]) == 0           # لسه مخرجتش
    assert cy.gate_exit([did], "gate") == 1
    with pytest.raises(ValueError): cy.review_return([did], "")
    assert cy.review_return([did], "الكمية مش مطابقة", "rev") == 1 and cy.get_delivery(did).status == cy.D_FIX
    cy.sales_issue([did], "sales"); assert cy.get_delivery(did).status == cy.D_OUT     # اتعدّلت ورجعت للمراجعة
    assert cy.review_approve([did], "rev") == 1
    d = cy.get_delivery(did); assert d.status == cy.D_APPROVED and d.invoice.status == "مسودة"   # المراجعة بتعتمد بس
    cy.issue_invoices([did], "inv")        # الفاتورة النهائية خطوة منفصلة بعد المراجعة
    d = cy.get_delivery(did); assert d.status == cy.D_INVOICED and d.invoice.number == "A-1" and d.invoice.status == "نهائية"
    assert sv.item_balance(a) == pytest.approx(854)          # مفيش خصم تاني
    assert sv.customer_balance(cid)["balance"] == d.total
    sv.set_status(d.invoice_id, "ملغاة")
    assert cy.get_delivery(did).status == cy.D_ISSUED and sv.item_balance(a) == pytest.approx(854)
    rows, st = cy.items_inquiry("F31")
    assert st["boxes"] == 100 and st["deliveries"] == 1
    assert cy.delivery_stats()["issued"] == 1           # بعد إلغاء الفاتورة الإذن رجع للمبيعات


def test_prices_and_reject(env):
    cid, a, b = env
    pv = cy.price_preview("inc_pct", 10, kind="أرضيات")
    assert len(pv) == 1 and pv[0]["new"] == 110
    n, _ = cy.price_apply(pv, "inc_pct", 10, "boss"); assert n == 1
    assert cy.price_log()[0]["old"] == 100 and cy.price_log_count() == 1
    pid = cy.save_permit(dict(customer_id=cid), [dict(code="F31", boxes=1)], submit=True)
    assert cy.get_permit(pid).lines[0].unit_price == 110
    cy.reject_permit(pid, "السعر غلط")
    assert cy.get_permit(pid).status == cy.P_REJECTED
    cy.save_permit(dict(customer_id=cid), [dict(code="F31", boxes=2)], permit_id=pid)
    cy.delete_permit(pid)
    st = cy.item_stats(); assert st["floors"] == 1 and st["walls"] == 1


def test_cash_cycle(env):
    cid, a, b = env
    pid = cy.save_permit(dict(customer_id=cid, channel="cash", payment="نقدي", sale_type="عينات"), [dict(code="F31", boxes=10)], "cashier")
    cy.instant_approve(pid, "cashier")
    p = cy.get_permit(pid); assert p.status == cy.P_APPROVED and p.sale_type == "عينات" and p.approved_by == "cashier"
    assert cy.permits_list(channel="local") == [] and len(cy.permits_list(channel="cash")) == 1
    ready = cy.permits_list(None, None, "", "", None, statuses=[cy.P_APPROVED])        # المخزن بيشوف كل الأنواع
    assert ready[0]["channel_name"] == "نقدي"
    _, rem = cy.permit_remaining(pid)
    did = cy.create_delivery(pid, {rem[0]["id"]: 10}, "store")
    assert cy.deliveries_list(channel=None)[0]["channel_name"] == "نقدي"
    cy.sales_issue([did], "cash"); cy.gate_exit([did], "gate")
    assert cy.delivery_stats(channel="cash")["out"] == 1 and cy.delivery_stats(channel="local")["out"] == 0
    cy.review_approve([did], "rev")
    assert cy.get_delivery(did).status == cy.D_APPROVED       # المراجعة بتعتمد بس
    cy.issue_invoices([did], "inv")
    assert cy.get_delivery(did).status == cy.D_INVOICED
    with pytest.raises(ValueError): cy.instant_approve(pid, "x")


def test_daily_dispatch_and_whatsapp(env):
    cid, a, b = env
    from sales import db
    from sales.models import Customer
    with db.session() as s:
        c = s.get(Customer, cid); c.phone = "0100 123 4567"; s.commit()
    pid = cy.save_permit(dict(customer_id=cid), [dict(code="F31", boxes=10)], "x", submit=True); cy.approve_permits([pid], "acc")
    _, rem = cy.permit_remaining(pid)
    did = cy.create_delivery(pid, {rem[0]["id"]: 10}, "store", car="ن ب 1", driver="سيد")
    assert cy.daily_dispatch()["rows"] == []                 # لسه مخرجش
    cy.sales_issue([did], "s"); cy.gate_exit([did], "gate")
    d = cy.daily_dispatch()
    assert d["deliveries"] == 1 and d["total"]["boxes"] == 10 and d["total"]["total"] > 0
    assert sum(d["total"][k] for k in cy.SORT_COLS) == d["total"]["total"]
    url, phone = cy.whatsapp_link(did)
    assert phone == "201001234567" and url.startswith("https://wa.me/201001234567?text=")
    assert cy._sort_key("ثانى") == "ثاني" and cy._sort_key("تجاري") == "تجاري" and cy._sort_key("") == "أول"


def test_alert_counts(tmp_path):
    from sales import db, cycle as cy
    db.init("sqlite:///" + str(tmp_path / "al.db"))
    c = cy.alert_counts(); assert set(c) == {k for k, *_ in cy.ALERTS} and not any(c.values())
    assert cy.alerts() == []
    assert cy.alerts(visible_pages=set()) == []


def test_eta_target_and_dashboard(tmp_path):
    import pytest
    from sales import db, services as sv
    db.init("sqlite:///" + str(tmp_path / "eta.db"))
    assert sv.eta_target()["env"] == "preprod"
    sv.create_user("clerk", "1234", full_name="موظف"); u = sv.login("clerk", "1234")
    with pytest.raises(PermissionError): sv.set_eta_target("فينيسيا", "prod", u)
    sv.set_eta_target("فاروق مصطفى محمد", "preprod", u)
    assert sv.eta_target() == dict(company="فاروق مصطفى محمد", env="preprod")
    k = sv.eta_dashboard("preprod"); assert k["today_total"] == 0 and k["pending"] == 0 and k["rejected"] == 0


def test_check_rows_helpers():
    import os; os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication, QTableWidget, QTableWidgetItem
    from PySide6.QtCore import Qt
    app = QApplication.instance() or QApplication([])
    from sales.ui import cycle_widgets as cw
    t = QTableWidget(3, 1)
    for r in range(3): t.setItem(r, 0, QTableWidgetItem(str(r)))
    cw.make_checkable(t.item(0, 0)); cw.make_checkable(t.item(2, 0), True)
    bar = cw.CheckBar(t); bar.update(); assert bar.n.text().endswith("1 من 2")
    cw.set_all_checked(t, True); assert cw.checked_rows(t) == [0, 2]


def test_review_shifts(tmp_path):
    import datetime as dt
    from sales import db, services as sv
    db.init("sqlite:///" + str(tmp_path / "s.db"))
    sv.create_user("admin", "1234", is_admin=True)
    uid = sv.create_user("night", "1234", "موظف الوردية التانية", perms=["delivery_review"])
    sv.update_user(uid, review_shifts=[2])
    u = sv.login("night", "1234")
    at = lambda h, m: dt.datetime(2026, 12, 20, h, m)
    assert sv.current_shift(at(7, 30)) == 1 and sv.current_shift(at(15, 0)) == 2 and sv.current_shift(at(22, 30)) == 3 and sv.current_shift(at(3, 0)) == 3
    # مفيش تقييد بالوردية بعد كده — الصلاحية بتشتغل في أي وقت حتى لو اتسجّلت ورديات للموظف (للعرض بس)
    assert sv.can(u, "delivery_review", at(10, 0)) and sv.can(u, "delivery_review", at(16, 0)) and sv.can(u, "delivery_review", at(23, 0))
    assert sv.has_perm(u, "delivery_review")
    sv.update_user(uid, review_shifts=[]); u = sv.login("night", "1234")
    assert sv.can(u, "delivery_review", at(10, 0))


def test_audit_log(tmp_path):
    from sales import db, services as sv, cycle as cy, audit
    db.init("sqlite:///" + str(tmp_path / "s.db"))
    audit.install(); audit.CURRENT = "mh"
    sv.seed_items_if_empty(); sv.seed_customers_if_empty()
    from sqlalchemy import select
    from sales.models import Item, Customer
    with db.session() as s:
        it = s.scalar(select(Item).where(Item.meters_per_box > 0, Item.price > 0)); c = s.scalar(select(Customer).where(Customer.kind != "export"))
    pid = cy.save_permit(dict(customer_id=c.id), [dict(code=it.code, boxes=10)], "خالد", submit=True)
    cy.approve_permits([pid], "حسام")
    try: cy.reject_permit(999999, "x", "حسام")
    except Exception: pass
    sv.create_user("emp", "1234")
    rows = audit.rows()
    acts = [r["action"] for r in rows]
    assert "حفظ تصريح" in acts and "اعتماد تصاريح" in acts and "إنشاء مستخدم" in acts
    assert any(r["user"] == "حسام" for r in rows) and any(r["user"] == "mh" and r["action"] == "إنشاء مستخدم" for r in rows)
