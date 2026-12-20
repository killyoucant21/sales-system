"""لقطات بيانات الشحن والجمارك + أزرار فواتير التصدير"""
import sys, os, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QApplication, QDialog
from sales import db, services as sv, cycle as cy, export_sales as ex
from sales.ui import theme
app = QApplication([]); app.setLayoutDirection(Qt.RightToLeft); app.setStyleSheet(theme.QSS)
db.init("sqlite:///" + tempfile.mkdtemp() + "/s.db"); out = sys.argv[1]; os.makedirs(out, exist_ok=True)
sv.seed_items_if_empty(); sv.seed_customers_if_empty(); sv.seed_export_agents_if_empty(); ex.seed_price_rules_if_empty(); ex.set_rate(54.4, None, "mh")
from sqlalchemy import select
from sales.models import Item, Customer
with db.session() as s:
    its = s.scalars(select(Item).where(Item.meters_per_box > 0, Item.sorting.in_(["أول", "ثاني"]), Item.size == "60×60").limit(6)).all()
    ags = s.scalars(select(Customer).where(Customer.kind == "export")).all()[:3]
for it in its: sv.add_stock_move(it.id, 1, 9000, 6000, kind="رصيد")
sv.create_user("mh", "1234", full_name="محمد حازم نوار", is_admin=True); u = sv.login("mh", "1234")
dd = []
for k, ag in enumerate(ags):
    pe = cy.save_permit(dict(customer_id=ag.id, channel="export", currency="USD", rate=54.4),
                        [dict(code=its[k].code, boxes=1800 - 400 * k, unit_price=2.60, vat_rate=0), dict(code=its[k + 1].code, boxes=648, unit_price=2.60, vat_rate=0)], "مها")
    cy.instant_approve(pe, "مها"); _, dids = cy.create_cps([pe], "أمين", car="ر س ق 5521", driver="سيد", country=ag.country or "السودان"); dd += dids
cy.save_shipping(dd[0], dict(container="عدد 1 سياره برى", port_discharge="ميناء الوصول قسطل", gross_weight="74.000", pallets="68"))
cy.export_issue_invoices(dd[:2], "مها"); cy.gate_exit(dd[1:2], "الأمن")
from sales.ui.main_window import MainWindow
w = MainWindow(u); w.resize(1500, 900); w.show(); app.processEvents()
w.go("مراجعة وفوترة التصدير"); pg = w.pages["مراجعة وفوترة التصدير"]; pg.view.setCurrentIndex(1); app.processEvents()
w.grab().save(f"{out}/s1_export_invoices.png")
def grab_dlg():
    for d in app.topLevelWidgets():
        if isinstance(d, QDialog) and d.isVisible(): d.grab().save(f"{out}/s2_shipping.png"); d.reject()
QTimer.singleShot(300, grab_dlg); pg.ship(dd[0]); print("ok")
cy.export_post_flag(dd[1:2], "سعر المتر 2.60 والقائمة 2.80", "المراجعة")
w.go("مراجعة التصدير (المالية)"); pg2 = w.pages["مراجعة التصدير (المالية)"]; pg2.st.setCurrentIndex(3); app.processEvents()
w.grab().save(f"{out}/s3_export_review.png")
sv.set_settings({"eta_send_doc_date": "1"})
w.go("الفواتير الإلكترونية"); pg3 = w.pages["الفواتير الإلكترونية"]; app.processEvents()
w.grab().save(f"{out}/s4_eta_today.png")
uid = sv.create_user("night", "1234", "موظف الوردية التانية", perms=["delivery_review"]); sv.update_user(uid, review_shifts=[2])
from sales.ui.admin_pages import UserDialog
ud = UserDialog(None, uid); ud.show(); app.processEvents(); ud.adjustSize(); app.processEvents(); ud.grab().save(f"{out}/s5_user_shifts.png")
