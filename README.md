# برنامج المبيعات (Venezia Sales)

برنامج فواتير مبيعات ومخازن — ديسكتوب (PySide6) على SQL Server أو SQLite.

- **التسطيب:** من صفحة [Releases](../../releases) نزّل آخر `VeneziaSales_Setup_*.exe`.
- **قسم IT:** `docs/IT_Setup_Guide.pdf`.
- **البناء:** أوتوماتيك مع كل تعديل على `main` (`.github/workflows/build.yml`).

## الهيكل
- `main.py` — بداية البرنامج.
- `sales/` — قاعدة البيانات (`db.py`, `dbconfig.py`, `models.py`) والمنطق (`services.py`) والواجهة (`ui/`).
- `eta_legacy/` — كود برنامج الفاتورة الإلكترونية (التوقيع بالتوكن والإرسال)؛ هيتدمج في وسيط التوقيع.
- `tests/` — اختبارات.

> ممنوع رفع أي ملف `.etacfg` أو باسوردات أو Client Secret على الريبو.
