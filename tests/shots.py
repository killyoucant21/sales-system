"""لقطات شاشة بدون شاشة حقيقية (offscreen) للتأكد إن الواجهة بتشتغل"""
import sys, os, datetime as dt
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import QApplication
from sales import db, services as sv
from sales.ui import theme
app = QApplication([]); app.setLayoutDirection(Qt.RightToLeft); app.setStyleSheet(theme.QSS)
db.init("sqlite:///:memory:")
out = sys.argv[1] if len(sys.argv) > 1 else "/tmp/shots"; os.makedirs(out, exist_ok=True)
CAT = "/mnt/user-data/uploads/0530ede0-New_Microsoft_Excel_Worksheet.xlsx"
from sales.ui.login import LoginDialog
d = LoginDialog(); d.u.setText("admin"); d.p.setText("1234"); d.p2.setText("1234"); d.fn.setText("المدير"); d.grab().save(f"{out}/1_login_first.png")
d.go(); assert d.user, d.err.text()
print("login ok", d.user.username)
sv.import_items(CAT)
sv.seed_customers_if_empty()
from sales.ui.main_window import MainWindow
w = MainWindow(d.user); w.resize(1380, 800); w.show(); app.processEvents(); w.grab().save(f"{out}/2_dashboard.png")
for name in ("الأصناف", "العملاء", "المستخدمين", "الإعدادات", "المخازن", "فواتير المبيعات"):
    w.show_page(w.pages[name]); app.processEvents(); w.grab().save(f"{out}/3_{name}.png")
# فاتورة
from sales.ui.invoices_page import InvoiceEditor
e = InvoiceEditor(d.user); e.show(); e.cust.setCurrentIndex(3)
from sqlalchemy import select
from sales.models import Item
for i, code in enumerate(("F5050529313V", "F6030011S")):
    with db.session() as s: iid = s.scalar(select(Item.id).where(Item.code == code))
    e.fill_item(i, iid)
e.put(0, 5, "40"); e.set_boxes(0, 40); e.recalc(0); e.t.item(1, 8).setText("10"); app.processEvents()
print("totals", {k: l.text() for k, l in e.lbl.items()})
e.grab().save(f"{out}/4_invoice_editor.png")
assert e.save("مسودة", quiet=True), e.err.text(); print("saved", e.number)
e.finalize = None
from sales.ui.print_invoice import save_pdf
print(save_pdf(e.inv_id, f"{out}/inv.pdf"))
e.close()
w.show_page(w.pages["فواتير المبيعات"]); app.processEvents(); w.grab().save(f"{out}/5_invoices_list.png")

from sales.ui.items_page import ItemDialog
from sales.ui.admin_pages import UserDialog
try:
    x = ItemDialog(); x.show(); app.processEvents(); x.grab().save(f"{out}/6_item_dialog.png"); x.close()
except Exception as ex: print("itemdlg", ex)
try:
    x = UserDialog(); x.show(); app.processEvents(); x.grab().save(f"{out}/7_user_dialog.png"); x.close()
except Exception as ex: print("userdlg", ex)
