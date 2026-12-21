"""نموذج 41 — الخصم والتحصيل من المنبع تحت حساب الضريبة.
بيتبني تلقائي من فواتير المشتريات (كل فاتورة بتحسب الخصم)، وبيتجمّع ربع سنوي للمصلحة."""
from __future__ import annotations
import datetime as dt
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from . import db
from .models import Purchase, Supplier

# طبيعة التعامل ونسبة الخصم والتحصيل الافتراضية (أ.ت.ص) — المستخدم يقدر يغيّرها في الفاتورة
DEAL_RATES = {
    "توريدات": 1.0,
    "مقاولات": 1.0,
    "خدمات": 3.0,
    "زيوت ومحروقات": 3.0,
    "عمولة / سمسرة": 5.0,
    "مهن حرة": 5.0,
    "نقل وشحن": 1.0,
    "مطبوعات ودعاية": 3.0,
    "أخرى": 1.0,
}
DEAL_TYPES = list(DEAL_RATES.keys())

QUARTERS = [
    ("الربع الأول (يناير - فبراير - مارس)", 1, 3),
    ("الربع الثاني (أبريل - مايو - يونيو)", 4, 6),
    ("الربع الثالث (يوليو - أغسطس - سبتمبر)", 7, 9),
    ("الربع الرابع (أكتوبر - نوفمبر - ديسمبر)", 10, 12),
]


def wht_for(deal_type: str) -> float:
    return DEAL_RATES.get((deal_type or "").strip(), 1.0)


def quarter_range(year: int, q: int):
    """q من 1 لـ 4 → (من تاريخ, إلى تاريخ)."""
    _, m1, m2 = QUARTERS[q - 1]
    d1 = dt.date(year, m1, 1)
    d2 = dt.date(year + (1 if m2 == 12 else 0), 1 if m2 == 12 else m2 + 1, 1) - dt.timedelta(days=1)
    return d1, d2


def report(year: int, q: int, kind: str = "") -> dict:
    """كشف نموذج 41 الربع سنوي: سطر لكل فاتورة مشتريات عليها خصم."""
    d1, d2 = quarter_range(year, q)
    rows, base_sum, tax_sum = [], 0.0, 0.0
    with db.session() as s:
        st = (select(Purchase).options(selectinload(Purchase.supplier))
              .where(Purchase.status == "مسجلة", Purchase.date >= d1, Purchase.date <= d2, Purchase.wht > 0)
              .order_by(Purchase.date, Purchase.id))
        if kind:
            st = st.where(Purchase.kind == kind)
        for i, p in enumerate(s.scalars(st), 1):
            base_sum += p.before_tax or 0
            tax_sum += p.wht or 0
            rows.append(dict(
                n=i, tax_no=p.supplier_tax or (p.supplier.tax_id if p.supplier else ""),
                supplier=p.supplier.name if p.supplier else "", invoice=p.ref or p.number,
                date=p.date, deal_type=p.deal_type, base=round(p.before_tax or 0, 2),
                rate=p.wht_rate or 0, tax=round(p.wht or 0, 2)))
    return dict(rows=rows, count=len(rows), base=round(base_sum, 2), tax=round(tax_sum, 2),
                label=QUARTERS[q - 1][0], year=year, d1=d1, d2=d2)


def monthly(year: int, month: int, kind: str = "") -> dict:
    """اليومية الشهرية للمشتريات — كل الفواتير في الشهر بإجماليات الضريبة والخصم."""
    d1 = dt.date(year, month, 1)
    d2 = dt.date(year + (1 if month == 12 else 0), 1 if month == 12 else month + 1, 1) - dt.timedelta(days=1)
    rows = []
    base_sum = vat_sum = wht_sum = net_sum = 0.0
    with db.session() as s:
        st = (select(Purchase).options(selectinload(Purchase.supplier))
              .where(Purchase.status == "مسجلة", Purchase.date >= d1, Purchase.date <= d2)
              .order_by(Purchase.date, Purchase.id))
        if kind:
            st = st.where(Purchase.kind == kind)
        for i, p in enumerate(s.scalars(st), 1):
            base_sum += p.before_tax or 0; vat_sum += p.vat or 0; wht_sum += p.wht or 0; net_sum += p.total or 0
            rows.append(dict(n=i, kind=p.kind, number=p.number, invoice=p.ref or p.number, date=p.date,
                             supplier=p.supplier.name if p.supplier else "", tax_no=p.supplier_tax,
                             base=round(p.before_tax or 0, 2), vat=round(p.vat or 0, 2),
                             wht=round(p.wht or 0, 2), net=round(p.total or 0, 2)))
    return dict(rows=rows, count=len(rows), base=round(base_sum, 2), vat=round(vat_sum, 2),
                wht=round(wht_sum, 2), net=round(net_sum, 2), year=year, month=month, d1=d1, d2=d2)
