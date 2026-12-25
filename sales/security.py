import hashlib, hmac, os

PERMS = {
    "items": "الأصناف (تعديل واستيراد)",
    "customers": "العملاء (تعديل واستيراد)",
    "warehouses": "المخازن",
    "inv_view": "عرض الفواتير",
    "inv_edit": "إنشاء وتعديل الفواتير",
    "inv_cancel": "إلغاء الفواتير",
    "manual_invoice": "فاتورة يدوية مباشرة (من غير الدورة) — صلاحية خاصة",
    "price_edit": "تعديل سعر الصنف داخل الفاتورة",
    "reports": "التقارير",
    "permits": "تصاريح البيع (المبيعات): إنشاء وتعديل",
    "permit_approve": "اعتماد تصاريح البيع (الحسابات)",
    "warehouse_issue": "إذون المخزن والتسليم (المخزن)",
    "security_gate": "بوابة الأمن: خروج العربيات",
    "delivery_review": "مراجعة إذون التسليم",
    "invoice_issue": "إصدار فواتير إذون التسليم",
    "price_bulk": "تعديل أسعار الأصناف (جماعي)",
    "inquiry": "استعلام منصرف الأصناف",
    "cash_sales": "المبيعات النقدية",
    "export_sales": "مبيعات التصدير",
    "exchange_rate": "سعر الدولار الشهري وأسعار التصدير",
    "eta_live": "الإرسال الفعلي للضرائب (تحويل البيئة لـ «فعلي»)",
    "excel_import": "استيراد ملفات Excel (محتاج باسورد الاستيراد كمان)",
    "collections": "التحصيل من العملاء (تسجيل إيصالات)",
    "checks": "متابعة الشيكات (تحصيل/ارتداد)",
    "cashbox": "الخزنة (إيداع/سحب كاش)",
    "expenses": "المصروفات",
    "see_cost": "رؤية التكلفة والأرباح",
    "collections_cancel": "إلغاء إيصال تحصيل",
    "credit_override": "اعتماد تصريح بيعدّي حد ائتمان العميل",
    "users": "إدارة المستخدمين",
    "settings": "الإعدادات والنسخ الاحتياطي",
    "edit_records": "تعديل السجلات الموجودة (التعديل فوق أي سجل متحفوظ)",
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
