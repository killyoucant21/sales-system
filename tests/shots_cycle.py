"""لقطات شاشة للدورة المستندية ببيانات تجريبية"""
import sys, os, random, datetime as dt
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from sales import db, services as sv, cycle as cy
from sales.ui import theme
app = QApplication([]); app.setLayoutDirection(Qt.RightToLeft); app.setStyleSheet(theme.QSS)
import tempfile; db.init("sqlite:///" + tempfile.mkdtemp() + "/s.db")
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
sv.seed_items_if_empty(); sv.seed_customers_if_empty()
from sqlalchemy import select
from sales.models import Item, Customer
random.seed(4)
with db.session() as s:
    items = s.scalars(select(Item).where(Item.active == True, Item.meters_per_box > 0, Item.price > 0).limit(400)).all()  # noqa
    custs = s.scalars(select(Customer).limit(40)).all()
    for c, g in zip(custs, ["القاهرة", "أسيوط", "الجيزة", "سوهاج", "المنيا", "الإسكندرية", "الشرقية", "قنا"] * 5):
        if not c.governorate: c.governorate = g
    s.commit()
for it in random.sample(items, 30): sv.add_stock_move(it.id, 1, 5000, 3000, kind="رصيد افتتاحي")
sv.create_user("mh", "1234", full_name="محمد حازم نوار", is_admin=True); u = sv.login("mh", "1234")
tones = ["A56", "A12", "B04", "", "C33"]
pids = []
for k in range(14):
    c = random.choice(custs); lines = [dict(code=it.code, boxes=random.choice([8, 40, 90, 120, 315, 384]), tone=random.choice(tones)) for it in random.sample(items[:30], random.randint(1, 4))]
    pids.append(cy.save_permit(dict(customer_id=c.id), lines, random.choice(["خالد عبد الناصر", "محمود سعيد", "أحمد علي"]), submit=k > 1))
cy.approve_permits(pids[2:11], "حسام (الحسابات)")
dids = []
for pid in pids[2:10]:
    _, rem = cy.permit_remaining(pid)
    dids.append(cy.create_delivery(pid, {l["id"]: l["rem_boxes"] for l in rem}, "أمين المخزن", car=random.choice(["ن ب ط 1234", "ر س ق 5521", "م ع 7781"]),
                                   driver=random.choice(["محمد الجمال", "سيد حسن", "عمرو فتحي"])))
cy.sales_issue(dids[:6], "المبيعات"); cy.gate_exit(dids[:6], "الأمن - بوابة 1"); cy.review_approve(dids[:3], "المراجعة")
from sales.ui.main_window import MainWindow
w = MainWindow(u); w.resize(1440, 860); w.show(); app.processEvents()
def shot(name, fn):
    w.go(name); app.processEvents(); app.processEvents(); w.grab().save(f"{out}/{fn}.png")
for i, (n, f) in enumerate((("تصاريح البيع", "01_permits"), ("اعتماد التصاريح", "03_approval"), ("المخزن: الصرف والتسليم", "04_warehouse"),
                            ("بوابة الأمن", "06_security"), ("مراجعة إذون التسليم", "07_review"), ("استعلام منصرف الأصناف بإذون", "08_inquiry"),
                            ("تعديل أسعار الأصناف", "09_prices"), ("دليل الأصناف", "10_items"), ("المبيعات النقدية", "11_cash"))):
    if n == "اعتماد التصاريح": pass
    shot(n, f)
inq = w.pages["استعلام منصرف الأصناف بإذون"]; inq.period.setCurrentIndex(2); inq.run(); shot("استعلام منصرف الأصناف بإذون", "08_inquiry")
pr = w.pages["تعديل أسعار الأصناف"]; pr.method.setCurrentIndex(2); pr.value.setValue(5); pr.kind.setCurrentIndex(1); pr.do_preview(); shot("تعديل أسعار الأصناف", "09_prices")
from sales.ui.permits_page import PermitEditor
e = PermitEditor(u, pids[0]); e.resize(1440, 860); e.show(); app.processEvents(); e.grab().save(f"{out}/02_permit_editor.png"); e.close()
from sales.ui.deliveries_page import DeliveryDialog
d = DeliveryDialog(u, pids[10]); d.car.setText("ن ب ط 1234"); d.driver.setText("محمد الجمال"); d.resize(1440, 760); d.show(); app.processEvents()
d.grab().save(f"{out}/05_delivery_dialog.png"); d.close()
print("ok")
