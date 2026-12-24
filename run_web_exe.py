# -*- coding: utf-8 -*-
"""
مشغّل نسخة الويب كـ exe — سيراميكا فينيسيا
بيرفع سيرفر الويب ويتوصّل على الـ SQL Server. (بيشتغل على SQL Server بس — مفيش SQLite.)

الاتصال بقاعدة البيانات:
  - بيقرا سطر الاتصال من ملف «web_config.txt» اللي جنب الـ exe.
  - لازم يكون فيه سطر SQL Server صح، وإلا البرنامج بيوقف ويطلب تظبيطه:
      mssql+pyodbc://USER:PASS@SERVER/DBNAME?driver=ODBC+Driver+17+for+SQL+Server

بعد ما يشتغل: افتح المتصفح على http://127.0.0.1:8000
ومن أجهزة الشبكة: http://آي-بي-الجهاز:8000
"""
import os
import sys

FROZEN = getattr(sys, "frozen", False)
HERE = os.path.dirname(os.path.abspath(sys.executable if FROZEN else __file__))

# نخلي موديولات الويب (app.py / pages_full.py) في المسار
if FROZEN:
    sys.path.insert(0, os.path.join(sys._MEIPASS, "web"))
    sys.path.insert(0, sys._MEIPASS)
else:
    sys.path.insert(0, os.path.join(HERE, "web"))
    sys.path.insert(0, HERE)


BACKUP_HOUR = 0  # الساعة 12 بالليل (منتصف الليل)
KEEP_DAYS = 30   # يمسح النسخ الأقدم من كده


def _backup_root():
    d = os.path.join(HERE, "Backups")
    os.makedirs(os.path.join(d, "database"), exist_ok=True)
    os.makedirs(os.path.join(d, "web_files"), exist_ok=True)
    return d


def _backup_once():
    """ياخد نسخة من قاعدة البيانات + كل ملفات الويب، ويحذف الأقدم من 30 يوم."""
    import datetime as _dt
    import shutil as _sh
    import zipfile as _zip
    ts = _dt.datetime.now().strftime("%Y-%m-%d_%H%M")
    root = _backup_root()
    url = os.environ.get("VENEZIA_DB", "")
    # 1) قاعدة البيانات
    try:
        if url.lower().startswith("mssql"):
            import re as _re
            from sales import db as _db
            m = _re.search(r"/([^/?]+)(?:\?|$)", url)
            dbname = m.group(1) if m else "VeneziaSales"
            bak = os.path.join(root, "database", f"{dbname}_{ts}.bak").replace("\\", "/")
            with _db._engine.connect() as cn:
                cn.exec_driver_sql(f"BACKUP DATABASE [{dbname}] TO DISK=N'{bak}' WITH INIT")
        elif url.lower().startswith("sqlite"):
            path = url.split("sqlite:///")[-1].lstrip("/")
            if os.name != "nt":
                path = "/" + path
            if os.path.exists(path):
                _sh.copy2(path, os.path.join(root, "database", f"data_{ts}.db"))
    except Exception as e:
        print("⚠ نسخة قاعدة البيانات فشلت:", str(e)[:150])
    # 2) ملفات الويب كلها (ومعاها web_config.txt)
    try:
        zp = os.path.join(root, "web_files", f"VeneziaWeb_{ts}.zip")
        broot = os.path.abspath(root)
        with _zip.ZipFile(zp, "w", _zip.ZIP_DEFLATED) as z:
            for base, _dirs, files in os.walk(HERE):
                if os.path.abspath(base).startswith(broot):
                    continue  # ماننسخش فولدر النسخ نفسه
                for f in files:
                    fp = os.path.join(base, f)
                    try:
                        z.write(fp, os.path.relpath(fp, HERE))
                    except Exception:
                        pass
    except Exception as e:
        print("⚠ نسخة ملفات الويب فشلت:", str(e)[:150])
    # 3) حذف النسخ الأقدم من 30 يوم
    import time as _t
    cutoff = _t.time() - KEEP_DAYS * 86400
    for sub in ("database", "web_files"):
        p = os.path.join(root, sub)
        for f in os.listdir(p):
            fp = os.path.join(p, f)
            try:
                if os.path.isfile(fp) and os.path.getmtime(fp) < cutoff:
                    os.remove(fp)
            except Exception:
                pass
    print(f"✅ نسخة احتياطية اتعملت: {root}")


def _backup_scheduler():
    """ياخد نسخة كل يوم الساعة 12 بالليل، لوحده."""
    import datetime as _dt
    import time as _t
    while True:
        now = _dt.datetime.now()
        nxt = now.replace(hour=BACKUP_HOUR, minute=0, second=0, microsecond=0)
        if nxt <= now:
            nxt += _dt.timedelta(days=1)
        _t.sleep(max(60, (nxt - now).total_seconds()))
        try:
            _backup_once()
        except Exception as e:
            print("⚠ النسخ التلقائي فشل:", str(e)[:150])


def _ensure_autostart():
    """يسجّل البرنامج يشتغل لوحده كل ما الجهاز يفتح (ويندوز، من غير أدمن)."""
    if os.name != "nt" or not FROZEN:
        return
    try:
        import winreg
        exe = f'"{sys.executable}"'
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, "VeneziaWeb", 0, winreg.REG_SZ, exe)
    except Exception:
        pass


def _read_db_url():
    """بيقرا سطر الاتصال بـ SQL Server من web_config.txt — من غير أي رجوع لـ SQLite."""
    cfg = os.path.join(HERE, "web_config.txt")
    if os.path.exists(cfg):
        try:
            with open(cfg, encoding="utf-8-sig") as f:
                for line in f:
                    line = line.strip()
                    if line and not line.startswith("#"):
                        return line
        except Exception:
            pass
    return ""  # مفيش اتصال — البرنامج هيوقف ويطلب تظبيط SQL Server


def main():
    port = int(os.environ.get("PORT", "8000"))
    cfg = os.path.join(HERE, "web_config.txt")
    # نكتب ملف إعداد أول مرة بمثال SQL Server جاهز
    if not os.path.exists(cfg):
        try:
            with open(cfg, "w", encoding="utf-8") as f:
                f.write("# اكتب سطر الاتصال بـ SQL Server هنا (سطر واحد، من غير # في أوله).\n"
                        "# غيّر: USER=اليوزر، PASS=الباسورد، SERVER=اسم السيرفر، DBNAME=اسم قاعدة البيانات.\n"
                        "# mssql+pyodbc://USER:PASS@SERVER/DBNAME?driver=ODBC+Driver+17+for+SQL+Server\n")
        except Exception:
            pass

    url = _read_db_url()
    os.environ["VENEZIA_DB"] = url
    import app as webapp  # web/app.py

    # نجرّب نفتح الاتصال. لو مفيش اتصال صح، السيرفر بيشتغل برضه ويفتح على «شاشة الإعداد»
    # عشان المستخدم يكتب بيانات SQL Server من المتصفح — زي شاشة الاتصال في البرنامج المكتبي (مفيش تعديل ملفات بالإيد).
    from sales import db
    if url.lower().startswith("mssql"):
        try:
            db.init(url)
            webapp._DB_READY = True  # القاعدة اتفتحت واتأكدنا منها
        except Exception as e:
            print("⚠ الاتصال المحفوظ مش شغّال — هتظهر شاشة الإعداد في المتصفح عشان تظبطه.")
            print("   التفاصيل:", str(e)[:300])
            os.environ["VENEZIA_DB"] = ""   # يخلّي البرنامج يروح لوضع الإعداد
            webapp._DB_ERR = str(e)[:200]
    else:
        print("ℹ مفيش اتصال محفوظ — افتح المتصفح واكتب بيانات SQL Server في شاشة الإعداد.")
        os.environ["VENEZIA_DB"] = ""

    # التشغيل الذاتي عند إقلاع الجهاز + النسخ الاحتياطي التلقائي اليومي
    _ensure_autostart()
    import threading as _th
    _th.Thread(target=_backup_scheduler, daemon=True).start()

    print("=" * 56)
    print("   سيراميكا فينيسيا — نسخة الويب")
    if webapp._DB_READY:
        print("   ✅ متوصّل بـ SQL Server")
    else:
        print("   ⚙ محتاج إعداد — افتح المتصفح واكتب بيانات الاتصال في شاشة الإعداد")
    print(f"   افتح المتصفح على:   http://127.0.0.1:{port}")
    print(f"   أو من الشبكة على:   http://آي-بي-الجهاز:{port}")
    print(f"   النسخ الاحتياطي التلقائي: كل يوم 12 بالليل → {os.path.join(HERE, 'Backups')}")
    print("   التشغيل الذاتي عند فتح الجهاز: مفعّل")
    print("   (سيب الشاشة دي مفتوحة طول ما الويب شغّال)")
    print("=" * 56)
    # يفتح المتصفح لوحده على شاشة البرنامج (أو شاشة الإعداد أول مرة) — على جهاز السيرفر نفسه
    def _open_browser():
        import time as _t, webbrowser as _wb
        _t.sleep(1.5)
        try: _wb.open(f"http://127.0.0.1:{port}")
        except Exception: pass
    _th.Thread(target=_open_browser, daemon=True).start()
    webapp.app.run(host="0.0.0.0", port=port, debug=False)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("حصل خطأ في تشغيل الويب:", e)
        try:
            input("اضغط Enter عشان تقفل... ")
        except Exception:
            pass
        sys.exit(1)
