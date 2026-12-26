"""نسخة الويب من برنامج سيراميكا فينيسيا — Flask، نفس قاعدة البيانات ومنطق الشغل."""
import os, sys, re, datetime as dt
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from flask import Flask, render_template, request, redirect, url_for, session, abort, send_file
from sales import db, services as sv, hr, gate_office as gate
from sales.models import Employee
from sqlalchemy import select, func

_BASE = os.path.join(sys._MEIPASS, "web") if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
app = Flask(__name__,
            template_folder=os.path.join(_BASE, "templates"),
            static_folder=os.path.join(_BASE, "static"))
app.secret_key = os.environ.get("VENEZIA_SECRET", "venezia-dev-secret-change-me")

_DB_READY = False
_DB_ERR = ""


def _ensure_db():
    """بيحاول يفتح القاعدة. بيرجّع True لو اتصل، False لو لسه محتاج إعداد (وساعتها نوديه لشاشة الإعداد)."""
    global _DB_READY, _DB_ERR
    if _DB_READY:
        return True
    url = os.environ.get("VENEZIA_DB")   # مثال: mssql+pyodbc://... (من web_config.txt)
    if not url:
        return False                      # مفيش اتصال محفوظ → وضع الإعداد
    try:
        db.init(url); _DB_READY = True; _DB_ERR = ""; return True
    except Exception as e:
        _DB_ERR = str(e)[:200]; return False


# ======= القائمة (نفس ترتيب البرنامج) =======
import pages_full as PF
NAV = PF.FULL_NAV
# فهرس المجموعة لكل مفتاح (يشمل البنود داخل الأقسام الفرعية)
_KEY_GROUP = {}
for grp, _i, _c, items in NAV:
    for it in items:
        if it[0] == "::sub":
            for k, _l in it[2]:
                _KEY_GROUP[k] = grp
        else:
            _KEY_GROUP[it[0]] = grp
# مفاتيح إنشاء التصاريح (أزرار «جديد» تظهر داخل شاشة القائمة)


def _common():
    now = dt.datetime.now()
    return dict(nav=NAV, user=_user(), company=sv.get_setting("company_name_ar") or "سيراميكا فينيسيا",
                today=now.strftime("%Y-%m-%d"), now_time=now.strftime("%I:%M %p"))


def _user():
    uid = session.get("uid")
    if not uid:
        return None
    with db.session() as s:
        from sales.models import User
        return s.get(User, uid)


def _require(perm=None):
    u = _user()
    if not u:
        return None
    return u


@app.before_request
def _boot():
    if _ensure_db():
        return
    # مفيش اتصال بقاعدة البيانات → ودّي المستخدم لشاشة الإعداد (ماعدا شاشة الإعداد نفسها والملفات الثابتة)
    if request.endpoint in ("web_setup", "web_setup_save", "static"):
        return
    return redirect(url_for("web_setup"))


@app.route("/setup", methods=["GET"])
def web_setup():
    if _DB_READY:
        return redirect(url_for("home"))
    return render_template("setup.html", err=_DB_ERR, cur=_current_conn())


@app.route("/setup/save", methods=["POST"])
def web_setup_save():
    global _DB_READY, _DB_ERR
    server = (request.form.get("server") or "").strip()
    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    database = (request.form.get("database") or "").strip()
    driver = (request.form.get("driver") or "ODBC Driver 17 for SQL Server").strip()
    cur = dict(server=server, username=username, database=database, driver=driver)
    if not server or not database:
        return render_template("setup.html", err="اكتب اسم السيرفر واسم قاعدة البيانات.", cur=cur)
    new_url = _build_mssql_url(server, username, password, database, driver)
    try:
        db.init(new_url)
    except Exception as e:
        return render_template("setup.html", err="فشل الاتصال: " + str(e)[:170], cur=cur)
    # نجح الاتصال → نحفظ web_config.txt ونعلّم إن القاعدة جاهزة
    os.environ["VENEZIA_DB"] = new_url
    _DB_READY = True; _DB_ERR = ""
    try:
        with open(_web_cfg_path(), "w", encoding="utf-8") as f:
            f.write("# سطر الاتصال بـ SQL Server (اتكتب من شاشة الإعداد).\n")
            f.write(new_url + "\n")
    except Exception:
        pass
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    from sales.models import User
    _ensure_db()
    with db.session() as s:
        no_users = (s.scalar(select(func.count(User.id))) or 0) == 0
    if request.method == "POST":
        if no_users:   # أول تشغيل — نعمل المدير الرئيسي
            un = (request.form.get("username") or "").strip()
            pw = request.form.get("password") or ""
            if not un or not pw:
                return render_template("login.html", first_run=True, error="اكتب اسم المستخدم وكلمة المرور")
            try:
                sv.create_user(un, pw, full_name=(request.form.get("full_name") or "").strip(), is_admin=True)
            except Exception as e:
                return render_template("login.html", first_run=True, error=str(e)[:120])
            u = sv.login(un, pw)
            if u:
                session["uid"] = u.id
                return redirect(url_for("home"))
            return render_template("login.html", first_run=True, error="تعذّر إنشاء المدير")
        u = sv.login(request.form.get("username", ""), request.form.get("password", ""))
        if u:
            session["uid"] = u.id
            return redirect(url_for("home"))
        return render_template("login.html", error="اسم المستخدم أو كلمة المرور غير صحيحة")
    return render_template("login.html", first_run=no_users)


@app.route("/recover", methods=["GET", "POST"])
def recover():
    from sales import recovery
    if request.method == "POST":
        try:
            recovery.reset_admin_password(request.form.get("key", ""), request.form.get("username", ""),
                                          request.form.get("new_password", ""))
            return render_template("recover.html", ok="تم تغيير الباسورد — تقدر تدخل بيه دلوقتي.")
        except Exception as e:
            return render_template("recover.html", error=str(e)[:160])
    return render_template("recover.html")


@app.route("/p/admin_users/import_pw", methods=["POST"])
def admin_import_pw():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import import_guard as ig
    try:
        ig.set_import_password(u, request.form.get("import_pw", ""))
    except Exception as e:
        return redirect(url_for("page", key="admin_users", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="admin_users", saved="imppw"))


@app.route("/p/admin_users/lock_import", methods=["POST"])
def admin_lock_import():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import import_guard as ig
    try:
        ig.lock_import(u)
    except Exception as e:
        return redirect(url_for("page", key="admin_users", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="admin_users", saved="implock"))


@app.route("/p/admin_users/recovery_key", methods=["POST"])
def admin_recovery_key():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import recovery
    try:
        key = recovery.create(u)
        session["_last_key"] = key
        return redirect(url_for("page", key="admin_users", saved="key"))
    except Exception as e:
        return redirect(url_for("page", key="admin_users", saved="err", msg=str(e)[:100]))


@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
def home():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    with db.session() as s:
        n_emp = s.scalar(select(func.count(Employee.id)).where(Employee.status == "active")) or 0
    try:
        al = hr.hr_alerts()
        alerts = sum(al["counts"].values())
    except Exception:
        alerts = 0
    kpis = [(f"{n_emp:,}", "إجمالي العاملين", "#0E7490"),
            (f"{alerts:,}", "تنبيهات الشؤون الإدارية", "#DC2626"),
            ("ويب ✓", "نفس قاعدة البيانات", "#166534"),
            (dt.datetime.now().strftime("%Y-%m-%d"), "تاريخ اليوم", "#7C3AED")]
    return render_template("home.html", active="home", kpis=kpis, **_common())


# ======= موجّه الصفحات =======
def _tbl(cells, cls=""):
    out = []
    for c in cells:
        if isinstance(c, dict):
            out.append(c)
        else:
            out.append({"text": c})
    return {"cells": out, "cls": cls}


# خريطة: مفتاح الشاشة ← كيان الحقول الإضافية (لزرار «➕ عمود» السريع)
_CF_KEY_ENTITY = {
    "items": "item", "items_gs1": "item", "price_edit": "item",
    "customers_local": "customer", "customers_export": "customer",
    "hr_directory": "employee",
    "sup_register": "supplier", "sup_accounts": "supplier",
    "local_permits": "permit", "cash_permits": "permit", "export_permits": "permit",
    "invoices_local": "permit", "deliveries": "permit",
    "hr_effects": "effect", "hr_warnings": "warning", "hr_certificates": "certificate",
    "hr_clinic": "clinic", "hr_it_custody": "custody", "hr_exits": "exit", "hr_postal": "letter",
    "fin_cash_out": "expense", "fin_cash_in": "cashmove",
    "fin_checks": "payment", "fin_bank": "payment", "fin_statement": "payment",
}


@app.route("/p/<key>")
def page(key):
    u = _user()
    if not u:
        return redirect(url_for("login"))
    fn = PAGES.get(key)
    ctx = dict(active=key, open_group=_KEY_GROUP.get(key), cf_entity_for_key=_CF_KEY_ENTITY.get(key), **_common())
    if not fn:
        ctx.update(heading="قيد الإنشاء للويب", subtitle="الشاشة دي بيتم تحويلها للويب حالياً.", headers=["—"], rows=[],
                   note="الصفحة دي موجودة في برنامج سطح المكتب وجاري تحويلها للويب.")
        return render_template("table.html", **ctx)
    try:
        data = fn(request.args)
        ctx.update(data)
    except Exception as e:
        ctx.update(heading=ctx.get("heading") or "الشاشة", subtitle="", headers=["—"], rows=[],
                   note="تعذّر تحميل بيانات الشاشة: " + str(e)[:200])
    if session.get("import_errors") and session.get("import_errors_page") == key and not ctx.get("extra_note"):
        ctx["extra_note"] = dict(url=url_for("import_errors_xlsx"),
                                 text=f"⬇ تصدير أخطاء/تحذيرات آخر استيراد ({len(session['import_errors'])}) Excel")
    return render_template(ctx.get("_template", "table.html"), **ctx)


# ---------- شاشات مكتب الأمن ----------
def p_gate_attendance(args):
    d = _date(args.get("date"))
    shift = args.get("shift", "كل الورديات")
    rows_src = hr.gate_attendance(d, None if shift == "كل الورديات" else shift)
    rows = []
    for n, r in enumerate(rows_src, 1):
        pill = "ok" if r["tier"] == 0 else "bad"
        rows.append(_tbl([n, r["code"], r["name"], r["sub"], r["dept"], r["shift"],
                          {"text": r["status"], "pill": pill},
                          f"AM {r['log_in']}" if r["log_in"] else "—"]))
    return dict(heading="مكتب الأمن — بيان دخول الموظفين (حضور البوابة)", hdr_class="red",
                subtitle="الحاضرين فعلياً بالبوابة فقط — بأوقات الدخول وحالة التأخير.",
                note="يعرض الموظفين الحاضرين بالبوابة فقط لاستبعاد الغائبين وتسهيل عمل الأمن.",
                kpis=[(len(rows_src), "إجمالي الحاضرين", "#166534"),
                      (len({r['sub'] or r['dept'] for r in rows_src}), "الأقسام المغطاة", "#0E7490"),
                      (sum(1 for r in rows_src if r["tier"]), "المتأخرون", "#DC2626")],
                toolbar=[{"type": "date", "name": "date", "label": "تاريخ الحضور", "value": d.isoformat()},
                         {"type": "select", "name": "shift", "label": "الوردية", "value": shift,
                          "options": ["كل الورديات"] + list(hr.SHIFTS.keys())}],
                headers=["#", "كود", "اسم الموظف", "القسم الفرعي", "المصنع/الإدارة", "الوردية", "حالة التأخير", "وقت الدخول"],
                rows=rows)


def p_gate_dispatch(args):
    d = _date(args.get("date"))
    kind_opts = ["الكل (شامل محلي + تصدير + دعاية)", "محلي", "تصدير", "دعاية"]
    kind_sel = args.get("kind", kind_opts[0])
    kind = "الكل" if kind_sel.startswith("الكل") else kind_sel
    data = gate.gate_dispatch(d, kind)
    rows = []
    for r in data["rows"]:
        rows.append(_tbl([r["size"], f"{r['cap']:g}", _m(r["أول"]), _m(r["ثاني"]), _m(r["تجاري"]), _m(r["رابع"]),
                          {"text": _m(r["total"])}]))
    tt = data["totals"]
    rows.append(_tbl(["الإجماليات", "", _m(tt["أول"]), _m(tt["ثاني"]), _m(tt["تجاري"]), _m(tt["رابع"]), _m(tt["total"])], cls="total"))
    kp = data["kpis"]
    return dict(heading="بيان منصرف مكتب أمن البوابة", hdr_class="red",
                subtitle="كميات المنصرف الخارج من بوابة الأمن بالمقاس والسعة والدرجات — بالمتر والكرتونة.",
                caption=f"عدد البنود: {data['n_items']} مقاس وسعة — إجمالي الكراتين: {data['grand_c']:,.0f}",
                kpis=[(f"{data['grand_m']:,.2f}", "إجمالي المنصرف (م²)", "#DC2626"),
                      (f"{kp['محلي']['m']:,.0f} / {kp['محلي']['n']}", "محلي (م² / إذن)", "#2563EB"),
                      (f"{kp['تصدير']['m']:,.0f} / {kp['تصدير']['n']}", "تصدير (م² / إذن)", "#059669"),
                      (f"{kp['دعاية']['m']:,.0f} / {kp['دعاية']['n']}", "دعاية (م² / إذن)", "#B45309")],
                toolbar=[{"type": "date", "name": "date", "label": "تاريخ البيان", "value": d.isoformat()},
                         {"type": "select", "name": "kind", "label": "نوع المنصرف", "value": kind_sel, "options": kind_opts}],
                headers=["المقاس", "السعة", "أول", "ثاني", "تجاري", "رابع", "الإجمالي"], rows=rows)


def p_gate_export_cars(args):
    data = gate.export_cars_by_country(None)
    rows = []
    for c in data["countries"]:
        rows.append(_tbl([c["country"], c["cars"], c["permits"], c["out"], c["inside"],
                          f"{c['meters']:,.2f}", f"{c['cartons']:,.0f}"]))
    return dict(heading="مكتب الأمن — سيارات التصدير بالدول", hdr_class="red",
                subtitle="عدد السيارات الخارجة من بوابة الأمن وإجمالي الأمتار والكراتين لكل دولة.",
                kpis=[(data["n_countries"], "دول التصدير", "#0E7490"),
                      (data["total_cars"], "إجمالي السيارات", "#2563EB"),
                      (data["total_out"], "خرجت من البوابة", "#166534"),
                      (f"{data['total_m']:,.0f} / {data['total_c']:,.0f}", "أمتار / كراتين", "#DC2626")],
                headers=["الدولة", "عدد السيارات", "تصاريح خروج", "خرجت", "داخل المصنع", "إجمالي الأمتار (م²)", "إجمالي الكراتين"],
                rows=rows)


# ---------- شاشات الشؤون الإدارية ----------
def p_hr_alerts(args):
    al = hr.hr_alerts()
    c = al["counts"]
    rows = []
    for r in al["pension"]:
        rows.append(_tbl([{"text": "قرب المعاش", "pill": "warn"}, r["code"], r["name"], r["dept"], r["factory"],
                          r.get("pension_age", ""), r["retire_on"]]))
    for r in al["contracts"]:
        rows.append(_tbl([{"text": "عقد قرب ينتهي", "pill": "bad" if r.get("expired") else "warn"},
                          r["code"], r["name"], r["dept"], r["factory"], "", r["end"]]))
    for r in al["missing_data"]:
        rows.append(_tbl([{"text": "بيانات ناقصة", "pill": "bad"}, r["code"], r["name"], r["dept"], r["factory"], "", r["gaps"]]))
    return dict(heading="لوحة تنبيهات الشؤون الإدارية", hdr_class="",
                subtitle="قرب سن المعاش، عقود قربت تنتهي، بيانات ناقصة، كروت ناقصة، غياب كتير — في مكان واحد.",
                kpis=[(c["pension"], "قرب المعاش", "#B45309"), (c["missing_data"], "بيانات ناقصة", "#DC2626"),
                      (c["contracts"], "عقود قربت تنتهي", "#CA8A04"), (c["missing_cards"], "كروت ناقصة", "#7C3AED"),
                      (c["absence"], "غياب >5", "#B91C1C")],
                headers=["النوع", "كود", "الاسم", "القسم", "المصنع", "تفاصيل", "ملاحظة"], rows=rows)


def p_hr_directory(args):
    from sales import custom_fields as cf
    defs = cf.get_defs("employee")
    term = (args.get("q") or "").strip()
    can_ed = _may_edit()
    _ST_LBL = {"على رأس العمل": "active", "موقوف مؤقتًا": "suspended_temp", "موقوف نهائي": "suspended_final", "الجميع": "all"}
    st_lbl = args.get("status") or "على رأس العمل"
    st_val = _ST_LBL.get(st_lbl, "active")
    n_all = 0
    with db.session() as s:
        q = select(Employee)
        if st_val != "all":
            q = q.where(Employee.status == st_val)
        emps = s.scalars(q.order_by(Employee.form_emp, Employee.code).limit(400)).all()
        rows = []
        for n, e in enumerate(emps, 1):
            if term and term not in (e.code or "") and term not in (e.name or ""):
                continue
            rows.append(_tbl([n, e.code, e.name, e.form_emp, e.factory, e.job, hr.norm_mobile(e.mobile)]
                             + [cf.read(e).get(d, "") for d in defs]
                             + ([_edit_cell("hr_directory", e.id)] if can_ed else [])))
        n_all = len(emps)
    return dict(heading="دليل شؤون الموظفين", subtitle="قاعدة بيانات العاملين.",
                kpis=[(f"{n_all:,}", "إجمالي العاملين (معروض 400)", "#0E7490")],
                toolbar=[{"type": "text", "name": "q", "label": "بحث بالكود أو الاسم", "value": term},
                         {"type": "select", "name": "status", "label": "الحالة",
                          "options": ["على رأس العمل", "موقوف مؤقتًا", "موقوف نهائي", "الجميع"], "value": st_lbl}],
                headers=["#", "كود", "اسم الموظف", "القسم", "المصنع", "الوظيفة", "الموبايل"] + defs + (["تعديل"] if can_ed else []), rows=rows)


def p_hr_warnings(args):
    from sales.models import Warning as _Wrn
    can_ed = _may_edit()
    ws = hr.warnings_list()
    _defs, _cv = _cf_bulk("warning", _Wrn, [r.get("id") for r in ws])
    rows = [_tbl([n, r["code"], r["name"], r["dept"], {"text": r["kind"], "pill": "bad"}, r["reason"], r["date"],
                  {"text": "🖨 خطاب", "href": url_for("print_warning", wid=r["id"])}] + _cv.get(r.get("id"), [""] * len(_defs))
                 + ([_edit_cell("hr_warnings", r["id"])] if can_ed else []))
            for n, r in enumerate(ws, 1)]
    msg = {"ok": "تم حفظ الإنذار.",
           "nocode": "لم يتم العثور على موظف بهذا الكود."}.get(args.get("saved"))
    from sales import custom_fields as _cfm
    edit_id = _edit_param(args); edit_rec = None
    if edit_id and str(edit_id).isdigit():
        with db.session() as s:
            w = s.get(_Wrn, int(edit_id))
            if w:
                edit_rec = dict(code=w.emp_code or "", kind=w.kind or "", reason=w.reason or "", penalty=w.penalty or "")
                edit_rec.update(_cfm.read(w))
    _act = url_for("hr_warnings_new", edit=edit_id) if edit_rec else url_for("hr_warnings_new")
    return dict(heading="سجل الإنذارات والجزاءات", subtitle="الإنذارات الصادرة للموظفين.",
                saved=msg if args.get("saved") == "ok" else None,
                note=("⚠ " + msg) if args.get("saved") == "nocode" else None,
                form=_prefill(dict(title="➕ إصدار إنذار جديد", action=_act, submit="حفظ الإنذار",
                          fields=[dict(name="code", label="كود الموظف", required=True, w=120),
                                  dict(name="kind", label="الدرجة", type="select", options=hr.WARNING_KINDS, required=True),
                                  dict(name="reason", label="السبب", required=True, w=240),
                                  dict(name="penalty", label="الجزاء (اختياري)", w=160)] + _cf_fields("warning")),
                          "hr_warnings", edit_id, edit_rec),
                headers=["#", "كود", "اسم الموظف", "القسم", "الدرجة", "السبب", "التاريخ", "خطاب"] + _defs + (["تعديل"] if can_ed else []), rows=rows)


@app.route("/p/hr_warnings/new", methods=["POST"])
def hr_warnings_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    blk = _edit_block("hr_warnings")
    if blk:
        return blk
    code = (request.form.get("code") or "").strip()
    emp_id = hr._emp_by_code(code)
    if not emp_id:
        return redirect(url_for("page", key="hr_warnings", saved="nocode"))
    _eid = request.args.get("edit")
    wid = int(_eid) if _eid and str(_eid).isdigit() else None
    new_id = hr.save_warning(emp_id, request.form.get("kind") or hr.WARNING_KINDS[0],
                    request.form.get("reason") or "", penalty=request.form.get("penalty") or "",
                    user=u.get("name") if isinstance(u, dict) else getattr(u, "name", ""), wid=wid)
    from sales.models import Warning as _Wrn
    _apply_cf("warning", _Wrn, match={"id": new_id})
    return redirect(url_for("page", key="hr_warnings", saved="ok"))


# ---------- إنشاء تصريح / فاتورة (تفاعلي) ----------
_CH = {"local_permits": ("local", "تصريح مبيعات محلية جديد", "#C62A3E"),
       "cash_permits": ("cash", "تصريح مبيعات نقدي جديد", "#059669"),
       "export_permits": ("export", "تصريح مبيعات تصدير جديد", "#0E7490")}


def _customers():
    from sales.models import Customer
    with db.session() as s:
        return [type("C", (), {"id": c.id, "name": c.name})
                for c in s.query(Customer).order_by(Customer.name).all()]


def _words(amount):
    try:
        from sales import tafqeet
        return tafqeet.tafqeet(amount)
    except Exception:
        return ""


@app.route("/print/permit/<int:pid>")
def print_permit(pid):
    if not _user():
        return redirect(url_for("login"))
    from sales import cycle
    p = cycle.get_permit(pid)
    cust = p.customer.name if getattr(p, "customer", None) else ""
    lines = [dict(code=l.code, desc=l.description, size=l.size, sorting=l.sorting,
                  boxes=l.boxes or 0, qty=l.qty or 0, price=l.unit_price or 0, total=l.total or 0) for l in p.lines]
    key = {"local": "local_permits", "cash": "cash_permits", "export": "export_permits"}.get(p.channel, "local_permits")
    return render_template("print_doc.html", title="تصريح بيع", number=p.number, date=str(p.date),
                           customer=cust, payment=p.payment or "", status=p.status, lines=lines,
                           subtotal=p.subtotal or 0, discount=p.discount or 0, vat=p.vat or 0, total=p.total or 0,
                           currency=p.currency or "ج.م", country=getattr(p, "country", ""),
                           words=_words(p.total or 0), back=url_for("page", key=key))


@app.route("/print/receipt/<number>")
def print_receipt(number):
    if not _user():
        return redirect(url_for("login"))
    from sales import collections as col
    r = next((x for x in col.payments_list(q=number) if str(x["number"]) == str(number)), None)
    if not r:
        return redirect(url_for("page", key="fin_statement", saved="err", msg="الإيصال مش موجود."))
    cur = "دولار أمريكي" if r["currency"] == "USD" else "جنيه مصري"
    ci = sv.customer_balance(r["customer_id"])
    company = sv.get_setting("company_name_ar") or "سيراميكا فينيسيا"
    method = r["method"] + (f" — رقم {r['ref']}" if r["ref"] else "") + (f" — {r['bank']}" if r["bank"] else "") \
        + (f" — استحقاق {r['due']:%Y-%m-%d}" if r.get("due") else "")
    rows = [("رقم الإيصال", r["number"]), ("التاريخ", f"{r['date']:%Y-%m-%d}"), ("استلمنا من", r["customer"]),
            ("مبلغ وقدره", f"{r['amount']:,.2f} {cur}"), ("بالحروف", _words(r["amount"])),
            ("طريقة الدفع", method), ("ملاحظات", r.get("notes", "")), ("الرصيد بعد التحصيل", f"{ci['balance']:,.2f}")]
    return render_template("print_receipt.html", company=company, rows=rows,
                           canceled=(r["status"] == "ملغي"), cancel=r.get("cancel", ""),
                           by=r.get("by", ""), number=number, back=url_for("page", key="fin_statement"))


@app.route("/print/voucher/<number>")
def print_voucher(number):
    """سند صرف نقدية — مطابق للديسكتوب (بالتفقيط والتوجيه المحاسبي)."""
    if not _user():
        return redirect(url_for("login"))
    from sales import finance as fin
    r = next((x for x in fin.expenses_list(q=number) if str(x["number"]) == str(number)), None)
    if not r:
        return redirect(url_for("page", key="fin_cash_out", saved="err", msg="السند مش موجود."))
    company = sv.get_setting("company_name_ar") or "سيراميكا فينيسيا"
    try:
        lines = fin.routing_for("expense", r["id"])
    except Exception:
        lines = []
    rows = [("رقم السند", r["number"]), ("التاريخ", f"{r['date']:%Y-%m-%d}"),
            ("يُصرف عن", r.get("category", "")), ("مبلغ وقدره", f"{r['amount']:,.2f} ج.م"),
            ("فقط لا غير", _words(r["amount"])), ("طريقة الدفع", r.get("method", "")),
            ("ملاحظات", r.get("notes", ""))]
    if not lines:
        rows.insert(6, ("التوجيه المحاسبي", r.get("account", "") or "—"))
    return render_template("print_receipt.html", company=company, rows=rows, lines=lines,
                           heading="سند صرف", subtitle="سند صرف نقدية",
                           signers=["المستلم", "المحاسب", "أمين الخزينة", "المدير"],
                           canceled=(r["status"] == "ملغي"), cancel=r.get("cancel", ""),
                           by=r.get("by", ""), number=number, back=url_for("page", key="fin_cash_out"))


@app.route("/print/delivery/<int:did>")
def print_delivery(did):
    if not _user():
        return redirect(url_for("login"))
    from sales import cycle
    d = cycle.get_delivery(did)
    cust = d.customer.name if getattr(d, "customer", None) else ""
    lines = [dict(code=l.code, desc=l.description, size=l.size, sorting=l.sorting,
                  boxes=l.boxes or 0, qty=l.qty or 0, price=l.unit_price or 0, total=l.total or 0) for l in d.lines]
    return render_template("print_doc.html", title="إذن تسليم وفاتورة", number=d.number, date=str(d.date),
                           customer=cust, payment="", status=d.status, lines=lines,
                           subtotal=d.subtotal or 0, discount=d.discount or 0, vat=d.vat or 0, total=d.total or 0,
                           currency="ج.م", country=getattr(d, "country", ""),
                           words=_words(d.total or 0), back=url_for("page", key="deliveries"))


@app.route("/action/<list_key>", methods=["POST"])
def permit_action(list_key):
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import cycle
    num = (request.form.get("number") or "").strip()
    do = request.form.get("do") or ""
    uname = getattr(u, "full_name", "") or getattr(u, "username", "")
    pid = None
    for r in cycle.permits_list(channel=None):
        if str(r.get("number")).strip() == num:
            pid = r["id"]; break
    if not pid:
        return redirect(url_for("page", key=list_key, act="notfound"))
    try:
        if do == "إرسال للاعتماد":
            cycle.submit_permits([pid], user_name=uname); act = "submitted"
        elif do == "اعتماد":
            cycle.approve_permits([pid], user_name=uname); act = "approved"
        else:
            cycle.reject_permit(pid, request.form.get("reason") or "—", user_name=uname); act = "rejected"
    except Exception as e:
        return redirect(url_for("page", key=list_key, act="notfound"))
    return redirect(url_for("page", key=list_key, act=act))


@app.route("/new/<list_key>", methods=["GET", "POST"])
def permit_new(list_key):
    u = _user()
    if not u:
        return redirect(url_for("login"))
    if list_key not in _CH:
        return redirect(url_for("page", key=list_key))
    from sales import cycle
    channel, title, color = _CH[list_key]
    ctx = dict(active=list_key, open_group=_KEY_GROUP.get(list_key), heading=title, hdr_class="",
               subtitle="اختَر العميل وأضف الأصناف بالكراتين ثم احفظ — يُحفظ فعلياً في قاعدة البيانات.",
               channel=channel, list_key=list_key, customers=_customers(), form={},
               cf_fields=_cf_fields("permit"), **_common())
    if request.method == "POST":
        cust_raw = (request.form.get("customer") or "").strip()
        m = re.match(r"^\s*(\d+)", cust_raw)
        cust_id = int(m.group(1)) if m else None
        _d = request.form.get("date") or ""
        try:
            pdate = dt.datetime.strptime(_d, "%Y-%m-%d").date() if _d else dt.date.today()
        except ValueError:
            pdate = dt.date.today()
        data = dict(date=pdate, customer_id=cust_id,
                    payment=request.form.get("payment", "آجل"), sale_type=request.form.get("sale_type", "بيع عادي"),
                    notes=request.form.get("notes", ""), channel=channel)
        codes = request.form.getlist("code"); boxes = request.form.getlist("boxes")
        prices = request.form.getlist("unit_price"); discs = request.form.getlist("discount_pct")
        lines = []
        for i, code in enumerate(codes):
            code = (code or "").strip()
            bx = (boxes[i] if i < len(boxes) else "").strip()
            if not code or not bx:
                continue
            lines.append(dict(code=code, boxes=bx,
                              unit_price=(prices[i] if i < len(prices) else "").strip() or None,
                              discount_pct=(discs[i] if i < len(discs) else "").strip() or 0))
        try:
            uname = getattr(u, "full_name", "") or getattr(u, "username", "")
            p = cycle.save_permit(data, lines, user_name=uname)
            pid = p.id if hasattr(p, "id") else p
            from sales import custom_fields as cf
            cfvals = _cf_collect("permit")
            if cfvals and pid:
                from sales.models import Permit
                with db.session() as s:
                    po = s.get(Permit, pid)
                    if po:
                        po.extra = cf.dump(cfvals); s.commit()
            return redirect(url_for("page", key=list_key, saved="created"))
        except Exception as e:
            ctx["error"] = str(e)
            ctx["form"] = dict(customer=cust_raw)
    return render_template("permit_new.html", **ctx)


def p_hr_effects(args):
    from sales.models import EmployeeEffect, Employee
    msg = {"ok": "تم تسجيل المؤثر وحفظه في قاعدة البيانات.", "nocode": None,
           "blocked": None}.get(args.get("saved"))
    note = {"nocode": "⚠ لم يتم العثور على موظف بهذا الكود.",
            "blocked": "⚠ الموظف موقوف لاستنفاد الرصيد — لا يمكن منح الإجازة."}.get(args.get("saved"))
    rows = []
    with db.session() as s:
        q = (s.query(EmployeeEffect, Employee).join(Employee, Employee.id == EmployeeEffect.employee_id)
             .order_by(EmployeeEffect.created_at.desc()).limit(25).all())
        for n, (e, emp) in enumerate(q, 1):
            rows.append(_tbl([n, emp.code, emp.name, {"text": e.effect, "pill": "bad" if e.effect == "غياب" else ""},
                              str(e.date), e.shift or "—", e.late_minutes or 0]))
    return dict(heading="تسجيل المؤثرات والجزاءات", subtitle="سجّل مؤثر يومي لأي موظف بالكود — يُحفظ فعلياً.",
                saved=msg, note=note,
                form=dict(title="➕ تسجيل مؤثر", action=url_for("hr_effects_new"), submit="حفظ المؤثر",
                          fields=[dict(name="code", label="كود الموظف", required=True, w=120),
                                  dict(name="date", label="التاريخ", type="date", required=True),
                                  dict(name="effect", label="المؤثر", type="select", options=hr.EFFECTS, required=True)] + _cf_fields("effect")),
                import_cfg=_imp("effects", "استيراد مؤثرات Excel", template=url_for("download_template", kind="effects")),
                headers=["#", "كود", "اسم الموظف", "المؤثر", "التاريخ", "الوردية", "تأخير (د)"], rows=rows)


@app.route("/p/hr_effects/new", methods=["POST"])
def hr_effects_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    emp_id = hr._emp_by_code((request.form.get("code") or "").strip())
    if not emp_id:
        return redirect(url_for("page", key="hr_effects", saved="nocode"))
    _d = request.form.get("date") or ""
    try:
        d = dt.datetime.strptime(_d, "%Y-%m-%d").date() if _d else dt.date.today()
    except ValueError:
        d = dt.date.today()
    uname = getattr(u, "full_name", "") or getattr(u, "username", "")
    try:
        hr.set_effect(emp_id, d, request.form.get("effect") or "حضور", user=uname, force=True)
        from sales import custom_fields as cf
        cfvals = _cf_collect("effect")
        if cfvals:
            from sales.models import EmployeeEffect
            with db.session() as s:
                eff = s.scalar(select(EmployeeEffect).where(EmployeeEffect.employee_id == emp_id,
                               EmployeeEffect.date == d).order_by(EmployeeEffect.id.desc()))
                if eff:
                    eff.extra = cf.dump(cfvals); s.commit()
    except Exception:
        return redirect(url_for("page", key="hr_effects", saved="blocked"))
    return redirect(url_for("page", key="hr_effects", saved="ok"))


def p_hr_tasqeen(args):
    a = hr.tasqeen_analysis()
    rows = [_tbl([k, f"{v:,}"]) for k, v in [
        ("إجمالي العاملين", a["total"]), ("عقد", a["aqd"]), ("بدون عقد", a["bedoon"]),
        ("ذكور", a["males"]), ("إناث", a["females"]), ("عدد الأقسام", a["n_depts"])]]
    return dict(heading="تحليل التسكين (داش بورد)", subtitle="إجماليات وتوزيعات قاعدة العاملين.",
                kpis=[(f"{a['total']:,}", "إجمالي العاملين", "#0E7490"), (f"{a['avg_age']:.1f}", "متوسط السن", "#7C3AED"),
                      (f"{a['avg_svc']:.1f}", "متوسط الخدمة (سنة)", "#059669"), (f"{a['n_depts']:,}", "عدد الأقسام", "#B45309")],
                headers=["البيان", "القيمة"], rows=rows)


_ST_PILL = {"مسودة": "warn", "بانتظار الاعتماد": "warn", "معتمد": "ok", "تم التسليم": "ok",
            "مرفوض": "bad", "ملغي": "bad", "خرجت": "ok", "بانتظار الخروج": "warn"}


def _permits_page(args, channel, title, color, list_key=None):
    from sales import cycle, custom_fields as cf
    rows_src = cycle.permits_list(channel=channel)
    nz = lambda x: x or 0
    saved = "تم إنشاء التصريح وحفظه في قاعدة البيانات." if args.get("saved") == "created" else None
    defs = cf.get_defs("permit")
    exmap = {}
    if defs:
        from sales.models import Permit
        ids = [r["id"] for r in rows_src]
        with db.session() as s:
            for po in s.query(Permit).filter(Permit.id.in_(ids)).all():
                exmap[po.id] = cf.read(po)
    rows = []
    for n, r in enumerate(rows_src, 1):
        ex = exmap.get(r["id"], {})
        rows.append(_tbl([n, r["number"], str(r["date"]), r["customer"], r.get("governorate", ""),
                          {"text": r["status"], "pill": _ST_PILL.get(r["status"], "")},
                          f"{nz(r['boxes']):,.0f}", f"{nz(r['meters']):,.2f}", f"{nz(r['total']):,.2f}"]
                         + [ex.get(f, "") for f in defs]
                         + [{"text": "🖨 طباعة", "href": url_for("print_permit", pid=r["id"])}]))
    total = sum(nz(r["total"]) for r in rows_src)
    act_msg = {"submitted": "تم إرسال التصريح للاعتماد.", "approved": "تم اعتماد التصريح.",
               "rejected": "تم رفض التصريح.", "notfound": None}.get(args.get("act"))
    act_note = "⚠ لم يتم العثور على تصريح بهذا الرقم." if args.get("act") == "notfound" else None
    action_form = dict(title="⚙ إجراء على تصريح (الدورة المستندية)", action=url_for("permit_action", list_key=list_key),
                       submit="تنفيذ", btn="",
                       fields=[dict(name="number", label="رقم التصريح", required=True, w=140),
                               dict(name="do", label="الإجراء", type="select",
                                    options=["إرسال للاعتماد", "اعتماد", "رفض"], required=True),
                               dict(name="reason", label="سبب الرفض (للرفض)", w=200)]) if list_key else None
    return dict(heading=title, hdr_class="", subtitle="تصاريح البيع.",
                saved=saved or act_msg, note=act_note,
                new_url=url_for("permit_new", list_key=list_key) if list_key else None,
                new_label="➕ تصريح جديد", form2=action_form,
                kpis=[(len(rows_src), "عدد التصاريح", color),
                      (f"{sum(nz(r['meters']) for r in rows_src):,.0f}", "إجمالي الأمتار", "#0E7490"),
                      (f"{total:,.0f}", "إجمالي القيمة", "#059669")],
                headers=["#", "رقم التصريح", "التاريخ", "العميل", "المحافظة", "الحالة", "الكراتين", "الأمتار", "الإجمالي"] + defs + ["طباعة"],
                rows=rows)


def p_local_permits(args):
    return _permits_page(args, "local", "تصاريح المبيعات المحلية", "#C62A3E", "local_permits")


def p_cash_permits(args):
    return _permits_page(args, "cash", "تصاريح المبيعات النقدية", "#059669", "cash_permits")


def p_export_permits(args):
    return _permits_page(args, "export", "تصاريح مبيعات التصدير", "#0E7490", "export_permits")


def p_deliveries(args):
    from sales import cycle
    rows_src = cycle.deliveries_list()
    def _wa(did):
        try:
            link, _ph = cycle.whatsapp_link(did)
            return {"text": "📱 واتساب", "href": link} if link else {"text": "—"}
        except Exception:
            return {"text": "—"}
    rows = [_tbl([n, r.get("number", ""), str(r.get("date", "")), r.get("customer", ""),
                  {"text": r.get("status", ""), "pill": _ST_PILL.get(r.get("status", ""), "")},
                  f"{r.get('boxes', 0):,.0f}", f"{r.get('meters', 0):,.2f}",
                  {"text": "🖨 طباعة", "href": url_for("print_delivery", did=r["id"])}, _wa(r["id"])]) for n, r in enumerate(rows_src, 1)]
    msg = {"ok": "تم إنشاء إذن التسليم والصرف من المخزن.", "err": None}.get(args.get("saved"))
    note = ("⚠ " + (args.get("msg") or "تعذّر إنشاء الإذن — تأكد إن التصريح معتمد.")) if args.get("saved") == "err" else None
    return dict(heading="إذون تسليم المبيعات", subtitle="إذون التسليم والصرف من المخزن.", saved=msg, note=note,
                new_url=url_for("delivery_create"), new_label="➕ إذن تسليم جديد (صرف جزئي)",
                kpis=[(len(rows_src), "عدد الإذون", "#C62A3E")],
                headers=["#", "رقم الإذن", "التاريخ", "العميل", "الحالة", "الكراتين", "الأمتار", "طباعة", "واتساب"], rows=rows)


@app.route("/p/deliveries/new", methods=["POST"])
def delivery_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import cycle
    num = (request.form.get("number") or "").strip()
    pid = None
    for r in cycle.permits_list(channel=None):
        if str(r.get("number")).strip() == num:
            pid = r["id"]; break
    if not pid:
        return redirect(url_for("page", key="deliveries", saved="err", msg="لم يتم العثور على التصريح."))
    try:
        _p, rem = cycle.permit_remaining(pid)
        boxes = {l["id"]: l["rem_boxes"] for l in rem if l["rem_boxes"] > 0}
        if not boxes:
            return redirect(url_for("page", key="deliveries", saved="err", msg="لا توجد كميات باقية للصرف."))
        uname = getattr(u, "full_name", "") or getattr(u, "username", "")
        cycle.create_delivery(pid, boxes, user_name=uname, car=request.form.get("car", ""),
                              driver=request.form.get("driver", ""), driver_phone=request.form.get("driver_phone", ""))
    except Exception as e:
        return redirect(url_for("page", key="deliveries", saved="err", msg=str(e)[:120]))
    return redirect(url_for("page", key="deliveries", saved="ok"))


@app.route("/p/deliveries/create", methods=["GET", "POST"])
def delivery_create():
    """المخزن: صرف جزئي كرتونة بكرتونة لكل صنف من تصريح معتمد (زي البرنامج المكتبي)."""
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import cycle
    ctx = dict(active="deliveries", open_group=_KEY_GROUP.get("deliveries"),
               heading="إنشاء إذن تسليم وصرف", hdr_class="",
               subtitle="اكتب رقم التصريح المعتمد، واصرف كرتونة بكرتونة لكل صنف.",
               permit=None, lines=[], number="", error=None, **_common())

    def _find_pid(num):
        num = (num or "").strip()
        for r in cycle.permits_list(channel=None):
            if str(r.get("number")).strip() == num:
                return r["id"]
        return None

    def _prow(pid):
        return next((r for r in cycle.permits_list(channel=None) if r["id"] == pid), None)

    def _with_lines(pid, num):
        ctx["permit"] = _prow(pid); ctx["number"] = num
        try:
            _p, rem = cycle.permit_remaining(pid)
            ctx["lines"] = [l for l in rem if l["rem_boxes"] > 0]
        except Exception:
            ctx["lines"] = []

    if request.method == "POST":
        num = (request.form.get("number") or "").strip()
        pid = _find_pid(num)
        if not pid:
            ctx["error"] = "لم يتم العثور على التصريح."; ctx["number"] = num
            return render_template("delivery_new.html", **ctx)
        line_ids = request.form.getlist("line_id"); boxes_list = request.form.getlist("boxes")
        tones_list = request.form.getlist("tone")
        boxes = {}; tones = {}
        for i, lid in enumerate(line_ids):
            try:
                lid = int(lid)
            except (TypeError, ValueError):
                continue
            try:
                b = float((boxes_list[i] if i < len(boxes_list) else "").strip() or 0)
            except (TypeError, ValueError):
                b = 0
            if b > 0:
                boxes[lid] = b
                tn = (tones_list[i] if i < len(tones_list) else "").strip()
                if tn:
                    tones[lid] = tn
        if not boxes:
            ctx["error"] = "اكتب كمية مصروفة لصنف واحد على الأقل."
            _with_lines(pid, num)
            return render_template("delivery_new.html", **ctx)
        try:
            cycle.create_delivery(pid, boxes, user_name=_uname(u),
                                  car=request.form.get("car", ""), driver=request.form.get("driver", ""),
                                  driver_phone=request.form.get("driver_phone", ""), tones=tones)
        except Exception as e:
            ctx["error"] = str(e)[:160]; _with_lines(pid, num)
            return render_template("delivery_new.html", **ctx)
        return redirect(url_for("page", key="deliveries", saved="ok"))

    num = (request.args.get("number") or "").strip()
    if num:
        pid = _find_pid(num)
        if not pid:
            ctx["error"] = "لم يتم العثور على التصريح."; ctx["number"] = num
            return render_template("delivery_new.html", **ctx)
        prow = _prow(pid)
        if prow and prow.get("status") not in (cycle.P_APPROVED, cycle.P_PARTIAL):
            ctx["error"] = f"التصريح حالته «{prow.get('status')}» — لازم يكون معتمد من الحسابات."
            ctx["number"] = num
            return render_template("delivery_new.html", **ctx)
        _with_lines(pid, num)
        if not ctx["lines"]:
            ctx["error"] = "لا توجد كميات باقية للصرف في هذا التصريح."
    return render_template("delivery_new.html", **ctx)


def p_stock(args):
    rows_src = sv.stock_balances()
    def g(r, i, k):
        return r[i] if isinstance(r, (list, tuple)) else r.get(k)
    rows = [_tbl([n, g(r, 1, "code"), g(r, 2, "name"), g(r, 3, "size"), g(r, 4, "sorting"),
                  f"{(g(r,6,'qty') or 0):,.2f}", f"{(g(r,7,'boxes') or 0):,.0f}"])
            for n, r in enumerate(rows_src, 1)]
    msg, note = _flash(args, "تم تسجيل حركة المخزون.")
    return dict(heading="أرصدة المخزون", subtitle="أرصدة الأصناف الحالية بالمخزن.",
                kpis=[(len(rows_src), "عدد الأصناف", "#B45309")], saved=msg, note=note,
                form=dict(title="➕ إضافة رصيد / وارد / تسوية", action=url_for("stock_adjust"), submit="تسجيل الحركة",
                          fields=[dict(name="code", label="كود الصنف", required=True, w=140),
                                  dict(name="qty", label="الكمية (م²)", type="number", required=True, w=130),
                                  dict(name="boxes", label="عدد الكراتين", type="number", w=120),
                                  dict(name="kind", label="نوع الحركة", type="select", options=["وارد", "تسوية", "منصرف"]),
                                  dict(name="notes", label="البيان / السبب", w=200)]),
                headers=["#", "كود الصنف", "الصنف", "المقاس", "الفرز", "الرصيد (م²)", "الكراتين"], rows=rows)


def p_bank_deposits(a):
    ctx = PF.bank_deposits(a)
    banks = ctx.pop("bank_names", [])
    ctx["saved"], ctx["note"] = _flash(a, "تم تسجيل الحركة البنكية.")
    ctx["form"] = dict(title="➕ حركة بنكية", action=url_for("bank_deposit_do"), submit="حفظ الحركة",
                       fields=[dict(name="direction", label="النوع", type="select", options=["إيداع", "سحب"], required=True),
                               dict(name="bank", label="البنك", w=160, required=True),
                               dict(name="amount", label="المبلغ", type="number", w=120, required=True),
                               dict(name="account_no", label="رقم الحساب", w=120),
                               dict(name="ref", label="رقم الإشعار/مرجع", w=130), dict(name="notes", label="ملاحظات", w=160)])
    ctx["form"]["hint"] = "الإيداع بيقلّل الخزنة النقدي ويزوّد رصيد البنك. السحب العكس."
    return ctx


@app.route("/p/bank_deposits/do", methods=["POST"])
def bank_deposit_do():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import finance as fin
    try:
        fin.add_bank_deposit(request.form.get("bank", ""), float(request.form.get("amount") or 0),
                             user_name=_uname(u), account_no=request.form.get("account_no", ""),
                             ref=request.form.get("ref", ""), notes=request.form.get("notes", ""),
                             direction=request.form.get("direction", "إيداع"))
    except Exception as e:
        return redirect(url_for("page", key="bank_deposits", saved="err", msg=str(e)[:120]))
    return redirect(url_for("page", key="bank_deposits", saved="ok"))


def p_warehouse_transfer(a):
    ctx = PF.warehouse_transfer(a)
    names = ctx.pop("wh_names", [])
    ctx["saved"], ctx["note"] = _flash(a, "تم التحويل بنجاح.")
    ctx["form"] = dict(title="↔ تحويل جديد", action=url_for("warehouse_transfer_do"), submit="تنفيذ التحويل",
                       fields=[dict(name="from_wh", label="من مخزن", type="select", options=names, required=True),
                               dict(name="to_wh", label="إلى مخزن", type="select", options=names, required=True),
                               dict(name="code", label="كود الصنف", required=True, w=140),
                               dict(name="qty", label="الكمية (م²)", type="number", required=True, w=120),
                               dict(name="boxes", label="الكراتين", type="number", w=100),
                               dict(name="notes", label="ملاحظات", w=180)])
    return ctx


def p_spare_parts(a):
    ctx = PF.spare_parts(a)
    opts = ctx.pop("part_opts", [])
    ctx["saved"], ctx["note"] = _flash(a, "تم الحفظ بنجاح.")
    ctx["form"] = dict(title="➕ صنف قطع غيار جديد", action=url_for("spare_part_add"), submit="حفظ الصنف",
                       fields=[dict(name="code", label="الكود", w=120), dict(name="name", label="الاسم", required=True, w=200),
                               dict(name="unit", label="الوحدة", type="select", options=["قطعة", "متر", "كيلو", "لتر", "علبة", "طقم"]),
                               dict(name="category", label="التصنيف", w=120), dict(name="cost", label="التكلفة", type="number", w=100),
                               dict(name="min_stock", label="حد الطلب", type="number", w=100), dict(name="opening", label="رصيد افتتاحي", type="number", w=110)])
    ctx["form2"] = dict(title="↕ حركة (وارد / منصرف)", action=url_for("spare_part_move"), submit="تسجيل الحركة", btn="green",
                        fields=[dict(name="part", label="الصنف", type="select", options=[""] + opts, required=True),
                                dict(name="direction", label="النوع", type="select", options=["وارد", "منصرف"]),
                                dict(name="qty", label="الكمية", type="number", required=True, w=100),
                                dict(name="party", label="المورد/المستلم", w=160), dict(name="reason", label="السبب", w=180)])
    return ctx


@app.route("/p/spare_parts/add", methods=["POST"])
def spare_part_add():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import spare_parts as sp
    try:
        sp.add_part(request.form.get("code", ""), request.form.get("name", ""), request.form.get("unit", "قطعة"),
                    request.form.get("category", ""), "", float(request.form.get("min_stock") or 0),
                    float(request.form.get("cost") or 0), float(request.form.get("opening") or 0))
    except Exception as e:
        return redirect(url_for("page", key="spare_parts", saved="err", msg=str(e)[:120]))
    return redirect(url_for("page", key="spare_parts", saved="ok"))


@app.route("/p/spare_parts/move", methods=["POST"])
def spare_part_move():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import spare_parts as sp
    code = (request.form.get("part", "") or "").split(" — ")[0].strip()
    try:
        parts = {p["code"]: p["id"] for p in sp.parts_list()}
        pid = parts.get(code)
        if not pid:
            return redirect(url_for("page", key="spare_parts", saved="err", msg="اختار الصنف"))
        direction = request.form.get("direction", "وارد")
        sp.add_move(pid, direction, float(request.form.get("qty") or 0),
                    supplier=request.form.get("party", "") if direction == "وارد" else "",
                    recipient=request.form.get("party", "") if direction == "منصرف" else "",
                    reason=request.form.get("reason", ""), user_name=_uname(u))
    except Exception as e:
        return redirect(url_for("page", key="spare_parts", saved="err", msg=str(e)[:120]))
    return redirect(url_for("page", key="spare_parts", saved="ok"))


def p_warehouse_stocktake(a):
    whs = sv.warehouses()
    wid = a.get("wh")
    wid = int(wid) if wid and str(wid).isdigit() else (whs[0]["id"] if whs else None)
    rows = sv.stocktake_rows(wid, (a.get("q") or "").strip()) if wid else []
    saved, note = _flash(a, "تم ترحيل الجرد بنجاح.")
    return dict(_template="stocktake.html", heading="جرد المخزن", warehouses=whs, wid=wid,
                rows=rows, q=(a.get("q") or ""), saved=saved, note=note, active="warehouse_stocktake",
                open_group="المخازن")


@app.route("/p/warehouse_stocktake/apply", methods=["POST"])
def warehouse_stocktake_apply():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    wid = request.form.get("wh")
    counts = {}
    for k, v in request.form.items():
        if k.startswith("cnt_"):
            try: counts[int(k[4:])] = float((v or "0").replace(",", ""))
            except Exception: pass
    try:
        res = sv.post_stocktake(int(wid), counts, user_name=_uname(u))
    except Exception as e:
        return redirect(url_for("page", key="warehouse_stocktake", wh=wid, saved="err", msg=str(e)[:120]))
    return redirect(url_for("page", key="warehouse_stocktake", wh=wid, saved="ok",
                            msg=f"اتسوّى {res['adjusted']} صنف — صافي الفرق {res['total_diff']:,.2f} م²"))


@app.route("/p/warehouse_transfer/do", methods=["POST"])
def warehouse_transfer_do():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales.models import Warehouse
    try:
        with db.session() as s:
            by_name = {w.name: w.id for w in s.query(Warehouse).all()}
        fid = by_name.get(request.form.get("from_wh", ""))
        tid = by_name.get(request.form.get("to_wh", ""))
        sv.transfer_stock(request.form.get("code", ""), fid, tid,
                          float(request.form.get("qty") or 0), float(request.form.get("boxes") or 0),
                          user_name=_uname(u), notes=request.form.get("notes", ""))
    except Exception as e:
        return redirect(url_for("page", key="warehouse_transfer", saved="err", msg=str(e)[:120]))
    return redirect(url_for("page", key="warehouse_transfer", saved="ok"))


@app.route("/p/stock/adjust", methods=["POST"])
def stock_adjust():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales.models import Item, Warehouse
    code = (request.form.get("code") or "").strip()
    try:
        with db.session() as s:
            it = s.query(Item).filter_by(code=code).first()
            if not it:
                return redirect(url_for("page", key="stock", saved="err", msg=f"الصنف «{code}» مش موجود."))
            wh = s.query(Warehouse).first()
            wid = wh.id if wh else 1
            iid = it.id
        sv.add_stock_move(iid, wid, float(request.form.get("qty") or 0),
                          boxes=float(request.form.get("boxes") or 0),
                          kind=request.form.get("kind", "وارد"),
                          notes=request.form.get("notes", ""), user_name=_uname(u))
    except Exception as e:
        return redirect(url_for("page", key="stock", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="stock", saved="ok"))


def p_dashboard(args):
    try:
        d = sv.dashboard_stats() or {}
    except Exception:
        d = {}
    g = lambda k: d.get(k) or 0
    rows = [_tbl([k, v]) for k, v in [
        ("مبيعات اليوم", f"{g('sales_today'):,.2f}"), ("فواتير اليوم", g('inv_today')),
        ("مُرسل للضرائب اليوم", g('sent_today')), ("عملاء الشهر", g('customers_month'))]]
    return dict(heading="لوحة المدير", hdr_class="teal", subtitle="مؤشرات الأداء المالي.",
                kpis=[(f"{g('sales_today'):,.0f}", "مبيعات اليوم", "#7C3AED"),
                      (g('inv_today'), "فواتير اليوم", "#0E7490"),
                      (f"{g('pct'):+.0f}%", "مقارنة بالأمس", "#059669")],
                headers=["البيان", "القيمة"], rows=rows)


def p_eta(args):
    c = sv.eta_counts()
    rows = [_tbl([k, v]) for k, v in (c.items() if isinstance(c, dict) else [])]
    return dict(heading="الفواتير الإلكترونية (ETA)", subtitle="حالة الربط مع مصلحة الضرائب.",
                headers=["البيان", "العدد"], rows=rows)


def p_admin_users(args):
    from sales.models import User
    can_ed = _may_edit()
    edit_id = _edit_param(args); edit_rec = None
    with db.session() as s:
        us = s.scalars(select(User)).all()
        rows = [_tbl([n, u.username, u.full_name or "", {"text": "مدير" if u.is_admin else "مستخدم", "pill": "ok" if u.is_admin else ""},
                      {"text": "نشط" if u.active else "موقوف", "pill": "ok" if u.active else "bad"}]
                     + ([_edit_cell("admin_users", u.id)] if can_ed else [])) for n, u in enumerate(us, 1)]
        if edit_id and str(edit_id).isdigit():
            eu = s.get(User, int(edit_id))
            if eu:
                edit_rec = dict(username=eu.username, full_name=eu.full_name or "",
                                role=("مدير" if eu.is_admin else "مستخدم"), active=("نشط" if eu.active else "موقوف"))
    msg = ("تم إنشاء المستخدم وحفظه." if args.get("saved") == "ok"
           else "تم ضبط باسورد الاستيراد." if args.get("saved") == "imppw"
           else "⛔ اتقفل الاستيراد على الكل — حط باسورد جديد عشان حد يقدر يستورد تاني." if args.get("saved") == "implock" else None)
    note = ("⚠ اسم المستخدم موجود بالفعل." if args.get("saved") == "dup"
            else ("⚠ " + args.get("msg", "تعذّر الحفظ.")) if args.get("saved") == "err" else None)
    from sales import recovery
    key_shown = None
    if args.get("saved") == "key":
        key_shown = session.pop("_last_key", None)
    rinfo = recovery.info()
    key_note = ("🔑 مفتاح الطوارئ الجديد: " + key_shown + " — اكتبه على ورقة واحفظه في مكان أمين. مش هيظهر تاني."
                ) if key_shown else ("مفتاح طوارئ متفعّل (اتعمل " + rinfo.get("at", "") + ")" if rinfo.get("exists") else
                                     "⚠ مفيش مفتاح طوارئ — اعمل واحد عشان متتقفلش لو نسيت الباسورد.")
    _uact = url_for("admin_user_new", edit=edit_id) if edit_rec else url_for("admin_user_new")
    _ufields = [dict(name="username", label="اسم المستخدم" + (" (ثابت)" if edit_rec else ""), required=not edit_rec, w=150),
                dict(name="full_name", label="الاسم الكامل", w=180),
                dict(name="password", label="كلمة المرور" + (" (سيبها فاضية لو مش هتغيّرها)" if edit_rec else ""), type="password", required=not edit_rec, w=150),
                dict(name="role", label="الصلاحية", type="select", options=["مستخدم", "مدير"], required=True)]
    if edit_rec:
        _ufields.append(dict(name="active", label="الحالة", type="select", options=["نشط", "موقوف"]))
    return dict(heading="المستخدمين والصلاحيات", subtitle="مستخدمي النظام.", saved=msg, note=note,
                form=_prefill(dict(title="➕ إضافة مستخدم", action=_uact, submit="إنشاء المستخدم", fields=_ufields),
                              "admin_users", edit_id, edit_rec),
                form2=dict(title="🔑 مفتاح الطوارئ (لو نسيت الباسورد)", action=url_for("admin_recovery_key"),
                           submit="إنشاء/تجديد مفتاح طوارئ", btn="", fields=[]),
                form3=dict(title="🔒 باسورد استيراد Excel", action=url_for("admin_import_pw"),
                           submit="حفظ باسورد الاستيراد", btn="",
                           fields=[dict(name="import_pw", label="باسورد الاستيراد (6 على الأقل)", type="password", required=True, w=180)]),
                form4=dict(title="⛔ قفل الاستيراد دلوقتي", action=url_for("admin_lock_import"),
                           submit="اقفل الاستيراد على الكل", btn="danger", fields=[],
                           hint="الباسورد القديم هيبطل فوراً ومحدش يقدر يستورد لحد ما تحط باسورد جديد."),
                caption=key_note,
                headers=["#", "اسم المستخدم", "الاسم", "الصلاحية", "الحالة"], rows=rows)


@app.route("/p/admin_users/new", methods=["POST"])
def admin_user_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales.models import User
    _eid = request.args.get("edit")
    uid = int(_eid) if _eid and str(_eid).isdigit() else None
    if uid and not _may_edit():
        return redirect(url_for("page", key="admin_users", saved="err", msg="مالكش صلاحية تعديل السجلات — كلّم المدير."))
    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    is_admin = (request.form.get("role") == "مدير")
    try:
        if uid:
            # تعديل مستخدم موجود — الباسورد اختياري، اسم المستخدم ثابت
            sv.update_user(uid, full_name=request.form.get("full_name") or "", is_admin=is_admin,
                           active=(request.form.get("active", "نشط") == "نشط"),
                           new_password=(password or None))
        else:
            if not username or not password:
                return redirect(url_for("page", key="admin_users", saved="err", msg="اكتب اسم المستخدم وكلمة المرور."))
            with db.session() as s:
                if s.scalar(select(User).where(User.username == username)):
                    return redirect(url_for("page", key="admin_users", saved="dup"))
            sv.create_user(username, password, full_name=request.form.get("full_name") or "", is_admin=is_admin)
    except Exception as e:
        return redirect(url_for("page", key="admin_users", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="admin_users", saved="ok"))


def _date(v):
    try:
        return dt.date.fromisoformat(v)
    except Exception:
        return dt.date.today()


def _m(x):
    return f"{x:,.2f}" if x else ""


PAGES = {
    "gate_attendance": p_gate_attendance,
    "gate_dispatch": p_gate_dispatch,
    "gate_export_cars": p_gate_export_cars,
    "hr_alerts": p_hr_alerts,
    "hr_directory": p_hr_directory,
    "hr_warnings": p_hr_warnings,
    "hr_effects": p_hr_effects,
    "hr_tasqeen": p_hr_tasqeen,
    "local_permits": p_local_permits,
    "cash_permits": p_cash_permits,
    "export_permits": p_export_permits,
    "deliveries": p_deliveries,
    "stock": p_stock,
    "cost_profit": PF.cost_profit,
    "dashboard": p_dashboard,
    "eta": p_eta,
    "admin_users": p_admin_users,
}
# دمج كل شاشات الـEXE المنقولة للويب (الموجود هنا له الأولوية)
for _k, _fn in PF.PAGES_FULL.items():
    PAGES.setdefault(_k, _fn)


# ===== أزرار إدخال تفاعلية إضافية (تحفظ فعلياً) =====
def _flash(a, ok_msg):
    saved = a.get("saved")
    msg = ok_msg if saved == "ok" else (("✓ " + a.get("msg", "تم الاستيراد.")) if saved == "imported" else None)
    note = ("⚠ " + a.get("msg", "تعذّر الحفظ.")) if saved == "err" else None
    return (msg, note)


def _imp(kind, title, template=None, hint=None):
    cfg = dict(title=title, action=url_for("do_import", kind=kind))
    if template:
        cfg["template"] = template
    if hint:
        cfg["hint"] = hint
    return cfg


def p_fin_cash_out(a):
    ctx = PF.cash_out(a)
    # زرار «سند صرف رسمي» لكل صف (مطابق للديسكتوب)
    from sales import finance as _fn
    _exps = _fn.expenses_list()
    if ctx.get("rows") and len(ctx["rows"]) == len(_exps):
        ctx["headers"] = list(ctx.get("headers", [])) + ["سند صرف"]
        for _row, _e in zip(ctx["rows"], _exps):
            _row["cells"].append({"text": "🖨 سند", "href": url_for("print_voucher", number=_e["number"])})
    ctx["saved"], ctx["note"] = _flash(a, "تم تسجيل المصروف وحفظه.")
    from sales import finance as _fin
    import json as _json
    _accs = [""] + [a["label"] for a in _fin.account_options()]
    _mains = [m["name"] for m in _fin.account_tree()]
    _subs = {m["name"]: [x["name"] for x in m.get("subs", [])] for m in _fin.account_tree()}
    ctx["form"] = dict(title="➕ تسجيل مصروف", action=url_for("fin_expense_new"), submit="حفظ المصروف",
                       fields=[dict(name="category", label="النوع/البند", required=True, w=180),
                               dict(name="amount", label="المبلغ", type="number", required=True, w=130),
                               dict(name="method", label="طريقة الدفع", type="select", options=["نقدي", "تحويل بنكي", "شيك"]),
                               dict(name="account", label="التوجيه الحسابي", type="select", options=_accs),
                               dict(name="notes", label="ملاحظات", w=200)] + _cf_fields("expense"),
                       routing=True, accounts=_mains, subs_map=_json.dumps(_subs, ensure_ascii=False))
    return ctx


@app.route("/p/fin_cash_out/new", methods=["POST"])
def fin_expense_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import finance as fin
    try:
        import json as _json
        routing = None
        try:
            rj = request.form.get("routing_json") or ""
            routing = _json.loads(rj) if rj.strip() else None
        except Exception:
            routing = None
        amount = float(request.form.get("amount") or 0)
        if routing:
            amount = round(sum(float(l.get("net") or 0) for l in routing), 2)
        acc = request.form.get("account", "")
        if routing and not acc:
            acc = routing[0].get("sub") or routing[0].get("main") or ""
        fin.add_expense(request.form.get("category") or "مصروف", amount,
                        user_name=getattr(u, "full_name", "") or getattr(u, "username", ""),
                        method=request.form.get("method", "نقدي"), notes=request.form.get("notes", ""),
                        account=acc, routing=routing)
        from sales.models import Expense as _Exp
        _apply_cf("expense", _Exp)
    except Exception as e:
        return redirect(url_for("page", key="fin_cash_out", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="fin_cash_out", saved="ok"))


def p_fin_cash_in(a):
    ctx = PF.cash_in(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تسجيل الوارد وحفظه.")
    ctx["form"] = dict(title="➕ تسجيل وارد نقدي", action=url_for("fin_cashin_new"), submit="حفظ الوارد",
                       fields=[dict(name="amount", label="المبلغ", type="number", required=True, w=130),
                               dict(name="reason", label="البيان/المصدر", required=True, w=220)] + _cf_fields("cashmove"))
    return ctx


@app.route("/p/fin_cash_in/new", methods=["POST"])
def fin_cashin_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import finance as fin
    try:
        fin.add_cash("وارد", float(request.form.get("amount") or 0), request.form.get("reason") or "وارد",
                     user_name=getattr(u, "full_name", "") or getattr(u, "username", ""))
        from sales.models import CashMove as _CM
        _apply_cf("cashmove", _CM)
    except Exception as e:
        return redirect(url_for("page", key="fin_cash_in", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="fin_cash_in", saved="ok"))


def p_fin_credit_cash(a):
    ctx = PF.credit_cash(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تسجيل التحصيل وحفظه.")
    ctx["form"] = dict(title="➕ تحصيل جديد من عميل", action=url_for("collect_new"), submit="حفظ التحصيل",
                       fields=[dict(name="customer", label="كود العميل أو اسمه", required=True, w=160),
                               dict(name="amount", label="المبلغ", type="number", required=True, w=130),
                               dict(name="method", label="طريقة الدفع", type="select", options=["نقدي", "تحويل بنكي", "شيك"]),
                               dict(name="ref", label="رقم الشيك/المرجع", w=140), dict(name="bank", label="البنك", w=130)])
    ctx["form"]["hint"] = "التحصيل بيقلّل مديونية العميل، والنقدي بيدخل الخزنة. الإيصال الاحترافي بيتطبع من كشف حساب العميل."
    return ctx


def p_fin_statement(a):
    ctx = PF.customer_statement(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تسجيل التحصيل من العميل وحفظه.")
    ctx["form"] = dict(title="➕ تحصيل من عميل", action=url_for("collect_new"), submit="حفظ التحصيل",
                       fields=[dict(name="customer", label="كود العميل", required=True, w=130),
                               dict(name="amount", label="المبلغ", type="number", required=True, w=130),
                               dict(name="method", label="طريقة الدفع", type="select", options=["نقدي", "تحويل بنكي", "شيك"]),
                               dict(name="ref", label="رقم الشيك/المرجع", w=150),
                               dict(name="bank", label="البنك", w=140)] + _cf_fields("payment"))
    ctx["form2"] = dict(title="🖨 طباعة كشف حساب عميل", action=url_for("print_customer_statement"), submit="عرض/طباعة الكشف", btn="",
                        fields=[dict(name="customer", label="كود العميل أو اسمه", required=True, w=180),
                                dict(name="d1", label="من تاريخ", type="date", w=150),
                                dict(name="d2", label="إلى تاريخ", type="date", w=150)],
                        hint="سيبه فاضي للسنة الحالية. بيطلع كشف بالفواتير والمرتجعات والتحصيلات والرصيد.")
    rcpt = (a.get("receipt") or "").strip()
    if rcpt:
        ctx["extra_note"] = dict(url=url_for("print_receipt", number=rcpt), text=f"🖨 اطبع إيصال رقم {rcpt}")
    return ctx


@app.route("/p/fin_statement/print", methods=["POST"])
def print_customer_statement():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    import datetime as _dt
    code = (request.form.get("customer") or "").strip()
    code = re.split(r"\s+[—-]\s+", code)[0].strip() or code
    if not code:
        return redirect(url_for("page", key="fin_statement", saved="err", msg="اكتب كود العميل أو اسمه."))

    def _pd(v, default):
        v = (v or "").strip()
        if not v:
            return default
        try:
            return _dt.datetime.strptime(v, "%Y-%m-%d").date()
        except ValueError:
            return default
    d1 = _pd(request.form.get("d1"), _dt.date(_dt.date.today().year, 1, 1))
    d2 = _pd(request.form.get("d2"), _dt.date.today())
    try:
        head, rows, tot = sv.report("كشف حساب عميل", d1, d2, item_code=code)
    except Exception as e:
        return redirect(url_for("page", key="fin_statement", saved="err", msg=str(e)[:140]))
    if tot:
        rows = list(rows) + [tot]
    return render_template("print_table.html", title="كشف حساب عميل",
                           subtitle=f"من {d1} إلى {d2}", headers=head, rows=rows, today=str(_dt.date.today()))


@app.route("/p/fin_statement/new", methods=["POST"])
def collect_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import collections as col
    cust_raw = (request.form.get("customer") or "").strip()
    m = re.match(r"^\s*(\d+)", cust_raw)
    cid = int(m.group(1)) if m else None
    if not cid:
        return redirect(url_for("page", key="fin_statement", saved="err", msg="اكتب كود العميل في أول الاسم."))
    try:
        num = col.add_payment(cid, float(request.form.get("amount") or 0),
                              user_name=getattr(u, "full_name", "") or getattr(u, "username", ""),
                              method=request.form.get("method", "نقدي"),
                              ref=(request.form.get("ref") or "").strip(),
                              bank=(request.form.get("bank") or "").strip())
        from sales.models import Payment as _Pay
        _apply_cf("payment", _Pay)
    except Exception as e:
        return redirect(url_for("page", key="fin_statement", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="fin_statement", saved="ok", receipt=num))


def p_security_exit(a):
    ctx = PF.security_exit(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم اعتماد خروج الشحنة من البوابة.")
    ctx["form"] = dict(title="⚙ اعتماد خروج شحنة", action=url_for("security_exit_do"), submit="اعتماد الخروج", btn="",
                       fields=[dict(name="number", label="رقم إذن التسليم", required=True, w=160)])
    return ctx


@app.route("/p/security_exit/do", methods=["POST"])
def security_exit_do():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import cycle
    num = (request.form.get("number") or "").strip()
    did = None
    for r in cycle.deliveries_list(channel=None):
        if str(r.get("number")).strip() == num:
            did = r["id"]; break
    if not did:
        return redirect(url_for("page", key="security_exit", saved="err", msg="لم يتم العثور على الإذن."))
    try:
        cycle.gate_exit([did], user_name=getattr(u, "full_name", "") or getattr(u, "username", ""))
    except Exception as e:
        return redirect(url_for("page", key="security_exit", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="security_exit", saved="ok"))


def p_sup_register(a):
    from sales.models import Supplier
    from sales import custom_fields as cf
    ctx = PF.suppliers_reg(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم حفظ المورد.")
    edit_id = _edit_param(a); edit_rec = None
    with db.session() as s:
        sups = s.query(Supplier).order_by(Supplier.name).limit(1000).all()
        _add_edit_column(ctx, "sup_register", sups)
        if edit_id and str(edit_id).isdigit():
            su = s.get(Supplier, int(edit_id))
            if su:
                edit_rec = {k: (getattr(su, k, "") or "") for k in ("name", "tax_id", "reg_no", "category", "activity", "contact", "phone", "governorate", "opening")}
                edit_rec.update(cf.read(su))
    _act = url_for("supplier_new", edit=edit_id) if edit_rec else url_for("supplier_new")
    ctx["form"] = _prefill(dict(title="➕ إضافة مورد", action=_act, submit="حفظ المورد",
                       fields=[dict(name="name", label="اسم المورد الرسمي", required=True, w=220),
                               dict(name="tax_id", label="الرقم الضريبي", w=140),
                               dict(name="reg_no", label="السجل التجاري", w=130),
                               dict(name="category", label="تصنيف التوريد", type="select", options=list(getattr(__import__("sales.suppliers", fromlist=["x"]), "CATEGORIES", ["خام", "قطع غيار", "زيوت", "تعبئة", "خدمات"]))),
                               dict(name="activity", label="النشاط", w=150),
                               dict(name="contact", label="مسؤول الاتصال", w=150),
                               dict(name="phone", label="الهاتف / الموبايل", w=140),
                               dict(name="governorate", label="المحافظة", w=130),
                               dict(name="opening", label="رصيد افتتاحي (علينا)", type="number", w=150)] + _cf_fields("supplier")),
                       "sup_register", edit_id, edit_rec)
    ctx["import_cfg"] = _imp("suppliers", "استيراد موردين Excel/CSV",
                             template=url_for("blank_template", key="sup_register"),
                             hint="الأعمدة: اسم المورد، الهاتف، التصنيف، الرقم الضريبي، السجل، النشاط، مسؤول الاتصال، المحافظة، رصيد افتتاحي")
    return ctx


@app.route("/p/sup_register/new", methods=["POST"])
def supplier_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    blk = _edit_block("sup_register")
    if blk: return blk
    from sales import suppliers as sup
    from sales.models import Supplier
    eid = request.args.get("edit")
    sid = int(eid) if eid and str(eid).isdigit() else None
    try:
        sup.save_supplier(dict(name=request.form.get("name", ""), tax_id=request.form.get("tax_id", ""),
                               reg_no=request.form.get("reg_no", ""), category=request.form.get("category", ""),
                               activity=request.form.get("activity", ""), contact=request.form.get("contact", ""),
                               phone=request.form.get("phone", ""), governorate=request.form.get("governorate", ""),
                               opening=request.form.get("opening") or 0), sid=sid)
        _apply_cf("supplier", Supplier, match=({"id": sid} if sid else {"name": request.form.get("name", "").strip()}))
    except Exception as e:
        return redirect(url_for("page", key="sup_register", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="sup_register", saved="ok"))


def p_sup_accounts(a):
    ctx = PF.suppliers_acc(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تسجيل الدفعة للمورد وحفظها.")
    ctx["form"] = dict(title="➕ دفع لمورد", action=url_for("supplier_pay"), submit="حفظ الدفعة",
                       fields=[dict(name="code", label="كود المورد", required=True, w=120),
                               dict(name="amount", label="المبلغ", type="number", required=True, w=130),
                               dict(name="method", label="طريقة الدفع", type="select", options=["نقدي", "تحويل بنكي", "شيك"])])
    return ctx


@app.route("/p/sup_accounts/pay", methods=["POST"])
def supplier_pay():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import suppliers as sup
    from sales.models import Supplier
    code = (request.form.get("code") or "").strip()
    sid = None
    with db.session() as s:
        o = s.scalar(select(Supplier).where(Supplier.code == code))
        sid = o.id if o else None
    if not sid:
        return redirect(url_for("page", key="sup_accounts", saved="err", msg="لم يتم العثور على المورد."))
    try:
        sup.pay_supplier(sid, float(request.form.get("amount") or 0),
                         user_name=getattr(u, "full_name", "") or getattr(u, "username", ""),
                         method=request.form.get("method", "نقدي"))
    except Exception as e:
        return redirect(url_for("page", key="sup_accounts", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="sup_accounts", saved="ok"))


def _suppliers_dl():
    from sales.models import Supplier
    with db.session() as s:
        return [type("S", (), {"id": x.id, "name": x.name}) for x in s.query(Supplier).order_by(Supplier.name).all()]


_PURCH_KIND = {"purch_raw": "خام", "purch_spare": "قطع غيار", "purch_oil": "زيوت ومحروقات",
               "purch_pack": "تعبئة وتغليف", "purch_maintenance": "صيانة وإصلاح", "purch_writing": "كتابة وطباعة"}


def _mk_purch_page(list_key, kind):
    def loader(a):
        from sales import suppliers as sup
        rows_src = sup.purchases_list() if hasattr(sup, "purchases_list") else []
        hd, rr = PF.auto(rows_src)
        return dict(heading="مشتريات " + kind, subtitle="فواتير المشتريات — " + kind + ".",
                    saved=("تم حفظ فاتورة الشراء." if a.get("saved") == "ok" else None),
                    note=("⚠ " + a.get("msg", "تعذّر الحفظ.")) if a.get("saved") == "err" else None,
                    new_url=url_for("purchase_new", list_key=list_key), new_label="➕ فاتورة شراء جديدة",
                    headers=hd, rows=rr)
    return loader


@app.route("/newpurch/<list_key>", methods=["GET", "POST"])
def purchase_new(list_key):
    u = _user()
    if not u:
        return redirect(url_for("login"))
    kind = _PURCH_KIND.get(list_key)
    if not kind:
        return redirect(url_for("page", key=list_key))
    from sales import suppliers as sup
    ctx = dict(active=list_key, open_group=_KEY_GROUP.get(list_key), heading="فاتورة مشتريات — " + kind,
               subtitle="اختَر المورد وأضف الأصناف بالتكلفة ثم احفظ — يُحفظ ويزوّد المخزون.",
               list_key=list_key, suppliers=_suppliers_dl(), **_common())
    if request.method == "POST":
        sraw = (request.form.get("supplier") or "").strip()
        m = re.match(r"^\s*(\d+)", sraw)
        sid = int(m.group(1)) if m else None
        codes = request.form.getlist("code"); boxes = request.form.getlist("boxes"); costs = request.form.getlist("unit_cost")
        lines = []
        for i, c in enumerate(codes):
            c = (c or "").strip()
            bx = (boxes[i] if i < len(boxes) else "").strip()
            if not c or not bx:
                continue
            lines.append(dict(code=c, boxes=bx, unit_cost=(costs[i] if i < len(costs) else "").strip() or 0))
        try:
            if not sid:
                raise ValueError("اختر المورد")
            sup.add_purchase(sid, lines, user_name=getattr(u, "full_name", "") or getattr(u, "username", ""),
                             kind=kind, deal_type=request.form.get("deal_type", "توريدات"),
                             notes=request.form.get("notes", ""))
            return redirect(url_for("page", key=list_key, saved="ok"))
        except Exception as e:
            ctx["error"] = str(e)
    return render_template("purchase_new.html", **ctx)


def p_hr_delays(a):
    ctx = PF.delays(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تسجيل التأخير وحفظه.")
    ctx["form"] = dict(title="➕ تسجيل تأخير", action=url_for("hr_delay_new"), submit="حفظ التأخير",
                       fields=[dict(name="code", label="كود الموظف", required=True, w=120),
                               dict(name="date", label="التاريخ", type="date", required=True),
                               dict(name="minutes", label="دقائق التأخير", type="number", required=True, w=130)])
    return ctx


@app.route("/p/hr_delays/new", methods=["POST"])
def hr_delay_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    eid = hr._emp_by_code((request.form.get("code") or "").strip())
    if not eid:
        return redirect(url_for("page", key="hr_delays", saved="err", msg="لم يتم العثور على الموظف."))
    _d = request.form.get("date") or ""
    try:
        d = dt.datetime.strptime(_d, "%Y-%m-%d").date() if _d else dt.date.today()
        hr.set_delay(eid, d, int(float(request.form.get("minutes") or 0)), user=_uname(u))
    except Exception as e:
        return redirect(url_for("page", key="hr_delays", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_delays", saved="ok"))


def p_gate_machine(a):
    ctx = PF.gate_machine(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم حفظ إعداد فترة السماح.")
    ctx["form"] = dict(title="⚙ ضبط فترة السماح للتأخير", action=url_for("gate_grace_set"), submit="حفظ الإعداد",
                       fields=[dict(name="grace", label="دقائق السماح", type="number", required=True, w=130)])
    return ctx


@app.route("/p/gate_machine/grace", methods=["POST"])
def gate_grace_set():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    try:
        hr.set_grace_minutes(int(float(request.form.get("grace") or 0)))
    except Exception as e:
        return redirect(url_for("page", key="gate_machine", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="gate_machine", saved="ok"))


def p_chat(a):
    u = _user()
    from sales import chat as _chat
    peers = _chat.users(exclude_id=u.id)
    unread = _chat.unread_by_peer(u.id) if hasattr(_chat, "unread_by_peer") else {}
    for p in peers:
        p["unread"] = (unread or {}).get(p["id"], 0)
    peer_id = None
    try:
        peer_id = int(a.get("peer")) if a.get("peer") else None
    except (TypeError, ValueError):
        peer_id = None
    messages = []
    peer_name = ""
    if peer_id:
        _chat.mark_read(u.id, peer_id)
        messages = _chat.conversation(u.id, peer_id)
        peer_name = next((p["name"] for p in peers if p["id"] == peer_id), "")
    saved = "تم إرسال الرسالة." if a.get("sent") == "ok" else None
    return dict(_template="chat.html", heading="الرسائل والمحادثات", hdr_class="",
                subtitle="رسائل داخلية بين مستخدمي النظام.", peers=peers, peer_id=peer_id,
                peer_name=peer_name, messages=messages, saved=saved)


@app.route("/p/chat/send", methods=["POST"])
def chat_send():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import chat as _chat
    try:
        pid = int(request.form.get("peer") or 0)
        _chat.send(u.id, pid, request.form.get("body", ""))
    except Exception as e:
        return redirect(url_for("page", key="chat", peer=request.form.get("peer"), saved="err", msg=str(e)[:80]))
    return redirect(url_for("page", key="chat", peer=request.form.get("peer"), sent="ok"))


def p_approve_local(a):
    ctx = PF.approve_local(a)
    ctx.pop("note", None)
    ctx["saved"], ctx["note"] = _flash(a, "تم تنفيذ الإجراء على التصريح.")
    ctx["form"] = dict(title="⚙ اعتماد / رفض تصريح", action=url_for("permit_action", list_key="approve_local"),
                       submit="تنفيذ", btn="green",
                       fields=[dict(name="number", label="رقم التصريح", required=True, w=150),
                               dict(name="do", label="الإجراء", type="select", options=["اعتماد", "رفض"]),
                               dict(name="reason", label="سبب الرفض (لو رفض)", w=200)])
    return ctx


def p_export_prices(a):
    ctx = PF.export_prices(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تحديث سعر تصدير الصنف.")
    ctx["form"] = dict(title="➕ تعديل سعر تصدير صنف ($)", action=url_for("export_price_set"), submit="حفظ السعر",
                       fields=[dict(name="code", label="كود الصنف", required=True, w=150),
                               dict(name="price_usd", label="سعر التصدير للمتر ($)", type="number", required=True, w=170)])
    return ctx


@app.route("/p/export_prices/set", methods=["POST"])
def export_price_set():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales.models import Item
    code = (request.form.get("code") or "").strip()
    try:
        with db.session() as s:
            it = s.query(Item).filter_by(code=code).first()
            if not it:
                return redirect(url_for("page", key="export_prices", saved="err", msg=f"الصنف «{code}» مش موجود."))
            it.price_usd = float(request.form.get("price_usd") or 0); s.commit()
    except Exception as e:
        return redirect(url_for("page", key="export_prices", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="export_prices", saved="ok"))


def p_hr_movement(a):
    ctx = PF.movement_absence(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تطبيق الحركة الجماعية.")
    ctx["form"] = dict(title="⚡ حركة جماعية (غياب/راحة/غير مكلف…) بالنطاق", action=url_for("hr_movement_bulk"),
                       submit="تطبيق الحركة", btn="green",
                       fields=[dict(name="day", label="اليوم", type="date", required=True, w=150),
                               dict(name="effect", label="الحركة", type="select", options=[e for e in hr.EFFECTS if e != "لا تغيير"], required=True),
                               dict(name="scope", label="النطاق", type="select", options=["الكل", "مصنع", "قسم", "قسم فرعي", "كود موظف", "أكواد (قائمة)"]),
                               dict(name="value", label="القيمة (مصنع/قسم/كود — أو أكواد مفصولة بفاصلة)", w=240),
                               dict(name="only_empty", label="اللي ملهمش حركة بس", type="select", options=["نعم", "لا"])])
    return ctx


@app.route("/p/hr_movement/bulk", methods=["POST"])
def hr_movement_bulk():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    import datetime as _dt
    scope = _SCOPE_MAP.get(request.form.get("scope", ""), "all")
    try:
        day = _dt.datetime.strptime(request.form.get("day"), "%Y-%m-%d").date()
        n = hr.bulk_set_effect(day, request.form.get("effect") or "غياب", scope,
                               (request.form.get("value") or "").strip(),
                               only_empty=(request.form.get("only_empty", "نعم") == "نعم"), user=_uname(u))
    except Exception as e:
        return redirect(url_for("page", key="hr_movement", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_movement", saved="ok", msg=f"اتطبّقت الحركة على {n} موظف."))


def p_hr_salary_permits(a):
    perms = hr.salary_permits(status=None) if "status" in hr.salary_permits.__code__.co_varnames else hr.salary_permits()
    rows = [_tbl([p.get("id"), p.get("code"), p.get("name"), p.get("by"), p.get("reason"),
                  {"text": p.get("status"), "pill": _ST_PILL.get(p.get("status"), "")},
                  str(p.get("at") or "")]) for p in perms]
    ctx = dict(heading="تدقيق تعديل المرتبات", subtitle="طلبات تعديل المرتب — اعتمد التصريح عشان الموظف يقدر يعدّل.",
               headers=["رقم التصريح", "كود الموظف", "الاسم", "طالب التعديل", "السبب", "الحالة", "التاريخ"], rows=rows)
    ctx["saved"], ctx["note"] = _flash(a, "تم اعتماد تصريح تعديل المرتب.")
    ctx["form"] = dict(title="✔ اعتماد تصريح تعديل مرتب", action=url_for("salary_permit_approve"),
                       submit="اعتماد التصريح", btn="green",
                       fields=[dict(name="permit_id", label="رقم التصريح (من الجدول)", required=True, w=160)])
    ctx["form2"] = dict(title="➕ طلب تصريح تعديل مرتب لموظف", action=url_for("salary_permit_request"),
                        submit="طلب تصريح",
                        fields=[dict(name="code", label="كود الموظف", required=True, w=120),
                                dict(name="reason", label="السبب", w=200)])
    return ctx


@app.route("/p/hr_salary_permits/approve", methods=["POST"])
def salary_permit_approve():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    try:
        hr.approve_salary_permit(int(request.form.get("permit_id") or 0), getattr(u, "username", ""))
    except Exception as e:
        return redirect(url_for("page", key="hr_salary_permits", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_salary_permits", saved="ok"))


@app.route("/p/hr_salary_permits/request", methods=["POST"])
def salary_permit_request():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    eid = hr._emp_by_code((request.form.get("code") or "").strip())
    if not eid:
        return redirect(url_for("page", key="hr_salary_permits", saved="err", msg="الموظف مش موجود."))
    try:
        hr.request_salary_permit(eid, getattr(u, "username", ""), request.form.get("reason", ""))
    except Exception as e:
        return redirect(url_for("page", key="hr_salary_permits", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_salary_permits", saved="ok", msg="تم تسجيل طلب التصريح."))


@app.route("/export/certificate/<int:cid>.docx")
def certificate_docx(cid):
    u = _user()
    if not u:
        return redirect(url_for("login"))
    import io, re as _re
    from docx import Document
    from docx.shared import Pt
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from sales.models import Certificate
    with db.session() as s:
        c = s.get(Certificate, cid)
        if not c:
            return redirect(url_for("page", key="hr_certificates", saved="err", msg="الشهادة مش موجودة."))
        emp_id, kind, to_whom = c.employee_id, c.kind, c.to_whom
    html = hr.certificate_html(emp_id, kind, to_whom)
    text = _re.sub(r"<br\s*/?>", "\n", html)
    text = _re.sub(r"</(p|div|h[1-6]|tr)>", "\n", text)
    text = _re.sub(r"<[^>]+>", "", text)
    import html as _h
    text = _h.unescape(text)
    lines = [ln.strip() for ln in text.splitlines()]
    doc = Document()
    try:
        doc.styles["Normal"].font.name = "Arial"; doc.styles["Normal"].font.size = Pt(13)
    except Exception:
        pass
    first = True
    for ln in lines:
        if not ln:
            continue
        p = doc.add_paragraph(ln)
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        if first:
            p.runs[0].bold = True; p.runs[0].font.size = Pt(16)
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER; first = False
    buf = io.BytesIO(); doc.save(buf); buf.seek(0)
    return send_file(buf, as_attachment=True, download_name=f"شهادة_{cid}.docx",
                     mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


PAGES["hr_salary_permits"] = p_hr_salary_permits
PAGES["hr_movement"] = p_hr_movement
PAGES["export_prices"] = p_export_prices
PAGES["approve_local"] = p_approve_local
PAGES["chat"] = p_chat
PAGES["fin_cash_out"] = p_fin_cash_out
PAGES["warehouse_transfer"] = p_warehouse_transfer
PAGES["warehouse_stocktake"] = p_warehouse_stocktake
PAGES["spare_parts"] = p_spare_parts
PAGES["bank_deposits"] = p_bank_deposits
PAGES["fin_cash_in"] = p_fin_cash_in
PAGES["fin_statement"] = p_fin_statement
PAGES["fin_credit_cash"] = p_fin_credit_cash
PAGES["security_exit"] = p_security_exit
PAGES["sup_register"] = p_sup_register
PAGES["sup_accounts"] = p_sup_accounts
PAGES["hr_delays"] = p_hr_delays
PAGES["gate_machine"] = p_gate_machine


# ===== دفعة شاملة: إدخال لكل شاشة لها إدخال في البرنامج =====
def _cf_fields(entity):
    """حقول الفورم الإضافية المعرّفة لكيان."""
    from sales import custom_fields as cf
    out = []
    for d in cf.field_defs(entity):
        if d["type"] == "list":
            out.append(dict(name="cf_" + d["label"], label=d["label"], w=160, type="select", options=[""] + d["choices"]))
        else:
            out.append(dict(name="cf_" + d["label"], label=d["label"], w=160))
    return out


def _cf_collect(entity):
    """يجمع قيم الحقول الإضافية من الفورم."""
    from sales import custom_fields as cf
    return {f: (request.form.get("cf_" + f) or "").strip() for f in cf.get_defs(entity)}


def _wa_phone(phone, name=""):
    """رابط واتساب جاهز لرقم العميل (مصر: 01xxxxxxxxx → 201…)."""
    import re as _re, urllib.parse as _up
    ph = _re.sub(r"\D", "", phone or "")
    if not ph:
        return {"text": "—"}
    if ph.startswith("00"):
        ph = ph[2:]
    elif ph.startswith("01") and len(ph) == 11:
        ph = "2" + ph
    text = _up.quote(f"السلام عليكم {name}".strip())
    return {"text": "📱 واتساب", "href": f"https://wa.me/{ph}?text={text}"}


def _cf_bulk(entity, model, ids):
    """يرجّع (قائمة الحقول, {id: [قيم الحقول]}) لعرضها كأعمدة في جدول."""
    from sales import custom_fields as cf
    defs = cf.get_defs(entity)
    ids = [i for i in ids if i is not None]
    if not defs or not ids:
        return defs, {}
    with db.session() as s:
        objs = s.query(model).filter(model.id.in_(ids)).all()
        vals = {o.id: [cf.read(o).get(d, "") for d in defs] for o in objs}
    return defs, vals


def _apply_cf(entity, model, match=None):
    """يحفظ قيم الحقول الإضافية على أحدث سجل تم إنشاؤه للكيان.
    match: dict اختياري لاستهداف السجل بدقة (مثلاً {'code': 'X'})."""
    from sales import custom_fields as cf
    vals = _cf_collect(entity)
    if not vals:
        return
    try:
        with db.session() as s:
            q = s.query(model)
            for k, v in (match or {}).items():
                q = q.filter(getattr(model, k) == v)
            obj = q.order_by(model.id.desc()).first()
            if obj is not None:
                obj.extra = cf.dump(vals)
                s.commit()
    except Exception:
        pass


def _edit_cell(key, rid):
    """خلية زرار «تعديل» لكل صف — بتفتح نفس الشاشة بالفورم متملّي."""
    return {"text": "✏️ تعديل", "href": url_for("page", key=key, edit=rid)}


def _may_edit():
    """هل المستخدم الحالي عنده صلاحية تعديل السجلات الموجودة."""
    return sv.can(_user(), "edit_records")


def _edit_param(a):
    """id السجل المطلوب تعديله — بس لو المستخدم عنده صلاحية التعديل، غير كده None."""
    return a.get("edit") if _may_edit() else None


def _edit_block(key):
    """لو جه طلب تعديل (POST فيه edit) من غير صلاحية، يرجّع redirect؛ غير كده None."""
    if request.args.get("edit") and not _may_edit():
        return redirect(url_for("page", key=key, saved="err", msg="مالكش صلاحية تعديل السجلات — كلّم المدير."))
    return None


def _add_edit_column(ctx, key, records):
    """بيضيف عمود «تعديل» لكل صف في ctx (جاي من PF) بنفس ترتيب records (كائنات ليها .id)."""
    if not _may_edit():
        return ctx
    rows = ctx.get("rows", [])
    for row, rec in zip(rows, records):
        rid = rec.get("id") if isinstance(rec, dict) else rec.id
        row["cells"].append(_edit_cell(key, rid))
    ctx["headers"] = list(ctx.get("headers", [])) + ["تعديل"]
    return ctx


def _prefill(form, key, edit_id, rec):
    """يملأ الفورم من سجل موجود (dict اسم الحقل→قيمته) ويخلّيه وضع تعديل."""
    if not rec or not _may_edit():
        return form
    for f in form.get("fields", []):
        nm = f.get("name")
        if nm in rec and rec[nm] is not None:
            f["value"] = rec[nm]
    base = form.get("action", "").split("?")[0]
    # نعيد بناء الـ action بنفس المسار + edit (باستخدام url_for على اسم الـ endpoint المخزّن)
    form["_edit_id"] = edit_id
    form["title"] = (form.get("title", "") or "").replace("➕ إضافة", "✏️ تعديل").replace("➕", "✏️ تعديل")
    form["submit"] = "حفظ التعديل"
    return form


def p_customers_local(a):
    from sales import custom_fields as cf
    from sales.models import Customer
    defs = cf.get_defs("customer")
    edit_id = _edit_param(a)
    edit_rec = None
    can_ed = _may_edit()
    with db.session() as s:
        cs = s.query(Customer).filter(Customer.kind != "export").limit(500).all()
        rows = []
        for n, c in enumerate(cs, 1):
            ex = cf.read(c)
            rows.append(_tbl([n, c.id, c.name, getattr(c, "phone", "") or "", getattr(c, "governorate", "") or ""]
                             + [ex.get(f, "") for f in defs] + [_wa_phone(getattr(c, "phone", ""), c.name)]
                             + ([_edit_cell("customers_local", c.id)] if can_ed else [])))
        if edit_id and str(edit_id).isdigit():
            ec = s.get(Customer, int(edit_id))
            if ec:
                edit_rec = {k: (getattr(ec, k, "") or "") for k in ("name", "nickname", "tax_id", "receiver_type", "governorate", "address", "phone", "credit_limit", "since", "notes")}
                edit_rec.update(cf.read(ec))
    msg, note = _flash(a, "تم حفظ العميل.")
    _act = url_for("customer_new", edit=edit_id) if edit_rec else url_for("customer_new")
    return dict(heading="الوكلاء محلي (العملاء)", subtitle="عملاء المبيعات المحلية.", saved=msg, note=note,
                form=_prefill(dict(title="➕ إضافة عميل", action=_act, submit="حفظ العميل",
                          fields=[dict(name="name", label="اسم العميل", required=True, w=220),
                                  dict(name="nickname", label="اسم الشهرة", w=140),
                                  dict(name="tax_id", label="الرقم الضريبي / القومي", w=160),
                                  dict(name="receiver_type", label="نوع المستلم (للفاتورة الإلكترونية)", type="select", options=["B", "P", "F"]),
                                  dict(name="governorate", label="المحافظة", w=120),
                                  dict(name="address", label="العنوان", w=200),
                                  dict(name="phone", label="التليفون", w=140),
                                  dict(name="credit_limit", label="حد الائتمان", type="number", w=130),
                                  dict(name="since", label="عميل منذ سنة", w=110),
                                  dict(name="notes", label="ملاحظات", w=180)] + _cf_fields("customer")),
                          "customers_local", edit_id, edit_rec),
                import_cfg=_imp("customers", "استيراد عملاء Excel"),
                form2=(dict(title="⚡ تحديد حد ائتمان جماعي", action=url_for("customers_bulk_credit"), submit="تطبيق", btn="green",
                            fields=[dict(name="governorate", label="المحافظة (فاضي = كل العملاء)", w=180),
                                    dict(name="limit", label="حد الائتمان الجديد", type="number", required=True, w=150)],
                            hint="بيحط نفس حد الائتمان لكل العملاء (أو محافظة معيّنة).") if can_ed else None),
                headers=["#", "الكود", "الاسم", "التليفون", "المحافظة"] + defs + ["واتساب"] + (["تعديل"] if can_ed else []), rows=rows)


@app.route("/p/customers_local/new", methods=["POST"])
def customer_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    blk = _edit_block("customers_local")
    if blk: return blk
    from sales.models import Customer
    from sales import custom_fields as cf
    name = (request.form.get("name") or "").strip()
    if not name:
        return redirect(url_for("page", key="customers_local", saved="err", msg="اكتب اسم العميل."))
    eid = request.args.get("edit")
    try:
        with db.session() as s:
            if eid and str(eid).isdigit():
                c = s.get(Customer, int(eid))
                if not c:
                    return redirect(url_for("page", key="customers_local", saved="err", msg="العميل مش موجود."))
            else:
                c = Customer(kind="local", active=True)
                s.add(c)
            c.name = name
            c.nickname = request.form.get("nickname", "").strip()
            c.tax_id = request.form.get("tax_id", "").strip()
            c.receiver_type = (request.form.get("receiver_type") or "P").strip()
            c.phone = request.form.get("phone", "").strip()
            c.governorate = request.form.get("governorate", "").strip()
            c.address = request.form.get("address", "").strip()
            c.notes = request.form.get("notes", "").strip()
            c.since = request.form.get("since", "").strip()
            c.credit_limit = float(request.form.get("credit_limit") or 0)
            c.extra = cf.dump(_cf_collect("customer"))
            s.commit()
    except Exception as e:
        return redirect(url_for("page", key="customers_local", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="customers_local", saved="ok"))


def p_customers_export(a):
    from sales import export_sales as xp
    from sales.models import Customer
    from sales import custom_fields as cf
    ctx = PF.customers_export(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم حفظ وكيل التصدير.")
    agents = xp.agents_list() if hasattr(xp, "agents_list") else []
    _add_edit_column(ctx, "customers_export", agents)
    edit_id = _edit_param(a); edit_rec = None
    if edit_id and str(edit_id).isdigit():
        with db.session() as s:
            ag = s.get(Customer, int(edit_id))
            if ag:
                edit_rec = dict(name=ag.name or "", nickname=ag.nickname or "", country=getattr(ag, "country", "") or "",
                                cc=getattr(ag, "country_code", "") or "", city=ag.governorate or "", tax_id=ag.tax_id or "",
                                address=ag.address or "", phone=ag.phone or "", notes=ag.notes or "")
                edit_rec.update(cf.read(ag))
    _act = url_for("agent_new", edit=edit_id) if edit_rec else url_for("agent_new")
    ctx["form"] = _prefill(dict(title="➕ إضافة وكيل تصدير", action=_act, submit="حفظ الوكيل",
                       fields=[dict(name="name", label="اسم العميل / الشركة", required=True, w=220),
                               dict(name="nickname", label="اسم الشهرة", w=140),
                               dict(name="country", label="الدولة", required=True, w=140),
                               dict(name="cc", label="كود الدولة", w=90),
                               dict(name="city", label="المدينة / المقاطعة", w=150),
                               dict(name="tax_id", label="الرقم الضريبي الدولي", w=160),
                               dict(name="address", label="العنوان وميناء الاستلام", w=220),
                               dict(name="phone", label="التليفون", w=140),
                               dict(name="notes", label="ملاحظات", w=180)] + _cf_fields("customer")),
                       "customers_export", edit_id, edit_rec)
    return ctx


@app.route("/p/customers_export/new", methods=["POST"])
def agent_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    blk = _edit_block("customers_export")
    if blk: return blk
    from sales import export_sales as xp
    from sales.models import Customer
    eid = request.args.get("edit")
    aid = int(eid) if eid and str(eid).isdigit() else None
    try:
        new_id = xp.save_agent(dict(name=request.form.get("name", ""), nickname=request.form.get("nickname", ""),
                           country=request.form.get("country", ""), cc=request.form.get("cc", ""),
                           city=request.form.get("city", ""), tax_id=request.form.get("tax_id", ""),
                           address=request.form.get("address", ""), phone=request.form.get("phone", ""),
                           notes=request.form.get("notes", "")), aid=aid)
        _apply_cf("customer", Customer, match={"id": new_id})
    except Exception as e:
        return redirect(url_for("page", key="customers_export", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="customers_export", saved="ok"))


def p_items(a):
    from sales.models import Item
    from sales import custom_fields as cf
    defs = cf.get_defs("item")
    edit_id = _edit_param(a); edit_rec = None
    can_ed = _may_edit()
    with db.session() as s:
        its = s.query(Item).limit(500).all()
        rows = [_tbl([i.code, i.name, i.size, i.kind or "", i.sorting, i.color or "", f"{(i.meters_per_box or 0):,.2f}",
                      f"{(i.price or 0):,.2f}", f"{(i.price_usd or 0):,.2f}", i.gs1 or ""] + [cf.read(i).get(d, "") for d in defs] + ([_edit_cell("items", i.id)] if can_ed else [])) for i in its]
        n = s.query(Item).count()
        if edit_id and str(edit_id).isdigit():
            ei = s.get(Item, int(edit_id))
            if ei:
                edit_rec = {k: (getattr(ei, k, "") or "") for k in ("code", "gs1", "name", "size", "category", "kind", "sorting", "color", "pricing_spec", "tiles_per_box", "price", "price_usd", "min_stock")}
                edit_rec["mpb"] = ei.meters_per_box or ""
                edit_rec.update(cf.read(ei))
    msg, note = _flash(a, "تم حفظ الصنف.")
    _act = url_for("item_new", edit=edit_id) if edit_rec else url_for("item_new")
    form = _prefill(dict(title="➕ إضافة صنف", action=_act, submit="حفظ الصنف",
                         fields=[dict(name="code", label="كود الصنف", required=True, w=140),
                                 dict(name="gs1", label="باركود GS1", w=150),
                                 dict(name="name", label="اسم الصنف", required=True, w=180),
                                 dict(name="size", label="المقاس", w=110),
                                 dict(name="category", label="الفئة العامة", w=120),
                                 dict(name="kind", label="النوع (أرضيات/حوائط/ديكور)", w=150),
                                 dict(name="sorting", label="الفرز", w=100),
                                 dict(name="color", label="اللون", w=110),
                                 dict(name="pricing_spec", label="مواصفات التسعير", w=140),
                                 dict(name="tiles_per_box", label="عدد البلاطات بالكرتونة", type="number", w=150),
                                 dict(name="mpb", label="م²/كرتونة", type="number", w=110),
                                 dict(name="price", label="سعر المتر (ج.م)", type="number", w=120),
                                 dict(name="price_usd", label="سعر التصدير للمتر ($)", type="number", w=140),
                                 dict(name="min_stock", label="حد الطلب (م²)", type="number", w=120)] + _cf_fields("item")),
                   "items", edit_id, edit_rec)
    ctx = dict(heading="دليل أصناف المبيعات", subtitle="كتالوج الأصناف وأسعارها.",
               kpis=[(f"{n:,}", "عدد الأصناف", "#2563EB")], saved=msg, note=note, form=form,
               import_cfg=_imp("items", "استيراد أصناف Excel", hint="الأعمدة: كود الصنف، الاسم، المقاس، الفرز، م/كرتونة، السعر"),
               headers=["الكود", "الاسم", "المقاس", "النوع", "الفرز", "اللون", "الكرتونة", "سعر المتر", "تصدير", "GS1"] + defs + (["تعديل"] if can_ed else []), rows=rows)
    ctx["note"] = (ctx.get("note") or "") + "  لتعديل الأسعار (فردي أو جماعي) افتح «تعديل أسعار الأصناف»."
    return ctx


@app.route("/p/items/new", methods=["POST"])
def item_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    blk = _edit_block("items")
    if blk: return blk
    from sales.models import Item
    code = (request.form.get("code") or "").strip()
    if not code:
        return redirect(url_for("page", key="items", saved="err", msg="اكتب كود الصنف."))
    eid = request.args.get("edit")
    try:
        from sales import custom_fields as _cf
        def _f(k):
            try:
                return float(request.form.get(k) or 0)
            except ValueError:
                return 0.0
        with db.session() as s:
            if eid and str(eid).isdigit():
                it = s.get(Item, int(eid))
                if not it:
                    return redirect(url_for("page", key="items", saved="err", msg="الصنف مش موجود."))
                if s.scalar(select(Item).where(Item.code == code, Item.id != it.id)):
                    return redirect(url_for("page", key="items", saved="err", msg="كود الصنف ده مستخدم لصنف تاني."))
            else:
                if s.scalar(select(Item).where(Item.code == code)):
                    return redirect(url_for("page", key="items", saved="err", msg="كود الصنف موجود بالفعل."))
                it = Item(active=True); s.add(it)
            it.code = code; it.gs1 = (request.form.get("gs1") or "").strip()
            it.name = request.form.get("name", "").strip(); it.size = request.form.get("size", "").strip()
            it.category = request.form.get("category", "").strip(); it.kind = request.form.get("kind", "").strip()
            it.sorting = sv.canon_sorting(request.form.get("sorting", "").strip())
            it.color = request.form.get("color", "").strip(); it.pricing_spec = request.form.get("pricing_spec", "").strip()
            it.tiles_per_box = _f("tiles_per_box"); it.meters_per_box = _f("mpb")
            it.price = _f("price"); it.price_usd = _f("price_usd"); it.min_stock = _f("min_stock")
            it.extra = _cf.dump(_cf_collect("item"))
            s.commit()
    except Exception as e:
        return redirect(url_for("page", key="items", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="items", saved="ok"))


@app.route("/p/items/bulk_price", methods=["POST"])
def items_bulk_price():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    if not _may_edit():
        return redirect(url_for("page", key="items", saved="err", msg="مالكش صلاحية تعديل السجلات — كلّم المدير."))
    field = "price_usd" if (request.form.get("field") == "سعر تصدير ($)") else "price"
    mode = {"نسبة %": "percent", "إضافة/خصم مبلغ": "add", "سعر ثابت جديد": "set"}.get(request.form.get("mode", ""), "percent")
    try:
        amount = float(request.form.get("amount") or 0)
    except ValueError:
        return redirect(url_for("page", key="items", saved="err", msg="اكتب قيمة رقمية صحيحة."))
    category = (request.form.get("category") or "").strip()
    try:
        n = sv.bulk_update_prices(field, mode, amount, category=category, user=_uname(u))
    except Exception as e:
        return redirect(url_for("page", key="items", saved="err", msg=str(e)[:120]))
    return redirect(url_for("page", key="items", saved="ok", msg=f"تم تحديث أسعار {n} صنف."))


@app.route("/p/customers_local/bulk_credit", methods=["POST"])
def customers_bulk_credit():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    if not _may_edit():
        return redirect(url_for("page", key="customers_local", saved="err", msg="مالكش صلاحية تعديل السجلات — كلّم المدير."))
    try:
        limit = float(request.form.get("limit") or 0)
    except ValueError:
        return redirect(url_for("page", key="customers_local", saved="err", msg="اكتب رقم صحيح لحد الائتمان."))
    try:
        n = sv.bulk_customer_credit(request.form.get("governorate", ""), limit, user=_uname(u))
    except Exception as e:
        return redirect(url_for("page", key="customers_local", saved="err", msg=str(e)[:120]))
    return redirect(url_for("page", key="customers_local", saved="ok", msg=f"تم تحديد حد الائتمان لـ {n} عميل."))


_EMP_FIELD_MAP = {"المصنع": "factory", "القسم": "form_emp", "القسم الفرعي": "sub_form_emp", "الوردية": "shift", "نوع العقد": "contract"}


@app.route("/p/hr_directory/bulk_employee", methods=["POST"])
def hr_bulk_employee():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    if not _may_edit():
        return redirect(url_for("page", key="hr_directory", saved="err", msg="مالكش صلاحية تعديل السجلات — كلّم المدير."))
    scope = _SCOPE_MAP.get(request.form.get("scope", ""), "all")
    value = (request.form.get("value") or "").strip()
    field = _EMP_FIELD_MAP.get(request.form.get("target", ""), "")
    newval = (request.form.get("newval") or "").strip()
    if not field or not newval:
        return redirect(url_for("page", key="hr_directory", saved="err", msg="اختار الحقل واكتب القيمة الجديدة."))
    try:
        n = hr.bulk_employee_update(scope, value, {field: newval})
    except Exception as e:
        return redirect(url_for("page", key="hr_directory", saved="err", msg=str(e)[:120]))
    return redirect(url_for("page", key="hr_directory", saved="ok", msg=f"تم تعديل {n} موظف."))


@app.route("/p/hr_directory/bulk_status", methods=["POST"])
def hr_bulk_status():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    if not _may_edit():
        return redirect(url_for("page", key="hr_directory", saved="err", msg="مالكش صلاحية تعديل السجلات — كلّم المدير."))
    scope = _SCOPE_MAP.get(request.form.get("scope", ""), "all")
    value = (request.form.get("value") or "").strip()
    new_status = {"تفعيل": "active", "إيقاف مؤقت": "suspended_temp",
                  "إنهاء خدمة (موقوف نهائي)": "suspended_final"}.get(request.form.get("status"), "suspended_temp")
    try:
        n = hr.bulk_employee_update(scope, value, {"status": new_status}, only_active=False)
    except Exception as e:
        return redirect(url_for("page", key="hr_directory", saved="err", msg=str(e)[:120]))
    return redirect(url_for("page", key="hr_directory", saved="ok", msg=f"تم تحديث حالة {n} موظف."))


def p_price_edit(a):
    ctx = PF.price_edit(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تعديل السعر وحفظه.")
    if _may_edit():
        ctx["form"] = dict(title="➕ تعديل سعر صنف (فردي)", action=url_for("price_set"), submit="حفظ السعر",
                           fields=[dict(name="code", label="كود الصنف", required=True, w=150),
                                   dict(name="basis", label="السعر على أساس", type="select", options=["سعر المتر", "سعر الكرتونة", "سعر التصدير ($)"]),
                                   dict(name="price", label="السعر الجديد", type="number", required=True, w=140)],
                           hint="سعر الكرتونة: البرنامج بيحوّله لسعر متر تلقائيًا (÷ م²/كرتونة).")
        ctx["form2"] = dict(title="⚡ تعديل أسعار جماعي", action=url_for("price_bulk"), submit="تطبيق على الأصناف المطابقة", btn="green",
                            fields=[dict(name="basis", label="السعر على أساس", type="select", options=["سعر المتر", "سعر الكرتونة", "سعر التصدير ($)"]),
                                    dict(name="mode", label="نوع التغيير", type="select", options=["نسبة %", "إضافة/خصم مبلغ", "سعر ثابت جديد"]),
                                    dict(name="amount", label="القيمة", type="number", required=True, w=120),
                                    dict(name="size", label="المقاس (فاضي = الكل)", w=130),
                                    dict(name="sorting", label="الفرز (فاضي = الكل)", w=120),
                                    dict(name="color", label="اللون (فاضي = الكل)", w=120)],
                            hint="مثال: نسبة % = 10 يرفع المطابق 10%. إضافة = -5 يخصم 5. سعر ثابت = يحط نفس السعر. الفلاتر بتضيّق على مقاس/فرز/لون معيّن.")
    ctx["import_cfg"] = _imp("prices", "استيراد أسعار Excel")
    return ctx


def _apply_price(it, basis, mode, amount):
    """بيطبّق تغيير السعر على صنف واحد حسب الأساس (متر/كرتونة/تصدير) ونوع التغيير"""
    mpb = it.meters_per_box or 0
    if basis == "سعر التصدير ($)":
        cur = it.price_usd or 0
        new = cur * (1 + amount / 100) if mode == "نسبة %" else (cur + amount if mode == "إضافة/خصم مبلغ" else amount)
        it.price_usd = round(max(new, 0), 2); return
    cur_m = it.price or 0
    if basis == "سعر الكرتونة":
        if mpb <= 0: return                                  # مفيش م²/كرتونة → مش هنعرف نحوّل
        cur_c = cur_m * mpb
        new_c = cur_c * (1 + amount / 100) if mode == "نسبة %" else (cur_c + amount if mode == "إضافة/خصم مبلغ" else amount)
        it.price = round(max(new_c, 0) / mpb, 4)
    else:                                                    # سعر المتر
        new_m = cur_m * (1 + amount / 100) if mode == "نسبة %" else (cur_m + amount if mode == "إضافة/خصم مبلغ" else amount)
        it.price = round(max(new_m, 0), 4)


@app.route("/p/price_edit/set", methods=["POST"])
def price_set():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    if not _may_edit():
        return redirect(url_for("page", key="price_edit", saved="err", msg="مالكش صلاحية تعديل الأسعار — كلّم المدير."))
    from sales.models import Item
    code = (request.form.get("code") or "").strip()
    basis = request.form.get("basis") or "سعر المتر"
    try:
        val = float(request.form.get("price") or 0)
        with db.session() as s:
            it = s.scalar(select(Item).where(Item.code == code))
            if not it:
                return redirect(url_for("page", key="price_edit", saved="err", msg="الصنف غير موجود."))
            _apply_price(it, basis, "سعر ثابت جديد", val)
            s.commit()
    except Exception as e:
        return redirect(url_for("page", key="price_edit", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="price_edit", saved="ok"))


@app.route("/p/price_edit/bulk", methods=["POST"])
def price_bulk():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    if not _may_edit():
        return redirect(url_for("page", key="price_edit", saved="err", msg="مالكش صلاحية تعديل الأسعار — كلّم المدير."))
    from sales.models import Item
    basis = request.form.get("basis") or "سعر المتر"
    mode = request.form.get("mode") or "نسبة %"
    size = (request.form.get("size") or "").strip()
    sorting = (request.form.get("sorting") or "").strip()
    color = (request.form.get("color") or "").strip()
    try:
        amount = float(request.form.get("amount") or 0)
        with db.session() as s:
            q = s.query(Item)
            if size: q = q.filter(Item.size == size)
            if sorting: q = q.filter(Item.sorting == sorting)
            if color: q = q.filter(Item.color == color)
            its = q.all()
            for it in its:
                _apply_price(it, basis, mode, amount)
            s.commit(); n = len(its)
    except Exception as e:
        return redirect(url_for("page", key="price_edit", saved="err", msg=str(e)[:120]))
    return redirect(url_for("page", key="price_edit", saved="ok", msg=f"تم تعديل أسعار {n} صنف."))


def p_items_gs1(a):
    ctx = PF.items_gs1(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم حفظ كود GS1 للصنف.")
    ctx["form"] = dict(title="➕ تعيين كود GS1", action=url_for("gs1_set"), submit="حفظ GS1",
                       fields=[dict(name="code", label="كود الصنف", required=True, w=150),
                               dict(name="gs1", label="كود GS1", required=True, w=180)])
    ctx["import_cfg"] = _imp("gs1", "استيراد أكواد GS1 Excel")
    return ctx


@app.route("/p/items_gs1/set", methods=["POST"])
def gs1_set():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales.models import Item
    code = (request.form.get("code") or "").strip()
    try:
        with db.session() as s:
            it = s.scalar(select(Item).where(Item.code == code))
            if not it:
                return redirect(url_for("page", key="items_gs1", saved="err", msg="الصنف غير موجود."))
            it.gs1 = (request.form.get("gs1") or "").strip()
            s.commit()
    except Exception as e:
        return redirect(url_for("page", key="items_gs1", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="items_gs1", saved="ok"))


def p_hr_directory_full(a):
    from sales import custom_fields as cf
    ctx = p_hr_directory(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم حفظ الموظف.")
    edit_id = _edit_param(a); edit_rec = None
    if edit_id and str(edit_id).isdigit():
        e = hr.get_employee(int(edit_id))
        if e:
            edit_rec = {k: (e.get(k) if e.get(k) is not None else "") for k in
                        ("code", "name", "form_emp", "sub_form_emp", "factory", "job", "hire_date", "shift", "contract",
                         "national_id", "insurance_no", "insurance_job", "education", "specialty", "marital", "address", "box_no", "mobile")}
            _ST2LBL = {"active": "على رأس العمل", "suspended_temp": "موقوف مؤقتًا", "suspended_final": "موقوف نهائي"}
            edit_rec["status"] = _ST2LBL.get(e.get("status") or "active", "على رأس العمل")
            from sales.models import Employee as _E
            with db.session() as s:
                eo = s.get(_E, int(edit_id))
                if eo:
                    edit_rec.update(cf.read(eo))
    _act = url_for("employee_new", edit=edit_id) if edit_rec else url_for("employee_new")
    ctx["form"] = _prefill(dict(title="➕ إضافة موظف", action=_act, submit="حفظ الموظف",
                       fields=[dict(name="code", label="الكود", required=True, w=110),
                               dict(name="name", label="الاسم", required=True, w=200),
                               dict(name="form_emp", label="القسم / الإدارة", w=150),
                               dict(name="sub_form_emp", label="القسم الفرعي / المجموعة", w=160),
                               dict(name="factory", label="المصنع", w=130),
                               dict(name="job", label="الوظيفة / المسمى", w=140),
                               dict(name="hire_date", label="تاريخ التعيين", type="date", w=150),
                               dict(name="shift", label="الوردية", type="select", options=["الوردية الأولى", "الوردية الثانية", "الوردية الثالثة"]),
                               dict(name="contract", label="عقد / بدون", type="select", options=["عقد", "بدون"]),
                               dict(name="status", label="حالة الموظف", type="select", options=["على رأس العمل", "موقوف مؤقتًا", "موقوف نهائي"]),
                               dict(name="national_id", label="الرقم القومي", w=160),
                               dict(name="insurance_no", label="الرقم التأميني", w=150),
                               dict(name="insurance_job", label="الوظيفة بالتأمينات", w=160),
                               dict(name="education", label="المؤهل الدراسي", w=150),
                               dict(name="specialty", label="التخصص / الشعبة", w=150),
                               dict(name="marital", label="الحالة الاجتماعية", type="select", options=["", "أعزب", "متزوج", "مطلق", "أرمل"]),
                               dict(name="address", label="العنوان / السكن", w=220),
                               dict(name="box_no", label="رقم البوكس", w=120),
                               dict(name="mobile", label="رقم الموبايل", w=140),
                               dict(name="sal_shamel", label="الراتب الشامل", type="number", w=120),
                               dict(name="sal_adaa", label="الأداء", type="number", w=100),
                               dict(name="sal_arbah", label="الأرباح", type="number", w=100),
                               dict(name="sal_tamayoz", label="التميز", type="number", w=100),
                               dict(name="sal_taqyeem", label="التقييم", type="number", w=100),
                               dict(name="sal_shahri", label="الشهري (منفصل → الاستحقاقات)", type="number", w=150)] + _cf_fields("employee")),
                       "hr_directory", edit_id, edit_rec)
    if edit_rec:
        ctx["form"]["hint"] = "تعديل بيانات الموظف. (المرتب بيتعدّل من شاشة الاستحقاقات بصلاحيتها، مش من هنا.)"
    ctx["import_cfg"] = _imp("employees", "استيراد التسكين (الموظفين) Excel", template=url_for("download_template", kind="employees"))
    if _may_edit():
        ctx["form2"] = dict(title="⚡ نقل/تعديل جماعي للموظفين (بالنطاق)", action=url_for("hr_bulk_employee"), submit="تطبيق على النطاق", btn="green",
                            fields=[dict(name="scope", label="النطاق", type="select", options=list(_SCOPE_MAP.keys())),
                                    dict(name="value", label="القيمة (اسم المصنع/القسم/الكود)", w=180),
                                    dict(name="target", label="الحقل المراد تغييره", type="select", options=["المصنع", "القسم", "القسم الفرعي", "الوردية", "نوع العقد"]),
                                    dict(name="newval", label="القيمة الجديدة", required=True, w=160)],
                            hint="مثال: النطاق=مصنع، القيمة=فينيسيا، الحقل=القسم، الجديد=التعبئة → ينقل كل موظفي المصنع للقسم ده.")
        ctx["form3"] = dict(title="⚡ إيقاف/تفعيل/إنهاء خدمة جماعي", action=url_for("hr_bulk_status"), submit="تطبيق", btn="",
                            fields=[dict(name="scope", label="النطاق", type="select", options=list(_SCOPE_MAP.keys())),
                                    dict(name="value", label="القيمة", w=160),
                                    dict(name="status", label="الحالة", type="select", options=["تفعيل", "إيقاف مؤقت", "إنهاء خدمة (موقوف نهائي)"])],
                            hint="تفعيل = على رأس العمل. إيقاف مؤقت = موقوف مؤقتًا. إنهاء خدمة = موقوف نهائي (اللي مشى) — يفضل محفوظ في القاعدة.")
    return ctx


@app.route("/p/hr_directory/new", methods=["POST"])
def employee_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    blk = _edit_block("hr_directory")
    if blk:
        return blk
    code = (request.form.get("code") or "").strip()
    name = (request.form.get("name") or "").strip()
    if not (code and name):
        return redirect(url_for("page", key="hr_directory", saved="err", msg="اكتب الكود والاسم."))
    _eid = request.args.get("edit")
    emp_id = int(_eid) if _eid and str(_eid).isdigit() else None
    try:
        from sales.models import Employee as _Emp
        if emp_id:
            with db.session() as s:
                dup = s.scalar(select(_Emp).where(_Emp.code == code, _Emp.id != emp_id))
                if dup:
                    return redirect(url_for("page", key="hr_directory", saved="err", msg="الكود ده مستخدم لموظف تاني."))
        _emp_data = dict(code=code, name=name, factory=request.form.get("factory", ""),
                         form_emp=request.form.get("form_emp", ""), sub_form_emp=request.form.get("sub_form_emp", ""),
                         job=request.form.get("job", ""), national_id=request.form.get("national_id", ""),
                         insurance_no=request.form.get("insurance_no", ""), insurance_job=request.form.get("insurance_job", ""),
                         education=request.form.get("education", ""), specialty=request.form.get("specialty", ""),
                         marital=request.form.get("marital", ""), address=request.form.get("address", ""),
                         box_no=request.form.get("box_no", ""), mobile=request.form.get("mobile", ""),
                         shift=request.form.get("shift", ""), contract=request.form.get("contract", ""))
        if (request.form.get("hire_date") or "").strip():
            _emp_data["hire_date"] = request.form.get("hire_date").strip()
        _ST_IN = {"على رأس العمل": "active", "موقوف مؤقتًا": "suspended_temp", "موقوف نهائي": "suspended_final"}
        _st = request.form.get("status")
        if emp_id and _st in _ST_IN:   # الحالة تتغيّر عند التعديل بس (الموظف الجديد يفضل نشط)
            _emp_data["status"] = _ST_IN[_st]
        eid = hr.save_employee(_emp_data, emp_id=emp_id)
        _apply_cf("employee", _Emp, match={"id": eid})
        # المرتب أول حفظ بس (التعديل من شاشة الاستحقاقات بصلاحيتها)
        if not emp_id:
            def _num(k):
                try:
                    return float(request.form.get(k) or 0)
                except ValueError:
                    return 0.0
            svals = {k: _num("sal_" + k) for k in ("shamel", "adaa", "arbah", "tamayoz", "taqyeem", "shahri")}
            if any(svals.values()) and eid:
                try:
                    hr.save_salary(eid, svals, user=_uname(u), is_admin=getattr(u, "is_admin", False), first_time=True)
                except Exception:
                    pass
    except Exception as e:
        return redirect(url_for("page", key="hr_directory", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_directory", saved="ok"))


def p_fin_bank(a):
    ctx = PF.bank_receipts(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تسجيل المقبوض البنكي وحفظه.")
    ctx["form"] = dict(title="➕ مقبوض بنكي", action=url_for("bank_new"), submit="حفظ المقبوض",
                       fields=[dict(name="code", label="كود العميل", required=True, w=120),
                               dict(name="amount", label="المبلغ", type="number", required=True, w=130),
                               dict(name="bank", label="البنك", w=150)] + _cf_fields("payment"))
    return ctx


@app.route("/p/fin_bank/new", methods=["POST"])
def bank_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import collections as col
    m = re.match(r"^\s*(\d+)", (request.form.get("code") or "").strip())
    cid = int(m.group(1)) if m else None
    if not cid:
        return redirect(url_for("page", key="fin_bank", saved="err", msg="اكتب كود العميل."))
    try:
        col.add_payment(cid, float(request.form.get("amount") or 0), user_name=_uname(u),
                        method="تحويل بنكي", bank=request.form.get("bank", ""))
        from sales.models import Payment as _Pay
        _apply_cf("payment", _Pay)
    except Exception as e:
        return redirect(url_for("page", key="fin_bank", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="fin_bank", saved="ok"))


def _mk_issue(list_key):
    def loader(a):
        ctx = PF.issue_invoice(a) if list_key == "issue_local" else PF.issue_cash(a)
        ctx["saved"], ctx["note"] = _flash(a, "تم إصدار الفاتورة وحفظها.")
        ctx["form"] = dict(title="⚙ إصدار فاتورة من إذن تسليم", action=url_for("invoice_issue", list_key=list_key),
                           submit="إصدار الفاتورة", btn="",
                           fields=[dict(name="number", label="رقم إذن التسليم", required=True, w=160)])
        return ctx
    return loader


@app.route("/issue/<list_key>", methods=["POST"])
def invoice_issue(list_key):
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import cycle
    num = (request.form.get("number") or "").strip()
    did = status = None
    for r in cycle.deliveries_list(channel=None):
        if str(r.get("number")).strip() == num:
            did = r["id"]; status = r.get("status"); break
    if not did:
        return redirect(url_for("page", key=list_key, saved="err", msg="لم يتم العثور على الإذن."))
    try:
        # الدورة الجديدة: إذن لسه «بانتظار إذن التسليم والفاتورة» → نطلّع الإذن والفاتورة (مسودة) ويروح للأمن.
        # إذن قديم «معتمد للفوترة» → فاتورة نهائية مباشرة (الدورة القديمة).
        if status == cycle.D_APPROVED:
            cycle.issue_invoices([did], user_name=_uname(u))
        else:
            r = cycle.sales_issue([did], user_name=_uname(u))
            if not r and status not in (cycle.D_ISSUED, cycle.D_FIX):
                return redirect(url_for("page", key=list_key, saved="err",
                                        msg=f"الإذن حالته «{status}» — مش جاهز لإصدار الفاتورة."))
    except Exception as e:
        return redirect(url_for("page", key=list_key, saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key=list_key, saved="ok"))


def p_settings(a):
    ctx = PF.settings_page(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم حفظ الإعداد.")
    ctx["form"] = dict(title="➕ تعديل إعداد", action=url_for("setting_set"), submit="حفظ الإعداد",
                       fields=[dict(name="key", label="المفتاح", required=True, w=200),
                               dict(name="value", label="القيمة", required=True, w=240)])
    return ctx


@app.route("/p/settings/set", methods=["POST"])
def setting_set():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    key = (request.form.get("key") or "").strip()
    if not key:
        return redirect(url_for("page", key="settings", saved="err", msg="اكتب المفتاح."))
    try:
        sv.set_settings({key: request.form.get("value", "")})
    except Exception as e:
        return redirect(url_for("page", key="settings", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="settings", saved="ok"))


import tempfile as _tempfile


def _normalize_upload(path, ext):
    """بيحوّل CSV (UTF-8/BOM أو Windows-1256) لـ xlsx عشان كل المستوردات تقراه.
    بيرجّع مسار xlsx جاهز."""
    if (ext or "").lower() not in (".csv", ".txt", ".tsv"):
        return path
    import csv as _csv, openpyxl, tempfile as _tf
    rows = None
    for enc in ("utf-8-sig", "utf-8", "cp1256", "latin-1"):
        try:
            with open(path, "r", encoding=enc, newline="") as fh:
                sample = fh.read(4096); fh.seek(0)
                delim = "\t" if (ext.lower() == ".tsv" or "\t" in sample) else ","
                rows = list(_csv.reader(fh, delimiter=delim))
            break
        except (UnicodeDecodeError, Exception):
            rows = None
            continue
    if rows is None:
        return path
    wb = openpyxl.Workbook(); ws = wb.active
    for r in rows:
        ws.append(r)
    out = _tf.NamedTemporaryFile(delete=False, suffix=".xlsx"); out.close()
    wb.save(out.name)
    return out.name


def _import_suppliers(path):
    """استيراد موردين بسيط: الاسم (إجباري) + الهاتف/التصنيف/الرقم الضريبي/السجل/النشاط/الاتصال/المحافظة/رصيد افتتاحي."""
    import openpyxl
    from sales import suppliers as sup
    wb = openpyxl.load_workbook(path); ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return 0, ["الملف فاضي."]
    hdr = [str(h or "").strip() for h in rows[0]]

    def col(*names):
        for nm in names:
            for i, h in enumerate(hdr):
                if nm in h:
                    return i
        return None
    ci = dict(name=col("اسم المورد", "الاسم", "اسم"), phone=col("الهاتف", "الموبايل", "التليفون"),
              category=col("تصنيف", "النوع", "التصنيف"), tax=col("الرقم الضريبي", "ضريبي"),
              reg=col("السجل"), activity=col("النشاط"), contact=col("مسؤول", "الاتصال"),
              gov=col("المحافظة"), opening=col("رصيد"))
    n, errs = 0, []
    for ri, row in enumerate(rows[1:], 2):
        def g(k):
            i = ci.get(k)
            return str(row[i]).strip() if (i is not None and i < len(row) and row[i] is not None) else ""
        name = g("name")
        if not name:
            continue
        try:
            op = 0.0
            try:
                op = float(g("opening") or 0)
            except ValueError:
                op = 0.0
            sup.save_supplier(dict(name=name, phone=g("phone"), category=g("category") or "خام",
                                   tax_id=g("tax"), reg_no=g("reg"), activity=g("activity"),
                                   contact=g("contact"), governorate=g("gov"), opening=op))
            n += 1
        except Exception as e:
            errs.append(f"صف {ri}: {str(e)[:80]}")
    return n, errs


def _do_import(kind, path, uname):
    """بيرجّع (عدد، أخطاء)"""
    from sales import services as sv, cycle, hr, invoice_import
    if kind == "suppliers":
        return _import_suppliers(path)
    if kind == "invoices_local":
        r = invoice_import.import_invoices(path, apply=True, kind="local"); return r.get("new", r.get("created", 0)) or 0, r.get("errors", [])
    if kind == "invoices_export":
        r = invoice_import.import_invoices(path, apply=True, kind="export"); return r.get("new", r.get("created", 0)) or 0, r.get("errors", [])
    if kind == "items":
        r = sv.import_items(path, apply=True); return r.get("created", r.get("new", 0)) or 0, r.get("errors", [])
    if kind == "customers":
        r = sv.import_customers(path, apply=True); return r.get("created", r.get("new", 0)) or 0, r.get("errors", [])
    if kind == "prices":
        r = cycle.import_prices(path, apply=True, user_name=uname); return r.get("applied", r.get("created", 0)) or 0, r.get("errors", [])
    if kind == "gs1":
        r = sv.import_gs1(path, apply=True); return r.get("updated", r.get("created", 0)) or 0, r.get("errors", [])
    if kind == "employees":
        r = hr.import_tasqeen(path); return (r.get("created", 0) if isinstance(r, dict) else 0), (r.get("errors", []) if isinstance(r, dict) else [])
    if kind in ("effects", "leaves"):
        parsed = hr.parse_import(path, kind); n = hr.apply_import(kind, parsed, user=uname); return (n or 0), []
    raise ValueError("نوع استيراد غير معروف")


_PRINT_BAR = ('<div style="position:sticky;top:0;background:#f1f5f9;padding:10px;text-align:center" class="noprint">'
              '<button onclick="window.print()" style="background:#7A1026;color:#fff;border:none;padding:9px 22px;'
              'border-radius:7px;font-size:15px;cursor:pointer;font-weight:bold">🖨 طباعة / حفظ PDF</button> '
              '<a href="javascript:history.back()" style="margin-inline-start:10px;color:#6b7280">رجوع</a></div>'
              '<style>@media print{.noprint{display:none}}</style>')


def _wrap_print(html):
    return _PRINT_BAR + (html or "<div style='padding:40px;text-align:center'>لا يوجد محتوى</div>")


@app.route("/print/warning/<int:wid>")
def print_warning(wid):
    if not _user():
        return redirect(url_for("login"))
    from sales.models import Warning
    with db.session() as s:
        w = s.get(Warning, wid)
        if not w:
            return redirect(url_for("page", key="hr_warnings"))
        emp_id, kind, reason, date, penalty = w.employee_id, w.kind, w.reason, w.date, w.penalty
    try:
        html = hr.warning_letter_html(emp_id, kind, reason, date=date, penalty=penalty)
    except Exception as e:
        html = f"<div style='padding:40px'>تعذّر توليد الخطاب: {e}</div>"
    return _wrap_print(html)


@app.route("/print/certificate/<int:cid>")
def print_certificate(cid):
    if not _user():
        return redirect(url_for("login"))
    from sales.models import Certificate
    with db.session() as s:
        c = s.get(Certificate, cid)
        if not c:
            return redirect(url_for("page", key="hr_certificates"))
        emp_id, kind, to_whom, date = c.employee_id, c.kind, c.to_whom, c.date
    try:
        html = hr.certificate_html(emp_id, kind, to_whom=to_whom, date=date)
    except Exception as e:
        html = f"<div style='padding:40px'>تعذّر توليد الشهادة: {e}</div>"
    return _wrap_print(html)


def _fmt_cell(v):
    if v is None:
        return ""
    if isinstance(v, float):
        return f"{v:,.2f}" if v % 1 else f"{int(v):,}"
    return str(v)


@app.route("/print/table/<kind>")
def print_table(kind):
    if not _user():
        return redirect(url_for("login"))
    from sales import hr, cycle
    title, subtitle, headers, rows = kind, "", [], []
    try:
        if kind == "gate_entry":
            data = hr.gate_attendance(dt.date.today()) if hasattr(hr, "gate_attendance") else []
            if isinstance(data, dict):
                data = data.get("rows", [])
            title = "بيان دخول الموظفين (الحضور)"; subtitle = "حضور اليوم"
            headers = ["#", "الكود", "الاسم", "القسم", "الوردية", "وقت الدخول", "التأخير"]
            rows = [[n, r.get("code", ""), r.get("name", ""), r.get("dept", ""), r.get("shift", ""),
                     r.get("log_in", r.get("in", "")), r.get("late_tier", r.get("late", ""))] for n, r in enumerate(data, 1)]
        elif kind == "dispatch":
            d = cycle.daily_dispatch(dt.date.today()) if hasattr(cycle, "daily_dispatch") else []
            rows_src = d.get("rows", d) if isinstance(d, dict) else d
            title = "بيان المنصرف اليومي"; subtitle = "منصرف اليوم"
            headers = ["#", "المقاس", "الفرز", "الكراتين", "الأمتار"]
            rows = [[n, r.get("size", ""), r.get("sorting", ""), _fmt_cell(r.get("boxes")), _fmt_cell(r.get("meters"))]
                    for n, r in enumerate(rows_src, 1)]
        elif kind == "leave_sheet":
            data = hr.leave_balances() if hasattr(hr, "leave_balances") else []
            title = "صحيفة الإجازات ومطابقة الرصيد"; subtitle = str(dt.date.today().year)
            headers = ["#", "الكود", "الاسم", "سنوي كلي", "سنوي متبقي", "عارضة كلي", "عارضة متبقي"]
            rows = [[n, r.get("code", ""), r.get("name", ""), _fmt_cell(r.get("annual_total")),
                     _fmt_cell(r.get("annual_left")), _fmt_cell(r.get("casual_total")), _fmt_cell(r.get("casual_left"))]
                    for n, r in enumerate((data or [])[:400], 1)]
        elif kind == "comprehensive":
            data = hr.comprehensive(dt.date.today()) if hasattr(hr, "comprehensive") else []
            data = data if isinstance(data, list) else []
            title = "التقرير الشامل"; subtitle = str(dt.date.today())
            if data and isinstance(data[0], dict):
                keys = [k for k in data[0].keys()][:8]
                headers = [PF.LBL.get(k, k) for k in keys]
                rows = [[_fmt_cell(r.get(k)) for k in keys] for r in data[:500]]
        elif kind == "form41":
            from sales import form41
            d = form41.monthly(dt.date.today().year, dt.date.today().month)
            title = "إقرار الخصم والإضافة (نموذج 41)"; subtitle = f"عن شهر {d.get('month')}/{d.get('year')}"
            headers = ["#", "النوع", "رقم", "الفاتورة", "التاريخ", "المورد", "الرقم الضريبي", "القيمة", "ض.ق.م", "الخصم", "الصافي"]
            rows = [[r.get("n", n), r.get("kind", ""), r.get("number", ""), r.get("invoice", ""), str(r.get("date", "")),
                     r.get("supplier", ""), r.get("tax_no", ""), _fmt_cell(r.get("base")), _fmt_cell(r.get("vat")),
                     _fmt_cell(r.get("wht")), _fmt_cell(r.get("net"))] for n, r in enumerate(d.get("rows", []), 1)]
            subtitle += f" — الإجمالي: قيمة {d.get('base', 0):,.2f} / خصم م.ن {d.get('wht', 0):,.2f} / صافي {d.get('net', 0):,.2f}"
        elif kind == "cps":
            data = cycle.cps_list() if hasattr(cycle, "cps_list") else []
            title = "إذون مخزن التصدير (CPS)"; subtitle = ""
            if data and isinstance(data[0], dict):
                keys = [k for k in data[0].keys() if k not in ("id",)][:8]
                headers = [PF.LBL.get(k, k) for k in keys]
                rows = [[_fmt_cell(r.get(k)) for k in keys] for r in data]
        else:
            return redirect(url_for("page", key="hr_directory"))
    except Exception as e:
        subtitle = "تعذّر تحميل بعض البيانات: " + str(e)[:80]
    return render_template("print_table.html", title=title, subtitle=subtitle, headers=headers,
                           rows=rows, today=str(dt.date.today()))


@app.route("/template/<kind>")
def download_template(kind):
    if not _user():
        return redirect(url_for("login"))
    import tempfile as _tf
    out = _tf.NamedTemporaryFile(delete=False, suffix=".xlsx").name
    fname = "نموذج.xlsx"
    try:
        if kind in ("invoice_local", "invoice_export"):
            from sales import invoice_form
            invoice_form.save_template(out, kind="local" if kind == "invoice_local" else "export")
            fname = ("نموذج_فاتورة_محلي.xlsx" if kind == "invoice_local" else "نموذج_فاتورة_تصدير.xlsx")
        elif kind == "prices":
            from sales.models import Item
            from openpyxl import Workbook
            wb = Workbook(); ws = wb.active; ws.title = "الأسعار"
            ws.append(["كود الصنف", "اسم الصنف", "المقاس", "الفرز", "السعر الحالي", "السعر الجديد"])
            with db.session() as s:
                for it in s.query(Item).filter(Item.price > 0).limit(200).all():
                    ws.append([it.code, it.name, it.size, it.sorting, it.price or 0, ""])
            wb.save(out); fname = "نموذج_الأسعار.xlsx"
        elif kind in ("effects", "leaves", "employees"):
            from sales import hr
            from openpyxl import Workbook
            wb = Workbook(); ws = wb.active; ws.title = "البيانات"
            ws.append(list(hr.import_headers(kind)))
            try:
                for row in (hr.import_template_data(kind) or [])[:3]:
                    ws.append(list(row))
            except Exception:
                pass
            wb.save(out)
            fname = {"effects": "نموذج_مؤثرات.xlsx", "leaves": "نموذج_إجازات.xlsx", "employees": "نموذج_تسكين_الموظفين.xlsx"}[kind]
        else:
            return redirect(url_for("page", key="items"))
        return send_file(out, as_attachment=True, download_name=fname)
    except Exception:
        return redirect(url_for("page", key="items"))


_ACTION_COLS = {"طباعة", "واتساب", "إجراءات", "خطاب", "#", "طباعه"}


@app.route("/template/blank/<key>.xlsx")
def blank_template(key):
    u = _user()
    if not u:
        return redirect(url_for("login"))
    fn = PAGES.get(key)
    cols, heading = [], key
    if fn:
        try:
            data = fn(request.args)
            heading = data.get("heading") or key
            # الأفضل: أعمدة فورم الإضافة (دي اللي الاستيراد بيقراها)
            form = data.get("form") or {}
            fields = form.get("fields") if isinstance(form, dict) else None
            if fields:
                cols = [f.get("label") or f.get("name") for f in fields]
            else:
                cols = [str(h) for h in (data.get("headers") or []) if str(h) not in _ACTION_COLS]
        except Exception:
            cols = []
    if not cols:
        cols = ["العمود 1", "العمود 2", "العمود 3"]
    import openpyxl, io
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = openpyxl.Workbook(); ws = wb.active
    ws.title = (str(heading)[:28] or "نموذج")
    ws.sheet_view.rightToLeft = True
    ws.append(cols)
    hdr_fill = PatternFill("solid", fgColor="7A1026")
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = hdr_fill
        c.alignment = Alignment(horizontal="center", vertical="center")
        ws.column_dimensions[c.column_letter].width = max(len(str(c.value)) + 4, 14)
    ws.freeze_panes = "A2"
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    fname = "نموذج_فاضي_" + (str(heading)[:30] or key).replace("/", "-") + ".xlsx"
    return send_file(buf, as_attachment=True, download_name=fname,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/export/<key>.xlsx")
def export_page(key):
    u = _user()
    if not u:
        return redirect(url_for("login"))
    fn = PAGES.get(key)
    if not fn:
        return redirect(url_for("page", key=key))
    try:
        data = fn(request.args)
    except Exception:
        return redirect(url_for("page", key=key, saved="err", msg="تعذّر تجهيز التصدير."))
    headers = data.get("headers") or []
    rows = data.get("rows") or []
    heading = data.get("heading") or key
    import openpyxl, io
    wb = openpyxl.Workbook(); ws = wb.active
    ws.title = (str(heading)[:28] or "تصدير")
    ws.sheet_view.rightToLeft = True
    ws.append([str(h) for h in headers])
    for r in rows:
        cells = r.get("cells", []) if isinstance(r, dict) else r
        vals = []
        for c in cells:
            if isinstance(c, dict):
                vals.append(c.get("text", "") if c.get("text") is not None else "")
            else:
                vals.append("" if c is None else c)
        ws.append([str(v) for v in vals])
    for col in ws.columns:
        w = max((len(str(c.value)) if c.value else 0) for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(max(w + 2, 10), 50)
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    fname = (str(heading)[:40] or key).replace("/", "-") + ".xlsx"
    return send_file(buf, as_attachment=True, download_name=fname,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/import/errors.xlsx")
def import_errors_xlsx():
    if not _user():
        return redirect(url_for("login"))
    errs = session.get("import_errors") or []
    import openpyxl, io
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "أخطاء الاستيراد"
    ws.sheet_view.rightToLeft = True
    ws.append(["#", "سبب الخطأ / التحذير"])
    for i, e in enumerate(errs, 1):
        ws.append([i, str(e)])
    ws.column_dimensions["B"].width = 90
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    return send_file(buf, as_attachment=True, download_name="أخطاء_الاستيراد.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/import/<kind>", methods=["POST"])
def do_import(kind):
    u = _user()
    if not u:
        return redirect(url_for("login"))
    back = {"invoices_local": "invoices_local", "invoices_export": "export_invoice", "items": "items",
            "customers": "customers_local", "prices": "price_edit", "gs1": "items_gs1",
            "employees": "hr_directory", "effects": "hr_effects", "leaves": "hr_leave_balances",
            "suppliers": "sup_register"}.get(kind, "items")
    from sales import import_guard as ig
    # ١) صلاحية + باسورد الاستيراد متعمل + مش مقفول
    ok, why = ig.can_import(u)
    if not ok:
        return redirect(url_for("page", key=back, saved="err", msg=why.replace("\n", " ")))
    # ٢) تحقق من باسورد المستخدم + باسورد الاستيراد
    ok, why = ig.verify(u, request.form.get("user_pw", ""), request.form.get("import_pw", ""), back)
    if not ok:
        return redirect(url_for("page", key=back, saved="err", msg=why))
    f = request.files.get("file")
    if not f or not f.filename:
        return redirect(url_for("page", key=back, saved="err", msg="اختر ملف Excel الأول."))
    ext = os.path.splitext(f.filename)[1] or ".xlsx"
    tmp = _tempfile.NamedTemporaryFile(delete=False, suffix=ext)
    f.save(tmp.name); tmp.close()
    uname = getattr(u, "full_name", "") or getattr(u, "username", "")
    try:
        use_path = _normalize_upload(tmp.name, ext)  # يقبل CSV/TSV (UTF-8 أو Windows) ويحوّله
        n, errs = _do_import(kind, use_path, uname)
        if errs and not n:
            ig.log(u.username, back, file_name=f.filename, result="فشل", note=str(errs[0])[:200])
            session["import_errors"] = [str(e) for e in errs]
            session["import_errors_page"] = back
            return redirect(url_for("page", key=back, saved="err", msg=f"فشل الاستيراد: {str(errs[0])[:90]}"))
        ig.log(u.username, back, file_name=f.filename, added=n, result="تم",
               note=(f"{len(errs)} تحذير" if errs else ""))
        if errs:
            session["import_errors"] = [str(e) for e in errs]
            session["import_errors_page"] = back
        else:
            session.pop("import_errors", None)
        msg = f"تم استيراد {n} سجل" + (f" (مع {len(errs)} تحذير)" if errs else "")
        return redirect(url_for("page", key=back, saved="imported", msg=msg))
    except Exception as e:
        ig.log(u.username, back, file_name=f.filename, result="خطأ", note=str(e)[:200])
        return redirect(url_for("page", key=back, saved="err", msg=str(e)[:120]))
    finally:
        try:
            os.remove(tmp.name)
        except OSError:
            pass


def _delivery_id(num):
    from sales import cycle
    for r in cycle.deliveries_list(channel=None):
        if str(r.get("number")).strip() == num:
            return r["id"]
    return None


def _permit_id(num):
    from sales import cycle
    for r in cycle.permits_list(channel=None):
        if str(r.get("number")).strip() == num:
            return r["id"]
    return None


def _mk_review(list_key, pf_fn, ok_msg):
    def loader(a):
        ctx = pf_fn(a)
        ctx["saved"], ctx["note"] = _flash(a, ok_msg)
        ctx["form2"] = dict(title="⚙ مراجعة واعتماد إذن", action=url_for("review_do", list_key=list_key),
                            submit="اعتماد المراجعة", btn="",
                            fields=[dict(name="number", label="رقم إذن التسليم", required=True, w=160)])
        return ctx
    return loader


@app.route("/review/<list_key>", methods=["POST"])
def review_do(list_key):
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import cycle
    did = _delivery_id((request.form.get("number") or "").strip())
    if not did:
        return redirect(url_for("page", key=list_key, saved="err", msg="لم يتم العثور على الإذن."))
    try:
        cycle.review_approve([did], user_name=_uname(u))
    except Exception as e:
        return redirect(url_for("page", key=list_key, saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key=list_key, saved="ok"))


def p_export_invoice(a):
    ctx = PF.export_invoice(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم إصدار فاتورة التصدير وحفظها.")
    ctx["form2"] = dict(title="⚙ إصدار فاتورة تصدير", action=url_for("export_issue"), submit="إصدار الفاتورة", btn="",
                        fields=[dict(name="number", label="رقم إذن التسليم", required=True, w=160)])
    ctx["import_cfg"] = _imp("invoices_export", "استيراد فواتير تصدير Excel", template=url_for("download_template", kind="invoice_export"))
    return ctx


@app.route("/p/export_invoice/issue", methods=["POST"])
def export_issue():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import cycle
    did = _delivery_id((request.form.get("number") or "").strip())
    if not did:
        return redirect(url_for("page", key="export_invoice", saved="err", msg="لم يتم العثور على الإذن."))
    try:
        cycle.export_issue_invoices([did], user_name=_uname(u))
    except Exception as e:
        return redirect(url_for("page", key="export_invoice", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="export_invoice", saved="ok"))


@app.route("/print/covers")
def print_covers():
    if not _user():
        return redirect(url_for("login"))
    rows = hr.letters_list()
    cards = []
    for r in rows:
        cards.append(dict(to=r["to"], gov=r["gov"], gov_no=r.get("gov_no", ""), address=r["address"], phone=r["phone"],
                          qr_name=_qr_uri(r["to"]), qr_addr=_qr_uri(r["address"]),
                          qr_gov=_qr_uri(r["gov"]), qr_ph=_qr_uri(r["phone"])))
    return render_template("print_covers.html", cards=cards,
                           company=sv.get_setting("company_name_ar") or "سيراميكا فينيسيا",
                           back=url_for("page", key="hr_postal"))


def p_hr_postal(a):
    from sales.models import PostalLetter as _PL
    from sales import custom_fields as _cfm
    ctx = PF.postal_qr(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم حفظ المراسلة.")
    ctx["extra_note"] = dict(url=url_for("print_covers"), text="🖨 طباعة الأغلفة (A4) مع QR")
    _add_edit_column(ctx, "hr_postal", hr.letters_list())
    edit_id = _edit_param(a); edit_rec = None
    if edit_id and str(edit_id).isdigit():
        with db.session() as s:
            l = s.get(_PL, int(edit_id))
            if l:
                edit_rec = dict(to_name=l.to_name or "", governorate=l.governorate or "", address=l.address or "", phone=l.phone or "")
                edit_rec.update(_cfm.read(l))
    _act = url_for("letter_new", edit=edit_id) if edit_rec else url_for("letter_new")
    ctx["form"] = _prefill(dict(title="➕ تسجيل مراسلة/خطاب", action=_act, submit="حفظ المراسلة",
                       fields=[dict(name="to_name", label="إلى (الاسم)", required=True, w=200),
                               dict(name="governorate", label="المحافظة", w=140),
                               dict(name="address", label="العنوان", w=200),
                               dict(name="phone", label="التليفون", w=140)] + _cf_fields("letter")),
                       "hr_postal", edit_id, edit_rec)
    return ctx


@app.route("/p/hr_postal/new", methods=["POST"])
def letter_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    blk = _edit_block("hr_postal")
    if blk:
        return blk
    to_name = (request.form.get("to_name") or "").strip()
    if not to_name:
        return redirect(url_for("page", key="hr_postal", saved="err", msg="اكتب اسم المرسل إليه."))
    _e = request.args.get("edit")
    lid = int(_e) if _e and str(_e).isdigit() else None
    try:
        new_id = hr.save_letter(to_name, governorate=request.form.get("governorate", ""),
                       address=request.form.get("address", ""), phone=request.form.get("phone", ""), lid=lid)
        from sales.models import PostalLetter as _PL
        _apply_cf("letter", _PL, match={"id": new_id})
    except Exception as e:
        return redirect(url_for("page", key="hr_postal", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_postal", saved="ok"))


def p_hr_kiosk(a):
    ctx = PF.kiosk(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تسجيل تمرير الكارت.")
    ctx["new_url"] = url_for("kiosk_screen")
    ctx["new_label"] = "🖥 افتح شاشة المحطة للموظفين (ملء الشاشة)"
    ctx["form"] = dict(title="➕ تمرير كارت يدوي (حضور/انصراف)", action=url_for("kiosk_swipe"), submit="تسجيل",
                       fields=[dict(name="card_code", label="كود الكارت", required=True, w=160),
                               dict(name="kind", label="النوع", type="select", options=["حضور", "انصراف"])])
    return ctx


@app.route("/p/hr_kiosk/swipe", methods=["POST"])
def kiosk_swipe():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    cc = (request.form.get("card_code") or "").strip()
    if not cc:
        return redirect(url_for("page", key="hr_kiosk", saved="err", msg="اكتب كود الكارت."))
    try:
        hr.swipe_card(cc, kind=request.form.get("kind", "حضور"))
    except Exception as e:
        return redirect(url_for("page", key="hr_kiosk", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_kiosk", saved="ok"))


def p_hr_leave_sheet(a):
    ctx = PF.leave_sheet(a)
    ctx["saved"], ctx["note"] = _flash(a, "تمت مطابقة رصيد الإجازات وحفظها.")
    ctx["form"] = dict(title="➕ مطابقة رصيد موظف", action=url_for("leave_recon"), submit="مطابقة الرصيد",
                       fields=[dict(name="code", label="كود الموظف", required=True, w=120),
                               dict(name="year", label="السنة", type="number", w=110),
                               dict(name="note", label="ملاحظة", w=200)])
    ctx["print_url"] = url_for("print_table", kind="leave_sheet")
    ctx["print_label"] = "🖨 طباعة صحيفة الإجازات"
    return ctx


@app.route("/p/hr_leave_sheet/reconcile", methods=["POST"])
def leave_recon():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    eid = hr._emp_by_code((request.form.get("code") or "").strip())
    if not eid:
        return redirect(url_for("page", key="hr_leave_sheet", saved="err", msg="لم يتم العثور على الموظف."))
    try:
        yr = int(float(request.form.get("year") or dt.date.today().year))
        hr.leave_reconcile(eid, yr, note=request.form.get("note", ""), user=_uname(u))
    except Exception as e:
        return redirect(url_for("page", key="hr_leave_sheet", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_leave_sheet", saved="ok"))


PAGES["customers_local"] = p_customers_local
PAGES["customers_export"] = p_customers_export
PAGES["items"] = p_items
PAGES["price_edit"] = p_price_edit
PAGES["items_gs1"] = p_items_gs1
PAGES["hr_directory"] = p_hr_directory_full
PAGES["fin_bank"] = p_fin_bank
PAGES["issue_local"] = _mk_issue("issue_local")
PAGES["issue_cash"] = _mk_issue("issue_cash")
PAGES["settings"] = p_settings
def p_export_review(a):
    ctx = PF.export_review(a)
    ctx["saved"], ctx["note"] = _flash(a, "تمت مراجعة التصدير المالية وحفظها.")
    ctx["form2"] = dict(title="⚙ اعتماد مراجعة تصدير", action=url_for("export_review_do"), submit="اعتماد", btn="",
                        fields=[dict(name="number", label="رقم التصريح", required=True, w=150)])
    return ctx


@app.route("/p/export_review/do", methods=["POST"])
def export_review_do():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import cycle
    pid = _permit_id((request.form.get("number") or "").strip())
    if not pid:
        return redirect(url_for("page", key="export_review", saved="err", msg="لم يتم العثور على التصريح."))
    try:
        cycle.export_post_review([pid], user_name=_uname(u))
    except Exception as e:
        return redirect(url_for("page", key="export_review", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="export_review", saved="ok"))


def p_returns(a):
    inv = sv.recent_invoices(100) if hasattr(sv, "recent_invoices") else []
    hd, rr = PF.auto(inv)
    msg, note = _flash(a, "تم عمل المرتجع وحفظه.")
    return dict(heading="المرتجعات", subtitle="مرتجعات المبيعات — بترجع كامل بنود فاتورة نهائية.",
                saved=msg, note=note,
                form=dict(title="➕ عمل مرتجع (كامل من فاتورة)", action=url_for("return_new"), submit="حفظ المرتجع",
                          fields=[dict(name="number", label="رقم الفاتورة", required=True, w=160),
                                  dict(name="notes", label="ملاحظات", w=220)]),
                headers=hd or ["رقم الفاتورة"], rows=rr)


@app.route("/p/returns/new", methods=["POST"])
def return_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales.models import Invoice
    num = (request.form.get("number") or "").strip()
    with db.session() as s:
        inv = s.scalar(select(Invoice).where(Invoice.number == num))
        iid = inv.id if inv else None
    if not iid:
        return redirect(url_for("page", key="returns", saved="err", msg="لم يتم العثور على الفاتورة."))
    try:
        info = sv.returnable_lines(iid)
        qtys = {l["line_id"]: l["left"] for l in info["lines"] if l["left"] > 0}
        if not qtys:
            return redirect(url_for("page", key="returns", saved="err", msg="لا توجد كميات متاحة للمرتجع."))
        sv.create_return(iid, qtys, user_name=_uname(u), notes=request.form.get("notes", ""), status="نهائية")
    except Exception as e:
        return redirect(url_for("page", key="returns", saved="err", msg=str(e)[:120]))
    return redirect(url_for("page", key="returns", saved="ok"))


def _eta_companies():
    try:
        from sales import eta_bridge
        return list(eta_bridge.companies()) or []
    except Exception:
        return []


def p_eta(a):
    base = globals().get("_p_eta_orig")
    ctx = base(a) if base else PF.page("الفواتير الإلكترونية", "الفواتير الإلكترونية (ETA).", [])
    msgs = {"queued": "تم وضع الفاتورة في طابور الإرسال.", "dequeued": "تم شيل الفاتورة من الطابور.", "sent": "تم توقيع وإرسال الفواتير للضرائب.",
            "token_ok": None}
    ctx["saved"] = msgs.get(a.get("saved"))
    ctx["note"] = ("⚠ " + a.get("msg", "تعذّر التنفيذ.")) if a.get("saved") == "err" else \
                  (("نتيجة فحص التوكن: " + a.get("msg", "")) if a.get("saved") == "token_ok" else None)
    comps = _eta_companies()
    comp_field = (dict(name="company", label="الحساب", type="select", options=comps, required=True)
                  if comps else dict(name="company", label="اسم الحساب", required=True, w=180))
    # فورم ١: وضع فاتورة في الطابور
    ctx["form"] = dict(title="➊ وضع فاتورة في طابور الإرسال", action=url_for("eta_send"), submit="إضافة للطابور",
                       fields=[dict(name="number", label="رقم الفاتورة", required=True, w=160)])
    # فورم ٢: توقيع وإرسال بالتوكن (الباسورد يدخله المستخدم بنفسه)
    ctx["form2"] = dict(title="➋ توقيع وإرسال للضرائب (بالتوكن)", action=url_for("eta_send_signed"),
                        submit="🔏 توقيع وإرسال", btn="",
                        fields=[comp_field,
                                dict(name="env", label="البيئة", type="select", options=["تجريبي", "فعلي"], required=True),
                                dict(name="pin", label="PIN التوكن", type="password", required=True, w=150)])
    ctx["form3"] = dict(title="✕ شيل فاتورة من الانتظار", action=url_for("eta_dequeue"),
                        submit="شيل من الطابور", btn="danger",
                        fields=[dict(name="number", label="رقم الفاتورة", required=True, w=160)])
    if not comps:
        ctx["note"] = (ctx.get("note") or "") + " (ملاحظة: مفيش حسابات ETA محفوظة على السيرفر ده — هتظهر لما تشغّل على الجهاز اللي فيه إعدادات الحسابات والتوكن)."
    return ctx


@app.route("/p/eta/dequeue", methods=["POST"])
def eta_dequeue():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales.models import Invoice
    num = (request.form.get("number") or "").strip()
    try:
        with db.session() as s:
            inv = s.query(Invoice).filter_by(number=num).first()
            if not inv:
                return redirect(url_for("page", key="eta", saved="err", msg=f"الفاتورة «{num}» مش موجودة."))
            if str(inv.eta_status) not in ("في الانتظار", "", None):
                return redirect(url_for("page", key="eta", saved="err",
                                        msg=f"مش ينفع تشيلها — حالتها «{inv.eta_status}»."))
            inv.eta_status = ""; s.commit()
    except Exception as e:
        return redirect(url_for("page", key="eta", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="eta", saved="dequeued"))


@app.route("/p/eta/send_signed", methods=["POST"])
def eta_send_signed():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    company = (request.form.get("company") or "").strip()
    env = "prod" if request.form.get("env") == "فعلي" else "preprod"
    pin = request.form.get("pin") or ""
    if not (company and pin):
        return redirect(url_for("page", key="eta", saved="err", msg="اختر الحساب واكتب PIN التوكن."))
    try:
        from sales import eta_bridge, signer_agent
        s = eta_bridge.profile(company, env)
        logs = []
        n = signer_agent.send_queued(s, pin, log=lambda m: logs.append(str(m)))
        return redirect(url_for("page", key="eta", saved="sent", msg=f"اتعامل مع {n} فاتورة"))
    except Exception as e:
        return redirect(url_for("page", key="eta", saved="err", msg=str(e)[:150]))


@app.route("/p/eta/send", methods=["POST"])
def eta_send():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales.models import Invoice
    num = (request.form.get("number") or "").strip()
    with db.session() as s:
        inv = s.scalar(select(Invoice).where(Invoice.number == num))
        iid = inv.id if inv else None
    if not iid:
        return redirect(url_for("page", key="eta", saved="err", msg="لم يتم العثور على الفاتورة."))
    try:
        sv.queue_eta([iid])
    except Exception as e:
        return redirect(url_for("page", key="eta", saved="err", msg=str(e)[:120]))
    return redirect(url_for("page", key="eta", saved="queued"))


def _qr_uri(text):
    try:
        import qrcode, io, base64
        img = qrcode.make(str(text or ""))
        buf = io.BytesIO(); img.save(buf, format="PNG")
        return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()
    except Exception:
        return ""


def p_hr_sheets(a):
    rows_src = hr.roster() if hasattr(hr, "roster") else []
    rows = [_tbl([n, r.get("code", ""), r.get("name", ""), r.get("factory", ""), r.get("dept", ""),
                  r.get("shift", ""), {"text": "🖨 بطاقة", "href": url_for("print_badge", code=r.get("code", ""))}])
            for n, r in enumerate(rows_src, 1)]
    return dict(heading="كشوف وبطاقات", subtitle="كشف الحضور اليومي للطباعة + بطاقة موظف QR.",
                new_url=url_for("print_sheet"), new_label="🖨 طباعة كشف الحضور اليومي",
                kpis=[(len(rows_src), "عدد الموظفين", "#0E7490")],
                headers=["#", "الكود", "الاسم", "المصنع", "القسم", "الوردية", "بطاقة"], rows=rows)


@app.route("/print/sheet")
def print_sheet():
    if not _user():
        return redirect(url_for("login"))
    rows = hr.roster() if hasattr(hr, "roster") else []
    return render_template("print_sheet.html", rows=rows, today=str(dt.date.today()),
                           company=sv.get_setting("company_name_ar") or "سيراميكا فينيسيا",
                           back=url_for("page", key="hr_sheets"))


@app.route("/print/badge/<code>")
def print_badge(code):
    if not _user():
        return redirect(url_for("login"))
    from sales.models import Employee
    with db.session() as s:
        e = s.scalar(select(Employee).where(Employee.code == code))
        emp = dict(code=e.code, name=e.name, factory=e.factory or "", job=e.job or "",
                   card_code=getattr(e, "card_code", "") or "", dept=getattr(e, "form_emp", "") or "") if e else None
    if not emp:
        return redirect(url_for("page", key="hr_sheets"))
    qr = _qr_uri(emp["card_code"] or emp["code"])
    return render_template("print_badge.html", e=emp, qr=qr,
                           company=sv.get_setting("company_name_ar") or "سيراميكا فينيسيا",
                           back=url_for("page", key="hr_sheets"))


@app.route("/kiosk")
def kiosk_screen():
    if not _user():
        return redirect(url_for("login"))
    return render_template("kiosk.html", company=sv.get_setting("company_name_ar") or "سيراميكا فينيسيا",
                           back=url_for("page", key="hr_kiosk"))


@app.route("/kiosk/swipe", methods=["POST"])
def kiosk_swipe_api():
    if not _user():
        return {"ok": False, "msg": "انتهت الجلسة"}, 401
    cc = (request.form.get("card_code") or "").strip()
    kind = request.form.get("kind", "حضور")
    if not cc:
        return {"ok": False, "msg": "مفيش كود كارت"}
    try:
        emp = hr.swipe_card(cc, station="محطة البوابة", kind=kind)
        if not emp:
            return {"ok": False, "msg": "الكارت ده مش مربوط بأي موظف", "card": cc}
        counts = hr.cycle_counts(emp["id"]) if hasattr(hr, "cycle_counts") else {}
        return {"ok": True, "name": emp.get("name", ""), "code": emp.get("code", ""),
                "dept": emp.get("dept", ""), "factory": emp.get("factory", ""), "shift": emp.get("shift", ""),
                "kind": kind,
                "present": counts.get("present", 0), "absent": counts.get("absent", 0),
                "late_days": counts.get("late_days", 0), "late_minutes": counts.get("late_minutes", 0)}
    except Exception as e:
        return {"ok": False, "msg": str(e)[:120]}


def p_hr_checkout(a):
    ctx = PF.checkout(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تسجيل الانصراف وحفظه.")
    ctx["form"] = dict(title="➕ تسجيل انصراف", action=url_for("hr_checkout_do"), submit="تسجيل الانصراف",
                       fields=[dict(name="code", label="كود الموظف", required=True, w=120),
                               dict(name="out_time", label="وقت الانصراف (HH:MM)", required=True, w=150)])
    ctx["form2"] = dict(title="⚡ انصراف جماعي (لكل الحاضرين النهاردة)", action=url_for("hr_checkout_bulk"),
                        submit="تعيين الخروج للكل", btn="green",
                        fields=[dict(name="out_time", label="وقت الانصراف (HH:MM)", required=True, w=150),
                                dict(name="only_empty", label="اللي لسه ماسجّلش خروج بس", type="select", options=["نعم", "لا"])])
    return ctx


@app.route("/p/hr_checkout/bulk", methods=["POST"])
def hr_checkout_bulk():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    import datetime as _dt
    from sales.models import EmployeeEffect
    out_time = (request.form.get("out_time") or "").strip()
    only_empty = request.form.get("only_empty", "نعم") == "نعم"
    today = _dt.date.today()
    n = 0
    try:
        with db.session() as s:
            q = s.query(EmployeeEffect).filter(EmployeeEffect.date == today,
                                               EmployeeEffect.log_in.isnot(None))
            for l in q.all():
                if only_empty and l.out_time:
                    continue
                l.out_time = out_time; n += 1
            s.commit()
    except Exception as e:
        return redirect(url_for("page", key="hr_checkout", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_checkout", saved="ok", msg=f"اتسجّل الخروج لـ {n} موظف."))


@app.route("/p/hr_checkout/do", methods=["POST"])
def hr_checkout_do():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales.models import EmployeeEffect
    eid = hr._emp_by_code((request.form.get("code") or "").strip())
    if not eid:
        return redirect(url_for("page", key="hr_checkout", saved="err", msg="لم يتم العثور على الموظف."))
    try:
        with db.session() as s:
            eff = s.scalar(select(EmployeeEffect).where(EmployeeEffect.employee_id == eid,
                           EmployeeEffect.date == dt.date.today()).order_by(EmployeeEffect.id.desc()))
            effid = eff.id if eff else None
        if not effid:
            return redirect(url_for("page", key="hr_checkout", saved="err", msg="لا يوجد حضور مسجّل اليوم لهذا الموظف."))
        hr.set_checkout(effid, (request.form.get("out_time") or "").strip())
    except Exception as e:
        return redirect(url_for("page", key="hr_checkout", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_checkout", saved="ok"))


_p_eta_orig = PAGES.get("eta")
PAGES["review_local"] = _mk_review("review_local", PF.review_deliveries, "تمت مراجعة واعتماد الإذن.")
PAGES["review_cash"] = _mk_review("review_cash", PF.review_cash, "تمت مراجعة واعتماد النقدي.")
PAGES["export_invoice"] = p_export_invoice
PAGES["export_review"] = p_export_review
PAGES["hr_postal"] = p_hr_postal
PAGES["hr_kiosk"] = p_hr_kiosk
PAGES["hr_leave_sheet"] = p_hr_leave_sheet
PAGES["returns"] = p_returns
PAGES["hr_checkout"] = p_hr_checkout
PAGES["hr_sheets"] = p_hr_sheets
PAGES["eta"] = p_eta
for _lk, _kd in _PURCH_KIND.items():
    PAGES[_lk] = _mk_purch_page(_lk, _kd)


# ===== حركات الشؤون الإدارية التفاعلية =====
def _uname(u):
    return getattr(u, "full_name", "") or getattr(u, "username", "")


def p_hr_exits(a):
    from sales.models import EmployeeExit as _EEx
    from sales import custom_fields as _cfm
    ctx = PF.exits(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم حفظ إذن الخروج والعودة.")
    _add_edit_column(ctx, "hr_exits", hr.exits_list())
    edit_id = _edit_param(a); edit_rec = None
    if edit_id and str(edit_id).isdigit():
        with db.session() as s:
            x = s.get(_EEx, int(edit_id))
            if x:
                edit_rec = dict(code=_emp_code_of(x.employee_id), kind=x.kind or "", out_time=x.out_time or "",
                                back_time=x.back_time or "", reason=x.reason or "")
                edit_rec.update(_cfm.read(x))
    _act = url_for("hr_exit_new", edit=edit_id) if edit_rec else url_for("hr_exit_new")
    ctx["form"] = _prefill(dict(title="➕ إذن خروج وعودة", action=_act, submit="حفظ الإذن",
                       fields=[dict(name="code", label="كود الموظف", required=True, w=120),
                               dict(name="kind", label="النوع", type="select", options=["مهمة عمل", "إذن شخصي", "خروج مبكر"]),
                               dict(name="out_time", label="وقت الخروج", w=110), dict(name="back_time", label="وقت العودة", w=110),
                               dict(name="reason", label="السبب", required=True, w=200)] + _cf_fields("exit")),
                       "hr_exits", edit_id, edit_rec)
    return ctx


@app.route("/p/hr_exits/new", methods=["POST"])
def hr_exit_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    blk = _edit_block("hr_exits")
    if blk:
        return blk
    eid = hr._emp_by_code((request.form.get("code") or "").strip())
    if not eid:
        return redirect(url_for("page", key="hr_exits", saved="err", msg="لم يتم العثور على الموظف."))
    _e = request.args.get("edit")
    xid = int(_e) if _e and str(_e).isdigit() else None
    try:
        hr.save_exit(eid, request.form.get("reason") or "", out_time=request.form.get("out_time", ""),
                     back_time=request.form.get("back_time", ""), kind=request.form.get("kind", "مهمة عمل"), user=_uname(u), xid=xid)
        from sales.models import EmployeeExit as _EEx
        _apply_cf("exit", _EEx, match=({"id": xid} if xid else {"employee_id": eid}))
    except Exception as e:
        return redirect(url_for("page", key="hr_exits", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_exits", saved="ok"))


def p_hr_certificates(a):
    from sales.models import Certificate as _Crt
    from sales import custom_fields as _cfm
    can_ed = _may_edit()
    cs = hr.certificates_list() if hasattr(hr, "certificates_list") else []
    _defs, _cv = _cf_bulk("certificate", _Crt, [r.get("id") for r in cs])
    rows = [_tbl([n, r.get("emp_code", r.get("code", "")), r.get("emp_name", r.get("name", "")),
                  r.get("kind", ""), r.get("to_whom", ""), str(r.get("date", "")),
                  {"text": "🖨 طباعة", "href": url_for("print_certificate", cid=r["id"])},
                  {"text": "⤓ Word", "href": url_for("certificate_docx", cid=r["id"])}] + _cv.get(r.get("id"), [""] * len(_defs))
                 + ([_edit_cell("hr_certificates", r["id"])] if can_ed else []))
            for n, r in enumerate(cs, 1)]
    msg, note = _flash(a, "تم حفظ الشهادة.")
    edit_id = _edit_param(a); edit_rec = None
    if edit_id and str(edit_id).isdigit():
        with db.session() as s:
            crt = s.get(_Crt, int(edit_id))
            if crt:
                edit_rec = dict(code=crt.emp_code or "", kind=crt.kind or "", to_whom=crt.to_whom or "")
                edit_rec.update(_cfm.read(crt))
    _act = url_for("hr_cert_new", edit=edit_id) if edit_rec else url_for("hr_cert_new")
    return dict(heading="الشهادات والمستخرجات", subtitle="الشهادات الصادرة للموظفين.", saved=msg, note=note,
                form=_prefill(dict(title="➕ إصدار شهادة", action=_act, submit="إصدار الشهادة",
                          fields=[dict(name="code", label="كود الموظف", required=True, w=120),
                                  dict(name="kind", label="نوع الشهادة", type="select", options=hr.CERT_KINDS, required=True),
                                  dict(name="to_whom", label="إلى جهة", w=200)] + _cf_fields("certificate")),
                          "hr_certificates", edit_id, edit_rec),
                headers=["#", "كود", "اسم الموظف", "نوع الشهادة", "إلى جهة", "التاريخ", "طباعة", "Word"] + _defs + (["تعديل"] if can_ed else []), rows=rows)


@app.route("/p/hr_certificates/new", methods=["POST"])
def hr_cert_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    blk = _edit_block("hr_certificates")
    if blk:
        return blk
    eid = hr._emp_by_code((request.form.get("code") or "").strip())
    if not eid:
        return redirect(url_for("page", key="hr_certificates", saved="err", msg="لم يتم العثور على الموظف."))
    _e = request.args.get("edit")
    cert_id = int(_e) if _e and str(_e).isdigit() else None
    try:
        new_id = hr.save_certificate(eid, request.form.get("kind") or hr.CERT_KINDS[0],
                            to_whom=request.form.get("to_whom", ""), user=_uname(u), cert_id=cert_id)
        from sales.models import Certificate as _Crt
        _apply_cf("certificate", _Crt, match={"id": new_id})
    except Exception as e:
        return redirect(url_for("page", key="hr_certificates", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_certificates", saved="ok"))


def p_hr_clinic(a):
    from sales.models import ClinicVisit as _CV
    from sales import custom_fields as _cfm
    ctx = PF.clinic(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم حفظ زيارة العيادة.")
    _add_edit_column(ctx, "hr_clinic", hr.clinic_list())
    edit_id = _edit_param(a); edit_rec = None
    if edit_id and str(edit_id).isdigit():
        with db.session() as s:
            v = s.get(_CV, int(edit_id))
            if v:
                edit_rec = dict(code=_emp_code_of(v.employee_id), complaint=v.complaint or "", diagnosis=v.diagnosis or "", rest_days=v.rest_days or 0)
                edit_rec.update(_cfm.read(v))
    _act = url_for("hr_clinic_new", edit=edit_id) if edit_rec else url_for("hr_clinic_new")
    ctx["form"] = _prefill(dict(title="➕ تسجيل زيارة عيادة", action=_act, submit="حفظ الزيارة",
                       fields=[dict(name="code", label="كود الموظف", required=True, w=120),
                               dict(name="complaint", label="الشكوى", required=True, w=200),
                               dict(name="diagnosis", label="التشخيص", w=180),
                               dict(name="rest_days", label="أيام الراحة", type="number", w=110)] + _cf_fields("clinic")),
                       "hr_clinic", edit_id, edit_rec)
    return ctx


@app.route("/p/hr_clinic/new", methods=["POST"])
def hr_clinic_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    blk = _edit_block("hr_clinic")
    if blk:
        return blk
    eid = hr._emp_by_code((request.form.get("code") or "").strip())
    if not eid:
        return redirect(url_for("page", key="hr_clinic", saved="err", msg="لم يتم العثور على الموظف."))
    _e = request.args.get("edit")
    vid = int(_e) if _e and str(_e).isdigit() else None
    try:
        hr.save_clinic(eid, request.form.get("complaint") or "", diagnosis=request.form.get("diagnosis", ""),
                       rest_days=int(float(request.form.get("rest_days") or 0)), user=_uname(u), vid=vid)
        from sales.models import ClinicVisit as _CV
        _apply_cf("clinic", _CV, match=({"id": vid} if vid else {"employee_id": eid}))
    except Exception as e:
        return redirect(url_for("page", key="hr_clinic", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_clinic", saved="ok"))


def _emp_code_of(emp_id):
    from sales.models import Employee as _E
    with db.session() as s:
        e = s.get(_E, emp_id)
        return e.code if e else ""


def p_hr_it_custody(a):
    from sales.models import ITCustody as _ITC
    from sales import custom_fields as _cfm
    ctx = PF.it_custody(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم حفظ العهدة.")
    _add_edit_column(ctx, "hr_it_custody", hr.it_custody_list())
    edit_id = _edit_param(a); edit_rec = None
    if edit_id and str(edit_id).isdigit():
        with db.session() as s:
            cst = s.get(_ITC, int(edit_id))
            if cst:
                edit_rec = dict(code=_emp_code_of(cst.employee_id), item=cst.item or "", serial=cst.serial or "", qty=cst.qty or 1)
                edit_rec.update(_cfm.read(cst))
    _act = url_for("hr_custody_new", edit=edit_id) if edit_rec else url_for("hr_custody_new")
    ctx["form"] = _prefill(dict(title="➕ تسجيل عهدة", action=_act, submit="حفظ العهدة",
                       fields=[dict(name="code", label="كود الموظف", required=True, w=120),
                               dict(name="item", label="الصنف/الجهاز", required=True, w=200),
                               dict(name="serial", label="الرقم المسلسل", w=150),
                               dict(name="qty", label="الكمية", type="number", w=100)] + _cf_fields("custody")),
                       "hr_it_custody", edit_id, edit_rec)
    return ctx


@app.route("/p/hr_it_custody/new", methods=["POST"])
def hr_custody_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    blk = _edit_block("hr_it_custody")
    if blk:
        return blk
    eid = hr._emp_by_code((request.form.get("code") or "").strip())
    if not eid:
        return redirect(url_for("page", key="hr_it_custody", saved="err", msg="لم يتم العثور على الموظف."))
    _e = request.args.get("edit")
    cid = int(_e) if _e and str(_e).isdigit() else None
    try:
        hr.save_custody(eid, request.form.get("item") or "", serial=request.form.get("serial", ""),
                        qty=int(float(request.form.get("qty") or 1)), cid=cid)
        from sales.models import ITCustody as _ITC
        _apply_cf("custody", _ITC, match=({"id": cid} if cid else {"employee_id": eid}))
    except Exception as e:
        return redirect(url_for("page", key="hr_it_custody", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_it_custody", saved="ok"))


def p_hr_cards(a):
    ctx = PF.card_registration(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تسجيل كود الكارت وحفظه.")
    ctx["form"] = dict(title="➕ تسجيل/تغيير كود كارت", action=url_for("hr_card_new"), submit="حفظ الكود",
                       fields=[dict(name="code", label="كود الموظف", required=True, w=120),
                               dict(name="card_code", label="كود الكارت", required=True, w=160)])
    return ctx


@app.route("/p/hr_cards/new", methods=["POST"])
def hr_card_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    eid = hr._emp_by_code((request.form.get("code") or "").strip())
    if not eid:
        return redirect(url_for("page", key="hr_cards", saved="err", msg="لم يتم العثور على الموظف."))
    try:
        hr.set_card(eid, (request.form.get("card_code") or "").strip(), user=_uname(u))
    except Exception as e:
        return redirect(url_for("page", key="hr_cards", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_cards", saved="ok"))


def p_fx_rate(a):
    from sales import export_sales as xp
    u = _user()
    can_edit = bool(u) and sv.can(u, "exchange_rate")
    cur = xp.current_rate()
    mkt = xp.market_rate()
    hist = xp.rate_history()
    mon = xp.month_label(cur.get("month")) if cur.get("month") else ""
    kpis = [(f"{cur.get('rate', 0):,.2f}", (f"سعر فواتير {mon}".strip() or "سعر الفواتير"), "#059669")]
    if mkt:
        kpis.append((f"{mkt['rate']:,.2f}", "سعر السوق (للعلم بس)", "#0891B2"))
    rows = []
    for r in hist:
        ch = r.get("change")
        ch_txt = "—" if ch is None else (f"▲ {ch:+.2f}" if ch > 0 else (f"▼ {ch:+.2f}" if ch < 0 else "ثابت"))
        rows.append(_tbl([r.get("month"), f"{r.get('rate', 0):,.2f}", ch_txt, r.get("by", ""), str(r.get("at") or "")[:16]]))
    ctx = dict(heading="سعر صرف العملة (الدولار)",
               subtitle="سعر الفواتير بيتسجل يدوي مرة في الشهر — وسعر السوق من الإنترنت للعلم بس (مش بيدخل الفواتير).",
               headers=["الشهر", "السعر (ج/دولار)", "التغيّر", "سجّله", "وقت التسجيل"], rows=rows, kpis=kpis)
    saved, fmsg = _flash(a, "تم حفظ سعر الدولار.")
    ctx["saved"] = saved
    # تنبيه لو الشهر لسه مالوش سعر مسجّل (زي البرنامج)
    if not cur.get("month_ok"):
        ctx["note"] = f"⚠ شهر {mon} لسه مالوش سعر مسجّل — السعر المعروض ({cur.get('rate', 0):,.2f}) من شهر سابق. سجّل سعر الشهر."
    elif fmsg:
        ctx["note"] = fmsg
    if can_edit:
        ctx["form"] = dict(title="➕ تسجيل سعر الدولار للشهر", action=url_for("fx_set"), submit="حفظ السعر",
                           fields=[dict(name="rate", label="سعر الدولار (ج.م)", type="number", required=True, w=150),
                                   dict(name="month", label="الشهر (يسري منه) — سيبه فاضي للشهر الحالي", type="date", w=220)])
        mkt_meta = (f"آخر جلب: {str(mkt['at'])[:16]}" if mkt and mkt.get("at") else "اضغط للجلب لو فيه إنترنت")
        ctx["form2"] = dict(title=f"↻ جلب سعر السوق من الإنترنت — {mkt_meta}", action=url_for("fx_fetch_market"),
                            submit="جلب سعر السوق الآن", btn="", fields=[],
                            hint="للعلم بس — سعر الفواتير بيفضل زي ما انت كاتبه.")
    else:
        extra = "مالكش صلاحية «سعر الدولار الشهري» — بتشوف السجل بس."
        ctx["note"] = (ctx.get("note", "") + "  " + extra).strip() if ctx.get("note") else extra
    return ctx


@app.route("/p/fx_rate/set", methods=["POST"])
def fx_set():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    if not sv.can(u, "exchange_rate"):
        return redirect(url_for("page", key="fx_rate", saved="err", msg="مالكش صلاحية تسجيل سعر الدولار."))
    from sales import export_sales as xp
    import datetime as _dt
    _d = None
    _m = (request.form.get("month") or "").strip()
    if _m:
        try:
            _d = _dt.datetime.strptime(_m, "%Y-%m-%d").date().replace(day=1)
        except ValueError:
            _d = None
    try:
        xp.set_rate(float(request.form.get("rate") or 0), date=_d, user=_uname(u))
    except Exception as e:
        return redirect(url_for("page", key="fx_rate", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="fx_rate", saved="ok"))


@app.route("/p/fx_rate/fetch", methods=["POST"])
def fx_fetch_market():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    if not sv.can(u, "exchange_rate"):
        return redirect(url_for("page", key="fx_rate", saved="err", msg="مالكش صلاحية."))
    from sales import export_sales as xp
    try:
        r = xp.fetch_rate_online()
        xp.set_rate(r, None, _uname(u), xp.MARKET)
    except Exception as e:
        return redirect(url_for("page", key="fx_rate", saved="err", msg=str(e)[:140]))
    return redirect(url_for("page", key="fx_rate", saved="ok", msg=f"سعر السوق دلوقتي {r:,.2f} ج.م للدولار — للعلم بس، الفواتير زي ما هي."))


def p_fin_checks(a):
    ctx = PF.checks(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تسجيل الشيك وحفظه.")
    ctx["form"] = dict(title="➕ تسجيل شيك وارد", action=url_for("check_new"), submit="حفظ الشيك",
                       fields=[dict(name="code", label="كود العميل", required=True, w=120),
                               dict(name="cheque_no", label="رقم الشيك", required=True, w=130),
                               dict(name="amount", label="المبلغ", type="number", required=True, w=130),
                               dict(name="bank", label="البنك", w=150),
                               dict(name="due_date", label="تاريخ الاستحقاق", type="date", w=150)] + _cf_fields("payment"))
    return ctx


@app.route("/p/fin_checks/new", methods=["POST"])
def check_new():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import collections as col
    m = re.match(r"^\s*(\d+)", (request.form.get("code") or "").strip())
    cid = int(m.group(1)) if m else None
    if not cid:
        return redirect(url_for("page", key="fin_checks", saved="err", msg="اكتب كود العميل."))
    _dd = request.form.get("due_date") or ""
    try:
        due = dt.datetime.strptime(_dd, "%Y-%m-%d").date() if _dd else None
        col.add_payment(cid, float(request.form.get("amount") or 0), user_name=_uname(u),
                        method="شيك", ref=(request.form.get("cheque_no") or "").strip(),
                        bank=request.form.get("bank", ""), due_date=due)
        from sales.models import Payment as _Pay
        _apply_cf("payment", _Pay)
    except Exception as e:
        return redirect(url_for("page", key="fin_checks", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="fin_checks", saved="ok"))


def p_hr_leave_balances(a):
    ctx = PF.leave_balances(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تعديل رصيد الإجازات وحفظه.")
    ctx["form"] = dict(title="➕ تعديل رصيد إجازات", action=url_for("hr_balance_set"), submit="حفظ الرصيد",
                       fields=[dict(name="code", label="كود الموظف", required=True, w=120),
                               dict(name="annual", label="الرصيد السنوي", type="number", w=130),
                               dict(name="casual", label="الرصيد العارضة", type="number", w=130)])
    ctx["import_cfg"] = _imp("leaves", "استيراد إجازات Excel", template=url_for("download_template", kind="leaves"))
    return ctx


@app.route("/p/hr_leave_balances/set", methods=["POST"])
def hr_balance_set():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    eid = hr._emp_by_code((request.form.get("code") or "").strip())
    if not eid:
        return redirect(url_for("page", key="hr_leave_balances", saved="err", msg="لم يتم العثور على الموظف."))
    try:
        an = request.form.get("annual"); ca = request.form.get("casual")
        hr.set_balance(eid, annual=float(an) if an else None, casual=float(ca) if ca else None)
    except Exception as e:
        return redirect(url_for("page", key="hr_leave_balances", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_leave_balances", saved="ok"))


def p_hr_shifts(a):
    ctx = PF.shifts_list(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم تعيين الوردية وحفظها.")
    ctx["form"] = dict(title="➕ تعيين وردية لموظف", action=url_for("hr_shift_assign"), submit="حفظ الوردية",
                       fields=[dict(name="code", label="كود الموظف", required=True, w=120),
                               dict(name="shift", label="الوردية", type="select", options=list(hr.SHIFTS.keys()), required=True)])
    ctx["form2"] = dict(title="⚡ تعيين وردية جماعي (بالنطاق)", action=url_for("hr_shift_assign_bulk"), submit="تطبيق على النطاق", btn="green",
                        fields=[dict(name="scope", label="النطاق", type="select", options=["الكل", "مصنع", "قسم", "قسم فرعي", "كود موظف", "أكواد (قائمة)"]),
                                dict(name="value", label="القيمة (مصنع/قسم/كود — أو أكواد مفصولة بفاصلة)", w=240),
                                dict(name="shift", label="الوردية", type="select", options=list(hr.SHIFTS.keys()), required=True),
                                dict(name="d1", label="من تاريخ", type="date", required=True, w=150),
                                dict(name="d2", label="إلى تاريخ", type="date", required=True, w=150)])
    return ctx


_SCOPE_MAP = {"الكل": "all", "مصنع": "factory", "قسم": "dept", "قسم فرعي": "sub", "كود موظف": "code", "أكواد (قائمة)": "codes"}


@app.route("/p/hr_shifts/assign", methods=["POST"])
def hr_shift_assign():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    eid = hr._emp_by_code((request.form.get("code") or "").strip())
    if not eid:
        return redirect(url_for("page", key="hr_shifts", saved="err", msg="لم يتم العثور على الموظف."))
    try:
        hr.assign_shift(eid, request.form.get("shift") or list(hr.SHIFTS.keys())[0])
    except Exception as e:
        return redirect(url_for("page", key="hr_shifts", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_shifts", saved="ok"))


@app.route("/p/hr_shifts/assign_bulk", methods=["POST"])
def hr_shift_assign_bulk():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    import datetime as _dt
    scope = _SCOPE_MAP.get(request.form.get("scope", ""), "all")
    value = (request.form.get("value") or "").strip()
    try:
        d1 = _dt.datetime.strptime(request.form.get("d1"), "%Y-%m-%d").date()
        d2 = _dt.datetime.strptime(request.form.get("d2"), "%Y-%m-%d").date()
        (_rows, cnt) = hr.assign_shift_scope(scope, value, d1, d2, request.form.get("shift") or list(hr.SHIFTS.keys())[0], user=_uname(u))
    except Exception as e:
        return redirect(url_for("page", key="hr_shifts", saved="err", msg=str(e)[:100]))
    return redirect(url_for("page", key="hr_shifts", saved="ok", msg=f"اتطبّقت الوردية على {cnt} موظف."))


def p_invoices_local(a):
    ctx = PF.invoices_local(a)
    ctx["saved"], ctx["note"] = _flash(a, "تم.")
    ctx["import_cfg"] = _imp("invoices_local", "استيراد فواتير مبيعات محلي Excel", template=url_for("download_template", kind="invoice_local"),
                             hint="الفاتورة لازم يكون العميل موجود في دليل العملاء")
    return ctx


def p_custom_fields(a):
    from sales import custom_fields as cf
    msg, note = _flash(a, "تم حفظ الحقول الإضافية.")
    rows = []
    for ent, label in cf.ENTITIES.items():
        flds = cf.get_defs(ent)
        rows.append(_tbl([label, "، ".join(flds) if flds else "— مفيش —",
                          {"text": "➕ إضافة حقل", "href": url_for("cf_add_form", entity=ent)}]))
    return dict(heading="الحقول الإضافية (أعمدة تضيفها بنفسك)",
                subtitle="عرّف أعمدة/حقول زيادة تظهر في شاشات الإدخال والجداول — في البرنامج والويب.",
                saved=msg, note=note,
                caption="بعد ما تضيف حقل، هيظهر تلقائياً في شاشة الإدخال وفي الجدول للكيان ده.",
                headers=["الكيان", "الحقول الإضافية الحالية", "إجراء"], rows=rows)


@app.route("/cf/<entity>/add", methods=["GET", "POST"])
def cf_add_form(entity):
    u = _user()
    if not u:
        return redirect(url_for("login"))
    from sales import custom_fields as cf
    if entity not in cf.ENTITIES:
        return redirect(url_for("page", key="custom_fields"))
    if request.method == "POST":
        action = request.form.get("action", "add")
        if action == "add":
            lbl = (request.form.get("label") or "").strip()
            if lbl:
                cf.add_field(entity, lbl)
        else:
            cf.remove_field(entity, request.form.get("label", ""))
        return redirect(url_for("cf_add_form", entity=entity))
    cur = cf.get_defs(entity)
    rows = [_tbl([n, f, {"text": "🗑 حذف", "href": url_for("cf_remove", entity=entity, label=f)}])
            for n, f in enumerate(cur, 1)]
    return dict_page(active="custom_fields", open_group=_KEY_GROUP.get("custom_fields"),
                     heading="حقول إضافية — " + cf.ENTITIES[entity], subtitle="أضف أو احذف حقل.",
                     form=dict(title="➕ إضافة حقل جديد", action=url_for("cf_add_form", entity=entity), submit="إضافة",
                               fields=[dict(name="label", label="اسم الحقل", required=True, w=220)]),
                     headers=["#", "اسم الحقل", "حذف"], rows=rows)


@app.route("/cf/<entity>/remove")
def cf_remove(entity):
    if not _user():
        return redirect(url_for("login"))
    from sales import custom_fields as cf
    cf.remove_field(entity, request.args.get("label", ""))
    return redirect(url_for("cf_add_form", entity=entity))


def dict_page(**ctx):
    full = dict(**_common())
    full.update(ctx)
    return render_template("table.html", **full)


def _with_print(pf_fn, print_kind, label="🖨 طباعة"):
    def loader(a):
        ctx = pf_fn(a)
        ctx["print_url"] = url_for("print_table", kind=print_kind)
        ctx["print_label"] = label
        return ctx
    return loader


PAGES["custom_fields"] = p_custom_fields
PAGES["invoices_local"] = p_invoices_local
_orig_gate_att = PAGES.get("gate_attendance")
_orig_gate_disp = PAGES.get("gate_dispatch")
if _orig_gate_att:
    PAGES["gate_attendance"] = _with_print(_orig_gate_att, "gate_entry", "🖨 طباعة بيان الدخول")
if _orig_gate_disp:
    PAGES["gate_dispatch"] = _with_print(_orig_gate_disp, "dispatch", "🖨 طباعة البيان")
PAGES["cps"] = _with_print(PF.cps, "cps", "🖨 طباعة CPS")
PAGES["hr_comprehensive"] = _with_print(PF.comprehensive, "comprehensive", "🖨 طباعة التقرير الشامل")
PAGES["form41"] = _with_print(PF.form41_page, "form41", "🖨 طباعة نموذج 41")


def _price_edit_with_template(a):
    ctx = p_price_edit(a)
    ctx["import_cfg"] = _imp("prices", "استيراد أسعار Excel", template=url_for("download_template", kind="prices"))
    return ctx


PAGES["price_edit"] = _price_edit_with_template


# ======================= شاشة إعدادات الاتصال بقاعدة البيانات (SQL Server) — زي البرنامج المكتبي =======================
def _web_cfg_path():
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "web_config.txt")


def _current_conn():
    """بيرجّع بيانات الاتصال الحالي (السيرفر/اليوزر/القاعدة/الدرايفر) من غير الباسورد"""
    try:
        u = db._engine.url
        return dict(server=u.host or "", username=u.username or "", database=u.database or "",
                    driver=(u.query.get("driver") if u.query else "") or "ODBC Driver 17 for SQL Server",
                    backend=u.get_backend_name(), has_pw=bool(u.password))
    except Exception:
        return dict(server="", username="", database="", driver="ODBC Driver 17 for SQL Server", backend="—", has_pw=False)


def _build_mssql_url(server, username, password, database, driver):
    from sqlalchemy.engine import URL
    return URL.create("mssql+pyodbc", username=username or None, password=password or None,
                      host=server or None, database=database or None,
                      query={"driver": driver or "ODBC Driver 17 for SQL Server"}).render_as_string(hide_password=False)


def p_web_conn(a):
    c = _current_conn()
    msg, note = _flash(a, "تم حفظ إعدادات الاتصال.")
    connected = (c["backend"] == "mssql")
    status = ("✅ متصل بـ SQL Server" if connected else "⚠ مش متصل بـ SQL Server")
    rows = [_tbl(["نوع القاعدة", c["backend"]]), _tbl(["السيرفر", c["server"] or "—"]),
            _tbl(["المستخدم", c["username"] or "—"]), _tbl(["اسم القاعدة", c["database"] or "—"]),
            _tbl(["الدرايفر", c["driver"]])]
    ctx = dict(heading="إعدادات الاتصال بقاعدة البيانات", subtitle="اتصال نسخة الويب بـ SQL Server — زي شاشة الاتصال في البرنامج المكتبي.",
               kpis=[(status, "الحالة", "#059669" if connected else "#B45309")], saved=msg, note=note,
               headers=["الإعداد", "القيمة"], rows=rows)
    if _user() and _user().is_admin:
        ctx["form"] = dict(title="⚙ تعديل الاتصال واختباره", action=url_for("web_conn_save"), submit="اختبار وحفظ الاتصال", btn="green",
                           fields=[dict(name="server", label="السيرفر (مثال: .\\SQLEXPRESS)", value=c["server"], required=True, w=220),
                                   dict(name="username", label="المستخدم (مثال: venezia)", value=c["username"], w=160),
                                   dict(name="password", label="الباسورد (سيبه فاضي لو مش عايز تغيّره)", type="password", w=180),
                                   dict(name="database", label="اسم القاعدة (مثال: CeramicaVenezia)", value=c["database"], required=True, w=200),
                                   dict(name="driver", label="درايفر ODBC", type="select",
                                        options=["ODBC Driver 17 for SQL Server", "ODBC Driver 18 for SQL Server", "SQL Server"],
                                        value=c["driver"])],
                           hint="البرنامج هيختبر الاتصال الأول — ومش هيحفظ غير لو نجح. الرموز الخاصة في الباسورد (زي @) بتتظبط تلقائيًا.")
    return ctx


@app.route("/p/web_conn/save", methods=["POST"])
def web_conn_save():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    if not u.is_admin:
        return redirect(url_for("page", key="web_conn", saved="err", msg="الإعداد ده للمدير بس."))
    server = (request.form.get("server") or "").strip()
    username = (request.form.get("username") or "").strip()
    password = request.form.get("password") or ""
    database = (request.form.get("database") or "").strip()
    driver = (request.form.get("driver") or "ODBC Driver 17 for SQL Server").strip()
    if not server or not database:
        return redirect(url_for("page", key="web_conn", saved="err", msg="اكتب السيرفر واسم القاعدة."))
    # لو الباسورد فاضي، نستخدم الباسورد الحالي المحفوظ (من غير ما نعرضه في الشاشة)
    old_full = None
    try:
        old_full = db._engine.url.render_as_string(hide_password=False)
        if not password and db._engine.url.password:
            password = db._engine.url.password
    except Exception:
        pass
    new_url = _build_mssql_url(server, username, password, database, driver)
    # نختبر الاتصال — db.init بيرمي استثناء لو فشل (وبيصفّر الـ engine)، فنرجّع القديم
    try:
        db.init(new_url)
    except Exception as e:
        if old_full:
            try: db.init(old_full)
            except Exception: pass
        return redirect(url_for("page", key="web_conn", saved="err", msg="فشل الاتصال: " + str(e)[:160]))
    # نجح → نكتب web_config.txt جنب البرنامج
    try:
        with open(_web_cfg_path(), "w", encoding="utf-8") as f:
            f.write("# سطر الاتصال بـ SQL Server (اتكتب من شاشة إعدادات الاتصال).\n")
            f.write(new_url + "\n")
    except Exception as e:
        return redirect(url_for("page", key="web_conn", saved="err", msg="اتصل بس مقدرش يحفظ الملف: " + str(e)[:120]))
    return redirect(url_for("page", key="web_conn", saved="ok", msg="تم الاتصال والحفظ ✓"))


PAGES["web_conn"] = p_web_conn

# ======================= نقل / دمج بيانات من قاعدة محلية (SQLite) على السيرفر =======================
_last_migrate = {}


@app.route("/p/data_migrate", methods=["GET"])
def data_migrate():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    ctx = dict(_common(), active="data_migrate", open_group="الإدارة", target=db.describe(),
               result=_last_migrate.get("result"))
    ctx["saved"] = request.args.get("saved"); ctx["msg"] = request.args.get("msg")
    return render_template("data_migrate.html", **ctx)


@app.route("/p/data_migrate/run", methods=["POST"])
def data_migrate_run():
    u = _user()
    if not u:
        return redirect(url_for("login"))
    if not u.is_admin:
        return redirect(url_for("data_migrate", saved="err", msg="النقل للمدير بس."))
    import tempfile as _tf
    from sales import migrate_data as _M
    f = request.files.get("dbfile")
    if not f or not f.filename:
        return redirect(url_for("data_migrate", saved="err", msg="اختار ملف قاعدة البيانات الأول."))
    tmpdir = _tf.mkdtemp()
    path = os.path.join(tmpdir, "local_source.db")
    f.save(path)
    try:
        stats = _M.merge_into_current(path)
    except Exception as e:
        return redirect(url_for("data_migrate", saved="err", msg="فشل النقل (مفيش حاجة اتكتبت): " + str(e)[:140]))
    ins = sum(s["inserted"] for s in stats.values()); reu = sum(s["reused"] for s in stats.values())
    rows = [(k, s["inserted"], s["reused"], s["total"]) for k, s in stats.items() if s["total"]]
    _last_migrate["result"] = dict(ins=ins, reu=reu, rows=rows)
    return redirect(url_for("data_migrate", saved="ok", msg=f"تم النقل والدمج: اتضاف {ins} سطر، اتعاد {reu} متكرر."))


PAGES["hr_exits"] = p_hr_exits
PAGES["hr_certificates"] = p_hr_certificates
PAGES["hr_clinic"] = p_hr_clinic
PAGES["hr_it_custody"] = p_hr_it_custody
PAGES["hr_cards"] = p_hr_cards
PAGES["fx_rate"] = p_fx_rate
PAGES["fin_checks"] = p_fin_checks
PAGES["hr_leave_balances"] = p_hr_leave_balances
PAGES["hr_shifts"] = p_hr_shifts


if __name__ == "__main__":
    _ensure_db()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8000)), debug=False)
