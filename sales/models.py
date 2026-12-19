"""جداول قاعدة البيانات (SQLAlchemy — نفس الكود شغال على SQLite وSQL Server).
كل النصوص Unicode (NVARCHAR على SQL Server) عشان العربي يتخزن صح."""
from __future__ import annotations
import datetime as dt
from sqlalchemy import Unicode as String, UnicodeText, Integer, Float, Boolean, Date, DateTime, ForeignKey
from sqlalchemy.dialects import mssql

# نص طويل: NVARCHAR(max) على SQL Server (مش NTEXT القديم)
Text = UnicodeText().with_variant(mssql.NVARCHAR(None), "mssql")
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


class Setting(Base):
    __tablename__ = "settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[str] = mapped_column(Text, default="")


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True)
    full_name: Mapped[str] = mapped_column(String(120), default="")
    pw_hash: Mapped[str] = mapped_column(String(200))
    is_admin: Mapped[bool] = mapped_column(Boolean, default=False)
    perms: Mapped[str] = mapped_column(Text, default="")          # مفصولة بفاصلة
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.now)


class Warehouse(Base):
    __tablename__ = "warehouses"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Customer(Base):
    __tablename__ = "customers"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    tax_id: Mapped[str] = mapped_column(String(40), default="")
    receiver_type: Mapped[str] = mapped_column(String(2), default="P")   # B شركة / P شخص / F أجنبي
    governorate: Mapped[str] = mapped_column(String(60), default="")
    address: Mapped[str] = mapped_column(String(300), default="")
    phone: Mapped[str] = mapped_column(String(60), default="")
    notes: Mapped[str] = mapped_column(String(300), default="")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    credit_limit: Mapped[float] = mapped_column(Float, default=0)              # حد الائتمان (0 = مفيش حد)
    nickname: Mapped[str] = mapped_column(String(120), default="")            # اسم الشهرة
    old_code: Mapped[str] = mapped_column(String(30), default="")             # الكود في النظام القديم
    since: Mapped[str] = mapped_column(String(10), default="")                # عميل من سنة ...


class Item(Base):
    __tablename__ = "items"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    gs1: Mapped[str] = mapped_column(String(20), default="")
    name: Mapped[str] = mapped_column(String(200), default="")
    size: Mapped[str] = mapped_column(String(30), default="")
    category: Mapped[str] = mapped_column(String(60), default="")       # الفئة العامة
    kind: Mapped[str] = mapped_column(String(30), default="")           # النوع: ارضيات/حوائط/ديكور
    sorting: Mapped[str] = mapped_column(String(20), default="")        # الفرز
    pricing_spec: Mapped[str] = mapped_column(String(80), default="")
    color: Mapped[str] = mapped_column(String(60), default="")
    tiles_per_box: Mapped[float] = mapped_column(Float, default=0)
    meters_per_box: Mapped[float] = mapped_column(Float, default=0)
    price: Mapped[float] = mapped_column(Float, default=0)              # سعر المتر
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    added_at: Mapped[str] = mapped_column(String(20), default="")


class Invoice(Base):
    __tablename__ = "invoices"
    id: Mapped[int] = mapped_column(primary_key=True)
    number: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    date: Mapped[dt.date] = mapped_column(Date, default=dt.date.today)
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"))
    warehouse_id: Mapped[int | None] = mapped_column(ForeignKey("warehouses.id"), nullable=True)
    payment: Mapped[str] = mapped_column(String(10), default="آجل")     # آجل / نقدي
    status: Mapped[str] = mapped_column(String(10), default="مسودة")    # مسودة / نهائية / ملغاة
    notes: Mapped[str] = mapped_column(String(400), default="")
    subtotal: Mapped[float] = mapped_column(Float, default=0)
    discount: Mapped[float] = mapped_column(Float, default=0)
    vat: Mapped[float] = mapped_column(Float, default=0)
    total: Mapped[float] = mapped_column(Float, default=0)
    created_by: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.now)
    # مرتجع المبيعات بيتسجّل في نفس الجدول: kind = "return" ومشاور على الفاتورة الأصلية
    kind: Mapped[str] = mapped_column(String(10), default="sale")             # sale / return
    ref_invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id"), nullable=True)
    # الفاتورة الإلكترونية (وسيط التوقيع بيملاها)
    eta_status: Mapped[str] = mapped_column(String(20), default="")          # "" / في الانتظار / Submitted / Valid / Invalid / Rejected / Error
    eta_uuid: Mapped[str] = mapped_column(String(40), default="")
    eta_submission: Mapped[str] = mapped_column(String(40), default="")
    eta_error: Mapped[str] = mapped_column(Text, default="")
    eta_env: Mapped[str] = mapped_column(String(10), default="")              # prod / preprod
    eta_sent_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)

    customer: Mapped[Customer] = relationship()
    warehouse: Mapped[Warehouse | None] = relationship()
    lines: Mapped[list["InvoiceLine"]] = relationship(back_populates="invoice", cascade="all, delete-orphan",
                                                      order_by="InvoiceLine.line_no")
    ref_invoice: Mapped["Invoice | None"] = relationship(remote_side="Invoice.id")


class InvoiceLine(Base):
    __tablename__ = "invoice_lines"
    id: Mapped[int] = mapped_column(primary_key=True)
    invoice_id: Mapped[int] = mapped_column(ForeignKey("invoices.id"))
    line_no: Mapped[int] = mapped_column(Integer, default=1)
    item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id"), nullable=True)
    code: Mapped[str] = mapped_column(String(40), default="")
    gs1: Mapped[str] = mapped_column(String(20), default="")
    description: Mapped[str] = mapped_column(String(300), default="")
    size: Mapped[str] = mapped_column(String(30), default="")
    sorting: Mapped[str] = mapped_column(String(20), default="")
    color: Mapped[str] = mapped_column(String(60), default="")
    boxes: Mapped[float] = mapped_column(Float, default=0)
    qty: Mapped[float] = mapped_column(Float, default=0)                # بالمتر المربع
    unit_price: Mapped[float] = mapped_column(Float, default=0)
    discount_pct: Mapped[float] = mapped_column(Float, default=0)
    net: Mapped[float] = mapped_column(Float, default=0)                # بعد الخصم وقبل الضريبة
    vat_rate: Mapped[float] = mapped_column(Float, default=14)
    vat: Mapped[float] = mapped_column(Float, default=0)
    total: Mapped[float] = mapped_column(Float, default=0)

    invoice: Mapped[Invoice] = relationship(back_populates="lines")


class StockMove(Base):
    """حركة مخزن: الرصيد = مجموع الكميات (الوارد موجب والمنصرف سالب)"""
    __tablename__ = "stock_moves"
    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[dt.date] = mapped_column(Date, default=dt.date.today, index=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id"), index=True)
    warehouse_id: Mapped[int] = mapped_column(ForeignKey("warehouses.id"), index=True)
    qty: Mapped[float] = mapped_column(Float, default=0)                  # متر مربع (+ وارد / - منصرف)
    boxes: Mapped[float] = mapped_column(Float, default=0)
    kind: Mapped[str] = mapped_column(String(20), default="")             # رصيد افتتاحي / وارد / تسوية / مبيعات / مرتجع / إلغاء
    invoice_id: Mapped[int | None] = mapped_column(ForeignKey("invoices.id"), nullable=True, index=True)
    notes: Mapped[str] = mapped_column(String(300), default="")
    created_by: Mapped[str] = mapped_column(String(60), default="")
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, default=dt.datetime.now)

    item: Mapped[Item] = relationship()
    warehouse: Mapped[Warehouse] = relationship()
