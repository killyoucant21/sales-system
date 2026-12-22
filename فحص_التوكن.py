# -*- coding: utf-8 -*-
"""
فحص التوكين (التوقيع الإلكتروني) — سيراميكا فينيسيا
بيقولك التوكين متوصّل وشغّال ولا لأ، من غير ما يطلب الباسورد
(فمفيش أي خطر إنه يقفل التوكين من محاولة غلط).

طريقة التشغيل على ويندوز:
  - وصّل التوكين في المنفذ (USB).
  - دبل-كليك على فحص_التوكن.bat   (أو شغّل: python فحص_التوكن.py)
  - استنى السطر اللي بيقول النتيجة.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# نخلي eta_legacy في المسار عشان نستورد موديول التوكين
for p in (HERE, os.path.join(HERE, "eta_legacy")):
    if p not in sys.path:
        sys.path.insert(0, p)


def main():
    print("=" * 60)
    print("   فحص التوكين — سيراميكا فينيسيا")
    print("=" * 60)
    try:
        from eta.token import check_token, all_dlls, process_bits
    except Exception as e:
        print("مش قادر أحمّل موديول التوكين:", e)
        print("اتأكد إن الملف شغّال من جوّه فولدر البرنامج.")
        return 2

    # 1) ملفات تعريف التوكين (PKCS#11 DLL) الموجودة على الجهاز
    try:
        dlls = all_dlls()
    except Exception:
        dlls = []
    print(f"بايثون شغّال: {process_bits()}-bit")
    if dlls:
        print("ملفات تعريف التوكين الملقاة على الجهاز:")
        for d in dlls:
            print("   •", d)
    else:
        print("⚠ مش لاقي أي ملف تعريف للتوكين (PKCS#11 DLL) على الجهاز.")
        print("  نزّل برنامج تعريف التوكين من الشركة المصنّعة (Epass2003 / أي درايفر للتوكين) الأول.")

    print("-" * 60)

    # 2) الفحص الفعلي (آمن — بدون باسورد)
    try:
        result = check_token()
        print("النتيجة:", result)
        print("-" * 60)
        if "متوصّل ✓" in result:
            print("✅ تمام — التوكين متوصّل والجهاز شايفه. تقدر تدخل البرنامج وتبعت.")
            rc = 0
        else:
            print("⚠ التوكين مش متوصّل أو مش ظاهر — وصّله كويس في المنفذ وجرّب تاني.")
            rc = 1
    except FileNotFoundError as e:
        print("❌", e)
        rc = 3
    except Exception as e:
        print("❌ حصل خطأ أثناء الفحص:", e)
        rc = 4
    return rc


if __name__ == "__main__":
    code = main()
    print()
    try:
        input("اضغط Enter عشان تقفل... ")
    except Exception:
        pass
    sys.exit(code)
