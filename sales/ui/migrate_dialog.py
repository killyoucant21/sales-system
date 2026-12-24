"""ديالوج «نقل/دمج بيانات من قاعدة محلية» — بيدمج ملف SQLite محلي (جهاز كان شغّال لوحده)
على القاعدة المتصلة حاليًا (SQL Server)، مع دمج ذكي للمرجعيات وإعادة ربط المفاتيح."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTextEdit, QFileDialog, QProgressBar)
from .. import db, migrate_data as M
from . import theme


class DataMigrateDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("نقل / دمج بيانات من قاعدة محلية"); self.setMinimumWidth(640); self.setLayoutDirection(Qt.RightToLeft)
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b>بينقل بيانات جهاز كان شغّال لوحده (ملف محلي) على السيرفر المتصل دلوقتي.</b>"))
        v.addWidget(QLabel("<span style='color:#475569'>القاعدة المتصلة دلوقتي (الوجهة):</span>"))
        tgt = QLabel(db.describe()); tgt.setWordWrap(True); tgt.setStyleSheet("background:#F1F5F9;border:1px solid #CBD5E1;border-radius:6px;padding:6px"); v.addWidget(tgt)

        h = QHBoxLayout(); h.addWidget(QLabel("ملف القاعدة المحلية:"))
        self.path = QLineEdit(M.default_local_db()); h.addWidget(self.path, 1)
        h.addWidget(theme.btn("استعراض…", "", self.browse)); v.addLayout(h)

        hb = QHBoxLayout(); hb.addWidget(theme.btn("👁 معاينة المحتوى", "", self.preview))
        self.b_go = theme.btn("⬇ نقل ودمج البيانات على السيرفر", "green", self.run); hb.addWidget(self.b_go); hb.addStretch()
        v.addLayout(hb)

        self.bar = QProgressBar(); self.bar.setVisible(False); v.addWidget(self.bar)
        self.out = QTextEdit(); self.out.setReadOnly(True); self.out.setMinimumHeight(240); v.addWidget(self.out, 1)
        v.addWidget(theme.hint("الدمج آمن: المرجعيات المكررة (الأصناف بالكود، العملاء بالاسم…) بتتعاد مش بتتكرر، "
                               "والفواتير والإذون بتتضاف وبتتربط بالأرقام الجديدة. لو حصل أي خطأ مفيش حاجة بتتكتب."))
        hc = QHBoxLayout(); hc.addStretch(); hc.addWidget(theme.btn("قفل", "", self.reject)); v.addLayout(hc)

    def browse(self):
        p, _ = QFileDialog.getOpenFileName(self, "اختار ملف قاعدة البيانات المحلية", "", "قواعد SQLite (*.db *.sqlite *.sqlite3);;كل الملفات (*.*)")
        if p: self.path.setText(p)

    def preview(self):
        try:
            counts = M.inspect_source(self.path.text().strip())
        except Exception as e:
            theme.warn(self, str(e)); return
        rows = [(k, v) for k, v in counts.items() if v]
        if not rows:
            self.out.setPlainText("الملف فاضي أو مفيهوش بيانات."); return
        txt = "محتوى الملف المحلي:\n" + "\n".join(f"  • {k}: {v:,} سطر" for k, v in rows)
        txt += f"\n\nإجمالي: {sum(v for _, v in rows):,} سطر.\nاضغط «نقل ودمج» عشان تضيفهم على السيرفر."
        self.out.setPlainText(txt)

    def run(self):
        path = self.path.text().strip()
        if not theme.ask(self, "متأكد تنقل بيانات الملف المحلي ده على السيرفر المتصل دلوقتي؟\n"
                               "المرجعيات المكررة هتتعاد، والحركات هتتضاف. الأفضل تاخد نسخة احتياطية من السيرفر الأول."):
            return
        self.b_go.setEnabled(False); self.bar.setVisible(True); self.bar.setRange(0, 0); self.out.clear()
        theme.process_events() if hasattr(theme, "process_events") else None
        try:
            stats = M.merge_into_current(path, progress=self._progress)
        except Exception as e:
            self.bar.setVisible(False); self.b_go.setEnabled(True)
            self.out.setPlainText("فشل النقل — مفيش حاجة اتكتبت:\n\n" + str(e)); theme.warn(self, "فشل النقل:\n" + str(e)[:200]); return
        self.bar.setVisible(False); self.b_go.setEnabled(True)
        ins = sum(s["inserted"] for s in stats.values()); reu = sum(s["reused"] for s in stats.values())
        lines = [f"  • {k}: اتضاف {s['inserted']:,} / اتعاد {s['reused']:,} (من {s['total']:,})"
                 for k, s in stats.items() if s["total"]]
        self.out.setPlainText(f"تم النقل بنجاح ✓\n\nإجمالي المضاف: {ins:,} — المدموج (المتكرر): {reu:,}\n\n" + "\n".join(lines))
        theme.info(self, f"تم نقل ودمج البيانات.\nاتضاف {ins:,} سطر، واتعاد استخدام {reu:,} سطر متكرر.", "تم")

    def _progress(self, name, i, total):
        self.bar.setRange(0, total); self.bar.setValue(i)
        from PySide6.QtWidgets import QApplication
        QApplication.processEvents()
