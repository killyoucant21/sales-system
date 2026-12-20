import json, os, shutil
from .canon import canonical
from .cades import build_cades
from .api import EtaApi
import base64

def sign_doc(doc, signer, variant="A"):
    cms = build_cades(canonical(doc).encode("utf-8"), signer.cert_der, signer.sign, variant=variant)
    return {**doc, "signatures": [{"signatureType": "I", "value": base64.b64encode(cms).decode()}]}

def check_env(s):
    """بيمنع الغلط: بيانات المُصدر لازم تكون مكتوبة، ورقم حساب التجريبي بتاع فاروق ما يتبعتش على الفعلي"""
    from .settings import TEST_ISSUER
    if not s.issuer_rin or not s.activity_code:
        raise RuntimeError(f"بيانات المُصدر ناقصة في الحساب '{s.name}': اكتب الرقم الضريبي (RIN) وكود النشاط واحفظ الحساب.")
    if s.env == "prod" and s.issuer_rin == TEST_ISSUER["issuer_rin"]:
        raise RuntimeError("إنت على الفعلي بس رقم المُصدر هو رقم حساب التجريبي (فاروق). راجع الحساب المختار.")

DATE_MODE = "today"     # today: تاريخ ووقت الإرسال (الاحتياطي) — doc: تاريخ الفاتورة نفسها


def _prep(s, doc):
    """التاريخ: «today» = تاريخ ووقت الإرسال (UTC، قبل دقيقتين عشان المصلحة ما ترفضش وقت في المستقبل)
    «doc» = تاريخ الفاتورة (لو هو النهارده بيتبعت بوقت الإرسال)"""
    import datetime
    now = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=2)
    d = now.strftime("%Y-%m-%dT%H:%M:%SZ")
    if DATE_MODE == "doc":
        day = str(doc.get("dateTimeIssued") or "")[:10]
        today = datetime.date.today().isoformat()
        if len(day) == 10 and day < today: d = f"{day}T10:00:00Z"
    return {**doc, "dateTimeIssued": d}

def send(s, invs, signer, log=print, batch=20):
    check_env(s)
    api, res = EtaApi(s), []
    for inv in invs:
        if inv.problems: res.append(dict(id=inv.internal_id, status="Error", uuid="", sub="", err=" | ".join(inv.problems)))
    ok = [i for i in invs if not i.problems]
    need = [i for i in ok if i.doc_type != "I" and not i.doc.get("references")]
    if need:                                          # إشعارات الفاتورة الأصلية بتاعتها مش في الملف: ندوّر عليها عند المصلحة برقمها
        rec = {d.get("internalId"): d for d in (api.recent_pages(5) if hasattr(api, "recent_pages") else api.recent(100))}
        for i in need:
            o = rec.get(i.ref.strip())
            if o and o.get("uuid") and o.get("status") == "Valid": i.doc["references"] = [o["uuid"]]
            else:
                why = "مش لاقيها في آخر 500 مستند عند المصلحة — اكتب الـ UUID بتاعها في عمود «الفاتورة الأصلية»" if not o else f"حالتها {o.get('status')} (لازم Valid)"
                res.append(dict(id=i.internal_id, status="Error", uuid="", sub="", err=f"الفاتورة الأصلية {i.ref}: {why}"))
        ok = [i for i in ok if i.doc.get("references")]
    if s.env == "prod" and ok:                      # حماية من تكرار فاتورة اتبعتت قبل كده (حتى لو الإكسيل مش متحدّث)
        known = {d.get("internalId"): d.get("status") for d in api.recent(100)}
        dup = [i for i in ok if known.get(i.internal_id) in ("Valid", "Submitted")]
        for i in dup:
            log(f"{i.internal_id}: موجودة عند المصلحة بحالة {known[i.internal_id]} — متبعتتش تاني")
            res.append(dict(id=i.internal_id, status=known[i.internal_id], uuid="", sub="", err="موجودة عند المصلحة بالفعل — اضغط 'فحص حالة' لتحديثها"))
        ok = [i for i in ok if i not in dup]
    for k in range(0, len(ok), batch):
        part = ok[k:k + batch]; log(f"إرسال {len(part)} فاتورة...")
        docs = {i.internal_id: _prep(s, i.doc) for i in part}
        out = api.submit([sign_doc(d, signer, s.sig_profile) for d in docs.values()])
        alt = "G" if s.sig_profile != "G" else "F"
        bad = [r for r in out if r["status"] == "Rejected" and _sig_error(r["err"])]
        if bad and getattr(s, "sig_fallback", True):
            log(f"المصلحة رفضت التوقيع لـ {len(bad)} فاتورة — بجرّب شكل التوقيع التاني ({alt})...")
            retry = api.submit([sign_doc(docs[r["id"]], signer, alt) for r in bad])
            got = {r["id"]: r for r in retry}
            out = [got.get(r["id"], r) if r in bad else r for r in out]
        res += out
    return res

def _sig_error(err):
    e = str(err or "").lower()
    return "signature" in e or "توقيع" in e

def refresh(s, invs, log=print):
    """بيجيب حالة الفواتير من المصلحة. لو الفاتورة مالهاش UUID محفوظ بيدوّر عليها في آخر المستندات برقمها."""
    api, res = EtaApi(s), []
    need = [i for i in invs if i.status != "Valid" and (i.uuid or i.status == "Submitted")]
    if not need:
        log("مفيش فواتير محتاجة تحديث (لازم تكون اتبعتت وحالتها Submitted أو Invalid)"); return res
    known = {}
    if any(not i.uuid for i in need):
        for d in api.recent(100):                       # الأحدث الأول
            known.setdefault(d.get("internalId"), d.get("uuid"))
    for i in need:
        uuid = i.uuid or known.get(i.internal_id)
        if not uuid: log(f"{i.internal_id}: مش لاقيها عند المصلحة"); continue
        st, err = api.status(uuid)
        if st == "Error": log(f"{i.internal_id}: تعذّر الاستعلام — {err}"); continue      # متغيّرش الحالة المحفوظة
        log(f"{i.internal_id}: {st}")
        res.append(dict(id=i.internal_id, status=st, uuid=uuid, sub="", err=err))
    return res

def write_back(path, invs, results):
    """بيكتب النتايج في نفس ملف الإكسيل (لازم يكون مقفول). بيعمل نسخة احتياطية الأول."""
    by = {i.internal_id: i for i in invs}
    if not path.lower().endswith((".xlsx", ".xlsm")):
        out = os.path.splitext(path)[0] + "_results.tsv"; write_tsv(out, invs, results); return out
    import openpyxl
    keep = path.lower().endswith(".xlsm")
    try:
        bak = os.path.splitext(path)[0] + ".backup" + os.path.splitext(path)[1]
        if not os.path.exists(bak): shutil.copy2(path, bak)
        wb = openpyxl.load_workbook(path, keep_vba=keep); ws = wb.worksheets[0]
        hdr = {str(c.value).strip(): c.column for c in ws[1] if c.value}
        for r in results:
            inv = by.get(r["id"])
            if not inv: continue
            for h in inv.cols:
                if h not in hdr: hdr[h] = ws.max_column + 1; ws.cell(1, hdr[h]).value = h
            st, uu, sb, er = inv.cols
            ws.cell(inv.row, hdr[st]).value = r["status"]
            if r["uuid"]: ws.cell(inv.row, hdr[uu]).value = r["uuid"]
            if r["sub"]: ws.cell(inv.row, hdr[sb]).value = r["sub"]
            ws.cell(inv.row, hdr[er]).value = r["err"]
        wb.save(path)
    except PermissionError:
        raise RuntimeError("مش قادر أكتب في الملف — اقفله من الإكسيل وجرب تاني")
    return path

def write_tsv(path, invs, results):
    c = lambda t: str(t or "").replace("\t", " ").replace("\r", " ").replace("\n", " ")
    by = {i.internal_id: i for i in invs}
    first = invs[0] if invs else None
    cols = first.cols if first else ("حالة الضرائب", "كود الضرائب (UUID)", "رقم الإرسال (Submission ID)", "أخطاء / ملاحظات الرد")
    lines = ["\t".join(["#cols", first.key_header if first else "رقم الفاتورة", *cols])]
    lines += ["\t".join(map(c, [r["id"], r["status"], r["uuid"], r["sub"], r["err"]])) for r in results]
    with open(path, "w", encoding="utf-8", newline="") as f: f.write("\n".join(lines) + "\n")


def _safe_name(x):
    import re
    return re.sub(r"[^\w.\- ]", "_", str(x), flags=re.U).strip() or "invoice"

def _cairo_day(iso):
    """يوم الإرسال (بتوقيت القاهرة) من تاريخ ISO بتاع المصلحة (UTC). لو فشل بيرجّع None"""
    import datetime as dt
    try:
        d = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00")[:26].rstrip("."))
        if d.tzinfo is None: d = d.replace(tzinfo=dt.timezone.utc)
        try:
            from zoneinfo import ZoneInfo; tz = ZoneInfo("Africa/Cairo")
        except Exception: tz = dt.timezone(dt.timedelta(hours=2))
        return d.astimezone(tz).date()
    except Exception: return None


def day_folder(day):
    """اسم فولدر اليوم: «18-12 فواتير الكترونية» (الـ / مش مسموحة في أسماء الفولدرات في ويندوز فاستخدمنا -)"""
    return f"{day.day:02d}-{day.month:02d} فواتير الكترونية"


def download_pdfs(s, invs, folder, log=print):
    """بينزّل PDF للفواتير الـ Valid بس. كل فاتورة بتتحط في فولدر بتاريخ يوم إرسالها (مثلاً «18-12 فواتير الكترونية»)
    واسم الملف «رقم الفاتورة - اسم العميل.pdf». بيرجّع قايمة نتايج: status = PDF أو Error"""
    import datetime as dt
    os.makedirs(folder, exist_ok=True); api, res = EtaApi(s), []
    valid = [i for i in invs if i.status == "Valid"]
    skipped = len(invs) - len(valid)
    if skipped: log(f"اتخطّيت {skipped} فاتورة مش Valid (حدّث الحالة الأول لو لسه مخلصتش)")
    known = {}
    try:
        for d in api.recent(100): known.setdefault(d.get("internalId"), d)
    except Exception as ex: log(f"مقدرتش أجيب تواريخ الإرسال ({ex}) — هستخدم تاريخ النهاردة")
    for i in valid:
        k = known.get(i.internal_id) or {}; uuid = i.uuid or k.get("uuid")
        if not uuid: res.append(dict(id=i.internal_id, status="Error", uuid="", sub="", err="مش لاقي الفاتورة عند المصلحة")); continue
        data, err = api.pdf(uuid)
        if data is None: log(f"{i.internal_id}: فشل — {err}"); res.append(dict(id=i.internal_id, status="Error", uuid=uuid, sub="", err=err)); continue
        day = _cairo_day(k.get("dateTimeReceived") or k.get("dateTimeIssued")) or dt.date.today()
        sub = os.path.join(folder, day_folder(day)); os.makedirs(sub, exist_ok=True)
        name = _safe_name(f"{i.internal_id} - {i.customer}" if i.customer else i.internal_id)[:150]
        path = os.path.join(sub, name + ".pdf")
        with open(path, "wb") as f: f.write(data)
        log(f"{i.internal_id}: اتنزّلت ← {day_folder(day)}"); res.append(dict(id=i.internal_id, status="PDF", uuid=uuid, sub="", err=path))
    return res
