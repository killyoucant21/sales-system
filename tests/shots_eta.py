"""لقطات الفواتير الإلكترونية وحسابات الضرائب"""
import sys, os, random, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from sales import db, services as sv, cycle as cy
from sales.ui import theme
app = QApplication([]); app.setLayoutDirection(Qt.RightToLeft); app.setStyleSheet(theme.QSS)
db.init("sqlite:///" + tempfile.mkdtemp() + "/s.db"); out = sys.argv[1]; os.makedirs(out, exist_ok=True)
sv.seed_items_if_empty(); sv.seed_customers_if_empty(); sv.seed_export_agents_if_empty()
from sqlalchemy import select
from sales.models import Item, Customer
random.seed(7)
with db.session() as s:
    items = s.scalars(select(Item).where(Item.active == True, Item.meters_per_box > 0, Item.price > 0).limit(300)).all()  # noqa
    custs = s.scalars(select(Customer).where(Customer.kind != "export").limit(30)).all()
for it in items[:25]: sv.add_stock_move(it.id, 1, 5000, 3000, kind="رصيد افتتاحي")
sv.create_user("mh", "1234", full_name="محمد حازم نوار", is_admin=True); u = sv.login("mh", "1234")
cash = []
for k in range(9):
    lines = [dict(code=it.code, boxes=random.choice([5, 12, 20, 40]), tone=random.choice(["A12", "", "B04"])) for it in random.sample(items[:25], random.randint(1, 3))]
    pid = cy.save_permit(dict(customer_id=random.choice(custs).id, channel="cash", payment="نقدي",
                              sale_type=random.choice(["بيع عادي", "بيع عادي", "دعاية وإعلان", "عينات"])), lines, random.choice(["خالد", "محمود سعيد"]))
    if k > 1: cy.instant_approve(pid, "المحاسب")
    cash.append(pid)
loc = []
for k in range(4):
    pid = cy.save_permit(dict(customer_id=random.choice(custs).id), [dict(code=items[k].code, boxes=60)], "خالد", submit=True); loc.append(pid)
cy.approve_permits(loc, "حسام (الحسابات)")
dids = []
for pid in cash[2:6] + loc[:2]:
    _, rem = cy.permit_remaining(pid)
    dids.append(cy.create_delivery(pid, {l["id"]: l["rem_boxes"] for l in rem}, "أمين المخزن", car=random.choice(["ن ب ط 1234", "ر س ق 5521"]), driver="سيد حسن"))
cy.sales_issue(dids[:3], "المبيعات"); cy.gate_exit(dids[:3], "الأمن - بوابة 1"); cy.review_approve(dids[:2], "المراجعة")
import datetime as dt
cy.review_approve(dids[:3], "المراجعة")
for k in range(5):
    pid = cy.save_permit(dict(customer_id=custs[k].id), [dict(code=items[k].code, boxes=10)], "خالد", submit=True)
    cy.approve_permits([pid], "حسام"); _, rem = cy.permit_remaining(pid)
    d = cy.create_delivery(pid, {l["id"]: l["rem_boxes"] for l in rem}, "أمين", car="ن ب ط 1", driver="سيد")
    cy.sales_issue([d], "المبيعات"); cy.gate_exit([d], "الأمن"); cy.review_approve([d], "م")
from sales.models import Invoice
from sqlalchemy import select
sts = ["Valid", "Valid", "Submitted", "Invalid", "في الانتظار", "", "Valid", ""]
with db.session() as s:
    for inv, st in zip(s.scalars(select(Invoice).order_by(Invoice.id)), sts):
        inv.eta_status = st
        if st in ("Valid", "Submitted", "Invalid"): inv.eta_env = "preprod"; inv.eta_sent_at = dt.datetime.now(); inv.eta_uuid = "R7X2K9" + str(inv.id) * 4
        if st == "Invalid": inv.eta_error = "BR-01: كود GS1 غلط في السطر 2"
    s.commit()
sv.set_eta_target("فاروق مصطفى محمد", "preprod")
from sales.ui.main_window import MainWindow
w = MainWindow(u); w.resize(1500, 900); w.show(); app.processEvents()
w.go("الفواتير الإلكترونية"); app.processEvents()
pg0 = w.pages["الفواتير الإلكترونية"]
from PySide6.QtCore import Qt as _Q
for r in range(pg0.t.rowCount()):
    it = pg0.t.item(r, 0)
    if it.data(_Q.CheckStateRole) is not None and r in (0, 2): it.setCheckState(_Q.Checked)
app.processEvents(); w.grab().save(f"{out}/t1_eta_test.png")
pg = w.pages["الفواتير الإلكترونية"]; sv.set_eta_target("فاروق مصطفى محمد", "prod"); pg.envb["prod"].setChecked(True); pg._paint_target(); pg.reload(); app.processEvents()
w.grab().save(f"{out}/t2_eta_live.png")
w.go("حسابات الضرائب"); app.processEvents(); w.grab().save(f"{out}/t3_accounts.png")
w.go("الفواتير الإلكترونية"); pg.tabs.setCurrentIndex(1); app.processEvents(); w.grab().save(f"{out}/t4_excel.png")
pg.tabs.setCurrentIndex(0); pg.kindsel.b["export"].click(); app.processEvents(); w.grab().save(f"{out}/t5_export_only.png")
print("ok")
