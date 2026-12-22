"""يبني ملف HTML واحد مستقل (بدون سيرفر) فيه كل شاشات الويب الشغّالة — للعرض في المتصفح."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from jinja2 import Template

os.environ.setdefault("VENEZIA_DB", "sqlite:////tmp/web.db")
from web import app as webapp
from sales import db

db.init(os.environ["VENEZIA_DB"])

CSS = open(os.path.join(os.path.dirname(__file__), "static", "style.css"), encoding="utf-8").read()

SECTION = Template("""
<section class="page" id="pg-{{ key }}" style="display:none">
  <div class="hdr {{ hdr_class or '' }}"><h1>{{ heading }}</h1>{% if subtitle %}<p>{{ subtitle }}</p>{% endif %}</div>
  {% if kpis %}<div class="kpis">{% for v,l,c in kpis %}<div class="kpi" style="--c:{{c}}"><div class="v" style="color:{{c}}">{{v}}</div><div class="l">{{l}}</div></div>{% endfor %}</div>{% endif %}
  {% if note %}<div class="card" style="background:#ECFEFF;border-color:#A5F3FC;color:#0E7490;padding:10px 14px">{{ note }}</div>{% endif %}
  <div class="card">
    {% if caption %}<div class="muted" style="margin-bottom:10px">{{ caption }}</div>{% endif %}
    <div style="overflow-x:auto"><table class="tbl"><thead><tr>{% for h in headers %}<th>{{h}}</th>{% endfor %}</tr></thead><tbody>
    {% for row in rows %}<tr class="{{ row.cls or '' }}">{% for cell in row.cells %}<td>{% if cell.pill %}<span class="pill {{cell.pill}}">{{cell.text}}</span>{% else %}{{cell.text}}{% endif %}</td>{% endfor %}</tr>{% endfor %}
    {% if not rows %}<tr><td colspan="{{ headers|length }}" class="muted" style="text-align:center;padding:26px">لا توجد بيانات</td></tr>{% endif %}
    </tbody></table></div>
  </div>
</section>
""")

HOME = Template("""
<section class="page" id="pg-home">
  <div class="hdr"><h1>مرحباً، محمد حازم نوار 👋</h1><p>{{ company }} — نظام إدارة الموارد المتكامل. نسخة الويب (عرض) — نفس بيانات البرنامج.</p></div>
  <div class="kpis">{% for v,l,c in kpis %}<div class="kpi" style="--c:{{c}}"><div class="v" style="color:{{c}}">{{v}}</div><div class="l">{{l}}</div></div>{% endfor %}</div>
  <div class="card"><h2>الأقسام</h2><div class="kpis" style="margin:0">
    {% for grp,icon,color,items in nav %}<a href="#" onclick="return go('{{ items[0][0] }}')" class="kpi" style="--c:{{color}};text-decoration:none"><div class="v" style="font-size:19px">{{icon}} {{grp}}</div><div class="l">{{ items|length }} شاشة</div></a>{% endfor %}
  </div></div>
</section>
""")

PAGE = Template("""<!DOCTYPE html><html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>سيراميكا فينيسيا — عرض الويب</title>
<style>{{ css }}</style></head><body><div class="app">
<aside class="side"><div class="brand"><div class="logo">V</div><div><b>سيراميكا فينيسيا</b><span>نظام إدارة الموارد — ERP (عرض ويب)</span></div></div>
<nav class="nav"><a class="item" href="#" onclick="return go('home')" style="padding-right:14px">🏠 الرئيسية</a>
{% for grp,icon,color,items in nav %}<details class="grp"><summary>{{icon}} {{grp}}</summary><div class="items">
{% for it in items %}{% if it[0] == '::sub' %}<details class="grp sub"><summary style="font-size:13px;opacity:.9">{{ it[1] }}</summary><div class="items" style="padding-inline-start:10px">{% for k,l in it[2] %}<a class="item" id="nav-{{k}}" href="#" onclick="return go('{{k}}')">{{l}}</a>{% endfor %}</div></details>{% else %}<a class="item" id="nav-{{it[0]}}" href="#" onclick="return go('{{it[0]}}')">{{it[1]}}</a>{% endif %}{% endfor %}
</div></details>{% endfor %}</nav>
<div class="user"><div class="av">م</div><div style="flex:1"><b>محمد حازم نوار</b><br><span style="color:#e9b8c0;font-size:11px">مدير</span></div></div></aside>
<div class="main"><div class="topbar"><span class="chip">📅 <b>{{ today }}</b></span><span class="chip">🏢 {{ company }}</span>
<span style="margin-inline-start:auto" class="muted">نسخة عرض ثابتة — للنسخة الحية شغّل السيرفر على جهازك</span></div>
<div class="content">{{ home }}{% for s in sections %}{{ s }}{% endfor %}</div></div></div>
<script>
function go(k){document.querySelectorAll('.page').forEach(function(p){p.style.display='none'});
var el=document.getElementById('pg-'+k); if(el){el.style.display='block'}
document.querySelectorAll('.nav a.item').forEach(function(a){a.classList.remove('active')});
var n=document.getElementById('nav-'+k); if(n){n.classList.add('active'); var d=n.closest('details'); if(d)d.open=true}
window.scrollTo(0,0); return false}
go('home');
</script></body></html>""")


def build():
    with webapp.app.test_request_context():
        common = {"nav": webapp.NAV, "company": webapp.sv.get_setting("company_name_ar") or "سيراميكا فينيسيا",
                  "today": __import__("datetime").date.today().isoformat()}
        # الرئيسية
        n_emp = db_count()
        home_ctx = dict(company=common["company"], nav=webapp.NAV,
                        kpis=[(f"{n_emp:,}", "إجمالي العاملين", "#0E7490"), ("عرض", "نسخة ويب", "#166534"),
                              (common["today"], "تاريخ اليوم", "#7C3AED")])
        home_html = HOME.render(**home_ctx)
        sections = []
        from types import SimpleNamespace
        empty = SimpleNamespace(get=lambda *a, **k: (a[1] if len(a) > 1 else ""))
        for key, fn in webapp.PAGES.items():
            try:
                ctx = fn(_Args())
                ctx["key"] = key
                sections.append(SECTION.render(**ctx))
            except Exception as e:
                sections.append(f'<section class="page" id="pg-{key}" style="display:none"><div class="card">تعذّر عرض الشاشة: {e}</div></section>')
        html = PAGE.render(css=CSS, nav=webapp.NAV, company=common["company"], today=common["today"],
                           home=home_html, sections=sections)
    out = "/tmp/venezia_web_demo.html"
    open(out, "w", encoding="utf-8").write(html)
    print("built", out, len(html), "bytes")


class _Args:
    def get(self, k, default=""):
        return default


def db_count():
    from sqlalchemy import select, func
    from sales.models import Employee
    with db.session() as s:
        return s.scalar(select(func.count(Employee.id)).where(Employee.status == "active")) or 0


if __name__ == "__main__":
    build()
