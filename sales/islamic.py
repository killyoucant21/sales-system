"""تاريخ هجري + باقي على رمضان + مواعيد الصلاة — حساب فلكي أوفلاين (من غير إنترنت).
الموقع الافتراضي: مدينة العاشر من رمضان / مصر. طريقة الحساب: الهيئة المصرية العامة للمساحة."""
from __future__ import annotations
import math
import datetime as dt

# موقع المصنع (العاشر من رمضان) + التوقيت
LAT, LNG, TZ = 30.31, 31.74, 2.0
# زوايا الفجر والعشاء — الطريقة المصرية
FAJR_ANGLE, ISHA_ANGLE = 19.5, 17.5

AR_MONTHS = ["", "محرم", "صفر", "ربيع الأول", "ربيع الآخر", "جمادى الأولى", "جمادى الآخرة",
             "رجب", "شعبان", "رمضان", "شوال", "ذو القعدة", "ذو الحجة"]
AR_DAYS = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]
PRAYERS = [("الفجر", "fajr"), ("الظهر", "dhuhr"), ("العصر", "asr"), ("المغرب", "maghrib"), ("العشاء", "isha")]


def hijri(d: dt.date | None = None):
    """يرجّع (سنة, اسم الشهر, يوم) هجري."""
    d = d or dt.date.today()
    try:
        from hijridate import Gregorian
        h = Gregorian(d.year, d.month, d.day).to_hijri()
        return h.year, AR_MONTHS[h.month], h.day
    except Exception:
        return None


def hijri_str(d: dt.date | None = None) -> str:
    h = hijri(d)
    return f"{h[2]} {h[1]} {h[0]} هـ" if h else ""


def days_to_ramadan(d: dt.date | None = None):
    """كام يوم باقي على أول رمضان (0 = النهارده أول رمضان، None لو مش متاح)."""
    d = d or dt.date.today()
    try:
        from hijridate import Gregorian, Hijri
        h = Gregorian(d.year, d.month, d.day).to_hijri()
        if h.month < 9:
            target = Hijri(h.year, 9, 1)
        elif h.month == 9:
            return 0 if True else None     # إحنا في رمضان
        else:
            target = Hijri(h.year + 1, 9, 1)
        g = target.to_gregorian()
        return (dt.date(g.year, g.month, g.day) - d).days
    except Exception:
        return None


def in_ramadan(d: dt.date | None = None) -> bool:
    h = hijri(d)
    return bool(h and h[1] == "رمضان")


# ---------------------------------------------------------------- مواعيد الصلاة
def _julian(y, m, d):
    if m <= 2: y -= 1; m += 12
    a = math.floor(y / 100); b = 2 - a + math.floor(a / 4)
    return math.floor(365.25 * (y + 4716)) + math.floor(30.6001 * (m + 1)) + d + b - 1524.5


def _sun_pos(jd):
    d = jd - 2451545.0
    g = math.radians((357.529 + 0.98560028 * d) % 360)
    q = (280.459 + 0.98564736 * d) % 360
    lam = math.radians((q + 1.915 * math.sin(g) + 0.020 * math.sin(2 * g)) % 360)
    e = math.radians(23.439 - 0.00000036 * d)
    decl = math.asin(math.sin(e) * math.sin(lam))
    eqt = q / 15 - (math.degrees(math.atan2(math.cos(e) * math.sin(lam), math.cos(lam)))) / 15
    return decl, eqt


def _hour_angle(lat, decl, angle):
    lat, decl = math.radians(lat), decl
    try:
        cosH = (-math.sin(math.radians(angle)) - math.sin(lat) * math.sin(decl)) / (math.cos(lat) * math.cos(decl))
        return math.degrees(math.acos(max(-1, min(1, cosH)))) / 15
    except ValueError:
        return None


def prayer_times(d: dt.date | None = None):
    """يرجّع dict باسم الصلاة → datetime.time (أوقات محلية)."""
    d = d or dt.date.today()
    jd = _julian(d.year, d.month, d.day) + (12 - LNG / 15) / 24
    decl, eqt = _sun_pos(jd)
    dhuhr = 12 + TZ - LNG / 15 - eqt

    def t(hours):
        hours = hours % 24
        h = int(hours); m = int(round((hours - h) * 60))
        if m == 60: h += 1; m = 0
        return dt.time(h % 24, m)

    asr_factor = 1   # الشافعي
    asr_angle = -math.degrees(math.atan(1 / (asr_factor + math.tan(abs(math.radians(LAT) - decl)))))
    ha_asr = _hour_angle(LAT, decl, asr_angle)
    ha_sun = _hour_angle(LAT, decl, 0.833)
    ha_fajr = _hour_angle(LAT, decl, FAJR_ANGLE)
    ha_isha = _hour_angle(LAT, decl, ISHA_ANGLE)
    out = {"dhuhr": t(dhuhr)}
    out["asr"] = t(dhuhr + ha_asr) if ha_asr else t(dhuhr + 3.5)
    out["maghrib"] = t(dhuhr + ha_sun) if ha_sun else t(dhuhr + 6)
    out["fajr"] = t(dhuhr - ha_fajr) if ha_fajr else t(dhuhr - 5)
    out["isha"] = t(dhuhr + ha_isha) if ha_isha else t(dhuhr + 7.5)
    out["sunrise"] = t(dhuhr - ha_sun) if ha_sun else t(dhuhr - 6)
    return out


def next_prayer(now: dt.datetime | None = None):
    """يرجّع (اسم الصلاة الجاية, وقتها datetime, الوقت الباقي timedelta)."""
    now = now or dt.datetime.now()
    today = prayer_times(now.date())
    for ar, key in PRAYERS:
        tm = today[key]; when = dt.datetime.combine(now.date(), tm)
        if when > now:
            return ar, when, when - now
    # بعد العشاء → فجر بكرة
    tom = now.date() + dt.timedelta(days=1); fajr = prayer_times(tom)["fajr"]
    when = dt.datetime.combine(tom, fajr)
    return "الفجر", when, when - now


def today_prayers_ar(d: dt.date | None = None):
    """[(اسم, 'hh:mm ص/م')] للصلوات الخمس."""
    pt = prayer_times(d); out = []
    for ar, key in PRAYERS:
        tm = pt[key]; ap = "ص" if tm.hour < 12 else "م"
        h12 = tm.hour % 12 or 12
        out.append((ar, f"{h12}:{tm.minute:02d} {ap}"))
    return out
