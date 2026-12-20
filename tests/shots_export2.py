import sys, os, tempfile, random, datetime as dt
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from sales import db, services as sv, cycle as cy, export_sales as ex
from sales.ui import theme
app = QApplication([]); app.setLayoutDirection(Qt.RightToLeft); app.setStyleSheet(theme.QSS)
db.init("sqlite:///" + tempfile.mkdtemp() + "/s.db"); out = sys.argv[1]; os.makedirs(out, exist_ok=True)
sv.seed_items_if_empty(); sv.seed_customers_if_empty(); sv.seed_export_agents_if_empty()
sv.create_user("mh", "1234", full_name="محمد حازم نوار", is_admin=True); u = sv.login("mh", "1234")
from sqlalchemy import select
from sales.models import Item
from sales.models import ExchangeRate
with db.session() as s:
    for d, r in ((dt.date(2026, 8, 1), 51.0), (dt.date(2026, 11, 2), 55.74), (dt.date(2026, 12, 1), 54.50)):
        s.add(ExchangeRate(rate=r, date=d, by="Hossam"))
    items = s.scalars(select(Item).where(Item.active == True, Item.meters_per_box > 0, Item.sorting.in_(["أول", "ثاني"])).limit(20)).all()  # noqa
    for it in items: it.price_usd = random.choice([3.8, 4.2, 4.5, 5.1, 6.0])
    s.commit()
random.seed(3)
agents = ex.agents_list()
for k in range(7):
    a = random.choice(agents)
    lines = [dict(code=it.code, boxes=random.choice([300, 600, 900]), unit_price=it.price_usd, vat_rate=0) for it in random.sample(items, 2)]
    pid = cy.save_permit(dict(customer_id=a["id"], channel="export", payment="تحويل بنكي", currency="USD", rate=54.5,
                              sale_type="دعاية وعينات مجانية" if k == 3 else "تجاري عادي"), lines, "مها (التصدير)")
    if k > 1: cy.instant_approve(pid, "مها (التصدير)")
for it in items: sv.add_stock_move(it.id, 1, 20000, 14000, kind="رصيد افتتاحي")
ready = [r["id"] for r in cy.permits_list(channel="export", statuses=[cy.P_APPROVED])]
cps1, d1 = cy.create_cps(ready[:2], "أمين مخزن التصدير", "ن ب ط 7781", "م ق 4410", "عمرو فتحي", "01001234567", "أحمد (مندوب)", "اليمن / السودان")
cps2, d2 = cy.create_cps(ready[2:3], "أمين مخزن التصدير", "ر س ق 5521", "م ق 9902", "سيد حسن", "", "", "السنغال")
cy.sales_issue(d1, "المبيعات"); cy.gate_exit(d1, "الأمن - بوابة 1")
from sales.ui.main_window import MainWindow
w = MainWindow(u); w.resize(1500, 900); w.show(); app.processEvents()
for n, f in (("سعر صرف العملة (الدولار)", "e1_rate"), ("تصاريح مبيعات التصدير", "e2_export_permits"), ("إذون مخزن التصدير (CPS)", "e4_cps_ready"),
             ("مراجعة وفوترة التصدير", "e6_export_invoices"), ("اعتماد خروج الشحنات", "e7_security")):
    w.go(n); app.processEvents(); w.grab().save(f"{out}/{f}.png")
pg = w.pages["إذون مخزن التصدير (CPS)"]; pg.view.setCurrentIndex(3); w.go("إذون مخزن التصدير (CPS)"); app.processEvents(); w.grab().save(f"{out}/e5_cps_list.png")
from sales.ui.permits_page import PermitEditor
e = PermitEditor(u, None, w, "export"); e.resize(1500, 880)
e.cust.setCurrentIndex(e.cust.findData(ex.agents_list("KARMA")[0]["id"]))
for it in items[:3]:
    e.scan.setText(it.code); e.scan_add()
for r in range(3):
    if e.t.item(r, 8): e.t.item(r, 8).setText(str([600, 300, 900][r]))
e.show(); app.processEvents(); e.grab().save(f"{out}/e3_export_editor.png")
print("ok")
