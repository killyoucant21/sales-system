"""شاشة «الاتصال بقاعدة البيانات»: محلي (SQLite) أو SQL Server، مع اختبار الاتصال."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QFormLayout, QLineEdit, QComboBox, QRadioButton,
                               QGroupBox, QLabel, QApplication)
from .. import dbconfig, db
from . import theme


class ConnectionDialog(QDialog):
    def __init__(self, parent=None, first_run=False):
        super().__init__(parent); self.setWindowTitle("الاتصال بقاعدة البيانات"); self.setMinimumWidth(580)
        cfg = dbconfig.load(); v = QVBoxLayout(self)
        v.addWidget(theme.title("الاتصال بقاعدة البيانات"))
        role = dbconfig.install_role()
        if first_run:
            v.addWidget(theme.hint("أول تشغيل: اختار البرنامج يحفظ بياناته فين. تقدر تغيّر ده بعدين من الإعدادات."))
            if role == "server":
                v.addWidget(theme.hint("🖥️ الجهاز ده اتسطّب كـ«سيرفر رئيسي (أدمن)» — المفروض يبقى عليه SQL Server، "
                                       "وهو ده اللي باقي الأجهزة هتتوصّل بيه. اكتب اسم السيرفر المحلي (مثلاً .\\SQLEXPRESS)."))
            elif role == "client":
                v.addWidget(theme.hint("💻 الجهاز ده اتسطّب كـ«جهاز عميل (يوزر)» — اكتب اسم أو IP السيرفر الرئيسي اللي عليه قاعدة البيانات."))
        self.r_local = QRadioButton("قاعدة محلية على الجهاز ده (للتجربة أو لو جهاز واحد بس)")
        self.r_sql = QRadioButton("SQL Server (جهاز واحد أو أكتر، أو سيرفر الشركة)")
        v.addWidget(self.r_local); v.addWidget(self.r_sql)

        self.box = QGroupBox("بيانات SQL Server"); f = QFormLayout(self.box)
        self.server = QLineEdit(cfg.get("server", "")); self.server.setPlaceholderText(r"مثلاً  SRV-SQL01   أو   PC-NAME\SQLEXPRESS   أو   192.168.1.10,1433")
        self.server.setLayoutDirection(Qt.LeftToRight)
        self.database = QLineEdit(cfg.get("database") or "SalesDB"); self.database.setLayoutDirection(Qt.LeftToRight)
        self.auth = QComboBox(); self.auth.addItem("دخول ويندوز (حساب الجهاز)", "windows"); self.auth.addItem("اسم مستخدم وباسورد (SQL Login)", "sql")
        self.auth.setCurrentIndex(max(0, self.auth.findData(cfg.get("auth", "windows"))))
        self.user = QLineEdit(cfg.get("username", "")); self.user.setLayoutDirection(Qt.LeftToRight)
        self.pw = QLineEdit(); self.pw.setEchoMode(QLineEdit.Password); self.pw.setLayoutDirection(Qt.LeftToRight)
        self._old_pw = cfg.get("password_enc", "")
        if self._old_pw: self.pw.setPlaceholderText("محفوظ — سيبه فاضي لو مش هتغيره")
        self.enc = QComboBox()
        self.enc.addItem("تشفير + الثقة في شهادة السيرفر (الأنسب)", "trust")
        self.enc.addItem("تشفير مع التحقق الكامل من الشهادة", "strict")
        self.enc.addItem("بدون تشفير (سيرفر قديم)", "off")
        self.enc.setCurrentIndex(max(0, self.enc.findData(cfg.get("encrypt", "trust"))))
        f.addRow("اسم السيرفر", self.server); f.addRow("اسم قاعدة البيانات", self.database); f.addRow("طريقة الدخول", self.auth)
        self.l_user = QLabel("اسم المستخدم"); self.l_pw = QLabel("الباسورد")
        f.addRow(self.l_user, self.user); f.addRow(self.l_pw, self.pw); f.addRow("تشفير الاتصال", self.enc)
        v.addWidget(self.box)

        self.msg = QLabel(""); self.msg.setWordWrap(True); self.msg.setTextInteractionFlags(Qt.TextSelectableByMouse); v.addWidget(self.msg)
        h = QHBoxLayout()
        self.b_test = theme.btn("اختبار الاتصال", "", self.do_test); h.addWidget(self.b_test)
        h.addStretch(); h.addWidget(theme.btn("حفظ", "primary", self.do_save)); h.addWidget(theme.btn("إلغاء", "", self.reject))
        v.addLayout(h)

        if first_run and role in ("server", "client") and not cfg.get("backend"):
            self.r_sql.setChecked(True)                       # السيرفر والعميل الاتنين على SQL Server
            if role == "server" and not self.server.text().strip():
                self.server.setText(r".\SQLEXPRESS")           # اقتراح افتراضي للسيرفر المحلي
        else:
            (self.r_sql if cfg.get("backend") == "mssql" else self.r_local).setChecked(True)
        self.r_sql.toggled.connect(self.sync); self.auth.currentIndexChanged.connect(self.sync); self.sync()

    def sync(self, *_):
        sql = self.r_sql.isChecked(); self.box.setEnabled(sql); self.b_test.setEnabled(sql)
        lg = self.auth.currentData() == "sql"
        for w in (self.l_user, self.user, self.l_pw, self.pw): w.setVisible(lg)

    def cfg(self) -> dict:
        c = dbconfig.load()
        c["backend"] = "mssql" if self.r_sql.isChecked() else "sqlite"
        c.update(server=self.server.text().strip(), database=self.database.text().strip() or "SalesDB",
                 auth=self.auth.currentData(), username=self.user.text().strip(), encrypt=self.enc.currentData())
        if self.pw.text(): c["password_enc"] = dbconfig.protect(self.pw.text())
        elif c["auth"] != "sql": c["password_enc"] = ""
        else: c["password_enc"] = self._old_pw
        return c

    def do_test(self):
        self.msg.setStyleSheet(""); self.msg.setText("بيجرّب الاتصال ..."); QApplication.processEvents()
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try: ok, m = dbconfig.test(self.cfg())
        finally: QApplication.restoreOverrideCursor()
        self.msg.setStyleSheet(f"color:{theme.GREEN if ok else theme.RED}"); self.msg.setText(m)
        return ok

    def do_save(self):
        c = self.cfg()
        if c["backend"] == "mssql" and not self.do_test():
            if not theme.ask(self, "الاتصال فشل. تحفظ الإعدادات دي برضه؟"): return
        dbconfig.save(c); self.accept()
