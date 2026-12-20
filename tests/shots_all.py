"""لقطة لكل صفحة في البرنامج (مراجعة التنسيق)"""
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
from sales import export_sales as ex
ex.set_rate(54.5, None, "mh"); ex.seed_price_rules_if_empty()
with db.session() as s_:
    eits = s_.scalars(select(Item).where(Item.meters_per_box > 0, Item.sorting.in_(["أول", "ثاني"]), Item.size == "60×60").limit(6)).all()
    ags = s_.scalars(select(Customer).where(Customer.kind == "export")).all()[:3]
for it in eits: sv.add_stock_move(it.id, 1, 9000, 6000, kind="رصيد")
edd = []
for k, ag in enumerate(ags):
    pe = cy.save_permit(dict(customer_id=ag.id, channel="export", currency="USD", rate=54.5),
                        [dict(code=eits[k].code, boxes=1800 - 400 * k, unit_price=2.60, vat_rate=0), dict(code=eits[k + 1].code, boxes=648, unit_price=2.60, vat_rate=0)], "مها")
    cy.instant_approve(pe, "مها"); _, d_ = cy.create_cps([pe], "أمين", car="ر س ق 5521", driver="سيد", country=ag.country or "السودان"); edd += d_
cy.save_shipping(edd[0], dict(container="عدد 1 سياره برى", port_discharge="ميناء الوصول قسطل", gross_weight="74.000", pallets="68"))
cy.export_issue_invoices(edd[:2], "مها"); cy.gate_exit(edd[:2], "الأمن"); cy.export_post_flag(edd[1:2], "سعر المتر 2.60 والقائمة 2.80", "المراجعة")
from sales.ui.main_window import MainWindow
w = MainWindow(u); w.resize(1500, 900); w.show(); app.processEvents()
seen = set()
for i, (name, page) in enumerate(list(w.pages.items())):
    if id(page) in seen: continue
    seen.add(id(page))
    w.go(name); app.processEvents()
    w.grab().save(f"{out}/p{i:02d}.png"); open(f"{out}/p{i:02d}.txt", "w").write(name); print(i, name)
