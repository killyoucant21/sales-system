"""سجل الحركات الكامل: بيلف على العمليات المهمة (تصاريح، إذون، أمن، مراجعة، فواتير، مستخدمين، أسعار، ضرائب)
ويسجل مين عمل إيه وإمتى ومن أنهي جهاز — حتى المحاولة اللي فشلت. الأدمن بس يشوفه، ومحدش يقدر يمسحه من البرنامج."""
from __future__ import annotations
import functools, inspect
from sqlalchemy import select
from . import db
from .models import AuditLog

_dev = None
CURRENT = ""          # المستخدم اللي داخل دلوقتي (للعمليات اللي مش بتاخد اسم المستخدم)


def _device():
    global _dev
    if _dev is None:
        from .import_guard import device_info
        d = device_info(); _dev = dict(computer=d["computer"], ip=d["ip"])
    return _dev


def log(username, action, target="", details="", result="تم"):
    try:
        with db.session() as s:
            s.add(AuditLog(username=str(username or CURRENT or "")[:60], action=action[:80], target=str(target or "")[:200],
                           details=str(details or "")[:600], result=result[:20], **_device()))
            s.commit()
    except Exception:
        pass                                   # السجل عمره ما يوقف الشغل


def _ids(v):
    if isinstance(v, (list, tuple, set)): return ", ".join(str(x) for x in list(v)[:20])
    return str(v)


def _nums(model, ids):
    """أرقام المستندات بدل الـ id الداخلي (De-12 / Pe-5)"""
    try:
        ids = list(ids) if isinstance(ids, (list, tuple, set)) else [ids]
        with db.session() as s:
            m = {o.id: o.number for o in s.scalars(select(model).where(model.id.in_(ids)))}
        return "، ".join(m.get(i, str(i)) for i in ids[:20]) + (f" (+{len(ids) - 20})" if len(ids) > 20 else "")
    except Exception:
        return _ids(ids)


def _cname(cid):
    try:
        from .models import Customer
        with db.session() as s:
            c = s.get(Customer, cid); return c.name if c else str(cid)
    except Exception: return str(cid)


def _res(r):
    if isinstance(r, (list, tuple)): return "، ".join(str(x) for x in r)
    if isinstance(r, int): return f"العدد: {r}"
    return str(r)


def _wrap(mod, name, action, user_arg="user_name", target=None, details=None):
    fn = getattr(mod, name, None)
    if fn is None or getattr(fn, "_audited", False): return
    sig = inspect.signature(fn)

    @functools.wraps(fn)
    def w(*a, **k):
        try: ba = sig.bind_partial(*a, **k); args = dict(ba.arguments)
        except TypeError: args = {}
        u = args.get(user_arg, "")
        if hasattr(u, "username"): u = u.username
        tg = target(args) if target else ""
        try:
            res = fn(*a, **k)
        except Exception as e:
            log(u, action, tg, f"{details(args, None) if details else ''} ✗ {e}", "فشل"); raise
        try:
            if callable(target) and not tg: tg = target(args)
            log(u, action, tg, details(args, res) if details else "")
        except Exception: pass
        return res
    w._audited = True
    setattr(mod, name, w)


def install():
    """بيتنادى مرة عند فتح البرنامج"""
    from . import cycle as cy, services as sv, export_sales as ex
    from .models import Delivery, Permit, Invoice, Customer
    D = lambda a, k="ids": _nums(Delivery, a.get(k)); P = lambda a, k="ids": _nums(Permit, a.get(k)); I = lambda a, k="invoice_id": _nums(Invoice, a.get(k))
    W = _wrap
    W(cy, "save_permit", "حفظ تصريح", target=lambda a: a.get("permit_id") or "جديد",
      details=lambda a, r: f"{'إرسال للاعتماد — ' if a.get('submit') else ''}{len(a.get('lines') or [])} صنف — {_nums(Permit, r)}")
    W(cy, "instant_approve", "اعتماد فوري لتصريح", target=lambda a: P(a, "permit_id"))
    W(cy, "approve_permits", "اعتماد تصاريح", target=P, details=lambda a, r: f"اتعتمد {r}" + (" — فوق حد الائتمان (بصلاحية)" if a.get("override") else ""))
    W(cy, "reject_permit", "رفض تصريح", target=lambda a: P(a, "permit_id"), details=lambda a, r: f"السبب: {a.get('reason')}")
    W(cy, "cancel_permit", "إلغاء تصريح", target=lambda a: P(a, "permit_id"))
    W(cy, "create_delivery", "إذن صرف مخزن", target=lambda a: f"تصريح {P(a, 'permit_id')}",
      details=lambda a, r: f"إذن {_nums(Delivery, r)} — عربية {a.get('car', '')} سواق {a.get('driver', '')}")
    W(cy, "create_cps", "إذن مخزن تصدير CPS", target=lambda a: P(a, "permit_ids"), details=lambda a, r: _res(r[0]) if isinstance(r, tuple) else _res(r))
    W(cy, "cancel_delivery", "إلغاء إذن", target=lambda a: D(a, "delivery_id"))
    W(cy, "sales_issue", "إصدار إذن التسليم والفاتورة", target=D, details=lambda a, r: "فواتير: " + _res(r))
    W(cy, "gate_exit", "خروج من البوابة (الأمن)", target=D, details=lambda a, r: _res(r))
    W(cy, "review_approve", "مراجعة — اعتماد", target=D, details=lambda a, r: _res(r))
    W(cy, "review_return", "مراجعة — رجوع للمبيعات", target=D, details=lambda a, r: f"السبب: {a.get('reason')}")
    W(cy, "export_post_review", "مراجعة التصدير — مطابقة", target=D)
    W(cy, "export_post_flag", "مراجعة التصدير — ملاحظة", target=D, details=lambda a, r: f"{a.get('note')}")
    W(cy, "save_shipping", "بيانات الشحن والجمارك", user_arg="user", target=lambda a: D(a, "did"), details=lambda a, r: f"{a.get('data')}")
    W(sv, "save_invoice", "حفظ فاتورة", target=lambda a: a.get("invoice_id") or "جديدة",
      details=lambda a, r: f"{(a.get('data') or {}).get('status', '')} — {len(a.get('lines') or [])} صنف — {_nums(Invoice, r)}")
    W(sv, "set_status", "تغيير حالة فاتورة", target=I, details=lambda a, r: f"← {a.get('status')}")
    W(sv, "delete_draft", "حذف مسودة فاتورة", user_arg="-", target=I)
    W(sv, "create_user", "إنشاء مستخدم", user_arg="-", target=lambda a: a.get("username"),
      details=lambda a, r: f"{'أدمن' if a.get('is_admin') else 'مستخدم'} — صلاحيات: {','.join(a.get('perms') or [])}")
    W(sv, "update_user", "تعديل مستخدم", user_arg="-", target=lambda a: f"id {a.get('uid')}",
      details=lambda a, r: "; ".join(f"{k}={'***' if k == 'new_password' else v}" for k, v in a.items() if k != "uid" and v is not None))
    W(sv, "set_eta_target", "تغيير بيئة/شركة الضرائب", user_arg="user", target=lambda a: f"{a.get('company')} / {a.get('env')}")
    W(sv, "queue_eta", "إرسال للضرائب (الطابور)", user_arg="-", target=lambda a: I(a, "invoice_ids"))
    from . import collections as col
    W(col, "add_payment", "تحصيل من عميل", details=lambda a, r: f"{r} — {a.get('amount')} {a.get('method', 'نقدي')} {a.get('ref', '')}",
      target=lambda a: _cname(a.get("customer_id")))
    W(col, "cancel_payment", "إلغاء إيصال تحصيل", target=lambda a: f"id {a.get('payment_id')}", details=lambda a, r: f"{r} — السبب: {a.get('reason')}")
    from . import finance as fin
    W(fin, "add_expense", "تسجيل مصروف", details=lambda a, r: f"{r} — {a.get('category')} {a.get('amount')} {a.get('method', '')}")
    W(fin, "cancel_expense", "إلغاء مصروف", target=lambda a: f"id {a.get('expense_id')}", details=lambda a, r: a.get("reason"))
    W(fin, "add_cash", "حركة خزنة", details=lambda a, r: f"{r} — {a.get('direction')} {a.get('amount')} — {a.get('reason', '')}")
    W(fin, "set_check", "متابعة شيك", target=lambda a: f"id {a.get('payment_id')}", details=lambda a, r: a.get("state"))
    W(ex, "set_rate", "سعر الصرف", user_arg="user", target=lambda a: f"{a.get('rate')} ({a.get('source', 'يدوي')})")
    W(ex, "save_price_rules", "قائمة أسعار التصدير", user_arg="user", details=lambda a, r: f"{len(a.get('rows') or [])} سطر")


def rows(d1=None, d2=None, q="", limit=5000) -> list[dict]:
    import datetime as dt
    with db.session() as s:
        st = select(AuditLog).order_by(AuditLog.id.desc())
        if d1: st = st.where(AuditLog.at >= dt.datetime.combine(d1, dt.time()))
        if d2: st = st.where(AuditLog.at < dt.datetime.combine(d2, dt.time()) + dt.timedelta(days=1))
        if q:
            like = f"%{q}%"
            from sqlalchemy import or_
            st = st.where(or_(AuditLog.username.like(like), AuditLog.action.like(like), AuditLog.target.like(like), AuditLog.details.like(like)))
        return [dict(id=r.id, at=r.at, user=r.username, action=r.action, target=r.target, details=r.details, result=r.result,
                     computer=r.computer, ip=r.ip) for r in s.scalars(st.limit(limit))]
