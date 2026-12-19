"""لقطات: دليل وكلاء التصدير + القائمة الجانبية الجديدة + حماية الاستيراد"""
import sys, os, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from sales import db, services as sv, import_guard as ig
from sales.ui import theme
app = QApplication([]); app.setLayoutDirection(Qt.RightToLeft); app.setStyleSheet(theme.QSS)
db.init("sqlite:///" + tempfile.mkdtemp() + "/s.db")
out = sys.argv[1]; os.makedirs(out, exist_ok=True)
sv.seed_items_if_empty(); sv.seed_customers_if_empty(); sv.seed_export_agents_if_empty()
sv.create_user("mh", "1234", full_name="محمد حازم نوار", is_admin=True); u = sv.login("mh", "1234")
from sales.ui.main_window import MainWindow
w = MainWindow(u); w.resize(1500, 900); w.show(); app.processEvents()
def shot(name, fn, prep=None):
    w.go(name); app.processEvents()
    if prep: prep(w.pages[name]); app.processEvents()
    w.grab().save(f"{out}/{fn}.png")
shot("الوكلاء تصدير (العملاء)", "01_export_agents")
shot("الوكلاء تصدير (العملاء)", "02_export_agents_sudan", lambda p: p.cn.setCurrentIndex(p.cn.findData("السودان")))
w.pages["الوكلاء تصدير (العملاء)"].reset()
shot("دليل أصناف المبيعات (GS1)", "03_items_gs1")
from sales.ui.export_pages import AgentDialog
from sales import export_sales as ex
a = ex.agents_list("CERAMIC BAGNO")[0]
d = AgentDialog(w, a["id"]); d.show(); app.processEvents(); d.grab().save(f"{out}/04_agent_dialog.png"); d.close()
from sales.ui.import_dialog import PasswordsDialog
pd = PasswordsDialog(w, u, "دليل وكلاء التصدير", "C:/Users/mh/Desktop/وكلاء جدد.xlsx"); pd.show(); app.processEvents(); pd.grab().save(f"{out}/05_import_passwords.png"); pd.close()
ig.set_import_password(u, "imp-2026"); ig.verify(u, "1234", "غلط", "دليل وكلاء التصدير"); ig.log("mh", "دليل وكلاء التصدير", "وكلاء جدد.xlsx", 3, 12)
from sales.ui.admin_pages import ImportLogDialog
ld = ImportLogDialog(w); ld.show(); app.processEvents(); ld.grab().save(f"{out}/06_import_log.png"); ld.close()
print("ok")
