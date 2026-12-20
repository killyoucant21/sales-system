"""مبيعات التصدير: دليل الوكلاء والعملاء الدوليين (وبعدين التصاريح بالدولار وإذن CPS والفواتير)."""
from __future__ import annotations
from sqlalchemy import select, func, or_
from . import db
from .models import Customer, ExchangeRate
import datetime as dt

# كود الدولة (ISO) لكل دولة معروفة — بيتحط تلقائي لو الكود فاضي
COUNTRY_CODES = {
    "السودان": "SD", "اليمن": "YE", "فلسطين": "PS", "الأردن": "JO", "لبنان": "LB", "ليبيا": "LY", "سوريا": "SY", "تركيا": "TR",
    "قبرص": "CY", "رومانيا": "RO", "السنغال": "SN", "غينيا": "GN", "كينيا": "KE", "رواندا": "RW", "الصومال": "SO",
    "سلطنة عمان": "OM", "أرمينيا": "AM", "بوركينا فاسو": "BF", "الكونغو": "CG", "مقدونيا الشمالية": "MK", "كوسوفو": "XK",
    "kosovo": "XK", "الكاميرون": "CM", "السويد": "SE", "جيبوتي": "DJ", "المملكة المتحدة": "GB", "بلغاريا": "BG",
    "تانزانيا": "TZ", "صربيا": "RS", "مالي": "ML", "هايتي": "HT", "مايوت": "YT", "مدغشقر": "MG", "غانا": "GH",
    "ليبيريا": "LR", "الامارات العربية المتحدة": "AE", "الإمارات العربية المتحدة": "AE", "السعودية": "SA", "العراق": "IQ",
    "الكويت": "KW", "قطر": "QA", "البحرين": "BH", "الجزائر": "DZ", "تونس": "TN", "المغرب": "MA", "إثيوبيا": "ET",
    "نيجيريا": "NG", "تشاد": "TD", "اليونان": "GR", "إيطاليا": "IT",
}

AGENT_COLS = ["الكود", "اسم العميل / الشركة", "اسم الشهرة", "الدولة", "كود الدولة", "المدينة / المقاطعة", "الرقم الضريبي الدولي",
              "العنوان وميناء الاستلام", "التليفون", "ملاحظات", "الحالة"]


def _row(c: Customer) -> dict:
    return dict(id=c.id, code=c.old_code, name=c.name, nickname=c.nickname, country=c.country, cc=c.country_code,
                city=c.governorate, tax_id=c.tax_id, address=c.address, phone=c.phone, notes=c.notes, active=c.active,
                status="نشط" if c.active else "معطل")


def agents_list(q: str = "", country: str = "", status: str = "") -> list[dict]:
    with db.session() as s:
        st = select(Customer).where(Customer.kind == "export")
        if country: st = st.where(Customer.country == country)
        if status == "نشط": st = st.where(Customer.active == True)  # noqa
        elif status == "معطل": st = st.where(Customer.active == False)  # noqa
        q = (q or "").strip().lstrip("#")
        if q:
            like = f"%{q}%"
            st = st.where(or_(Customer.name.ilike(like), Customer.nickname.ilike(like), Customer.old_code.ilike(like),
                              Customer.country.ilike(like), Customer.address.ilike(like), Customer.governorate.ilike(like)))
        rows = [_row(c) for c in s.scalars(st)]
    def key(r):
        try: return (0, int(r["code"]))
        except (TypeError, ValueError): return (1, r["code"] or "")
    return sorted(rows, key=key)


def agent_stats() -> dict:
    with db.session() as s:
        base = select(func.count(Customer.id)).where(Customer.kind == "export")
        total = s.scalar(base) or 0
        active = s.scalar(base.where(Customer.active == True)) or 0  # noqa
        countries = s.scalar(select(func.count(func.distinct(Customer.country))).where(Customer.kind == "export", Customer.country != "")) or 0
        review = s.scalar(base.where(Customer.notes.like("%يحتاج مراجعة%"))) or 0
    return dict(total=total, active=active, inactive=total - active, countries=countries, review=review)


def countries() -> list[str]:
    with db.session() as s:
        have = [c for c in s.scalars(select(func.distinct(Customer.country)).where(Customer.kind == "export")) if c]
    return sorted(set(have) | set(k for k in COUNTRY_CODES if k != "kosovo"))


def next_code() -> str:
    with db.session() as s:
        codes = [c for c in s.scalars(select(Customer.old_code).where(Customer.kind == "export"))]
    nums = [int(c) for c in codes if str(c).isdigit()]
    return str(max(nums) + 1 if nums else 1000001)


def get_agent(aid: int) -> dict | None:
    with db.session() as s:
        c = s.get(Customer, aid)
        return _row(c) if c and c.kind == "export" else None


def save_agent(data: dict, aid: int | None = None) -> int:
    name = (data.get("name") or "").strip()
    if not name: raise ValueError("اسم العميل / الشركة مطلوب")
    code = (data.get("code") or "").strip().lstrip("#") or next_code()
    country = (data.get("country") or "").strip()
    if not country: raise ValueError("الدولة مطلوبة")
    with db.session() as s:
        dup = s.scalar(select(Customer).where(Customer.kind == "export", Customer.old_code == code, Customer.id != (aid or 0)))
        if dup: raise ValueError(f"الكود {code} مستخدم قبل كده للوكيل: {dup.name}")
        c = s.get(Customer, aid) if aid else Customer(name=name, kind="export", receiver_type="F")
        if not aid: s.add(c)
        c.name = name; c.old_code = code; c.nickname = (data.get("nickname") or "").strip() or name
        c.country = country; c.country_code = (data.get("cc") or "").strip().upper() or COUNTRY_CODES.get(country, "")
        c.governorate = (data.get("city") or "").strip(); c.tax_id = (data.get("tax_id") or "").strip()
        c.address = (data.get("address") or "").strip(); c.phone = (data.get("phone") or "").strip()
        c.notes = (data.get("notes") or "").strip()
        if "active" in data: c.active = bool(data["active"])
        s.commit(); return c.id


def set_active(ids: list[int], active: bool) -> int:
    with db.session() as s:
        n = 0
        for i in ids:
            c = s.get(Customer, i)
            if c and c.kind == "export": c.active = active; n += 1
        s.commit()
    return n


def agents_export_rows(rows: list[dict]) -> list[list]:
    return [[r["code"], r["name"], r["nickname"], r["country"], r["cc"], r["city"], r["tax_id"], r["address"], r["phone"],
             r["notes"], r["status"]] for r in rows]


def agents_template_rows() -> list[list]:
    return [["1000414", "اسم الشركة كامل", "اسم الشهرة", "السودان", "SD", "الخرطوم", "", "العنوان / ميناء الاستلام", "", "", "نشط"]]


def import_agents(path: str, apply: bool = True) -> dict:
    """بيقرا ملف إكسل بنفس أعمدة النموذج. بيحدّث الوكيل لو الكود موجود، ويضيف الجديد.
    apply=False: معاينة بس (من غير حفظ) — بترجّع الأخطاء والأعداد."""
    from .services import _rows, _t
    new = upd = 0; errors = []; preview = []
    with db.session() as s:
        have = {c.old_code: c for c in s.scalars(select(Customer).where(Customer.kind == "export"))}
        for i, row in enumerate(_rows(path, AGENT_COLS), start=2):
            g = lambda *names: _t(next((row[n] for n in names if n in row), ""))
            name = g("اسم العميل / الشركة", "اسم العميل", "الاسم"); code = g("الكود").lstrip("#")
            country = g("الدولة")
            if not name and not code: continue
            if not name: errors.append(f"سطر {i}: الاسم فاضي"); continue
            if not country: errors.append(f"سطر {i}: الدولة فاضية ({name})"); continue
            vals = dict(name=name, nickname=g("اسم الشهرة") or name, country=country,
                        country_code=(g("كود الدولة") or COUNTRY_CODES.get(country, "")).upper(), governorate=g("المدينة / المقاطعة", "المدينة"),
                        tax_id=g("الرقم الضريبي الدولي", "الرقم الضريبي"), address=g("العنوان وميناء الاستلام", "العنوان"),
                        phone=g("التليفون"), notes=g("ملاحظات"))
            st = g("الحالة")
            o = have.get(code) if code else None
            preview.append(("تحديث" if o else "جديد", code, name, country))
            if not apply:
                if o: upd += 1
                else: new += 1
                continue
            if o:
                for k, v in vals.items():
                    if v or k == "notes": setattr(o, k, v)
                if st: o.active = st != "معطل"
                upd += 1
            else:
                if not code:
                    nums = [int(c) for c in have if str(c).isdigit()]; code = str(max(nums) + 1 if nums else 1000001)
                o = Customer(kind="export", receiver_type="F", old_code=code, active=(st != "معطل"), **vals)
                s.add(o); have[code] = o; new += 1
        if apply: s.commit()
    return dict(new=new, updated=upd, errors=errors, preview=preview)


# ====================================================================== سعر صرف الدولار
DEFAULT_RATE = 50.0


# سعر الفواتير شهري ويتكتب يدوي (source = يدوي) — سعر السوق اليوم من الإنترنت (source = API) للعلم بس
MARKET = "API"
MONTHS_AR = ["يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر"]


def month_label(d) -> str:
    return f"{MONTHS_AR[d.month - 1]} {d.year}" if d else ""


def _rate_row(r):
    return dict(id=r.id, rate=r.rate, date=r.date, by=r.by, at=r.at, source=r.source)


def current_rate(on=None) -> dict:
    """سعر الفواتير للشهر ده (أو لشهر التاريخ on): آخر سعر يدوي اتسجل للشهر؛ لو الشهر لسه مالوش سعر → آخر سعر يدوي قبله
    و month_ok=False عشان البرنامج ينبّه إن سعر الشهر لسه متسجلش."""
    on = on or dt.date.today(); first = on.replace(day=1)
    nxt = (first + dt.timedelta(days=32)).replace(day=1)
    with db.session() as s:
        base = select(ExchangeRate).where(ExchangeRate.currency == "USD", ExchangeRate.source != MARKET)
        r = s.scalar(base.where(ExchangeRate.date >= first, ExchangeRate.date < nxt).order_by(ExchangeRate.id.desc()))
        if r: return dict(_rate_row(r), month_ok=True, month=first)
        r = s.scalar(base.where(ExchangeRate.date < nxt).order_by(ExchangeRate.date.desc(), ExchangeRate.id.desc()))
        if r: return dict(_rate_row(r), month_ok=False, month=first)
    return dict(id=None, rate=DEFAULT_RATE, date=None, by="", at=None, source="", month_ok=False, month=first)


def market_rate() -> dict | None:
    """آخر سعر سوق اتجاب من الإنترنت (للعلم — مش بيدخل في الفواتير)"""
    with db.session() as s:
        r = s.scalar(select(ExchangeRate).where(ExchangeRate.currency == "USD", ExchangeRate.source == MARKET)
                     .order_by(ExchangeRate.date.desc(), ExchangeRate.id.desc()))
        return _rate_row(r) if r else None


def set_rate(rate: float, date=None, user="", source="يدوي") -> int:
    """source=يدوي: سعر فواتير الشهر (بيتسجل على أول يوم في الشهر) — source=API: سعر السوق النهارده"""
    rate = float(rate)
    if not (1 <= rate <= 1000): raise ValueError("سعر الصرف مش منطقي — اكتب سعر الدولار بالجنيه (مثلاً 54.50)")
    d = date or dt.date.today()
    if source != MARKET: d = d.replace(day=1)
    with db.session() as s:
        r = ExchangeRate(currency="USD", rate=round(rate, 4), date=d, by=user, source=source)
        s.add(r); s.commit(); return r.id


def rate_history(limit=500, market=False) -> list[dict]:
    """سجل أسعار الفواتير الشهرية (market=True: سجل أسعار السوق)"""
    with db.session() as s:
        cond = ExchangeRate.source == MARKET if market else ExchangeRate.source != MARKET
        rows = s.scalars(select(ExchangeRate).where(ExchangeRate.currency == "USD", cond)
                         .order_by(ExchangeRate.date.desc(), ExchangeRate.id.desc()).limit(limit))
        out = [_rate_row(r) for r in rows]
    for i, r in enumerate(out):
        prev = out[i + 1]["rate"] if i + 1 < len(out) else None
        r["change"] = None if prev is None else round(r["rate"] - prev, 4)
        r["month"] = month_label(r["date"])
    return out


def fetch_rate_online(timeout=8) -> float:
    """جلب سعر السوق من الإنترنت (open.er-api.com) — لو مفيش نت بيرجّع خطأ واضح"""
    import json, urllib.request
    try:
        with urllib.request.urlopen("https://open.er-api.com/v6/latest/USD", timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        return float(data["rates"]["EGP"])
    except Exception as e:
        raise RuntimeError(f"مقدرتش أجيب السعر من الإنترنت ({e}). اكتب السعر يدوي.")


EXPORT_TYPES = ["تجاري عادي", "دعاية وعينات مجانية"]


def agent_label(c: Customer) -> str:
    nick = f" ({c.nickname})" if c.nickname and c.nickname != c.name else ""
    return f"#{c.old_code} - {c.name}{nick} - [{c.country_code or c.country}]"
