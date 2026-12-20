"""لقطات استيراد الأصناف والعملاء"""
import sys, os, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from sales import db, services as sv
from sales.ui import theme
app = QApplication([]); app.setLayoutDirection(Qt.RightToLeft); app.setStyleSheet(theme.QSS)
tmp = tempfile.mkdtemp(); db.init("sqlite:///" + tmp + "/s.db"); out = sys.argv[1]; os.makedirs(out, exist_ok=True)
sv.seed_items_if_empty(); sv.seed_customers_if_empty()
sv.create_user("mh", "1234", full_name="محمد حازم نوار", is_admin=True); u = sv.login("mh", "1234")
import openpyxl
from sqlalchemy import select
from sales.models import Item
with db.session() as s: its = s.scalars(select(Item).limit(3)).all()
p = tmp + "/items.xlsx"; wb = openpyxl.Workbook(); ws = wb.active
ws.append(["كود الصنف", "اسم الصنف", "السعر", "السعر بالدولار"])
for i, it in enumerate(its): ws.append([it.code, it.name, it.price + 10, 6 + i])
ws.append(["NEW-77", "بورسلين جديد 60×120 لامع", 420, 8.75]); ws.append(["", "سطر من غير كود", 5, 0]); wb.save(p)
from sales.ui.main_window import MainWindow
w = MainWindow(u); w.resize(1500, 900); w.show(); app.processEvents()
w.go("دليل أصناف المبيعات"); app.processEvents(); w.grab().save(f"{out}/i1_items.png")
from sales.ui.import_dialog import PasswordsDialog, PreviewDialog
d = PasswordsDialog(w, u, "دليل أصناف المبيعات", p); d.show(); app.processEvents(); d.grab().save(f"{out}/i2_passwords.png"); d.close()
d = PreviewDialog(w, "دليل أصناف المبيعات", sv.import_items(p, apply=False)); d.show(); app.processEvents(); d.grab().save(f"{out}/i3_preview.png"); d.close()
w.go("الوكلاء محلي (العملاء)"); app.processEvents(); w.grab().save(f"{out}/i4_customers.png")
print("ok")
