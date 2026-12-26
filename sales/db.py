import os, sys, shutil, datetime as dt
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from .models import Base, Setting, Warehouse
from . import dbconfig

_engine = None


def app_dir():
    base = os.environ.get("APPDATA") or os.path.expanduser("~")
    d = os.path.join(base, "VeneziaSales" if os.environ.get("APPDATA") else ".venezia_sales")
    os.makedirs(d, exist_ok=True)
    return d


def resource(*parts):
    """مسار ملف جوه البرنامج (شغال سواء من السورس أو من الـ EXE)"""
    root = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(root, *parts)


def db_path():
    return os.path.join(app_dir(), "sales.db")


def is_mssql() -> bool:
    return _engine is not None and _engine.url.get_backend_name() == "mssql"


def init(url=None):
    """بيفتح القاعدة (SQLite محلي أو SQL Server حسب شاشة الاتصال) وبيعمل الجداول لو مش موجودة"""
    global _engine
    if url is None:
        cfg = dbconfig.load()
        if cfg.get("backend") == "mssql":
            dbconfig.ensure_database(cfg)
        url = dbconfig.url(cfg, db_path())
    if _engine is not None:
        _engine.dispose()
    kw = {"future": True}
    if url.startswith("mssql"):
        kw.update(pool_pre_ping=True)
    elif url.startswith("sqlite"):
        kw.update(connect_args={"check_same_thread": False, "timeout": 30})   # وسيط التوقيع بيشتغل في thread تاني
    _want_mssql = url.startswith("mssql")
    try:
        _engine = create_engine(url, **kw)
        if _want_mssql:
            # اختبار الاتصال فورًا قبل أي استخدام
            with _engine.connect() as _c:
                _c.exec_driver_sql("SELECT 1")
    except Exception as e:
        try:
            if _engine is not None:
                _engine.dispose()
        except Exception:
            pass
        _engine = None
        if _want_mssql:
            # فشل SQL Server (درايفر ناقص أو بيانات/سيرفر غلط): نوقف — وممنوع الرجوع لـ SQLite
            raise RuntimeError(
                "⛔ مش قادر أتوصّل بـ SQL Server.\n"
                "البرنامج هيقف — ومش هيتحوّل لقاعدة محلية (SQLite) عشان البيانات ماتتحفظش في مكان غلط.\n"
                "راجع بيانات الاتصال (السيرفر/اليوزر/الباسورد/اسم القاعدة)، وإن SQL Server شغّال وإن ODBC Driver 17 متسطّب، وجرّب تاني.\n"
                "التفاصيل الفنية: " + str(e)[:300]) from e
        raise
    if _engine.url.get_backend_name() == "sqlite":
        from sqlalchemy import event
        @event.listens_for(_engine, "connect")
        def _fk(dbapi_con, _):
            dbapi_con.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(_engine)
    migrate(_engine)
    with Session(_engine) as s:
        # المخازن الستة المرجعية — «المخزن الرئيسي» القديم بيتحوّل لـ«مخزن الإنتاج التام» (الأرصدة المسجّلة عليه تفضل)
        WH = [("مخزن الإنتاج التام", "finished", 1), ("مخزن قطع الغيار", "spare", 2),
              ("مخزن الكرتون", "carton", 3), ("مخزن مهمات التعبئة والتغليف", "packaging", 4),
              ("مخزن المواد الخام", "raw", 5), ("مخزن الزيوت والشحومات", "oils", 6)]
        old_main = s.scalar(select(Warehouse).where(Warehouse.name == "المخزن الرئيسي"))
        if old_main:
            old_main.name = "مخزن الإنتاج التام"; old_main.kind = "finished"; old_main.sort = 1
        for name, kind, sort in WH:
            w = s.scalar(select(Warehouse).where(Warehouse.name == name))
            if w:
                if not (w.kind or ""): w.kind = kind
                if not (w.sort or 0): w.sort = sort
            else:
                s.add(Warehouse(name=name, kind=kind, sort=sort))
        s.commit()
        defaults = {"company_name_ar": "سيراميكا فينيسيا", "company_name_en": "Ceramica Venezia", "tax_id": "200315234",
                    "address": "", "phone": "", "vat_rate": "14", "inv_prefix": "A-", "inv_next": "1"}
        for k, v in defaults.items():
            if not s.get(Setting, k): s.add(Setting(key=k, value=v))
        s.commit()
    return _engine


def migrate(engine):
    """بيضيف الأعمدة الجديدة لقاعدة اتعملت بإصدار أقدم (create_all مش بيضيف أعمدة لجدول موجود)"""
    from sqlalchemy import inspect, text
    insp = inspect(engine)
    with engine.begin() as con:
        for table in Base.metadata.sorted_tables:
            if not insp.has_table(table.name): continue
            have = {c["name"] for c in insp.get_columns(table.name)}
            for col in table.columns:
                if col.name in have: continue
                typ = col.type.compile(dialect=engine.dialect)
                default = col.default.arg if col.default is not None and not callable(col.default.arg) else None
                q = engine.dialect.identifier_preparer
                sql = f"ALTER TABLE {q.quote(table.name)} ADD {q.quote(col.name)} {typ}"
                if default is not None:
                    lit = (("N" if engine.dialect.name == "mssql" else "") + "'" + default.replace("'", "''") + "'") if isinstance(default, str) else str(int(default) if isinstance(default, bool) else default)
                    sql += f" NOT NULL DEFAULT {lit}" if engine.dialect.name == "sqlite" else f" NOT NULL CONSTRAINT DF_{table.name}_{col.name} DEFAULT {lit} WITH VALUES"
                    sql = sql.replace(" WITH VALUES", "")
                else:
                    sql += " NULL"
                con.execute(text(sql))


def describe() -> str:
    return dbconfig.describe(dbconfig.load(), db_path())


def session() -> Session:
    return Session(_engine, expire_on_commit=False)


def next_number(s, key, prefix, model, number_col, sep="-", start=1):
    """عدّاد ترقيم آمن للتزامن: بيقفل صف العدّاد (SELECT ... FOR UPDATE على SQL Server) طول الحركة،
    فلو مستخدمين كتير بيعملوا فواتير/أذون/سندات في نفس اللحظة بياخدوا أرقام ورا بعض من غير تكرار ولا خطأ.
    على SQLite (مستخدم واحد محلي) الكتابة متسلسلة أصلاً فمفيش تعارض.
    number_col = العمود اللي فيه الرقم (مثلاً model.number)، sep = الفاصل بين البادئة والرقم."""
    row = None
    if is_mssql():
        try:
            row = s.execute(select(Setting).where(Setting.key == key).with_for_update()).scalar_one_or_none()
        except Exception:
            row = s.get(Setting, key)
    else:
        row = s.get(Setting, key)
    if row is None:
        row = Setting(key=key, value=str(start)); s.add(row); s.flush()
    n = int(row.value or start)
    while s.scalar(select(model.id).where(number_col == f"{prefix}{sep}{n}")):
        n += 1
    row.value = str(n + 1)
    return f"{prefix}{sep}{n}"


def backup(dest_dir=None):
    """نسخة احتياطية من ملف القاعدة. بترجّع مسار النسخة."""
    if is_mssql():
        raise ValueError("البرنامج متوصل بـ SQL Server — النسخ الاحتياطي بيتعمل على السيرفر نفسه (قسم IT).\nالتفاصيل في دليل التركيب، قسم ٨.")
    dest_dir = dest_dir or os.path.join(app_dir(), "backups")
    os.makedirs(dest_dir, exist_ok=True)
    out = os.path.join(dest_dir, "sales_" + dt.datetime.now().strftime("%Y%m%d_%H%M%S") + ".db")
    if _engine is not None:
        _engine.dispose()
    shutil.copy2(db_path(), out)
    return out
