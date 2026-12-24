# -*- coding: utf-8 -*-
# ============================================================
#  سيراميكا فينيسيا — Ceramica Venezia ERP
#  © 2026 محمد حازم نوار (Mohamed Hazem Nawar) — جميع الحقوق محفوظة
#  All rights reserved. Proprietary software — see LICENSE.
# ============================================================
import sys, os, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication
from sales import db, dbconfig, __version__
from sales.ui import theme
from sales.ui.login import LoginDialog
from sales.ui.main_window import MainWindow
from sales.ui.connection_dialog import ConnectionDialog


def open_database() -> bool:
    """أول تشغيل: يسأل عن مكان البيانات. لو الاتصال فشل: يعرض السبب ويفتح شاشة الاتصال تاني."""
    if not dbconfig.exists():
        if not ConnectionDialog(first_run=True).exec(): return False
    while True:
        try:
            db.init(); return True
        except Exception as e:
            msg = dbconfig.explain(e) if dbconfig.load().get("backend") == "mssql" else f"{e}"
            theme.warn(None, "مقدرتش أفتح قاعدة البيانات:\n\n" + msg + "\n\nهتتفتح شاشة الاتصال عشان تراجع البيانات.")
            if not ConnectionDialog().exec(): return False


def main():
    # نمنع Qt من تطبيق وضع ويندوز الداكن من الأساس (شريط العنوان ممكن يفضل غامق بس محتوى البرنامج يفضل فاتح)
    if sys.platform.startswith("win") and "-platform" not in sys.argv:
        sys.argv += ["-platform", "windows:darkmode=1"]
    app = QApplication(sys.argv); app.setLayoutDirection(Qt.RightToLeft)
    # نجبر الوضع الفاتح كمان على مستوى الـ styleHints — من Qt 6.8 البرنامج بياخد وضع ويندوز الداكن أوتوماتيك
    try:
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    except Exception:
        pass
    app.setStyle("Fusion")   # عشان خلفيات الأزرار (العنابي..) ترسم صح على كل ويندوز — من غيره ستايل ويندوز بيتجاهلها فيطلع زرار أبيض على أبيض
    # نفرض ألوان فاتحة ثابتة — من غيرها Fusion بياخد ألوان ويندوز، ولو ويندوز على الوضع الداكن البرنامج بيطلع غامق (شاشات سمرة)
    from PySide6.QtGui import QPalette, QColor
    pal = QPalette()
    pal.setColor(QPalette.Window, QColor("#F8FAFC")); pal.setColor(QPalette.WindowText, QColor("#0F172A"))
    pal.setColor(QPalette.Base, QColor("#FFFFFF")); pal.setColor(QPalette.AlternateBase, QColor("#F1F5F9"))
    pal.setColor(QPalette.ToolTipBase, QColor("#FFFFFF")); pal.setColor(QPalette.ToolTipText, QColor("#0F172A"))
    pal.setColor(QPalette.Text, QColor("#0F172A")); pal.setColor(QPalette.PlaceholderText, QColor("#94A3B8"))
    pal.setColor(QPalette.Button, QColor("#F1F5F9")); pal.setColor(QPalette.ButtonText, QColor("#0F172A"))
    pal.setColor(QPalette.Highlight, QColor("#2563EB")); pal.setColor(QPalette.HighlightedText, QColor("#FFFFFF"))
    pal.setColor(QPalette.Link, QColor("#2563EB"))
    pal.setColor(QPalette.Disabled, QPalette.Text, QColor("#94A3B8")); pal.setColor(QPalette.Disabled, QPalette.ButtonText, QColor("#94A3B8"))
    pal.setColor(QPalette.Disabled, QPalette.WindowText, QColor("#94A3B8"))
    app.setPalette(pal)
    app.setStyleSheet(theme.QSS)

    # ضمان: على بعض الأجهزة الـ QSS الأساسي مابيوصلش للنوافذ المنبثقة (ديالوجات) فبتطلع سودا.
    # نجبر الستايل الفاتح + خلفية معتمة على كل ديالوج أول ما يتفتح — ده بيتحط على النافذة نفسها فمضمون.
    from PySide6.QtCore import QObject, QEvent
    from PySide6.QtWidgets import QDialog

    class _ForceLightDialogs(QObject):
        def eventFilter(self, obj, ev):
            try:
                if ev.type() == QEvent.Type.Show and isinstance(obj, QDialog):
                    obj.setAttribute(Qt.WA_TranslucentBackground, False)
                    if not obj.styleSheet():
                        obj.setStyleSheet(theme.QSS)
            except Exception:
                pass
            return False

    app._force_light = _ForceLightDialogs()
    app.installEventFilter(app._force_light)

    app.setApplicationVersion(__version__)
    app.setWindowIcon(QIcon(db.resource("assets", "app.ico")))
    if not open_database(): return 0
    if "--agent" in sys.argv:                      # وسيط التوقيع (جهاز التوكن)
        from sales.ui.agent_window import AgentWindow
        app.setQuitOnLastWindowClosed(False)
        w = AgentWindow(); w.show()
        if "--minimized" in sys.argv: QTimer.singleShot(1500, w.hide)
        return app.exec()
    from sales import services; services.seed_customers_if_empty(); services.seed_items_if_empty(); services.seed_export_agents_if_empty(); services.normalize_sortings(); __import__('sales.export_sales', fromlist=['x']).seed_price_rules_if_empty()
    from sales import audit; audit.install()
    holder = {}

    def session(msg=""):
        dlg = LoginDialog()
        if msg: dlg.err.setText(msg)
        if not dlg.exec(): app.quit(); return
        audit.CURRENT = dlg.user.username; audit.log(dlg.user.username, "تسجيل دخول")
        w = MainWindow(dlg.user); holder["w"] = w
        w.logged_out.connect(lambda why: QTimer.singleShot(0, lambda: session(why if "أوتوماتيك" in why else "")))
        w.show()

    app.setQuitOnLastWindowClosed(False)
    session()
    if "w" not in holder: return 0
    return app.exec()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        log = os.path.join(db.app_dir(), "error.log")
        with open(log, "a", encoding="utf-8") as f: f.write(traceback.format_exc() + "\n")
        try: theme.warn(None, f"حصل خطأ غير متوقع واتسجّل في:\n{log}\n\nابعت الملف ده أو صورة الرسالة.")
        except Exception: pass
        raise
