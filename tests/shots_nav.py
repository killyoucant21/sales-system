import sys, os, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from sales import db, services as sv
from sales.ui import theme
app = QApplication([]); app.setLayoutDirection(Qt.RightToLeft); app.setStyleSheet(theme.QSS)
db.init("sqlite:///" + tempfile.mkdtemp() + "/s.db"); out = sys.argv[1]; os.makedirs(out, exist_ok=True)
sv.seed_items_if_empty(); sv.seed_customers_if_empty(); sv.seed_export_agents_if_empty()
sv.create_user("mh", "1234", full_name="محمد حازم نوار", is_admin=True); u = sv.login("mh", "1234")
from sales.ui.main_window import MainWindow
w = MainWindow(u); w.resize(1500, 900); w.show(); app.processEvents()
w.go("الرئيسية"); app.processEvents(); w.grab().save(f"{out}/nav_closed.png")
w.go("تصاريح مبيعات آجل"); app.processEvents(); w.grab().save(f"{out}/nav_local.png")
w.go("الوكلاء تصدير (العملاء)"); app.processEvents(); w.grab().save(f"{out}/nav_export.png")
print("ok")
