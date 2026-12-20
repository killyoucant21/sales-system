"""لقطات الاقتراحات التسعة"""
import sys, os, tempfile, random, datetime as dt
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import QApplication
from sales import db, services as sv, cycle as cy, audit, export_sales as ex
from sales.ui import theme
app = QApplication([]); app.setLayoutDirection(Qt.RightToLeft); app.setStyleSheet(theme.QSS)
tmp = tempfile.mkdtemp(); os.environ["APPDATA"] = tmp
db.init("sqlite:///" + db.db_path()); out = sys.argv[1]; os.makedirs(out, exist_ok=True)
audit.install()
sv.seed_items_if_empty(); sv.seed_customers_if_empty(); ex.set_rate(54.5, None, "mh")
sv.create_user("mh", "1234", full_name="محمد حازم نوار", is_admin=True); u = sv.login("mh", "1234"); audit.CURRENT = "mh"
audit.log("mh", "تسجيل دخول")
from sqlalchemy import select
from sales.models import Item, Customer
random.seed(3)
with db.session() as s:
    items = s.scalars(select(Item).where(Item.meters_per_box > 0, Item.price > 0).limit(30)).all()
    custs = s.scalars(select(Customer).where(Customer.kind != "export").limit(10)).all()
    for it in items[:5]: s.get(Item, it.id).min_stock = 8000
    s.get(Customer, custs[0].id).credit_limit = 5000; s.commit()
for it in items[:12]: sv.add_stock_move(it.id, 1, 6000, 4000, kind="رصيد")
ids = []
for k in range(6):
    pid = cy.save_permit(dict(customer_id=custs[k % 4].id), [dict(code=items[k].code, boxes=random.choice([20, 40, 60]))], random.choice(["خالد", "محمود"]), submit=True); ids.append(pid)
cy.approve_permits(ids[1:], "حسام", override=True)
for pid in ids[1:]:
    _, rem = cy.permit_remaining(pid); d = cy.create_delivery(pid, {l["id"]: l["rem_boxes"] for l in rem}, "أمين")
    cy.sales_issue([d], "خالد"); cy.gate_exit([d], "الأمن"); cy.review_approve([d], "المراجعة")
from sales import autobackup as ab
ab.run_now("mh")
from sales.ui.main_window import MainWindow
w = MainWindow(u); w.resize(1500, 900); w.show(); app.processEvents()
def go(name, fn):
    w.go(name); app.processEvents(); w.grab().save(f"{out}/{fn}.png")
rp = w.pages["التقارير"]
for k, nm in enumerate(["تقرير آخر اليوم (بالوردية)", "مقارنة شهرية", "كشف حساب عميل", "نقص المخزون (تحت حد الطلب)", "تقرير تسليم الوردية"]):
    w.go("التقارير"); rp.kind.setCurrentText(nm)
    if nm == "كشف حساب عميل": rp.code.setText(custs[1].name); rp.d1.setDate(QDate.currentDate().addDays(-30))
    rp.run(); app.processEvents(); w.grab().save(f"{out}/r{k}.png")
go("سجل الحركات", "audit")
w.go("الإعدادات"); app.processEvents(); w.grab().save(f"{out}/settings.png")
ap = w.pages["اعتماد تصاريح البيع المحلي"]; w.go("اعتماد تصاريح البيع المحلي"); ap.reload(); app.processEvents(); w.grab().save(f"{out}/credit.png")
w.show_alerts = w.show_alerts
print("ok")
