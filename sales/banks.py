"""أسماء البنوك المصرية (المسجّلة في البنك المركزي) — للاختيار في التحصيل والبيانات البنكية."""
BANKS = [
    "البنك الأهلي المصري",
    "بنك مصر",
    "بنك القاهرة",
    "البنك التجاري الدولي (CIB)",
    "البنك العربي الأفريقي الدولي",
    "بنك الإسكندرية",
    "QNB الأهلي",
    "بنك التعمير والإسكان (HD Bank)",
    "المصرف المتحد",
    "بنك الاستثمار العربي",
    "بنك التنمية الصناعية",
    "البنك الزراعي المصري",
    "بنك التمويل المصري السعودي (بنك فيصل الإسلامي)",
    "بنك فيصل الإسلامي المصري",
    "مصرف أبو ظبي الإسلامي (ADIB)",
    "بنك أبو ظبي الأول (FAB)",
    "بنك الإمارات دبي الوطني (Emirates NBD)",
    "البنك التجاري وفا بنك (Attijariwafa)",
    "بنك عوده (Audi) — الأهلي الكويتي",
    "بنك الكويت الوطني (NBK)",
    "بنك الشركة المصرفية العربية الدولية (SAIB)",
    "بنك كريدي أجريكول مصر",
    "بنك HSBC مصر",
    "بنك الباركليز — بنك مصر إيران",
    "بنك التعمير والإسكان",
    "البنك المصري الخليجي (EG Bank)",
    "بنك البركة مصر",
    "بنك نكست (Nexta)",
    "بنك قناة السويس",
    "بنك الأهلي المتحد (ABK مصر)",
    "بنك المشرق",
    "ناصر الاجتماعي",
    "بنك الاستثمار القومي",
    "المصرف العربي الدولي (AIB)",
    "بنك ستاندرد تشارترد مصر",
    "بنك الإمارات الإسلامي",
    "سيتي بنك مصر (Citibank)",
    "بنك ميد بنك (MIDBank)",
    "البنك الأهلي اليوناني",
    "البنك العقاري المصري العربي",
]


# شارة لونية لكل بنك (أول حروف اسمه في دايرة ملوّنة) — بتتولّد جوه البرنامج، مش لوجو البنك الرسمي
_PALETTE = ["#0B5394", "#1E8449", "#B7472A", "#6A1B9A", "#00695C", "#283593", "#AD1457",
            "#4E342E", "#37474F", "#C62828", "#1565C0", "#2E7D32", "#8E24AA", "#EF6C00"]


def _initials(name: str) -> str:
    import re
    # لو فيه اختصار لاتيني بين قوسين (CIB, QNB, HSBC) استخدمه
    m = re.search(r"\(([A-Za-z]{2,5})", name)
    if m: return m.group(1).upper()[:3]
    lat = re.findall(r"[A-Za-z]{2,5}", name)
    if lat: return lat[0].upper()[:3]
    skip = {"بنك", "مصرف", "البنك", "ال", "و", "مصر", "المصري", "المصرية", "الدولي", "الوطني"}
    strip_al = lambda w: w[2:] if w.startswith("ال") and len(w) > 3 else w
    words = [strip_al(w) for w in name.replace("(", " ").replace(")", " ").split() if w not in skip]
    words = [w for w in words if w] or name.split()
    return "".join(w[0] for w in words[:2]) or name[:1]


def badge(name: str, size: int = 22):
    """QIcon: دايرة ملوّنة فيها أول حروف البنك — ثابتة لكل بنك، ومش علامته التجارية"""
    from PySide6.QtGui import QPixmap, QPainter, QColor, QFont, QBrush, QPen
    from PySide6.QtCore import Qt
    color = _PALETTE[sum(ord(c) for c in name) % len(_PALETTE)]
    pm = QPixmap(size, size); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QBrush(QColor(color))); p.setPen(QPen(Qt.NoPen)); p.drawEllipse(0, 0, size - 1, size - 1)
    p.setPen(QColor("white")); f = QFont("Tahoma", int(size * 0.34), QFont.Bold); p.setFont(f)
    p.drawText(pm.rect(), Qt.AlignCenter, _initials(name))
    p.end()
    from PySide6.QtGui import QIcon
    return QIcon(pm)
