"""شاشة «وسيط التوقيع» — بتشتغل على جهاز التوكن (VeneziaSales.exe --agent) وبتفضل في الخلفية جنب الساعة."""
import os, datetime as dt, traceback
from PySide6.QtCore import Qt, QTimer, QThread, Signal
from PySide6.QtGui import QIcon, QAction
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QComboBox, QLabel, QPlainTextEdit,
                               QInputDialog, QLineEdit, QFileDialog, QSystemTrayIcon, QMenu, QGroupBox, QApplication, QCheckBox)
from .. import db, services as sv, eta_bridge
from . import theme

ENV_AR = {"preprod": "تجريبي", "prod": "فعلي"}
INTERVAL = 30_000


class Worker(QThread):
    log = Signal(str); done = Signal(str)

    def __init__(self, company, env, pin):
        super().__init__(); self.company, self.env, self.pin = company, env, pin

    def run(self):
        from .. import signer_agent as ag
        try:
            s = eta_bridge.profile(self.company, self.env)
            if not s.client_id or not s.secret: self.done.emit("الحساب ده مالوش Client ID / Secret — استورد ملف الحسابات"); return
            n = ag.send_queued(s, self.pin, self.log.emit)
            m = ag.refresh_submitted(s, self.log.emit)
            self.done.emit("" if (n or m) else "idle")
        except Exception as e:
            from eta.token import PinError
            self.done.emit(("PIN:" if isinstance(e, PinError) else "") + str(e))
            if not isinstance(e, PinError): self.log.emit(traceback.format_exc(limit=2))


class AgentWindow(QMainWindow):
    def __init__(self):
        super().__init__(); self.setWindowTitle("وسيط التوقيع — الفاتورة الإلكترونية"); self.resize(760, 560)
        self.worker = None; self.running = False
        root = QWidget(); self.setCentralWidget(root); v = QVBoxLayout(root)
        v.addWidget(theme.title("وسيط التوقيع"))
        v.addWidget(theme.hint("بيلقط الفواتير والمرتجعات اللي اتدوس لها «إرسال للضرائب» من أي جهاز، يمضيها بالتوكن اللي في الجهاز ده، ويبعتها، ويحدّث حالتها."))
        g = QGroupBox("الحساب"); f = QFormLayout(g)
        self.company = QComboBox(); self.env = QComboBox(); self.env.addItem("تجريبي (preprod)", "preprod"); self.env.addItem("فعلي (prod)", "prod")
        f.addRow("الشركة", self.company); f.addRow("البيئة", self.env)
        self.acc = QLabel(""); self.acc.setWordWrap(True); f.addRow("", self.acc)
        h = QHBoxLayout()
        h.addWidget(theme.btn("استيراد ملف الحسابات (.etacfg)", "", self.import_cfg))
        h.addWidget(theme.btn("باسورد التوكن", "", self.set_pin)); h.addWidget(theme.btn("فحص التوكن", "", self.check_token)); h.addStretch()
        f.addRow(h); v.addWidget(g)
        st = QHBoxLayout()
        self.state = QLabel(""); self.state.setStyleSheet("font-weight:bold"); st.addWidget(self.state, 1)
        self.b_run = theme.btn("تشغيل", "green", self.toggle); st.addWidget(self.b_run)
        st.addWidget(theme.btn("فحص دلوقتي", "", self.tick)); v.addLayout(st)
        self.counts = QLabel(""); self.counts.setObjectName("hint"); v.addWidget(self.counts)
        self.logw = QPlainTextEdit(); self.logw.setReadOnly(True); v.addWidget(self.logw, 1)
        self.auto = QCheckBox("يشتغل لوحده أول ما يفتح"); v.addWidget(self.auto)

        self.timer = QTimer(self); self.timer.setInterval(INTERVAL); self.timer.timeout.connect(self.tick)
        self.tray = QSystemTrayIcon(QIcon(db.resource("assets", "app.ico")), self); self.tray.setToolTip("وسيط التوقيع")
        m = QMenu(); a1 = QAction("فتح", self); a1.triggered.connect(self.showNormal); a2 = QAction("خروج", self); a2.triggered.connect(self.quit)
        m.addAction(a1); m.addAction(a2); self.tray.setContextMenu(m); self.tray.activated.connect(lambda *_: self.showNormal()); self.tray.show()

        self.load_prefs(); self.company.currentIndexChanged.connect(self.changed); self.env.currentIndexChanged.connect(self.changed)
        self.auto.toggled.connect(lambda *_: self.save_prefs())
        QTimer.singleShot(300, self.first_run)

    # ---------- إعدادات محلية للجهاز ده
    def prefs_path(self): return os.path.join(db.app_dir(), "agent.json")

    def load_prefs(self):
        import json
        try: p = json.load(open(self.prefs_path(), encoding="utf-8"))
        except Exception: p = {}
        self.fill_companies(p.get("company"))
        self.env.setCurrentIndex(max(0, self.env.findData(p.get("env", "preprod"))))
        self.auto.setChecked(p.get("auto", True)); self.show_account()

    def save_prefs(self):
        import json
        json.dump({"company": self.company.currentText(), "env": self.env.currentData(), "auto": self.auto.isChecked()},
                  open(self.prefs_path(), "w", encoding="utf-8"), ensure_ascii=False)

    def fill_companies(self, select=None):
        self.company.blockSignals(True); self.company.clear()
        try: names = eta_bridge.companies()
        except Exception as e: names = []; self.log(f"مقدرتش أقرا الحسابات: {e}")
        self.company.addItems(names)
        if select and select in names: self.company.setCurrentText(select)
        self.company.blockSignals(False)

    def prof(self): return eta_bridge.profile(self.company.currentText(), self.env.currentData())

    def show_account(self):
        try:
            s = self.prof()
            ok = bool(s.client_id and s.secret_enc)
            self.acc.setText(f"المُصدر: {s.issuer_name} — {s.issuer_rin} — نشاط {s.activity_code}\n"
                             f"Client ID: {'✓ محفوظ' if s.client_id else '✗ مش موجود'} — Secret: {'✓ محفوظ' if s.secret_enc else '✗ مش موجود'} — "
                             f"باسورد التوكن: {'✓ محفوظ' if s.pin_enc else 'هيتسأل عنه'}")
            self.acc.setStyleSheet(f"color:{theme.GREEN if ok else theme.RED}")
        except Exception as e:
            self.acc.setText(str(e))

    def changed(self, *_):
        self.save_prefs(); self.show_account()
        if self.env.currentData() == "prod" and self.running:
            self.log("اتغيرت البيئة لـ «فعلي» — الفواتير هتتبعت رسمي للمصلحة")

    # ---------- أول تشغيل: ملف الحسابات المتضمّن في البرنامج
    def first_run(self):
        import sys
        cands = [os.path.join(os.path.dirname(sys.executable), "eta_initial.etacfg"), db.resource("assets", "eta_initial.etacfg")]
        p = next((c for c in cands if os.path.exists(c)), "")
        if not eta_bridge.has_secrets() and p:
            pw, ok = QInputDialog.getText(self, "ملف الحسابات", "البرنامج فيه ملف حسابات الفاتورة الإلكترونية جاهز.\n"
                                                                "اكتب باسورد الملف (مرة واحدة بس على الجهاز ده):", QLineEdit.Password)
            if ok and pw: self._import(p, pw)
        if self.auto.isChecked(): self.start()
        else: self.set_state()

    def import_cfg(self):
        p, _ = QFileDialog.getOpenFileName(self, "ملف الحسابات", "", "ملف إعدادات (*.etacfg)")
        if not p: return
        pw, ok = QInputDialog.getText(self, "ملف الحسابات", "باسورد الملف:", QLineEdit.Password)
        if ok and pw: self._import(p, pw)

    def _import(self, p, pw):
        try: n = eta_bridge.import_cfg(p, pw)
        except Exception as e: theme.warn(self, str(e)); return
        self.fill_companies(self.company.currentText()); self.show_account(); self.log(f"اتستورد {n} حساب ✓")
        theme.info(self, f"اتستورد {n} حساب واتحفظوا على الجهاز ده (مشفّرين بحساب الويندوز).", "تم")

    def set_pin(self):
        pw, ok = QInputDialog.getText(self, "باسورد التوكن", "اكتب باسورد التوكن (هيتحفظ مشفّر على الجهاز ده عشان الوسيط يشتغل لوحده):", QLineEdit.Password)
        if ok:
            s = self.prof(); s.pin = pw; s.save(); self.show_account(); self.log("اتحفظ باسورد التوكن")

    def check_token(self):
        try: theme.info(self, eta_bridge.check_token(self.prof()), "فحص التوكن")
        except Exception as e: theme.warn(self, str(e))

    # ---------- التشغيل
    def set_state(self):
        if self.running:
            self.state.setText(f"شغال ✓ — {self.company.currentText()} ({ENV_AR.get(self.env.currentData())}) — بيفحص كل {INTERVAL // 1000} ثانية")
            self.state.setStyleSheet(f"font-weight:bold;color:{theme.GREEN}"); self.b_run.setText("إيقاف"); self.b_run.setObjectName("danger")
        else:
            self.state.setText("متوقف"); self.state.setStyleSheet(f"font-weight:bold;color:{theme.RED}"); self.b_run.setText("تشغيل"); self.b_run.setObjectName("green")
        self.b_run.style().unpolish(self.b_run); self.b_run.style().polish(self.b_run)
        try:
            c = sv.eta_counts(); self.counts.setText("  —  ".join(f"{k}: {v}" for k, v in c.items()) or "مفيش فواتير متبعتة لسه")
        except Exception: pass

    def toggle(self):
        self.stop() if self.running else self.start()

    def start(self):
        if not self.company.currentText(): theme.warn(self, "مفيش حسابات — استورد ملف الحسابات الأول"); return
        self.running = True; self.timer.start(); self.set_state(); self.log("الوسيط اشتغل"); self.tick()

    def stop(self):
        self.running = False; self.timer.stop(); self.set_state(); self.log("الوسيط وقف")

    def pin(self):
        s = self.prof()
        if s.pin_enc: return s.pin
        pw, ok = QInputDialog.getText(self, "باسورد التوكن", "اكتب باسورد التوكن:", QLineEdit.Password)
        if not ok or not pw: return None
        if theme.ask(self, "أحفظ الباسورد على الجهاز ده عشان الوسيط يشتغل لوحده من غير ما يسأل؟"): s.pin = pw; s.save(); self.show_account()
        return pw

    def follow_target(self):
        """الوسيط بيمشي على الشركة والبيئة اللي اتحددت من صفحة «الفواتير الإلكترونية»"""
        try: t = sv.eta_target()
        except Exception: return
        changed = False
        if t["company"] and t["company"] != self.company.currentText() and self.company.findText(t["company"]) >= 0:
            self.company.setCurrentText(t["company"]); changed = True
        if t["env"] != self.env.currentData():
            self.env.setCurrentIndex(max(0, self.env.findData(t["env"]))); changed = True
        if changed:
            self.log(f"اتغيّر الإرسال من البرنامج: {self.company.currentText()} — {ENV_AR.get(self.env.currentData())}")

    def tick(self):
        if self.worker and self.worker.isRunning(): return
        self.follow_target()
        try: pending = sv.eta_counts().get(sv.ETA_QUEUED, 0) + sv.eta_counts().get("Submitted", 0)
        except Exception as e: self.log(f"مش قادر أوصل لقاعدة البيانات: {e}"); return
        self.set_state()
        if not pending: return
        pin = self.pin()
        if pin is None: self.log("اتلغى — مفيش باسورد توكن"); return
        self.worker = Worker(self.company.currentText(), self.env.currentData(), pin)
        self.worker.log.connect(self.log); self.worker.done.connect(self.finished); self.worker.start()

    def finished(self, msg):
        if msg.startswith("PIN:"):
            s = self.prof(); s.pin = ""; s.save(); self.show_account(); self.stop()
            theme.warn(self, msg[4:] + "\n\nالوسيط وقف عشان التوكن مايتقفلش. اكتب الباسورد الصح من «باسورد التوكن» وشغّله تاني.")
        elif msg and msg != "idle":
            self.log("⚠ " + msg)
        self.set_state()

    def log(self, text):
        self.logw.appendPlainText(f"[{dt.datetime.now():%H:%M:%S}] {text}")

    # ---------- القفل = يستخبى جنب الساعة
    def closeEvent(self, e):
        if self.running and self.tray.isVisible():
            e.ignore(); self.hide(); self.tray.showMessage("وسيط التوقيع", "لسه شغال في الخلفية (جنب الساعة).")
        else:
            e.accept(); QApplication.quit()

    def quit(self):
        self.stop(); self.tray.hide(); QApplication.quit()
