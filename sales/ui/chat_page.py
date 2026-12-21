"""شات داخلي بين المستخدمين — قائمة مستخدمين (مع عدد غير المقروء) + محادثة + مربع إرسال."""
import datetime as dt
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QWidget, QHBoxLayout, QVBoxLayout, QListWidget, QListWidgetItem, QLabel, QLineEdit,
                               QScrollArea, QFrame)
from .. import chat
from . import theme, cycle_widgets as cw


class Bubble(QFrame):
    def __init__(self, text, mine, at):
        super().__init__()
        lay = QVBoxLayout(self); lay.setContentsMargins(12, 7, 12, 7); lay.setSpacing(2)
        t = QLabel(text); t.setWordWrap(True); t.setStyleSheet("background:transparent;" + ("color:white" if mine else "color:#1F2937"))
        tm = QLabel(at.strftime("%Y-%m-%d %H:%M")); tm.setStyleSheet("background:transparent;font-size:8pt;" + ("color:#FBD9E1" if mine else "color:#9CA3AF"))
        lay.addWidget(t); lay.addWidget(tm, 0, Qt.AlignLeft if mine else Qt.AlignRight)
        self.setStyleSheet(f"QFrame{{background:{theme.PRIMARY if mine else '#FFFFFF'};border:1px solid {'transparent' if mine else theme.BORDER};border-radius:14px}}")
        self.setMaximumWidth(520)


class ChatPage(QWidget):
    def __init__(self, user):
        super().__init__(); self.user = user; self.peer = None
        root = QHBoxLayout(self); root.setContentsMargins(16, 16, 16, 16); root.setSpacing(12)

        # ---- قائمة المستخدمين
        left = QVBoxLayout(); left.setSpacing(6)
        left.addWidget(theme.h2("المستخدمين"))
        self.search = QLineEdit(); self.search.setPlaceholderText("ابحث عن مستخدم…"); self.search.textChanged.connect(self.fill_users); left.addWidget(self.search)
        self.ulist = QListWidget(); self.ulist.setFixedWidth(260); self.ulist.currentRowChanged.connect(self.pick); left.addWidget(self.ulist, 1)
        lw = QWidget(); lw.setLayout(left); lw.setFixedWidth(272); root.addWidget(lw)

        # ---- المحادثة
        right = QVBoxLayout(); right.setSpacing(8)
        self.title = theme.h2("اختر مستخدم للمحادثة"); right.addWidget(self.title)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setStyleSheet("QScrollArea{border:1px solid %s;border-radius:14px;background:#FAFAFB}" % theme.BORDER)
        self.msgbox = QWidget(); self.mv = QVBoxLayout(self.msgbox); self.mv.setContentsMargins(14, 14, 14, 14); self.mv.setSpacing(8); self.mv.addStretch()
        self.scroll.setWidget(self.msgbox); right.addWidget(self.scroll, 1)
        bar = QHBoxLayout()
        self.inp = QLineEdit(); self.inp.setPlaceholderText("اكتب رسالتك…"); self.inp.setMinimumHeight(40); self.inp.returnPressed.connect(self.send)
        self.inp.setEnabled(False); bar.addWidget(self.inp, 1)
        self.sendb = theme.btn("إرسال", "primary", self.send); self.sendb.setEnabled(False); bar.addWidget(self.sendb)
        right.addLayout(bar)
        rw = QWidget(); rw.setLayout(right); root.addWidget(rw, 1)

        self.peers = []
        self.fill_users()
        self.timer = QTimer(self); self.timer.timeout.connect(self.poll); self.timer.start(5000)   # تحديث كل 5 ثواني

    # ---------- المستخدمين
    def fill_users(self, *_):
        q = self.search.text().strip()
        self.peers = chat.users(exclude_id=self.user.id)
        unread = chat.unread_by_peer(self.user.id); times = chat.last_times(self.user.id)
        self.peers.sort(key=lambda p: times.get(p["id"], dt.datetime.min), reverse=True)
        if q: self.peers = [p for p in self.peers if q in p["name"] or q in p["username"]]
        cur = self.peer
        self.ulist.blockSignals(True); self.ulist.clear()
        for p in self.peers:
            n = unread.get(p["id"], 0)
            label = p["name"] + (f"   🔴 {n}" if n else "")
            it = QListWidgetItem(label); it.setData(Qt.UserRole, p["id"])
            if n: it.setForeground(Qt.red)
            self.ulist.addItem(it)
            if cur and p["id"] == cur: self.ulist.setCurrentItem(it)
        self.ulist.blockSignals(False)

    def pick(self, row):
        if not (0 <= row < len(self.peers)): return
        self.peer = self.peers[row]["id"]; self.title.setText("محادثة مع " + self.peers[row]["name"])
        self.inp.setEnabled(True); self.sendb.setEnabled(True)
        chat.mark_read(self.user.id, self.peer); self.load_msgs(); self.fill_users()

    # ---------- الرسائل
    def load_msgs(self):
        for i in reversed(range(self.mv.count())):
            w = self.mv.itemAt(i).widget()
            if w: w.setParent(None)
        for m in chat.conversation(self.user.id, self.peer):
            row = QHBoxLayout(); b = Bubble(m["body"], m["mine"], m["at"])
            if m["mine"]: row.addStretch(); row.addWidget(b)
            else: row.addWidget(b); row.addStretch()
            wrap = QWidget(); wrap.setLayout(row); wrap.setStyleSheet("background:transparent"); self.mv.addWidget(wrap)
        self.mv.addStretch()
        QTimer.singleShot(50, lambda: self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum()))

    def send(self):
        txt = self.inp.text().strip()
        if not txt or not self.peer: return
        try:
            chat.send(self.user.id, self.peer, txt); self.inp.clear(); self.load_msgs()
        except Exception as e:
            theme.warn(self, str(e))

    def poll(self):
        """تحديث دوري: رسائل جديدة + أعداد غير المقروء."""
        if self.peer:
            chat.mark_read(self.user.id, self.peer); self.load_msgs()
        self.fill_users()

    def refresh(self): self.fill_users()
