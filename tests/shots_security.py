import sys, os, tempfile, random
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from sales import db, services as sv, cycle as cy
from sales.ui import theme
app = QApplication([]); app.setLayoutDirection(Qt.RightToLeft); app.setStyleSheet(theme.QSS)
db.init("sqlite:///" + tempfile.mkdtemp() + "/s.db"); out = sys.argv[1]; os.makedirs(out, exist_ok=True)
sv.seed_items_if_empty(); sv.seed_customers_if_empty()
from sqlalchemy import select
from sales.models import Item, Customer
random.seed(5)
with db.session() as s:
    items = s.scalars(select(Item).where(Item.active == True, Item.meters_per_box > 0, Item.price > 0).limit(400)).all()  # noqa
    items = [i for i in items if i.size][:30]
    custs = s.scalars(select(Customer).where(Customer.kind != "export").limit(20)).all()
for it in items: sv.add_stock_move(it.id, 1, 9000, 6000, kind="رصيد افتتاحي")
sv.create_user("mh", "1234", full_name="محمد حازم نوار", is_admin=True); u = sv.login("mh", "1234")
dids = []
for k in range(10):
    lines = [dict(code=it.code, boxes=random.choice([20, 40, 60, 100])) for it in random.sample(items, 3)]
    pid = cy.save_permit(dict(customer_id=random.choice(custs).id), lines, "خالد", submit=True); cy.approve_permits([pid], "الحسابات")
    _, rem = cy.permit_remaining(pid)
    dids.append(cy.create_delivery(pid, {l["id"]: l["rem_boxes"] for l in rem}, "المخزن", car=random.choice(["ن ب ط 1234", "ر س ق 5521", "م ع 8890"]), driver="سيد حسن"))
cy.sales_issue(dids[:7], "المبيعات"); cy.gate_exit(dids[:7], "الأمن - بوابة 1")
from sales.ui.main_window import MainWindow
w = MainWindow(u); w.resize(1500, 900); w.show(); app.processEvents()
w.go("اعتماد خروج الشحنات"); app.processEvents(); w.grab().save(f"{out}/s1_security.png")
from sales.ui.deliveries_page import DailyDispatchDialog
d = DailyDispatchDialog(w); d.show(); app.processEvents(); d.grab().save(f"{out}/s2_daily.png")
print("ok")
