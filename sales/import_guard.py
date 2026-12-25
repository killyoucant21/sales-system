"""حماية استيراد الإكسل: صلاحية + باسورد المستخدم + باسورد الاستيراد (الأدمن بيحدده ويغيره) + سجل بالجهاز."""
from __future__ import annotations
import os, socket, getpass, datetime as dt
from sqlalchemy import select, func
from . import db, security
from .models import ImportLog, Setting, User

MAX_FAILS = 5            # بعد 5 محاولات غلط في نفس اليوم الاستيراد بيتقفل للمستخدم ده لحد بكرة


def device_info() -> dict:
    comp = os.environ.get("COMPUTERNAME") or socket.gethostname()
    try: win = getpass.getuser()
    except Exception: win = os.environ.get("USERNAME", "")
    ip = ""
    try:
        sk = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); sk.settimeout(0.3)
        sk.connect(("10.255.255.255", 1)); ip = sk.getsockname()[0]; sk.close()
    except Exception:
        try: ip = socket.gethostbyname(socket.gethostname())
        except Exception: ip = ""
    return dict(computer=comp, win_user=win, ip=ip)


def log(username, page, file_name="", added=0, updated=0, result="تم", note=""):
    d = device_info()
    with db.session() as s:
        s.add(ImportLog(username=username, page=page, file_name=os.path.basename(file_name or ""), added=added, updated=updated,
                        result=result, note=note[:400], **d))
        s.commit()


def import_password_set() -> bool:
    with db.session() as s:
        st = s.get(Setting, "import_pw_hash")
        return bool(st and st.value)


def set_import_password(admin, new_pw: str):
    if not admin.is_admin: raise PermissionError("الأدمن بس اللي يغيّر باسورد الاستيراد")
    if len(new_pw) < 6: raise ValueError("باسورد الاستيراد لازم 6 حروف/أرقام على الأقل")
    with db.session() as s:
        st = s.get(Setting, "import_pw_hash") or Setting(key="import_pw_hash")
        st.value = security.hash_password(new_pw); s.merge(st); s.commit()
    log(admin.username, "الإعدادات", result="تغيير الباسورد", note="الأدمن غيّر باسورد استيراد الإكسل")


def item_edit_password_set() -> bool:
    with db.session() as s:
        st = s.get(Setting, "item_edit_pw_hash")
        return bool(st and st.value)


def set_item_edit_password(admin, new_pw: str):
    """باسورد مستقل لتعديل/حذف الأصناف في دليل الأصناف (زي باسورد الاستيراد بالظبط)."""
    if not admin.is_admin: raise PermissionError("الأدمن بس اللي يغيّر باسورد تعديل الصنف")
    if len(new_pw) < 6: raise ValueError("باسورد تعديل الصنف لازم 6 حروف/أرقام على الأقل")
    with db.session() as s:
        st = s.get(Setting, "item_edit_pw_hash") or Setting(key="item_edit_pw_hash")
        st.value = security.hash_password(new_pw); s.merge(st); s.commit()
    log(admin.username, "الإعدادات", result="تغيير الباسورد", note="الأدمن غيّر باسورد تعديل الصنف")


def preview_export_password_set() -> bool:
    with db.session() as s:
        st = s.get(Setting, "preview_export_pw_hash")
        return bool(st and st.value)


def set_preview_export_password(admin, new_pw: str):
    """باسورد مستقل للمعاينة (تعديل الأسعار) والتصدير Excel. فاضي = مفيش باسورد."""
    if not admin.is_admin: raise PermissionError("الأدمن بس اللي يغيّر باسورد المعاينة والتصدير")
    with db.session() as s:
        st = s.get(Setting, "preview_export_pw_hash") or Setting(key="preview_export_pw_hash")
        if not (new_pw or "").strip():
            st.value = ""; s.merge(st); s.commit()                 # مسح الباسورد (إلغاء الحماية)
            log(admin.username, "الإعدادات", result="تغيير الباسورد", note="الأدمن شال باسورد المعاينة والتصدير"); return
        if len(new_pw) < 6: raise ValueError("باسورد المعاينة والتصدير لازم 6 حروف/أرقام على الأقل")
        st.value = security.hash_password(new_pw); s.merge(st); s.commit()
    log(admin.username, "الإعدادات", result="تغيير الباسورد", note="الأدمن غيّر باسورد المعاينة والتصدير")


def check_preview_export(pw: str) -> bool:
    with db.session() as s:
        st = s.get(Setting, "preview_export_pw_hash")
        return bool(st and st.value and security.check_password(pw, st.value))


def lock_import(admin):
    """قفل الاستيراد على الكل فوراً — الباسورد القديم بيبطل، ومحدش يستورد لحد ما الأدمن يحط باسورد جديد"""
    if not admin.is_admin: raise PermissionError("الأدمن بس")
    with db.session() as s:
        st = s.get(Setting, "import_pw_hash") or Setting(key="import_pw_hash")
        st.value = ""; s.merge(st); s.commit()
    log(admin.username, "الإعدادات", result="قفل الاستيراد", note="الأدمن قفل الاستيراد على الكل (الباسورد القديم بطل)")


def fails_today(username) -> int:
    start = dt.datetime.combine(dt.date.today(), dt.time())
    with db.session() as s:
        return s.scalar(select(func.count(ImportLog.id)).where(ImportLog.username == username, ImportLog.at >= start,
                                                               ImportLog.result == "فشل الباسورد")) or 0


def can_import(user) -> tuple[bool, str]:
    if not (user.is_admin or "excel_import" in (user.perms or "").split(",")):
        return False, "معندكش صلاحية استيراد ملفات Excel.\nاطلبها من مدير النظام."
    if not import_password_set():
        return False, "باسورد الاستيراد لسه متعملش.\nالأدمن يحدده من: الإعدادات ← باسورد استيراد الإكسل."
    if fails_today(user.username) >= MAX_FAILS:
        return False, f"الاستيراد اتقفل النهارده بعد {MAX_FAILS} محاولات باسورد غلط. كلم مدير النظام."
    return True, ""


def verify(user, user_pw: str, import_pw: str, page: str) -> tuple[bool, str]:
    with db.session() as s:
        u = s.get(User, user.id); st = s.get(Setting, "import_pw_hash")
        ok_user = bool(u and security.check_password(user_pw, u.pw_hash))
        ok_imp = bool(st and st.value and security.check_password(import_pw, st.value))
    if ok_user and ok_imp: return True, ""
    which = "باسورد المستخدم" if not ok_user else "باسورد الاستيراد"
    log(user.username, page, result="فشل الباسورد", note=f"{which} غلط")
    left = MAX_FAILS - fails_today(user.username)
    return False, f"{which} غلط." + (f" باقي {left} محاولات النهارده." if left > 0 else " الاستيراد اتقفل النهارده.")


def log_rows(limit=2000) -> list[dict]:
    with db.session() as s:
        return [dict(id=r.id, at=r.at, user=r.username, page=r.page, file=r.file_name, added=r.added, updated=r.updated,
                     computer=r.computer, win_user=r.win_user, ip=r.ip, result=r.result, note=r.note)
                for r in s.scalars(select(ImportLog).order_by(ImportLog.id.desc()).limit(limit))]
