import hashlib, hmac, os

PERMS = {
    "items": "الأصناف (تعديل واستيراد)",
    "customers": "العملاء (تعديل واستيراد)",
    "warehouses": "المخازن",
    "inv_view": "عرض الفواتير",
    "inv_edit": "إنشاء وتعديل الفواتير",
    "inv_cancel": "إلغاء الفواتير",
    "manual_invoice": "فاتورة مبيعات كاملة بدون دورة مستندية — صلاحية خاصة",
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
    "eta_send_local": "إرسال فواتير المبيعات المحلي للضرائب",
    "eta_send_export": "إرسال فواتير التصدير للضرائب",
    "eta_live": "الإرسال الفعلي للضرائب (مش تجريبي)",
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

# الصلاحيات مجمّعة حسب القسم — عشان تظهر مرتّبة في شاشة المستخدم بدل قايمة واحدة طويلة
# كل صلاحية في مجموعة واحدة بس
PERM_GROUPS = [
    ("المبيعات", ["items", "customers", "permits", "inv_view", "inv_edit", "inv_cancel",
                   "manual_invoice", "price_edit", "cash_sales", "export_sales", "credit_override", "inquiry"]),
    ("المالية والحسابات", ["permit_approve", "collections", "collections_cancel", "checks",
                            "cashbox", "expenses", "see_cost", "reports", "exchange_rate"]),
    ("المخازن والتسليم", ["warehouses", "warehouse_issue", "delivery_review"]),
    ("الأمن والبوابة", ["security_gate"]),
    ("الفواتير الإلكترونية والضرائب", ["invoice_issue", "eta_send_local", "eta_send_export", "eta_live", "excel_import", "price_bulk"]),
    ("إدارة النظام", ["users", "settings", "edit_records"]),
]

# الأدوار الوظيفية الجاهزة — تختار الدور فتتعلّم صلاحياته أوتوماتيك (وتقدر تعدّل بعدها)
# "__admin__" = مدير بكل الصلاحيات
ROLE_BUNDLES = {
    "— بدون (أحدد يدوي) —": [],
    "مبيعات محلي": ["items", "customers", "permits", "inv_view", "inv_edit", "cash_sales", "price_edit", "inquiry"],
    "مبيعات تصدير": ["items", "customers", "permits", "inv_view", "inv_edit", "export_sales", "exchange_rate", "inquiry"],
    "الحسابات والمالية": ["permit_approve", "collections", "collections_cancel", "checks", "cashbox",
                           "expenses", "see_cost", "reports", "inv_view", "credit_override"],
    "المخازن والتسليم": ["warehouses", "warehouse_issue", "delivery_review", "inv_view"],
    "أمن البوابة": ["security_gate"],
    "الفواتير الإلكترونية / الضرائب": ["invoice_issue", "eta_send_local", "eta_send_export", "eta_live", "excel_import", "inv_view"],
    "التسعير": ["price_bulk", "price_edit", "items", "inquiry"],
    "مدير نظام (كل الصلاحيات)": ["__admin__"],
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
