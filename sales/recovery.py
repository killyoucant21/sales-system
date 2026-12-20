"""مفتاح الطوارئ: مفتاح سري بيعمله الأدمن مرة، بيتكتب على ورقة ويتشال في مكان أمين.
لو أي أدمن نسي الباسورد: من شاشة الدخول «نسيت الباسورد؟» ← المفتاح + اسم المستخدم + باسورد جديد.
- المفتاح مش متخزن نفسه — متخزن متشفّر (hash) زي الباسوردات، ومش موجود جوه البرنامج نفسه (مفيش باب خلفي ثابت).
- بيتستخدم مرة واحدة وبعدها بيتلغي — لازم تعمل مفتاح جديد.
- 5 محاولات غلط ← قفل 15 دقيقة. وكل محاولة (صح أو غلط) بتتسجل في السجل باسم الجهاز.
"""
from __future__ import annotations
import datetime as dt, secrets
from sqlalchemy import select
from . import db, services as sv
from .models import User
from .security import hash_password, check_password
from . import import_guard as ig

ALPH = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"        # من غير حروف بتتلخبط (O/0, I/1)
MAX_TRIES, LOCK_MIN = 5, 15


def _norm(k: str) -> str:
    return "".join(ch for ch in (k or "").upper() if ch.isalnum())


def exists() -> bool:
    return bool(sv.get_setting("recovery_hash", ""))


def info() -> dict:
    return dict(exists=exists(), at=sv.get_setting("recovery_at", ""), by=sv.get_setting("recovery_by", ""))


def create(admin) -> str:
    """بيعمل مفتاح جديد (واللي قبله بيتلغي) — الأدمن بس. بيرجّع المفتاح مرة واحدة للعرض"""
    if not (admin and admin.is_admin): raise PermissionError("الأدمن بس اللي يعمل مفتاح الطوارئ")
    raw = "".join(secrets.choice(ALPH) for _ in range(20))
    key = "-".join(raw[i:i + 5] for i in range(0, 20, 5))
    sv.set_settings({"recovery_hash": hash_password(_norm(key)), "recovery_at": f"{dt.datetime.now():%Y-%m-%d %H:%M}",
                     "recovery_by": admin.username, "recovery_fails": "0", "recovery_lock": ""})
    ig.log(admin.username, "مفتاح الطوارئ", result="تم", note="اتعمل مفتاح طوارئ جديد (القديم اتلغى)")
    return key


def reset_admin_password(key: str, username: str, new_password: str) -> None:
    lock = sv.get_setting("recovery_lock", "")
    if lock and dt.datetime.now() < dt.datetime.fromisoformat(lock):
        raise ValueError(f"محاولات غلط كتير — جرّب تاني بعد {dt.datetime.fromisoformat(lock):%H:%M}")
    h = sv.get_setting("recovery_hash", "")
    if not h: raise ValueError("مفيش مفتاح طوارئ متعمل في البرنامج")
    if not check_password(_norm(key), h):
        fails = int(sv.get_setting("recovery_fails", "0") or 0) + 1
        upd = {"recovery_fails": str(fails)}
        if fails >= MAX_TRIES:
            upd.update(recovery_fails="0", recovery_lock=(dt.datetime.now() + dt.timedelta(minutes=LOCK_MIN)).isoformat(timespec="minutes"))
        sv.set_settings(upd); ig.log(username or "?", "مفتاح الطوارئ", result="فشل", note=f"مفتاح غلط (محاولة {fails})")
        raise ValueError("مفتاح الطوارئ غلط")
    if len(new_password or "") < 6: raise ValueError("الباسورد الجديد 6 حروف على الأقل")
    with db.session() as s:
        u = s.scalar(select(User).where(User.username == (username or "").strip()))
        if not u or not u.is_admin: raise ValueError("اسم المستخدم ده مش أدمن (المفتاح بيرجّع باسورد أدمن بس)")
        u.pw_hash = hash_password(new_password); u.active = True; s.commit()
    sv.set_settings({"recovery_hash": "", "recovery_fails": "0", "recovery_lock": ""})      # مرة واحدة بس
    ig.log(username, "مفتاح الطوارئ", result="تم", note="اتغيّر باسورد الأدمن بمفتاح الطوارئ — المفتاح اتلغى ولازم يتعمل جديد")
