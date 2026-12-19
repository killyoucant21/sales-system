import json, time, requests
from .canon import dumps

def _err(e):
    parts = []
    def walk(n):
        if isinstance(n, dict):
            if n.get("message"): parts.append(str(n["message"]))
            for d in n.get("details") or []: walk(d)
    walk(e); return " | ".join(dict.fromkeys(parts))

class EtaApi:
    def __init__(self, s):
        self.s, self.http, self.token = s, requests.Session(), None
    def _call(self, method, url, **kw):
        """بيعيد المحاولة تلقائي لو المصلحة قالت 'طلبات كتير' (429)"""
        for _ in range(8):
            r = self.http.request(method, url, **kw)
            if r.status_code != 429: return r
            time.sleep(float(r.headers.get("Retry-After", 1) or 1) + 0.5)
        return r
    def recent(self, size=100):
        self.auth()
        r = self._call("GET", f"{self.s.api_url}/api/v1/documents/recent", params={"pageNo": 1, "pageSize": size}, timeout=60)
        return r.json().get("result", []) if r.status_code == 200 else []
    def recent_pages(self, pages=5, size=100):
        """آخر مستندات على عدة صفحات (لحد pages×size) — لدوّر على فاتورة أصلية قديمة لإشعار خصم/إضافة"""
        self.auth(); out = []
        for p in range(1, pages + 1):
            r = self._call("GET", f"{self.s.api_url}/api/v1/documents/recent", params={"pageNo": p, "pageSize": size}, timeout=60)
            if r.status_code != 200: break
            part = r.json().get("result", []); out += part
            if len(part) < size: break
        return out
    def auth(self):
        if self.token: return
        r = self.http.post(self.s.id_url + "/connect/token", data={"grant_type": "client_credentials", "client_id": self.s.client_id,
                           "client_secret": self.s.secret, "scope": "InvoicingAPI"}, timeout=60)
        if r.status_code != 200: raise RuntimeError("فشل الدخول على المصلحة (راجع Client ID / Secret / البيئة): " + r.text)
        self.token = r.json()["access_token"]; self.http.headers["Authorization"] = "Bearer " + self.token

    def submit(self, docs):
        self.auth()
        r = self._call("POST", self.s.api_url + "/api/v1/documentsubmissions", data=dumps({"documents": docs}).encode("utf-8"),
                       headers={"Content-Type": "application/json"}, timeout=180)
        try: j = r.json()
        except Exception: j = None
        if not j or ("acceptedDocuments" not in j and "rejectedDocuments" not in j):
            msg = (_err(j.get("error")) if isinstance(j, dict) else "") or r.text
            return [dict(id=d["internalID"], status="Error", uuid="", sub="", err=f"HTTP {r.status_code}: {msg}") for d in docs]
        sub, out = j.get("submissionId", ""), []
        for a in j.get("acceptedDocuments") or []: out.append(dict(id=a["internalId"], status="Submitted", uuid=a["uuid"], sub=sub, err=""))
        for a in j.get("rejectedDocuments") or []: out.append(dict(id=a["internalId"], status="Rejected", uuid="", sub=sub, err=_err(a.get("error"))))
        return out

    def pdf(self, uuid):
        """نسخة PDF من الفاتورة (للفواتير الـ Valid). بيرجّع (bytes, خطأ)"""
        self.auth()
        r = self._call("GET", f"{self.s.api_url}/api/v1/documents/{uuid}/pdf", timeout=120)
        time.sleep(0.6)
        if r.status_code == 200 and r.content[:4] == b"%PDF": return r.content, ""
        return None, f"HTTP {r.status_code}: {r.text[:300]}"

    def search(self, **params):
        """Search Documents (الجديد). بيرجّع (قايمة, continuationToken). المصلحة بتسمح بطلب واحد كل 2 ثانية"""
        self.auth(); time.sleep(2.1)
        r = self._call("GET", f"{self.s.api_url}/api/v1.0/documents/search", params={k: v for k, v in params.items() if v not in (None, "")}, timeout=90)
        if r.status_code != 200: raise RuntimeError(f"البحث فشل HTTP {r.status_code}: {r.text[:300]}")
        j = r.json(); return j.get("result", []), (j.get("metadata") or {}).get("continuationToken", "")

    def search_range(self, d_from, d_to, direction="Received", log=print, stop=lambda: False, **extra):
        """كل المستندات (مرسلة/مستلمة) بين تاريخين: بيقسّم المدة لفترات 30 يوم (حد المصلحة) وبيقلّب الصفحات. d_from/d_to: datetime.date"""
        import datetime as dt
        out, a = [], d_from
        while a <= d_to and not stop():
            b = min(a + dt.timedelta(days=29), d_to); tok = ""
            log(f"بحث من {a} إلى {b}...")
            while not stop():
                part, tok = self.search(direction=direction, submissionDateFrom=f"{a}T00:00:00Z", submissionDateTo=f"{b}T23:59:59Z", pageSize=100, continuationToken=tok, **extra)
                out += part
                if not part or not tok or tok == "EndofResultSet": break
            a = b + dt.timedelta(days=1)
        return out

    def find_by_internal_id(self, num, months=12, log=print):
        """بيدوّر على فاتورة برقمها (internalID) في آخر months شهر، فترة 30 يوم في كل مرة (من الأحدث للأقدم)"""
        import datetime as dt
        end = dt.date.today()
        for k in range(months):
            b = end - dt.timedelta(days=30 * k); a = b - dt.timedelta(days=29)
            log(f"بحث عن {num} ({a} → {b})...")
            part, _ = self.search(internalID=num, direction="Sent", submissionDateFrom=f"{a}T00:00:00Z", submissionDateTo=f"{b}T23:59:59Z", pageSize=10)
            for d in part:
                if str(d.get("internalId", "")).strip().lower() == num.strip().lower(): return d
        return None

    def get_document(self, uuid):
        """الفاتورة كاملة من المصلحة: بيرجّع (الرد, المستند كـ dict, خطأ)"""
        import json as _j
        self.auth()
        r = self._call("GET", f"{self.s.api_url}/api/v1/documents/{uuid}/raw", timeout=60)
        if r.status_code != 200: return {}, None, f"HTTP {r.status_code}: {r.text[:300]}"
        j = r.json(); d = j.get("document")
        try: doc = _j.loads(d) if isinstance(d, str) else d
        except Exception: doc = None
        if not isinstance(doc, dict): return j, None, "رد المصلحة مفيهوش بيانات المستند"
        return j, doc, ""

    def status(self, uuid):
        self.auth()
        r = self._call("GET", f"{self.s.api_url}/api/v1/documents/{uuid}/raw", timeout=60)
        time.sleep(0.6)
        if r.status_code != 200: return "Error", f"HTTP {r.status_code}: {r.text[:300]}"
        j = r.json(); st = j.get("status", ""); errs = []
        if st == "Invalid":
            for step in (j.get("validationResults") or {}).get("validationSteps") or []:
                if step.get("status") == "Invalid":
                    e = step.get("error") or {}; errs.append(f'{step.get("stepName")}: {_err(e)} {e.get("error", "")}'.strip())
        return st, " | ".join(errs)
