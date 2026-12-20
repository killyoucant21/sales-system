"""تقارير الإدارة: آخر اليوم، تسليم الوردية، المقارنة الشهرية، الأكتر/الأقل مبيعاً، كشف حساب عميل، نقص المخزون.
كل تقرير بيرجّع (العناوين, الصفوف, سطر الإجمالي أو None) زي باقي التقارير — فيتصدّر Excel ويتطبع."""
from __future__ import annotations
import datetime as dt
from sqlalchemy import select, or_
from sqlalchemy.orm import selectinload
from . import db
from .models import Invoice, Permit, Delivery, Customer, AuditLog

NAMES = ["تقرير آخر اليوم (بالوردية)", "تقرير تسليم الوردية", "مقارنة شهرية", "الأصناف الأكتر والأقل مبيعاً",
         "كشف حساب عميل", "نقص المخزون (تحت حد الطلب)"]
SH = {1: "الأولى (7:30 – 3)", 2: "التانية (3 – 10:30)", 3: "التالتة (10:30 – 7:30)"}


def _shift(t):
    from .services import current_shift
    return current_shift(t) if t else 1


def _egp(inv):
    return (inv.total or 0) * ((inv.rate or 1) if (inv.currency or "EGP") != "EGP" else 1)


def _r(x): return round(float(x or 0), 2)


def run(name, d1, d2, warehouse_id=None, code=""):
    a, b = dt.datetime.combine(d1, dt.time()), dt.datetime.combine(d2, dt.time()) + dt.timedelta(days=1)
    with db.session() as s:
        if name == NAMES[0]:
            rows = {k: [SH[k], 0, 0, 0, 0, 0.0, 0.0, 0.0, 0, 0] for k in (1, 2, 3)}
            for p in s.scalars(select(Permit).where(Permit.created_at >= a, Permit.created_at < b)): rows[_shift(p.created_at)][1] += 1
            for d in s.scalars(select(Delivery).where(Delivery.created_at >= a, Delivery.created_at < b)): rows[_shift(d.created_at)][2] += 1
            for d in s.scalars(select(Delivery).where(Delivery.exit_at >= a, Delivery.exit_at < b)): rows[_shift(d.exit_at)][3] += 1
            for i in s.scalars(select(Invoice).where(Invoice.created_at >= a, Invoice.created_at < b, Invoice.status != "ملغاة")):
                r = rows[_shift(i.created_at)]
                if i.kind == "return": r[7] += _egp(i); continue
                r[4] += 1
                if (i.currency or "EGP") != "EGP": r[6] += i.total or 0
                else: r[5] += i.total or 0
                if i.eta_status in ("Valid", "Submitted"): r[8] += 1
                elif i.status == "نهائية": r[9] += 1
            out = [[v[0], v[1], v[2], v[3], v[4], _r(v[5]), _r(v[6]), _r(v[7]), v[8], v[9]] for v in rows.values()]
            head = ["الوردية", "تصاريح اتعملت", "إذون صرف", "عربيات خرجت", "فواتير", "محلي + نقدي (ج.م)", "تصدير ($)", "مرتجعات (ج.م)",
                    "اتبعتت للضرائب", "نهائية لسه متبعتتش"]
            return head, out, ["الإجمالي"] + [(_r(sum(r[c] for r in out)) if isinstance(out[0][c], float) else sum(r[c] for r in out)) for c in range(1, 10)]
        if name == NAMES[1]:
            agg = {}
            for l in s.scalars(select(AuditLog).where(AuditLog.at >= a, AuditLog.at < b)):
                k = (l.at.date(), _shift(l.at), l.username, l.action)
                g = agg.setdefault(k, [0, 0]); g[0] += 1
                if l.result != "تم": g[1] += 1
            out = [[k[0].isoformat(), SH[k[1]], k[2], k[3], v[0], v[1]] for k, v in sorted(agg.items(), key=lambda x: (x[0][0], x[0][1], x[0][2]))]
            return ["اليوم", "الوردية", "الموظف", "العملية", "العدد", "فشل"], out, ["الإجمالي", "", "", "", sum(r[4] for r in out), sum(r[5] for r in out)]
        if name == NAMES[2]:
            first = d2.replace(day=1); months = []
            for k in range(11, -1, -1):
                y, m = first.year, first.month - k
                while m <= 0: m += 12; y -= 1
                months.append(dt.date(y, m, 1))
            start = months[0]; agg = {mm: [0, 0.0, 0.0, 0.0, 0.0, 0.0] for mm in months}
            for i in s.scalars(select(Invoice).options(selectinload(Invoice.lines)).where(Invoice.date >= start, Invoice.date <= d2, Invoice.status == "نهائية")):
                g = agg.get(i.date.replace(day=1))
                if g is None: continue
                sign = -1 if i.kind == "return" else 1
                if i.kind == "sale": g[0] += 1
                g[1] += sign * sum(l.qty or 0 for l in i.lines)
                if (i.currency or "EGP") != "EGP": g[3] += sign * (i.total or 0); g[4] += sign * _egp(i)
                else: g[2] += sign * (i.total or 0)
            out, prev = [], None
            for mm in months:
                g = agg[mm]; tot = g[2] + g[4]
                ch = "" if not prev else f"{(tot - prev) / prev * 100:+.1f}%"
                out.append([f"{mm:%Y-%m}", g[0], _r(g[1]), _r(g[2]), _r(g[3]), _r(g[4]), _r(tot), ch]); prev = tot or prev
            head = ["الشهر", "عدد الفواتير", "الأمتار م2", "محلي + نقدي (ج.م)", "تصدير ($)", "التصدير بالجنيه", "الإجمالي (ج.م)", "التغيير عن الشهر اللي قبله"]
            return head, out, ["الإجمالي", sum(r[1] for r in out)] + [_r(sum(r[c] for r in out)) for c in range(2, 7)] + [""]
        if name == NAMES[3]:
            agg = {}
            for i in s.scalars(select(Invoice).options(selectinload(Invoice.lines)).where(Invoice.date >= d1, Invoice.date <= d2, Invoice.status == "نهائية")):
                sign = -1 if i.kind == "return" else 1; fx = (i.rate or 1) if (i.currency or "EGP") != "EGP" else 1
                for l in i.lines:
                    g = agg.setdefault(l.code, [l.description, l.size, l.sorting, 0.0, 0.0, 0.0])
                    g[3] += sign * (l.qty or 0); g[4] += sign * (l.boxes or 0); g[5] += sign * (l.net or 0) * fx
            items = sorted(agg.items(), key=lambda x: -x[1][3])
            out = [[n, k, v[0], v[1], v[2], _r(v[3]), _r(v[4]), _r(v[5])] for n, (k, v) in enumerate(items, 1)]
            return ["الترتيب", "الكود", "الصنف", "المقاس", "الفرز", "الأمتار م2", "الكراتين", "القيمة قبل الضريبة (ج.م)"], out, \
                ["الإجمالي", f"{len(out)} صنف", "", "", "", _r(sum(r[5] for r in out)), _r(sum(r[6] for r in out)), _r(sum(r[7] for r in out))]
        if name == NAMES[4]:
            q = (code or "").strip()
            if not q: raise ValueError("اكتب كود العميل أو اسمه أو رقمه الضريبي في الخانة اللي جنب «عرض التقرير»")
            c = s.scalar(select(Customer).where(or_(Customer.old_code == q, Customer.tax_id == q, Customer.name == q)))
            if not c:
                cs = list(s.scalars(select(Customer).where(Customer.name.contains(q)).limit(5)))
                if len(cs) != 1: raise ValueError("مالقيتش العميل" if not cs else "فيه أكتر من عميل بالاسم ده: " + "، ".join(x.name for x in cs))
                c = cs[0]
            usd = c.kind == "export"; cur = "$" if usd else "ج.م"
            from .models import Payment
            invs = list(s.scalars(select(Invoice).where(Invoice.customer_id == c.id, Invoice.status == "نهائية").order_by(Invoice.date, Invoice.id)))
            pays = list(s.scalars(select(Payment).where(Payment.customer_id == c.id, Payment.status == "مسجل").order_by(Payment.date, Payment.id)))
            bal = 0.0; out = []
            opening = sum((i.total if i.kind == "sale" else -i.total) for i in invs if i.date < d1 and (i.payment == "آجل" or usd)) \
                - sum(p.amount for p in pays if p.date < d1)
            bal = opening
            evs = [(i.date, 0, i.id, i) for i in invs if d1 <= i.date <= d2] + [(p.date, 1, p.id, p) for p in pays if d1 <= p.date <= d2]
            evs.sort(key=lambda e: (e[0], e[1], e[2]))
            out.append([f"{d1:%Y-%m-%d}", "", "رصيد أول المدة", 0.0, 0.0, _r(bal)])
            for _, typ, _, i in evs:
                if typ == 1:
                    lbl = f"تحصيل {i.method}" + (f" {i.ref}" if i.ref else "")
                    out.append([f"{i.date:%Y-%m-%d}", i.number, lbl, 0.0, _r(i.amount), _r(bal - i.amount)]); bal -= i.amount; continue
                if i.kind == "sale":
                    out.append([f"{i.date:%Y-%m-%d}", i.number, f"فاتورة {i.payment}", _r(i.total), 0.0, _r(bal + i.total)]); bal += i.total
                    if i.payment == "نقدي" and not usd:
                        out.append([f"{i.date:%Y-%m-%d}", i.number, "سداد نقدي", 0.0, _r(i.total), _r(bal - i.total)]); bal -= i.total
                else:
                    out.append([f"{i.date:%Y-%m-%d}", i.number, "مرتجع / إشعار خصم", 0.0, _r(i.total), _r(bal - i.total)]); bal -= i.total
            head = ["التاريخ", "المستند", f"البيان — {c.name} ({cur})", f"مدين ({cur})", f"دائن ({cur})", f"الرصيد ({cur})"]
            return head, out, ["الإجمالي", "", "", _r(sum(r[3] for r in out)), _r(sum(r[4] for r in out)), _r(bal)]
        if name == NAMES[5]:
            from .services import low_stock
            out = [[r["code"], r["name"], r["size"], r["sorting"], r["min"], r["qty"], r["boxes"], r["short"]] for r in low_stock()]
            return ["الكود", "الصنف", "المقاس", "الفرز", "حد الطلب م2", "الرصيد م2", "الرصيد كراتين", "الناقص م2"], out, None
    raise ValueError("تقرير مش معروف")
