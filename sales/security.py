import hashlib, hmac, os

PERMS = {
    "items": "الأصناف (تعديل واستيراد)",
    "customers": "العملاء (تعديل واستيراد)",
    "warehouses": "المخازن",
    "inv_view": "عرض الفواتير",
    "inv_edit": "إنشاء وتعديل الفواتير",
    "inv_cancel": "إلغاء الفواتير",
    "price_edit": "تعديل سعر الصنف داخل الفاتورة",
    "reports": "التقارير",
    "users": "إدارة المستخدمين",
    "settings": "الإعدادات والنسخ الاحتياطي",
}
ITERATIONS = 200_000


def hash_password(pw: str) -> str:
    salt = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), salt, ITERATIONS)
    return f"pbkdf2${ITERATIONS}${salt.hex()}${h.hex()}"


def check_password(pw: str, stored: str) -> bool:
    try:
        _, it, salt, h = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(calc.hex(), h)
    except Exception:
        return False
