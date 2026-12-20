"""الربط بين فواتير برنامج المبيعات وكود الفاتورة الإلكترونية (eta_legacy/eta).

- الحسابات (Client ID / Secret / باسورد التوكن / بيانات المُصدر) هي نفس حسابات برنامج الفاتورة الإلكترونية،
  ومحفوظة في %APPDATA%\\EtaInvoicing على جهاز التوكن (مشفّرة بحساب الويندوز).
- الفاتورة بتتبعت «I»، والمرتجع بيتبعت إشعار خصم «C» مشاور على UUID الفاتورة الأصلية.
"""
from __future__ import annotations
import os, sys, datetime as dt
from decimal import Decimal


def _ensure_path():
    from . import db
    for base in (db.resource("eta_legacy"), os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eta_legacy")):
        if os.path.isdir(os.path.join(base, "eta")) and base not in sys.path:
            sys.path.insert(0, base); break


_ensure_path()


def D(x) -> Decimal:
    return Decimal(str(x or 0))


def _now_utc():
    import datetime as _d
    return (_d.datetime.now(_d.timezone.utc) - _d.timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")


def build_doc(inv, s) -> tuple[dict, list]:
    """inv: Invoice (محمّلة ببنودها والعميل والفاتورة الأصلية). s: eta.settings.Settings. بيرجّع (doc, مشاكل)"""
    from eta.util import r5, rounder
    from eta.builder import _issuer
    R = rounder(getattr(s, "decimals", 5)); unit = getattr(s, "unit_type", "MTK") or "MTK"
    probs, items = [], []
    t_sales = t_disc = t_net = t_tax = Decimal(0)
    export = (inv.channel == "export") or ((getattr(inv, "currency", "EGP") or "EGP") != "EGP")
    cur = (getattr(inv, "currency", "") or "USD") if export else "EGP"; fx = D(getattr(inv, "rate", 1) or 1)
    if export and fx <= 1: probs.append("فاتورة التصدير مالهاش سعر صرف")
    for l in inv.lines:
        qty, price, pct, rate = D(l.qty), D(l.unit_price), D(l.discount_pct), D(l.vat_rate)
        sold = price
        if export: price = R(sold * fx); rate = Decimal(0)
        sales = R(qty * price); disc = R(sales * pct / 100); net = R(sales - disc); tax = R(net * rate / 100)
        gs1 = (l.gs1 or "").strip()
        if not gs1: probs.append(f"الصنف {l.code} مالوش كود GS1")
        it = {"description": " ".join(x for x in (l.description, l.size, l.sorting, l.color) if x) or l.code,
              "itemType": "GS1", "itemCode": gs1, "unitType": unit, "quantity": r5(qty), "internalCode": l.code,
              "salesTotal": sales, "total": R(net + tax), "valueDifference": 0, "totalTaxableFees": 0, "netTotal": net,
              "itemsDiscount": 0,
              "unitValue": ({"currencySold": cur, "amountEGP": R(price), "amountSold": r5(sold), "currencyExchangeRate": r5(fx)} if export
                            else {"currencySold": "EGP", "amountEGP": R(price)}),
              "taxableItems": [{"taxType": "T1", "amount": tax, "subType": "V009" if rate else "V001", "rate": rate}]}
        if disc: it["discount"] = {"rate": pct, "amount": disc}
        items.append(it)
        t_sales += sales; t_disc += disc; t_net += net; t_tax += tax
    if not items: probs.append("مفيش بنود")
    c = inv.customer
    if export:
        # زي فواتير التصدير اللي بتطلع من السيستم: عميل أجنبي F، والعنوان/المدينة = عنوان الوكيل، والدولة بكود ISO
        cc = ((c.country_code or "").upper() or "XX").replace("LE", "LY")
        place = (c.address or "").strip() or (c.country or cc)
        receiver = {"address": {"country": cc, "governate": place, "regionCity": place, "street": place, "buildingNumber": "1"},
                    "type": "F", "id": (c.tax_id or "").strip() or (c.old_code or "1"), "name": c.name}
        if not c.country_code: probs.append(f"الوكيل {c.name} مالوش كود دولة")
    else:
        rtype = (c.receiver_type or "B").upper()
        rid = (c.tax_id or "").strip()
        if rtype == "B" and not rid: probs.append(f"العميل {c.name} (شركة) مالوش رقم ضريبي")
        if rtype == "P" and rid and len(rid) != 14: rtype = "B" if len(rid) == 9 else rtype
        gov = (c.governorate or "").strip() or s.def_governate
        receiver = {"address": {"country": "EG", "governate": gov, "regionCity": gov or s.def_city,
                                "street": (c.address or "").strip() or s.def_street, "buildingNumber": "1"},
                    "type": rtype, "id": rid, "name": c.name}
    # dateTimeIssued: _prep في الإرسال بيحطه = وقت الإرسال (زرار «بتاريخ اليوم») أو تاريخ الفاتورة
    doc = {"issuer": _issuer(s),
           "receiver": receiver,
           "documentType": "C" if inv.kind == "return" else "I", "documentTypeVersion": "1.0",
           "dateTimeIssued": f"{inv.date:%Y-%m-%d}T00:00:00Z", "taxpayerActivityCode": s.activity_code, "internalID": inv.number,
           "invoiceLines": items, "totalDiscountAmount": t_disc, "totalSalesAmount": t_sales, "netAmount": t_net,
           "taxTotals": [{"taxType": "T1", "amount": t_tax}], "totalAmount": t_net + t_tax,
           "extraDiscountAmount": 0, "totalItemsDiscountAmount": 0}
    po = _delivery_number(inv)
    if po: doc["purchaseOrderReference"] = po                        # زي السيستم: PO Reference = رقم إذن التسليم De-
    if inv.kind == "return":
        ref = inv.ref_invoice
        if ref is None or not ref.eta_uuid: probs.append("الفاتورة الأصلية مالهاش UUID من المصلحة")
        else: doc["references"] = [ref.eta_uuid]
    return doc, probs


def _delivery_number(inv):
    if not getattr(inv, "delivery_id", None): return ""
    try:
        from . import db
        from .models import Delivery
        with db.session() as ss:
            d = ss.get(Delivery, inv.delivery_id); return d.number if d else ""
    except Exception:
        return ""


def companies():
    from eta.settings import companies as _c
    return _c()


def profile(company, env):
    from eta.settings import profile_of
    return profile_of(company, env)


def import_cfg(path, password) -> int:
    from eta.cfgio import import_settings
    return import_settings(path, password)


def has_secrets() -> bool:
    try:
        from eta.settings import Settings
        return any(Settings.get(n).client_id and Settings.get(n).secret_enc for n in Settings.names())
    except Exception:
        return False


def check_token(s) -> str:
    from eta.token import check_token as _ct
    return _ct(getattr(s, "pkcs11_dll", ""))


def date_mode() -> str:
    """العادي «today»: بتتبعت بتاريخ يوم الإرسال (فواتير يوم 20 بتترفع يوم 21 بتاريخ 21) —
    الزرار الاحتياطي «الإرسال بتاريخ الفاتورة» بيخليها «doc»"""
    from . import services as sv
    return "doc" if (sv.get_setting("eta_send_doc_date", "0") or "0") == "1" else "today"


def apply_date_mode():
    try:
        import eta.engine as en
        en.DATE_MODE = date_mode()
    except Exception: pass
    return date_mode()
