"""نسخة احتياطية أوتوماتيك كل يوم.
- قاعدة محلية (SQLite): نسخة سليمة بـ backup API (حتى والبرنامج شغال) في فولدر النسخ، ويتشال اللي أقدم من «عدد الأيام».
- SQL Server: أمر BACKUP DATABASE (COPY_ONLY) على فولدر على السيرفر نفسه (لازم الـ IT يحدده ويدي صلاحية).
- أول جهاز يفتح البرنامج في اليوم هو اللي بيعمل النسخة (مفيش تكرار)، وأي جهاز بيشيك كل ساعة.
"""
from __future__ import annotations
import os, glob, sqlite3, datetime as dt
from sqlalchemy import text
from . import db, services as sv


def folder() -> str:
    return sv.get_setting("backup_dir", "") or os.path.join(db.app_dir(), "backups")


def keep_days() -> int:
    try: return max(1, int(sv.get_setting("backup_keep", "30") or 30))
    except ValueError: return 30


def status() -> dict:
    return dict(last=sv.get_setting("backup_last", ""), file=sv.get_setting("backup_last_file", ""), err=sv.get_setting("backup_last_err", ""),
                folder=folder(), keep=keep_days(), on=(sv.get_setting("backup_auto", "1") or "1") == "1")


def run_now(who="") -> str:
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    try:
        if db.is_mssql():
            d = sv.get_setting("backup_dir_server", "")
            if not d: raise ValueError("حدد فولدر النسخ على السيرفر (الـ IT) من الإعدادات — SQL Server بيكتب النسخة على السيرفر نفسه")
            name = db._engine.url.database
            out = d.rstrip("\\/") + ("\\" if "\\" in d else "/") + f"{name}_{stamp}.bak"
            with db._engine.connect().execution_options(isolation_level="AUTOCOMMIT") as c:
                c.execute(text(f"BACKUP DATABASE [{name}] TO DISK = :p WITH COPY_ONLY, INIT, NAME = :n"), {"p": out, "n": f"Venezia {stamp}"})
        else:
            d = folder(); os.makedirs(d, exist_ok=True)
            out = os.path.join(d, f"sales_{stamp}.db")
            src = sqlite3.connect(db.db_path()); dst = sqlite3.connect(out)
            with dst: src.backup(dst)
            src.close(); dst.close()
            _prune(d)
        sv.set_settings({"backup_last": dt.datetime.now().strftime("%Y-%m-%d %H:%M"), "backup_last_file": out, "backup_last_err": "", "backup_by": who})
        return out
    except Exception as e:
        sv.set_settings({"backup_last_err": f"{dt.datetime.now():%Y-%m-%d %H:%M} — {e}"[:400]})
        raise


def _prune(d):
    limit = dt.datetime.now() - dt.timedelta(days=keep_days())
    for f in glob.glob(os.path.join(d, "sales_*.db")):
        try:
            if dt.datetime.fromtimestamp(os.path.getmtime(f)) < limit: os.remove(f)
        except OSError: pass


def due() -> bool:
    if (sv.get_setting("backup_auto", "1") or "1") != "1": return False
    return (sv.get_setting("backup_last", "") or "")[:10] != dt.date.today().isoformat()


def tick(who="") -> str | None:
    """بيتنادى عند الفتح وكل ساعة — بيعمل نسخة لو النهارده لسه مالوش"""
    if not due(): return None
    try: return run_now(who or "أوتوماتيك")
    except Exception: return None
