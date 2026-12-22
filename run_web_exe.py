# -*- coding: utf-8 -*-
"""
مشغّل نسخة الويب كـ exe — سيراميكا فينيسيا
بيرفع سيرفر الويب ويتوصّل على الـ SQL Server الرئيسي (أو SQLite للتجربة).

الاتصال بقاعدة البيانات:
  - بيقرا سطر الاتصال من ملف «web_config.txt» اللي جنب الـ exe.
  - لو الملف مش موجود أو فاضي → بيشتغل بـ SQLite (ملف venezia_web.db جنب الـ exe) للتجربة.
  - لو عايز SQL Server الرئيسي: افتح web_config.txt واكتب فيه سطر زي:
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


def _read_db_url():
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
    # افتراضي: SQLite للتجربة جنب الـ exe
    return "sqlite:///" + os.path.join(HERE, "venezia_web.db").replace("\\", "/")


def main():
    os.environ.setdefault("VENEZIA_DB", _read_db_url())
    port = int(os.environ.get("PORT", "8000"))
    # نكتب ملف إعداد فاضي أول مرة عشان المستخدم يلاقيه جاهز
    cfg = os.path.join(HERE, "web_config.txt")
    if not os.path.exists(cfg):
        try:
            with open(cfg, "w", encoding="utf-8") as f:
                f.write("# سطر الاتصال بقاعدة البيانات. سيبه فاضي للتجربة (SQLite)،\n"
                        "# أو احذف # من السطر اللي تحت واكتب بيانات SQL Server بتاعتك:\n"
                        "# mssql+pyodbc://USER:PASS@SERVER/DBNAME?driver=ODBC+Driver+17+for+SQL+Server\n")
        except Exception:
            pass

    url = os.environ["VENEZIA_DB"]
    intended_mssql = url.strip().lower().startswith("mssql")

    # نفتح القاعدة ونتأكد من الاتصال قبل ما السيرفر يشتغل — فشل SQL Server = وقوف، مش SQLite
    from sales import db
    try:
        db.init(url)
    except Exception as e:
        print("=" * 56)
        if intended_mssql:
            print("⛔ فشل الاتصال بـ SQL Server — الويب مش هيشتغل.")
            print("   البرنامج مش هيتحوّل لقاعدة محلية عشان متدخّلش بيانات وتفتكرها")
            print("   اتحفظت على السيرفر وهي محلية. صحّح web_config.txt وجرّب تاني.")
        else:
            print("⛔ فشل فتح قاعدة البيانات — الويب مش هيشتغل.")
        print("   التفاصيل:", str(e)[:400])
        print("=" * 56)
        try:
            input("اضغط Enter عشان تقفل... ")
        except Exception:
            pass
        return

    import app as webapp  # web/app.py
    webapp._DB_READY = True  # القاعدة اتفتحت واتأكدنا منها فوق

    print("=" * 56)
    print("   سيراميكا فينيسيا — نسخة الويب")
    if intended_mssql:
        print("   ✅ متوصّل بـ SQL Server (السيرفر الرئيسي)")
    else:
        print("   ⚠⚠ تنبيه: شغّال على قاعدة محلية SQLite (وضع تجربة فقط)")
        print("   ⚠⚠ مش متوصّل بالسيرفر الرئيسي — البيانات بتتحفظ على الجهاز ده بس.")
        print("   عشان السيرفر الرئيسي: اكتب سطر SQL Server في web_config.txt.")
    print(f"   افتح المتصفح على:   http://127.0.0.1:{port}")
    print(f"   أو من الشبكة على:   http://آي-بي-الجهاز:{port}")
    print("   (سيب الشاشة دي مفتوحة طول ما الويب شغّال)")
    print("=" * 56)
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
