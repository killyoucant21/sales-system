import os, json, tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from .settings import Settings, companies, profile_of, SUF_REAL, SUF_TEST
from .builder import load_invoices
from . import builder
from .engine import send, refresh, write_back, download_pdfs, _prep
from .api import EtaApi
from .token import signer_for, check_token
from .pin import ask_pin
from . import gs1, cfgio, certs, images, auth, users_ui, greeting, exporter, notes, received
from .tables import ensure_xlsx, SUPPORTED

# ألوان مختلفة عن البرنامج القديم: تركواز غامق + بنفسجي للتجريبي + أخضر غامق للفعلي
NAVY, NAVY2, BLUE, ORANGE, GREEN, AMBER, BG, LINE = "#1e1b4b", "#312e81", "#4f46e5", "#d97706", "#059669", "#b45309", "#f5f6fb", "#d9dcee"   # باليت محايدة لكل الشركات
CHAR, ROSE, ROSE_TXT, STAT_BG, ACCENT = "#334155", "#e8eafc", "#312e81", "#e6e8f7", "#a5b4fc"
RED_DARK, RED_SOFT = "#b91c1c", "#fca5a5"
CREDIT_AR, CREDIT_EN = "تطوير: محمد حازم نوار", "Developed by Mohamed Hazem Nawar"
FONT = ("Segoe UI", 10)
COLS = ("send", "n", "kind", "inv", "date", "cust", "total", "st_t", "uu_t", "st_r", "uu_r", "note")
HEADS = ("إرسال؟", "م", "النوع", "رقم الفاتورة", "التاريخ", "اسم العميل", "الإجمالي الشامل", "حالة التجريبي", "UUID تجريبي", "حالة الفعلي", "UUID فعلي", "ملاحظات")
WIDTHS = (60, 36, 100, 110, 90, 230, 120, 110, 150, 110, 150, 320)


def enable_clipboard(root):
    """نسخ/لصق شغّال في كل الخانات حتى لو الكيبورد عربي (Ctrl+C/V/X/A) + قايمة كليك يمين"""
    codes = {67: "<<Copy>>", 86: "<<Paste>>", 88: "<<Cut>>"}

    def on_ctrl(e):
        w = e.widget
        if e.keycode in codes: w.event_generate(codes[e.keycode]); return "break"
        if e.keycode == 65:
            try: w.selection_range(0, "end"); w.icursor("end")
            except Exception: pass
            return "break"
    for cls in ("TEntry", "Entry"): root.bind_class(cls, "<Control-KeyPress>", on_ctrl)

    def menu(e):
        w = e.widget; m = tk.Menu(w, tearoff=0)
        for t, ev in (("قص", "<<Cut>>"), ("نسخ", "<<Copy>>"), ("لصق", "<<Paste>>")): m.add_command(label=t, command=lambda ev=ev: w.event_generate(ev))
        w.focus_set(); m.tk_popup(e.x_root, e.y_root)
    root.bind_class("TEntry", "<Button-3>", menu)


def btn(parent, text, cmd, bg="#ffffff", fg="#111827", bold=False, **kw):
    b = tk.Button(parent, text=text, command=cmd, bg=bg, fg=fg, relief="flat", bd=0, padx=12, pady=7, cursor="hand2",
                  activebackground=bg, font=(FONT[0], FONT[1], "bold" if bold else "normal"), highlightthickness=1, highlightbackground=LINE, **kw)
    return b


def _asset(name):
    import sys
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "assets", name)


def _load_img(name):
    try: return tk.PhotoImage(file=_asset(name))
    except Exception: return None


class App(tk.Tk):
    def __init__(self):
        super().__init__(); self.withdraw(); enable_clipboard(self)
        self._first_run_import()
        lg = users_ui.login(self)
        if not lg: self.destroy(); raise SystemExit
        self.user_name, self.user = lg; users_ui.set_icon(self); users_ui.welcome(self, self.user_name); self.deiconify(); self.geometry("1320x820"); self.configure(bg=BG)
        self.title("منظومة إرسال الفواتير الإلكترونية الموحدة — " + CREDIT_AR + " | " + CREDIT_EN)
        self.company = tk.StringVar(); self.xlsx = tk.StringVar(); self.inv = {"preprod": [], "prod": []}; self.pins = {}
        self.checked = set(); self.s_t = self.s_r = None; self._wins = []
        self._built = False; self._build(); self._built = True; self._apply_perms(); self.after(800, lambda: certs.check_and_install(self.log)); self._select_company(Settings.load().name.replace(SUF_REAL, "").replace(SUF_TEST, ""))

    def _first_run_import(self):
        """أول تشغيل على جهاز جديد (مفيش مستخدمين لسه) ولو فيه ملف إعدادات متضمّن جوه البرنامج (assets/initial.etacfg): بيطلب باسورد الملف مرة واحدة ويستورد كل حاجة (الشركات والأسرار والمستخدمين)."""
        try:
            if auth.load() is not None: return
        except ValueError: return
        p = _asset("initial.etacfg")
        if not os.path.exists(p): return
        for _ in range(3):
            pw = simpledialog.askstring("إعدادات جاهزة", "البرنامج ده جاي بإعدادات جاهزة.\nاكتب كلمة سر الإعدادات (مرة واحدة بس على الجهاز ده).\nلو لغيت هتبدأ من الصفر وتعمل حساب أدمن جديد:", show="*")
            if not pw: return
            try: n = cfgio.import_settings(p, pw); messagebox.showinfo("تم", f"اتستوردت إعدادات {n} حساب. ادخل دلوقتي بمستخدم الأدمن بتاعك."); return
            except Exception as e: messagebox.showerror("خطأ", f"كلمة السر غلط أو الملف تالف.\n{e}")

    # ---------- الشكل ----------
    def _build(self):
        hd = tk.Frame(self, bg=NAVY); hd.pack(fill="x")
        self._img = {}
        self.lbl_logo = tk.Label(hd, bg=NAVY, bd=0); self.lbl_logo.pack(side="right", padx=(6, 14), pady=6)   # لوجو الشركة (فينيسيا فقط)
        self.lbl_me = tk.Label(hd, bg=NAVY, bd=0); self.lbl_me.pack(side="left", padx=(14, 6), pady=6); self._show_me()
        gf = tk.Frame(hd, bg=NAVY2, highlightthickness=1, highlightbackground="#6366f1"); gf.pack(side="left", padx=(4, 10), pady=24)   # شريط العبارة جنب الصورة
        self.lbl_greet = tk.Label(gf, text=greeting.LINE1 + "\n" + greeting.line2(), bg=NAVY2, fg="#fde68a", font=(FONT[0], 12, "bold"), justify="center", wraplength=300, padx=14, pady=10); self.lbl_greet.pack()
        if auth.is_admin(self.user):      # الشريط نفسه يتضغط عليه للتعديل (للأدمن)
            hint = tk.Label(gf, text="✎ اضغط هنا لتعديل العبارة", bg=NAVY2, fg="#a5b4fc", font=(FONT[0], 8)); hint.pack(pady=(0, 6))
            for w in (gf, self.lbl_greet, hint): w.bind("<Button-1>", lambda e: self.edit_greeting()); w.config(cursor="hand2")
        mid = tk.Frame(hd, bg=NAVY); mid.pack(side="left", fill="x", expand=True)
        self.lbl_title = tk.Label(mid, text="", bg=NAVY, fg="white", font=(FONT[0], 15, "bold"), anchor="e"); self.lbl_title.pack(fill="x", padx=10, pady=(12, 0))
        tk.Label(mid, text="نظام موحد للتوقيع الإلكتروني (USB Token) والإرسال المباشر والاستعلام وتحميل الـ PDF (تجريبي وفعلي)", bg=NAVY, fg="#c7cdf5",
                 font=(FONT[0], 9), anchor="e").pack(fill="x", padx=10, pady=(2, 0))
        tk.Label(mid, text=CREDIT_AR + "   |   " + CREDIT_EN, bg=NAVY, fg=ACCENT, font=(FONT[0], 9, "bold"), anchor="e").pack(fill="x", padx=10, pady=(0, 4))
        tk.Frame(mid, bg=NAVY, height=8).pack()

        cb = tk.Frame(self, bg=ROSE, highlightthickness=1, highlightbackground=LINE); cb.pack(fill="x")
        tk.Label(cb, text="الشركة اللي هتبعت منها:", bg=ROSE, fg=ROSE_TXT, font=(FONT[0], 12, "bold")).pack(side="right", padx=(6, 14), pady=8)
        self.cmb = ttk.Combobox(cb, textvariable=self.company, state="readonly", width=34, justify="right", font=(FONT[0], 12, "bold")); self.cmb.pack(side="right", padx=6, pady=8)
        self.cmb.bind("<<ComboboxSelected>>", lambda e: self._select_company(self.company.get()))
        if auth.can(self.user, "newco"): btn(cb, "＋ شركة جديدة", self.new_company, "white", ROSE_TXT).pack(side="right", padx=6)
        # ---- اختيار البيئة: تجريبي / فعلي (المستخدم العادي فعلي بس) ----
        self.env = tk.StringVar(value="prod" if auth.can(self.user, "live") else "preprod")
        ef = tk.Frame(cb, bg=ROSE); ef.pack(side="left", padx=14, pady=6)
        self.env_btns = {}
        for env, txt in (("prod", "🚀 الفعلي"), ("preprod", "🧪 التجريبي")):
            if not auth.can(self.user, "test" if env == "preprod" else "live"): continue
            b = tk.Button(ef, text=txt, command=lambda e=env: self._set_env(e), font=(FONT[0], 11, "bold"), relief="flat", bd=0, padx=16, pady=7, cursor="hand2"); b.pack(side="left", padx=2)
            self.env_btns[env] = b
        self.lbl_env = tk.Label(ef, bg=ROSE, font=(FONT[0], 11, "bold")); self.lbl_env.pack(side="left", padx=(12, 0))
        self._set_env(self.env.get())

        top = tk.Frame(self, bg="white", highlightthickness=1, highlightbackground=LINE); top.pack(fill="x")
        r1 = tk.Frame(top, bg="white"); r1.pack(fill="x", padx=6, pady=(6, 4))
        btn(r1, "📂  اختيار ملف Excel", self.pick_file, BLUE, "white", True, width=20).pack(side="right", padx=8)
        self.lbl_file = tk.Label(r1, text="لم يتم اختيار ملف بعد... اضغط لاختيار ملف فواتير (محلي أو تصدير).", bg="white", fg="#6b7280", anchor="e"); self.lbl_file.pack(side="right", padx=8)
        C = lambda p: auth.can(self.user, p)
        if C("token"): btn(r1, "🔑 فحص الختم (Token)", self.do_token, ROSE, ROSE_TXT, width=20).pack(side="left", padx=8)
        if C("settings"): btn(r1, "⚙ إعدادات الحساب", self.open_settings, ROSE, ROSE_TXT, width=18).pack(side="left", padx=4)
        btn(r1, "🔒 باسوردي", lambda: users_ui.change_password(self, self.user_name), ROSE, ROSE_TXT, width=18).pack(side="left", padx=4)
        btn(r1, "🚪 تسجيل خروج", self.logout, ROSE, ROSE_TXT, width=16).pack(side="left", padx=4)
        r2 = tk.Frame(top, bg=ROSE)
        tools = []
        if C("cfg"): tools += [("⬇ استيراد إعدادات", self.import_cfg), ("⬆ تصدير إعدادات", self.export_cfg)]
        if C("brand"): tools += [("🖼 لوجو الشركة", self.change_logo), ("👤 صورتي", self.change_me)]
        if auth.is_admin(self.user): tools += [("✎ العبارة", self.edit_greeting), ("👥 المستخدمين", lambda: users_ui.UsersDialog(self))]
        if tools:
            r2.pack(fill="x", padx=0, pady=(2, 0))          # صف الأدوات: أزرار بنفس العرض والمسافات
            tk.Label(r2, text="أدوات:", bg=ROSE, fg=ROSE_TXT, font=(FONT[0], 10, "bold")).pack(side="right", padx=(10, 6), pady=7)
            for t, c in tools: btn(r2, t, c, "white", ROSE_TXT, width=16).pack(side="right", padx=4, pady=6)

        st = tk.Frame(self, bg=STAT_BG); st.pack(fill="x")
        for t, c in (("تحديد الكل", self.sel_all), ("إلغاء التحديد", self.sel_none), ("المحلي فقط", lambda: self.sel_kind("local")), ("التصدير فقط", lambda: self.sel_kind("export"))):
            btn(st, t, c).pack(side="right", padx=5, pady=8)
        self.v_total, self.v_sel, self.v_sales, self.v_tax = (tk.StringVar(value="0") for _ in range(4))
        for lab, var, col in (("الإجمالي:", self.v_total, "#111827"), ("المحدد:", self.v_sel, GREEN), ("المبيعات:", self.v_sales, AMBER), ("الضريبة:", self.v_tax, BLUE)):
            tk.Label(st, textvariable=var, bg=STAT_BG, fg=col, font=(FONT[0], 10, "bold")).pack(side="left", padx=(0, 4))
            tk.Label(st, text=lab, bg=STAT_BG, fg=col, font=(FONT[0], 10, "bold")).pack(side="left", padx=(14, 0))

        mid = tk.Frame(self, bg=BG)
        style = ttk.Style(self); style.theme_use("clam")
        style.configure("Treeview", rowheight=26, font=FONT, background="white", fieldbackground="white")
        style.configure("Treeview.Heading", background=NAVY, foreground="white", font=(FONT[0], 10, "bold"), relief="flat")
        style.map("Treeview.Heading", background=[("active", NAVY2)])
        self.tree = ttk.Treeview(mid, columns=COLS, show="headings", selectmode="extended")
        for c, h, w in zip(COLS, HEADS, WIDTHS): self.tree.heading(c, text=h); self.tree.column(c, width=w, anchor="center" if c != "note" else "e")
        for tag, col in (("Valid", "#bbf7d0"), ("Submitted", "#fde68a")):
            self.tree.tag_configure(tag, background=col)
        for tag in ("Invalid", "Rejected", "Error"): self.tree.tag_configure(tag, background=RED_SOFT, foreground="#7f1d1d")
        self.tree.tag_configure("prob", background=RED_DARK, foreground="white")     # ناقص GS1 أو أي مشكلة: أحمر غامق واضح
        style.map("Treeview", background=[("selected", NAVY2)], foreground=[("selected", "white")])
        sb = ttk.Scrollbar(mid, command=self.tree.yview); self.tree.configure(yscrollcommand=sb.set)
        sb.pack(side="left", fill="y"); self.tree.pack(side="left", fill="both", expand=True)
        self.tree.bind("<Button-1>", self.on_click); self.tree.bind("<Button-3>", self._ctx_open)

        bar = tk.Frame(self, bg=BG)
        row1 = tk.Frame(bar, bg=BG); row1.pack(fill="x")
        row2 = tk.Frame(bar, bg=BG); row2.pack(fill="x", pady=(6, 0))
        C = lambda p: auth.can(self.user, p)
        b1 = [("✔  فحص وتطابق", self.do_check, BLUE, "white")]
        if C("test"): b1 += [("🔍  معاينة JSON", self.do_json, CHAR, "white"), ("✎  رفع تجريبي (Pre-Prod)", lambda: self.do_send("preprod"), ORANGE, "white")]
        if C("live"): b1 += [("🚀  رفع فعلي (Live Prod)", lambda: self.do_send("prod"), GREEN, "white")]
        for t, c, bg, fg in b1: btn(row1, t, c, bg, fg, True).pack(side="right", padx=6)
        b2 = []
        if C("test"): b2 += [("⟳  فحص حالة (تجريبي)", lambda: self.do_status("preprod"), "#fef3c7", "#92400e")]
        if C("live"): b2 += [("⟳  فحص حالة (فعلي)", lambda: self.do_status("prod"), "#d1fae5", "#065f46"), ("⬇  تنزيل PDF (فعلي)", lambda: self.do_pdf("prod"), "#a7f3d0", "#065f46")]
        if C("test"): b2 += [("⬇  تنزيل PDF (تجريبي)", lambda: self.do_pdf("preprod"), "#fde68a", "#92400e")]
        if C("gs1"): b2 += [("✎  إكمال / تعديل GS1", self.gs1_dialog, "#e2e8f0", CHAR)]
        if C("export"): b2 += [("📤  تصدير الفواتير", self.do_export, "#ddd6fe", "#3730a3")]
        if C("notes"): b2 += [("🔎  بحث + إشعار", self.find_dialog, "#fce7f3", "#9d174d")]
        if C("received"): b2 += [("📥  الفواتير المستلمة", self.received_dialog, "#cffafe", "#155e75")]
        for t, c, bg, fg in b2: btn(row2, t, c, bg, fg, True).pack(side="right", padx=6)
        self.log_box = tk.Text(self, height=7, bg=NAVY, fg="#cbd5e1", insertbackground="white", font=("Consolas", 9), relief="flat")
        cr = tk.Label(self, text=CREDIT_AR + "  |  " + CREDIT_EN, bg=NAVY, fg=ACCENT, font=(FONT[0], 9, "bold"))
        # الترتيب مهم: اللي تحت (الحقوق ← السجل ← الأزرار) الأول عشان يفضلوا ظاهرين حتى لو النافذة قصيرة، والجدول ياخد الباقي
        cr.pack(side="bottom", fill="x"); self.log_box.pack(side="bottom", fill="x", padx=0, pady=(6, 0)); bar.pack(side="bottom", fill="x", pady=6)
        mid.pack(fill="both", expand=True)

    def _set_env(self, env):
        """بيغيّر البيئة المختارة ويلوّن الشريط: فعلي = أخضر (رسمي)، تجريبي = برتقالي"""
        if not auth.can(self.user, "test" if env == "preprod" else "live"): env = "prod" if auth.can(self.user, "live") else "preprod"
        self.env.set(env)
        for e, b in self.env_btns.items():
            on = e == env; col = GREEN if e == "prod" else ORANGE
            b.config(bg=col if on else "white", fg="white" if on else "#6b7280", activebackground=col, activeforeground="white")
        self.lbl_env.config(text="البيئة المختارة: " + ("الفعلي — رسمي" if env == "prod" else "التجريبي — للتجربة"), fg=GREEN if env == "prod" else ORANGE)
        if getattr(self, "_built", False): self.log(f"البيئة المختارة دلوقتي: {'الفعلي' if env == 'prod' else 'التجريبي'}")

    def _env_ok(self, env, what):
        """لو الزرار بتاع بيئة غير المختارة فوق: بيسأل للتأكيد عشان ماتبعتش على البيئة الغلط بالغلط"""
        if env == self.env.get(): return True
        n = lambda e: "الفعلي" if e == "prod" else "التجريبي"
        return messagebox.askyesno("بيئة مختلفة", f"أنت مختار البيئة {n(self.env.get())} فوق، لكن اللي ضغطته {what} على {n(env)}.\nتكمل على {n(env)}؟", icon="warning", default="no")

    def _need(self, perm, what=""):
        if auth.can(self.user, perm): return True
        messagebox.showwarning("صلاحيات", "مفيش عندك صلاحية " + (what or perm) + ". كلّم الأدمن."); return False

    def _admin_only(self):
        if auth.is_admin(self.user): return True
        messagebox.showwarning("صلاحيات", "ده للأدمن بس."); return False

    def logout(self):
        """تسجيل خروج: بيقفل النوافذ المفتوحة ويطلب دخول (نفس المستخدم أو غيره). لو اتلغى الدخول البرنامج بيقفل. الباسوردات/PIN المحفوظة في الذاكرة بتتمسح."""
        if not messagebox.askyesno("تسجيل خروج", "تسجّل خروج وتدخل بمستخدم تاني؟", default="no"): return
        for w in list(self._wins):
            try: w.destroy()
            except Exception: pass
        self._wins = []; self.pins = {}; self.withdraw()
        lg = users_ui.login(self)
        if not lg: self.destroy(); return
        self.user_name, self.user = lg
        for w in list(self.winfo_children()): w.destroy()
        self.company = tk.StringVar(); self.xlsx = tk.StringVar(); self.inv = {"preprod": [], "prod": []}; self.checked = set(); self.s_t = self.s_r = None
        self._built = False; self._build(); self._built = True; self._apply_perms(); self.deiconify()
        self._select_company(Settings.load().name.replace(SUF_REAL, "").replace(SUF_TEST, ""))

    def _apply_perms(self):
        self.title("منظومة إرسال الفواتير الإلكترونية الموحدة — " + CREDIT_AR + " | " + CREDIT_EN + "   |   المستخدم: " + self.user_name)

    def edit_greeting(self):
        if not self._admin_only(): return
        t = users_ui.edit_greeting(self)
        if t is None: return
        greeting.set_line2(t); self.lbl_greet.config(text=greeting.LINE1 + "\n" + greeting.line2())

    def _photo(self, path):
        try: return tk.PhotoImage(file=path)
        except Exception: return None

    def _show_me(self):
        self._img["me"] = self._photo(images.my_photo_path(images.ME_H)); self.lbl_me.config(image=self._img["me"] or "")

    def _show_logo(self, name):
        p = images.sized(name, images.LOGO_H)
        if not p and ("فينيسيا" in name or "فينسيا" in name or "venezia" in name.lower()): p = _asset("logo_venezia.png")
        self._img["logo"] = self._photo(p) if p else None; self.lbl_logo.config(image=self._img["logo"] or "")

    def _pick_image(self, key, height, what):
        f = filedialog.askopenfilename(title=f"اختار {what}", filetypes=[("صور", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("كل الملفات", "*.*")])
        if not f: return False
        try: images.set_image(key, f, height)
        except Exception as e: messagebox.showerror("الصورة", f"مقدرتش أفتح الصورة: {e}"); return False
        return True

    def change_logo(self):
        if not self._need("brand", "تغيير اللوجو"): return
        c = self.company.get()
        if self._pick_image(c, images.LOGO_H, "لوجو " + c): self._show_logo(c); self.log("اتغير لوجو: " + c)

    def change_me(self):
        if not self._need("brand", "تغيير الصورة"): return
        if self._pick_image("__me__", images.ME_H, "صورتك"): self._show_me(); self.log("اتغيرت الصورة الشخصية")

    def log(self, m):
        import datetime
        self.log_box.insert("end", f"[{datetime.datetime.now():%H:%M:%S}] {m}\n"); self.log_box.see("end"); self.update_idletasks()

    # ---------- الشركة والحسابات ----------
    def _track(self, w):
        self._wins.append(w); return w

    def _close_wins(self):
        """بيقفل نوافذ الفاتورة/GS1/المعاينة المفتوحة (بتبقى تبع الشركة القديمة)"""
        for w in self._wins:
            try: w.destroy()
            except Exception: pass
        self._wins = []

    def _select_company(self, name):
        self._close_wins()
        cs = [c for c in companies() if auth.can_company(self.user, c)]
        if not cs: messagebox.showerror("صلاحيات", "مفيش شركات متاحة ليك. كلّم الأدمن."); self.destroy(); raise SystemExit
        name = name if name in cs else cs[0]
        self.cmb["values"] = cs; self.company.set(name)
        self.s_t, self.s_r = profile_of(name, "preprod"), profile_of(name, "prod")
        Settings.set_active(self.s_t.name)
        self.lbl_title.config(text=f"مرسل الفواتير الإلكترونية الموحد (Excel) - {name}")
        self._show_logo(name)
        self.inv = {"preprod": [], "prod": []}; self.checked.clear(); self.tree.delete(*self.tree.get_children()); self._stats()
        if self.s_t.last_xlsx and os.path.exists(self.s_t.last_xlsx): self.xlsx.set(self.s_t.last_xlsx); self._show_file()
        else: self.xlsx.set(""); self.lbl_file.config(text="لم يتم اختيار ملف بعد... اضغط لاختيار ملف فواتير (محلي أو تصدير).", fg="#6b7280")

    def new_company(self):
        if not self._need("newco", "إضافة شركة"): return
        name = simpledialog.askstring("شركة جديدة", "اسم الشركة / الحساب:", parent=self)
        if not name or not name.strip(): return
        name = name.strip()
        if name in companies(): messagebox.showinfo("", "الاسم ده موجود بالفعل"); return
        from dataclasses import replace
        for env, suf in (("preprod", SUF_TEST), ("prod", SUF_REAL)):
            replace(self.s_t, name=name + suf, env=env, client_id="", secret_enc="", pin_enc="", last_xlsx="", issuer_rin="", issuer_name="", activity_code="",
                    issuer_governate="", issuer_city="", issuer_street="", issuer_building="").save()
        self._select_company(name); self.log(f"اتعملت الشركة '{name}': افتح 'إعدادات الحساب' واكتب بيانات التجريبي والفعلي"); self.open_settings()

    def export_cfg(self):
        if not self._need("cfg", "تصدير الإعدادات"): return
        pw = simpledialog.askstring("تصدير الإعدادات", "اكتب باسورد لتشفير الملف (6 حروف على الأقل).\nهتحتاجه لما تستورد الإعدادات على أي جهاز:", show="*", parent=self)
        if not pw: return
        if simpledialog.askstring("تأكيد الباسورد", "اكتب الباسورد تاني للتأكيد:", show="*", parent=self) != pw: messagebox.showerror("", "الباسوردين مش زي بعض"); return
        f = filedialog.asksaveasfilename(defaultextension=".etacfg", initialfile="ETA_settings.etacfg", filetypes=[("ملف إعدادات", "*.etacfg")])
        if not f: return
        try: n = cfgio.export_settings(f, pw); self.log(f"اتصدّرت إعدادات {n} حساب في: {f}"); messagebox.showinfo("تم", "الملف مشفّر. احتفظ بالباسورد؛ من غيره مفيش طريقة لفتحه.")
        except Exception as e: self.log("خطأ: " + str(e)); messagebox.showerror("خطأ", str(e))

    def import_cfg(self):
        if not self._need("cfg", "استيراد الإعدادات"): return
        f = filedialog.askopenfilename(filetypes=[("ملف إعدادات", "*.etacfg"), ("All", "*.*")])
        if not f: return
        pw = simpledialog.askstring("استيراد الإعدادات", "اكتب باسورد الملف:", show="*", parent=self)
        if not pw: return
        try: n = cfgio.import_settings(f, pw); self.log(f"اتستوردت إعدادات {n} حساب"); self._select_company(self.company.get())
        except Exception as e: self.log("خطأ: " + str(e)); messagebox.showerror("خطأ", str(e))

    def open_settings(self):
        if not self._need("settings", "الإعدادات"): return
        SettingsDialog(self, self.company.get(), self._select_company)

    # ---------- الملف والجدول ----------
    def pick_file(self):
        p = filedialog.askopenfilename(filetypes=[("كل ملفات الجداول", SUPPORTED), ("All", "*.*")])
        if p: self.xlsx.set(p); self.s_t.last_xlsx = p; self.s_t.save(); self.s_r.last_xlsx = p; self.s_r.save(); self._show_file(); self.load()

    def _show_file(self): self.lbl_file.config(text=os.path.basename(self.xlsx.get()), fg="#111827")

    def load(self):
        try:
            if not self.xlsx.get(): messagebox.showinfo("", "اختار ملف Excel الأول"); return
            newp, msg = ensure_xlsx(self.xlsx.get())
            if msg: self.log(msg)
            if newp != self.xlsx.get():
                self.xlsx.set(newp); self.s_t.last_xlsx = newp; self.s_t.save(); self.s_r.last_xlsx = newp; self.s_r.save(); self._show_file()
            self.s_t, self.s_r = profile_of(self.company.get(), "preprod"), profile_of(self.company.get(), "prod")
            self.inv["preprod"] = load_invoices(self.xlsx.get(), self.s_t); self.inv["prod"] = load_invoices(self.xlsx.get(), self.s_r)
            self.checked = {i.internal_id for i in self.inv["preprod"] if i.sendable}
            self._fill(); miss = {c for i in self.inv["preprod"] for c, _ in i.missing}
            self.log(f"اتحمّلت {len(self.inv['preprod'])} فاتورة" + (f" — فيه {len(miss)} صنف ناقص GS1، دوس 'إكمال / تعديل GS1'" if miss else ""))
        except Exception as e: self.log("خطأ: " + str(e)); messagebox.showerror("خطأ", str(e))

    def _by(self, env): return {i.internal_id: i for i in self.inv[env]}

    def _fill(self):
        self.tree.delete(*self.tree.get_children()); rr = self._by("prod")
        for n, t in enumerate(self.inv["preprod"], 1):
            r = rr.get(t.internal_id)
            e_ = (r if self.env.get() == "prod" and r else t); note = " | ".join(t.problems + t.warnings) or (e_.err if e_.status != "Valid" else "")
            stt, str_ = t.status or "—", (r.status if r else "") or "—"
            tag = "prob" if t.problems else (str_ if str_ in ("Valid",) else stt if stt in ("Valid", "Submitted", "Invalid", "Rejected", "Error") else "")
            self.tree.insert("", "end", iid=t.internal_id, tags=(tag,), values=(
                "☑" if t.internal_id in self.checked else "☐", n, (t.type_ar if t.doc_type != "I" else ("تصدير" if t.kind == "export" else "محلي")), t.internal_id, t.doc["dateTimeIssued"][:10], t.customer,
                f"{t.total:,.2f}", stt, t.uuid or "", str_, (r.uuid if r else "") or "", note))
        self._stats()

    def _stats(self):
        invs = self.inv["preprod"]; sel = [i for i in invs if i.internal_id in self.checked]
        self.v_total.set(f"{len(invs)}"); self.v_sel.set(f"{len(sel)}")
        sales = sum(float(i.doc.get("totalSalesAmount", 0)) for i in sel); tax = sum(float(t.get("amount", 0)) for i in sel for t in i.doc.get("taxTotals", []))
        self.v_sales.set(f"{sales:,.2f} ج.م"); self.v_tax.set(f"{tax:,.2f} ج.م")

    def on_click(self, e):
        """كليك شمال: عمود «إرسال؟» بيعلّم/يشيل العلامة. أي مكان تاني في الصف بيفتح بيانات الفاتورة.
        (Ctrl/Shift + كليك = تحديد أكتر من صف من غير فتح النافذة)"""
        if self.tree.identify_region(e.x, e.y) != "cell": return
        iid = self.tree.identify_row(e.y)
        if not iid: return
        if self.tree.identify_column(e.x) == "#1":
            self.checked.symmetric_difference_update({iid}); v = list(self.tree.item(iid, "values")); v[0] = "☑" if iid in self.checked else "☐"
            self.tree.item(iid, values=v); self._stats(); return "break"
        if getattr(e, "state", 0) & 0x5: return          # Shift/Ctrl: تحديد عادي
        self.after(10, lambda: self.show_invoice(iid))

    def _set_gs1(self, code, text, iid, parent):
        """بيحفظ كود GS1 لصنف: يتأكد من الطول ورقم التحقق، يحفظه في البرنامج وفي الإكسيل، ويحدّث الجدول وبيانات الفاتورة"""
        g_ = gs1.clean(text)
        if len(g_) not in (8, 12, 13, 14): messagebox.showerror("كود غلط", f"الكود ده طوله {len(g_)} رقم. لازم 13 رقم.", parent=parent); return
        if not gs1.check_digit_ok(g_) and not messagebox.askyesno("تنبيه", "الكود ده مش مطابق لرقم التحقق (ممكن فيه رقم غلط). تحفظه برضو؟", parent=parent, default="no"): return
        gs1.save_override(code, g_)
        try: n = gs1.write_to_excel(self.xlsx.get(), {code: g_}); self.log(f"GS1 {g_} اتحفظ للصنف {code} واتكتب في {n} صف في الإكسيل")
        except Exception as e: self.log(f"GS1 اتحفظ في البرنامج بس: {e}")
        self.load(); self.show_invoice(iid)

    def show_invoice(self, iid):
        """نافذة بيانات الفاتورة كاملة: الرأس + كل البنود بأكواد GS1 + الحالة. البند الناقص GS1 أحمر."""
        invs = self.inv["preprod"]
        if not any(i.internal_id == iid for i in invs): return
        d = exporter.build_full(invs, self._by("prod"), {iid})[0]
        old = getattr(self, "_inv_win", None)
        try:
            if old is not None and old.winfo_exists(): old.destroy()
        except Exception: pass
        w = self._inv_win = self._track(tk.Toplevel(self)); w.title(f"الفاتورة {iid}"); w.geometry("1060x640"); w.configure(bg="white"); users_ui.set_icon(w)
        top = tk.Frame(w, bg=NAVY); top.pack(fill="x")
        tk.Label(top, text=f"فاتورة {d['رقم الفاتورة']}  —  {d['اسم العميل']}", bg=NAVY, fg="white", font=(FONT[0], 14, "bold"), anchor="e").pack(fill="x", padx=14, pady=(10, 2))
        tk.Label(top, text=f"{d['النوع']}   |   {d['التاريخ']}   |   إذن التسليم: {d['إذن التسليم'] or '—'}   |   رقم العميل: {d['رقم العميل الضريبي/القومي'] or '—'}",
                 bg=NAVY, fg="#c7cdf5", anchor="e").pack(fill="x", padx=14, pady=(0, 10))
        info = tk.Frame(w, bg="#f1f2fb"); info.pack(fill="x")
        cells = [("الإجمالي قبل الضريبة", f"{d['الإجمالي قبل الضريبة']:,.2f}"), ("الضريبة", f"{d['الضريبة']:,.2f}"), ("الإجمالي الشامل", f"{d['الإجمالي الشامل']:,.2f}"),
                 ("حالة التجريبي", d["حالة التجريبي"] or "—"), ("حالة الفعلي", d["حالة الفعلي"] or "—"), ("بنود ناقصة GS1", str(d["بنود ناقصة GS1"]))]
        for lab, val in cells:
            f = tk.Frame(info, bg="#f1f2fb"); f.pack(side="right", padx=14, pady=8)
            bad = lab == "بنود ناقصة GS1" and d["بنود ناقصة GS1"]
            tk.Label(f, text=lab, bg="#f1f2fb", fg="#6b7280", font=(FONT[0], 9)).pack(anchor="e")
            tk.Label(f, text=val, bg="#f1f2fb", fg=RED_DARK if bad else "#111827", font=(FONT[0], 12, "bold")).pack(anchor="e")
        for lab, key in (("UUID تجريبي", "UUID تجريبي"), ("UUID فعلي", "UUID فعلي")):
            if d[key]: tk.Label(w, text=f"{lab}: {d[key]}", bg="white", fg="#374151", anchor="e", font=("Consolas", 9)).pack(fill="x", padx=14, pady=(4, 0))
        for lab, env_ in (("تجريبي", "preprod"), ("فعلي", "prod")):      # سبب رفض المصلحة (نص قابل للنسخ)
            ii = self._by(env_).get(iid)
            if ii is not None and ii.err and ii.status != "Valid":
                tk.Label(w, text=f"رد المصلحة ({lab}) — {ii.status}:", bg="white", fg=RED_DARK, anchor="e", font=(FONT[0], 10, "bold")).pack(fill="x", padx=14, pady=(6, 0))
                tx = tk.Text(w, height=min(6, 2 + len(ii.err) // 110), bg="#fff1f2", fg="#7f1d1d", font=(FONT[0], 10), wrap="word", relief="flat"); tx.insert("1.0", ii.err); tx.pack(fill="x", padx=14, pady=(0, 4))
        if d["ملاحظات / مشاكل"]: tk.Label(w, text="⚠ " + d["ملاحظات / مشاكل"], bg="white", fg=RED_DARK, anchor="e", wraplength=1000, justify="right").pack(fill="x", padx=14, pady=4)
        cols = ("code", "gs1", "desc", "unit", "qty", "price", "total", "tax", "gross", "st")
        heads = ("كود الصنف", "كود GS1", "البيان", "الوحدة", "الكمية", "سعر الوحدة", "قبل الضريبة", "الضريبة", "الشامل", "GS1")
        wid = (130, 140, 250, 55, 70, 90, 100, 90, 100, 70)
        tv = ttk.Treeview(w, columns=cols, show="headings", height=12)
        for c, h, wd in zip(cols, heads, wid): tv.heading(c, text=h); tv.column(c, width=wd, anchor="center" if c != "desc" else "e")
        tv.tag_configure("prob", background=RED_DARK, foreground="white")
        fm = lambda v: f"{v:,.2f}" if isinstance(v, (int, float)) else (v if v is not None else "")
        for n, l in enumerate(d["_lines"]):
            tv.insert("", "end", iid=str(n), tags=("prob",) if l["حالة GS1"] == "ناقص" else (), values=(
                l["كود الصنف الداخلي"], l["كود GS1"] or "— ناقص —", l["بيان الصنف"], l["الوحدة"], l["الكمية"], fm(l["سعر الوحدة"]), fm(l["الإجمالي قبل الضريبة"]),
                fm(l["مبلغ الضريبة"]), fm(l["الإجمالي الشامل"]), l["حالة GS1"]))
        sb = ttk.Scrollbar(w, command=tv.yview); tv.configure(yscrollcommand=sb.set)
        tk.Label(w, text="كليك يمين على أي بند: نسخ كود GS1 / لصق كود GS1 (من الحافظة) على البند الناقص وحفظه فوراً.   |   Ctrl+C = نسخ GS1 للبند المحدد   |   دبل كليك = كتابة الكود",
                 bg="white", fg="#4f46e5", anchor="e", font=(FONT[0], 9)).pack(fill="x", padx=14, pady=(6, 0), side="bottom")
        sb.pack(side="left", fill="y", pady=8); tv.pack(fill="both", expand=True, padx=(14, 0), pady=8)
        lines = d["_lines"]; line_of = lambda r: lines[int(r)]

        def sel_line():
            s = tv.selection(); return line_of(s[0]) if s else None

        def copy_gs1(_=None):
            l = sel_line()
            if l and l["كود GS1"]: self._copy([l["كود GS1"]]); return "break"

        def paste_into(l):
            try: txt = self.clipboard_get()
            except Exception: txt = ""
            if not gs1.clean(txt): messagebox.showinfo("لصق", "الحافظة مفيهاش كود GS1. انسخ الكود الأول (كليك يمين على بند ← نسخ كود GS1).", parent=w); return
            self._set_gs1(l["كود الصنف الداخلي"], txt, iid, w)

        def type_gs1(l):
            try: clip = gs1.clean(self.clipboard_get())
            except Exception: clip = ""
            t = simpledialog.askstring("كود GS1", f"اكتب أو الصق كود GS1 للصنف {l['كود الصنف الداخلي']}:", initialvalue=l["كود GS1"] or clip, parent=w)
            if t: self._set_gs1(l["كود الصنف الداخلي"], t, iid, w)

        def row_menu(e):
            r = tv.identify_row(e.y)
            if not r: return
            tv.selection_set(r); l = line_of(r); m = tk.Menu(w, tearoff=0, font=(FONT[0], 10))
            if l["كود GS1"]: m.add_command(label="📋 نسخ كود GS1   " + l["كود GS1"], command=lambda: self._copy([l["كود GS1"]]))
            m.add_command(label="📋 نسخ كود الصنف", command=lambda: self._copy([l["كود الصنف الداخلي"]]))
            m.add_command(label="📋 نسخ البيان", command=lambda: self._copy([l["بيان الصنف"]]))
            m.add_separator()
            m.add_command(label="📥 لصق كود GS1 من الحافظة هنا" + ("" if not l["كود GS1"] else "  (يغيّر الكود)"), command=lambda: paste_into(l))
            m.add_command(label="✎ كتابة كود GS1 يدويًا...", command=lambda: type_gs1(l))
            try: m.tk_popup(e.x_root, e.y_root)
            finally: m.grab_release()
        tv.bind("<Button-3>", row_menu); tv.bind("<Control-c>", copy_gs1); tv.bind("<Control-C>", copy_gs1)
        tv.bind("<Double-1>", lambda e: (lambda r: type_gs1(line_of(r)) if r else None)(tv.identify_row(e.y)))
        bar = tk.Frame(w, bg="white"); bar.pack(fill="x", padx=14, pady=(0, 10), side="bottom")
        ids = [iid]
        dl = [("✎  إكمال / تعديل GS1", lambda: (w.destroy(), self.gs1_dialog(ids)), BLUE, "white")] if auth.can(self.user, "gs1") else []
        if auth.can(self.user, "test"): dl.append(("📄  PDF تجريبي", lambda: self.do_pdf("preprod", ids), "#fef3c7", "#92400e"))
        if auth.can(self.user, "notes"): dl += [("🧾  إشعار خصم / إضافة", lambda: (w.destroy(), self.note_dialog(iid)), "#fce7f3", "#9d174d")]
        if auth.can(self.user, "live"): dl += [("📄  PDF فعلي", lambda: self.do_pdf("prod", ids), "#d1fae5", "#065f46")]
        if auth.can(self.user, "export"): dl += [("📤  تصدير", lambda: self.do_export(ids), "#ddd6fe", "#3730a3")]
        dl += [("📋  نسخ رقم الفاتورة", lambda: self._copy([iid]), "#e2e8f0", CHAR), ("إغلاق", w.destroy, "white", "#111827")]
        for t, c, bg, fg in dl: btn(bar, t, c, bg, fg, True).pack(side="right", padx=4)

    def _set_checked(self, pred):
        self.checked = {i.internal_id for i in self.inv["preprod"] if pred(i)}; self._fill()
    def sel_all(self): self._set_checked(lambda i: True)
    def sel_none(self): self._set_checked(lambda i: False)
    def sel_kind(self, k): self._set_checked(lambda i: i.kind == k)

    def _ctx_open(self, e):
        """كليك يمين على فاتورة: PDF / GS1 / تصدير / نسخ (على الفاتورة اللي واقف عليها، أو على كل المحدد)"""
        iid = self.tree.identify_row(e.y)
        if not iid: return
        if iid in self.checked and len(self.checked) > 1: ids = [i.internal_id for i in self.inv["preprod"] if i.internal_id in self.checked]
        else:
            if iid not in self.tree.selection(): self.tree.selection_set(iid)
            ids = list(self.tree.selection())
        sfx = f"  ({len(ids)} فواتير)" if len(ids) > 1 else ""
        m = tk.Menu(self, tearoff=0, font=(FONT[0], 10))
        if auth.can(self.user, "test"): m.add_command(label="📄 تنزيل PDF (تجريبي)" + sfx, command=lambda: self.do_pdf("preprod", ids))
        if auth.can(self.user, "live"): m.add_command(label="📄 تنزيل PDF (فعلي)" + sfx, command=lambda: self.do_pdf("prod", ids))
        m.add_separator()
        if auth.can(self.user, "gs1"): m.add_command(label="✎ إكمال / تعديل GS1" + sfx, command=lambda: self.gs1_dialog(ids))
        if auth.can(self.user, "export"): m.add_command(label="📤 تصدير" + sfx, command=lambda: self.do_export(ids))
        if auth.can(self.user, "notes"): m.add_command(label=f"🧾 إنشاء إشعار خصم / إضافة على {iid}", command=lambda: self.note_dialog(iid))   # على الفاتورة اللي كليكت عليها بالظبط حتى لو فيه تحديد متعدد
        cm = tk.Menu(m, tearoff=0, font=(FONT[0], 10))
        for lbl, col in (("رقم الفاتورة", "inv"), ("اسم العميل", "cust"), ("الإجمالي", "total"), ("UUID تجريبي", "uu_t"), ("UUID فعلي", "uu_r"), ("ملاحظات", "note")):
            cm.add_command(label=lbl, command=lambda c=col: self._copy([self.tree.set(i, c) for i in ids]))
        cm.add_separator()
        cm.add_command(label="الصف كامل" + sfx, command=lambda: self._copy(["\t".join(str(self.tree.set(i, c)) for c in COLS[1:]) for i in ids]))
        m.add_cascade(label="📋 نسخ", menu=cm)
        try: m.tk_popup(e.x_root, e.y_root)
        finally: m.grab_release()

    def note_dialog(self, iid):
        """إنشاء إشعار خصم / إضافة على فاتورة Valid موجودة في الملف المفتوح"""
        if not self._need("notes", "الإشعارات"): return
        env = self.env.get(); o = self._by(env).get(iid)
        if o is None: return
        if o.doc_type != "I": messagebox.showinfo("إشعار", "الإشعار بيتعمل على فاتورة عادية بس، مش على إشعار تاني."); return
        if o.status != "Valid" or not o.uuid:
            messagebox.showwarning("إشعار", f"الفاتورة {iid} مش Valid على {'الفعلي' if env == 'prod' else 'التجريبي'} (البيئة المختارة فوق).\nالإشعار بيتعمل على فاتورة اتقبلت عند المصلحة. دوس «فحص حالة» الأول أو غيّر البيئة."); return
        def create(typ, nn, picks): return notes.add_note(self.xlsx.get(), iid, nn, typ, picks)
        self._note_ui(iid, o.customer, o.doc.get("invoiceLines", []), {i.internal_id for i in self.inv["preprod"]}, create, env)

    def find_dialog(self):
        """بحث عن فاتورة اتبعتت قبل كده (حتى لو مش في الملف) برقمها أو بالـ UUID، وإنشاء إشعار خصم / إضافة عليها"""
        env = self.env.get()
        if not (self._need("notes", "البحث والإشعارات") and self._need("test" if env == "preprod" else "live", "البيئة دي")): return
        win = self._track(tk.Toplevel(self)); win.title("بحث عن فاتورة عند المصلحة"); win.geometry("640x300"); win.configure(bg="white"); users_ui.set_icon(win)
        tk.Label(win, text=f"البحث على البيئة {'الفعلي' if env == 'prod' else 'التجريبي'}", bg="white", fg=GREEN if env == "prod" else ORANGE, font=(FONT[0], 12, "bold")).pack(pady=(14, 4))
        tk.Label(win, text="اكتب رقم الفاتورة (زي A-79146) أو الـ UUID بتاعها (26 حرف). بالرقم البحث بيغطي آخر 12 شهر (وقد ياخد دقيقة). بالـ UUID أسرع.", bg="white", fg="#6b7280", wraplength=580, justify="right").pack(padx=14)
        q = tk.StringVar(); e = ttk.Entry(win, textvariable=q, width=50, justify="center", font=("Consolas", 12)); e.pack(pady=14, ipady=4)
        msg = tk.Label(win, text="", bg="white", fg="#b91c1c", wraplength=580, justify="right"); msg.pack(padx=14)
        def go(*_):
            t = q.get().strip()
            if not t: return
            msg.config(text="جاري البحث...", fg="#4f46e5"); win.update_idletasks()
            try:
                s = self._settings(env)
                if not self._ready(s): return
                api = EtaApi(s); uuid, hit = None, None
                if len(t) == 26 and t.isalnum(): uuid = t.upper()
                else:
                    hit = api.find_by_internal_id(t, 12, lambda m: (msg.config(text=m, fg="#4f46e5"), win.update_idletasks()))
                    if not hit: msg.config(text="مش لاقي فاتورة بالرقم ده في آخر 12 شهر على البيئة دي. افتحها من بوابة المصلحة وخد الـ UUID بتاعها والصقه هنا.", fg="#b91c1c"); return
                    uuid = hit.get("uuid")
                j, doc, err = api.get_document(uuid)
                if not doc: msg.config(text="مقدرتش أجيب الفاتورة: " + err, fg="#b91c1c"); return
            except Exception as ex: msg.config(text="خطأ: " + str(ex), fg="#b91c1c"); return
            if j.get("status") != "Valid": msg.config(text=f"الفاتورة حالتها {j.get('status')} — لازم تكون Valid.", fg="#b91c1c"); return
            if doc.get("documentType", "I") != "I": msg.config(text="دي إشعار مش فاتورة — الإشعار بيتعمل على فاتورة.", fg="#b91c1c"); return
            win.destroy(); num = doc.get("internalID") or t; name = (doc.get("receiver") or {}).get("name", "")
            def create(typ, nn, picks):
                import os as _os
                cnt, total, path = notes.make_note_file(_os.path.dirname(_os.path.abspath(self.xlsx.get())) if self.xlsx.get() else _os.path.expanduser("~"), doc, uuid, num, nn, typ, picks)
                self.xlsx.set(path); self.s_t.last_xlsx = path; self.s_t.save(); self.s_r.last_xlsx = path; self.s_r.save(); self._show_file()
                self.log(f"اتعمل ملف الإشعار: {path}"); return cnt, total
            self._note_ui(num, name, doc.get("invoiceLines", []), set(), create, env, uuid=uuid)
        e.bind("<Return>", go); e.focus_set()
        bar = tk.Frame(win, bg="white"); bar.pack(pady=8)
        btn(bar, "🔎  بحث", go, BLUE, "white", True).pack(side="right", padx=6); btn(bar, "إلغاء", win.destroy, "white", "#111827", True).pack(side="right", padx=6)

    def received_dialog(self):
        """تنزيل الفواتير المستلمة (اللي اتبعتت لشركتك) من المصلحة: PDF لكل فاتورة في فولدر بتاريخها + إكسيل ملخص اختياري"""
        import datetime, threading, queue
        env = self.env.get()
        if not (self._need("received", "الفواتير المستلمة") and self._need("test" if env == "preprod" else "live", "البيئة دي")): return
        win = self._track(tk.Toplevel(self)); win.title("الفواتير المستلمة"); win.geometry("620x420"); win.configure(bg="white"); users_ui.set_icon(win)
        tk.Label(win, text=f"الفواتير المستلمة — الشركة: {self.company.get()}", bg="white", font=(FONT[0], 12, "bold")).pack(pady=(14, 0))
        tk.Label(win, text=f"البيئة: {'الفعلي' if env == 'prod' else 'التجريبي'}", bg="white", fg=GREEN if env == "prod" else ORANGE, font=(FONT[0], 11, "bold")).pack()
        fr = tk.Frame(win, bg="white"); fr.pack(pady=12)
        today = datetime.date.today(); v_to, v_from = tk.StringVar(value=str(today)), tk.StringVar(value=str(today - datetime.timedelta(days=29)))
        tk.Label(fr, text="من تاريخ:", bg="white").grid(row=0, column=3, padx=4); ttk.Entry(fr, textvariable=v_from, width=14, justify="center").grid(row=0, column=2)
        tk.Label(fr, text="إلى تاريخ:", bg="white").grid(row=0, column=1, padx=(14, 4)); ttk.Entry(fr, textvariable=v_to, width=14, justify="center").grid(row=0, column=0)
        tk.Label(win, text="الصيغة: 2026-12-18. أي مدة، والبرنامج بيقسّمها 30 يوم 30 يوم (حد المصلحة) وبيستنى ثانيتين بين كل طلب، فالمدد الطويلة بتاخد وقت.", bg="white", fg="#6b7280", wraplength=560, justify="right").pack(padx=14)
        v_pdf, v_xl, v_items = tk.BooleanVar(value=True), tk.BooleanVar(value=True), tk.BooleanVar(value=False)
        ttk.Checkbutton(win, text="نزّل PDF لكل فاتورة (في فولدر بتاريخ الفاتورة)", variable=v_pdf).pack(anchor="e", padx=30, pady=(10, 2))
        ttk.Checkbutton(win, text="اعمل كمان ملف إكسيل ملخص بالفواتير", variable=v_xl).pack(anchor="e", padx=30)
        ttk.Checkbutton(win, text="وضيف في الإكسيل بنود كل فاتورة (أبطأ)", variable=v_items).pack(anchor="e", padx=30, pady=(2, 0))
        st = tk.Label(win, text="", bg="white", fg="#4f46e5", wraplength=560, justify="right"); st.pack(pady=8, padx=14)
        flag = {"stop": False}; qq = queue.Queue()
        def poll():
            try:
                while True:
                    m = qq.get_nowait()
                    if m is None: return
                    st.config(text=m); self.log(m)
            except queue.Empty: pass
            win.after(400, poll)
        def run():
            try:
                f = datetime.date.fromisoformat(v_from.get().strip()); t = datetime.date.fromisoformat(v_to.get().strip())
            except ValueError: messagebox.showerror("", "التاريخ بالشكل ده: 2026-12-18", parent=win); return
            if f > t: messagebox.showerror("", "تاريخ البداية بعد النهاية.", parent=win); return
            s = self._settings(env)
            try:
                if not self._ready(s): return
            except Exception as e: messagebox.showerror("خطأ", str(e), parent=win); return
            if not (v_pdf.get() or v_xl.get()): messagebox.showinfo("", "اختار PDF أو إكسيل على الأقل.", parent=win); return
            base = os.path.dirname(os.path.abspath(self.xlsx.get())) if self.xlsx.get() else os.path.expanduser("~")
            path = filedialog.askdirectory(parent=win, initialdir=base, title="اختار الفولدر اللي تتنزّل فيه الفواتير المستلمة")
            if not path: return
            flag["stop"] = False; qq.put("جاري التنفيذ...")
            def work():
                try:
                    n, k, p = received.export_received(s, f, t, path, v_xl.get(), v_items.get() and v_xl.get(), v_pdf.get(), lambda m: qq.put(m), lambda: flag["stop"])
                    qq.put(f"✓ خلصت: {n} فاتورة مستلمة" + (f"، نزّلت {k} PDF" if v_pdf.get() else "") + f" ← {p}")
                    if hasattr(os, "startfile"): os.startfile(os.path.dirname(p))
                except Exception as e: qq.put("خطأ: " + str(e))
            threading.Thread(target=work, daemon=True).start(); poll()
        bar = tk.Frame(win, bg="white"); bar.pack(pady=8)
        btn(bar, "📥  ابدأ التنزيل", run, GREEN, "white", True).pack(side="right", padx=6)
        btn(bar, "⏹  وقف", lambda: flag.update(stop=True), "white", "#b91c1c", True).pack(side="right", padx=6); btn(bar, "إغلاق", win.destroy, "white", "#111827", True).pack(side="right", padx=6)

    def _note_ui(self, iid, customer, lines, existing, create, env, uuid=None):
        if not lines: messagebox.showinfo("", "الفاتورة مفيهاش بنود."); return
        win = self._track(tk.Toplevel(self)); win.title("إنشاء إشعار على " + iid); win.geometry("940x560"); win.configure(bg="white"); users_ui.set_icon(win)
        tk.Label(win, text=f"إشعار على الفاتورة {iid} — {customer}", bg="white", font=(FONT[0], 12, "bold"), anchor="e").pack(fill="x", padx=14, pady=(12, 2))
        tk.Label(win, text="اكتب الكمية (والسعر لو هيتغيّر) للأصناف اللي عليها الإشعار. اللي كميته فاضية أو صفر مش هيدخل. الضريبة 14% بتتحسب لوحدها في المحلي.", bg="white", fg="#6b7280", anchor="e", wraplength=900, justify="right").pack(fill="x", padx=14)
        top = tk.Frame(win, bg="white"); top.pack(fill="x", padx=14, pady=8)
        typ, num = tk.StringVar(value="إشعار خصم"), tk.StringVar()
        def auto(*_): num.set(notes.next_number(existing, iid, "CN" if typ.get() == "إشعار خصم" else "DN"))
        ttk.Combobox(top, textvariable=typ, values=("إشعار خصم", "إشعار إضافة"), state="readonly", width=14, justify="right").pack(side="right", padx=6)
        tk.Label(top, text="النوع:", bg="white").pack(side="right")
        ttk.Entry(top, textvariable=num, width=28, justify="center").pack(side="right", padx=(20, 6)); tk.Label(top, text="رقم الإشعار:", bg="white").pack(side="right")
        typ.trace_add("write", auto); auto()
        grid = tk.Frame(win, bg="white"); grid.pack(fill="both", expand=True, padx=14)
        for c, (t_, w_) in enumerate((("الكمية الجديدة", 14), ("سعر الوحدة (ج.م)", 16), ("الكمية الأصلية", 14), ("البيان", 52), ("كود الصنف", 22))):
            tk.Label(grid, text=t_, bg=NAVY, fg="white", font=(FONT[0], 10, "bold"), width=w_, pady=5).grid(row=0, column=c, sticky="nsew", padx=1)
        ents = []
        for n_, ln in enumerate(lines, 1):
            q, p = tk.StringVar(), tk.StringVar(value=str(float(ln["unitValue"]["amountEGP"])))
            tk.Entry(grid, textvariable=q, width=14, justify="center", relief="solid", bd=1).grid(row=n_, column=0, padx=1, pady=1, ipady=3)
            tk.Entry(grid, textvariable=p, width=16, justify="center", relief="solid", bd=1).grid(row=n_, column=1, padx=1, pady=1, ipady=3)
            tk.Label(grid, text=str(float(ln["quantity"])), bg="white", width=14).grid(row=n_, column=2)
            tk.Label(grid, text=ln.get("description", ""), bg="white", anchor="e", width=52).grid(row=n_, column=3)
            tk.Label(grid, text=ln.get("internalCode", ""), bg="white", anchor="e", width=22).grid(row=n_, column=4); ents.append((q, p, ln))
        def go():
            picks = {}
            try:
                for i, (q, p, ln) in enumerate(ents):
                    qt = q.get().strip().replace(",", "")
                    if not qt or float(qt) == 0: continue
                    if float(qt) < 0: raise ValueError("الكمية لازم تكون موجبة")
                    pr = p.get().strip().replace(",", ""); orig_p = float(ln["unitValue"]["amountEGP"])
                    if float(pr) <= 0: raise ValueError("السعر لازم يكون أكبر من صفر")
                    picks[i] = (qt, None if abs(float(pr) - orig_p) < 1e-9 else pr)
            except ValueError as e: messagebox.showerror("بيانات غلط", str(e) if str(e).startswith(("الكمية", "السعر")) else "الكمية والسعر لازم يكونوا أرقام.", parent=win); return
            if not picks: messagebox.showinfo("", "اكتب كمية لصنف واحد على الأقل.", parent=win); return
            nn = num.get().strip()
            if not nn or nn in existing: messagebox.showerror("", "رقم الإشعار فاضي أو موجود قبل كده.", parent=win); return
            over = [ents[i][2].get("internalCode", "") for i, (q, _) in picks.items() if typ.get() == "إشعار خصم" and float(q) > float(ents[i][2]["quantity"])]
            if over and not messagebox.askyesno("تنبيه", "الكمية أكبر من كمية الفاتورة الأصلية للأصناف:\n" + "\n".join(over[:8]) + "\nتكمل؟", parent=win): return
            try: cnt, total = create(typ.get(), nn, picks)
            except Exception as e: messagebox.showerror("خطأ", str(e), parent=win); return
            win.destroy(); self.load(); self.checked = {nn}; self._fill(); self._stats()
            self.log(f"اتعمل {typ.get()} رقم {nn} على {iid} ({cnt} صنف، إجمالي {total:,.2f}) — راجعه ودوس «رفع {'فعلي' if env == 'prod' else 'تجريبي'}»")
        bar = tk.Frame(win, bg="white"); bar.pack(fill="x", padx=14, pady=10)
        btn(bar, "✔  إنشاء الإشعار", go, GREEN, "white", True).pack(side="right", padx=6); btn(bar, "إلغاء", win.destroy, "white", "#111827", True).pack(side="right", padx=6)

    def _copy(self, lines):
        self.clipboard_clear(); self.clipboard_append("\n".join(str(x) for x in lines)); self.update(); self.log(f"اتنسخ {len(lines)} سطر")

    def _chosen(self, env):
        by = self._by(env); return [by[i] for i in (x.internal_id for x in self.inv["preprod"]) if i in self.checked and i in by]

    def _apply(self, env, res):
        by = self._by(env)
        for r in res:
            i = by.get(r["id"])
            if i: i.status = r["status"]; i.uuid = r["uuid"] or i.uuid; i.err = r.get("err", "") if r["status"] != "Valid" else ""
        self._fill()
        try: self.log("اتكتبت النتايج في: " + write_back(self.xlsx.get(), self.inv[env], res))
        except Exception as e: self.log(str(e))

    def _settings(self, env): return self.s_r if env == "prod" else self.s_t

    def _ready(self, s):
        if not s.client_id or not s.secret:
            messagebox.showinfo("", f"اكتب Client ID و Secret للحساب '{s.name}' من 'إعدادات الحساب'"); return False
        return True

    # ---------- الأوامر ----------
    def do_export(self, ids=None):
        """تصدير كامل: كل بيانات الفواتير + كل البنود بأكواد GS1 + حالة التجريبي والفعلي + UUID. الصيغة من امتداد الملف."""
        if not self._need("export", "التصدير"): return
        invs = self.inv["preprod"]
        if not invs: messagebox.showinfo("تصدير", "مفيش فواتير. حمّل ملف الأول."); return
        sel = set(ids) if ids else None
        if not ids and 0 < len(self.checked) < len(invs):
            if messagebox.askyesno("التصدير", f"تصدّر الفواتير المحددة بس ({len(self.checked)})؟\n(لا = تصدّر كل الفواتير {len(invs)})"): sel = set(self.checked)
        import datetime
        f = filedialog.asksaveasfilename(title="تصدير الفواتير", defaultextension=".xlsx", filetypes=exporter.FORMATS,
                                         initialfile=f"{self.company.get()} - فواتير {datetime.datetime.now():%Y-%m-%d_%H%M}.xlsx")
        if not f: return
        try:
            data = exporter.build_full(invs, self._by("prod"), sel); ni, nl = exporter.export_full(f, data, f"{self.company.get()} — الفواتير والبنود")
            self.log(f"اتصدّر {ni} فاتورة و{nl} بند: {f}")
            if messagebox.askyesno("تم التصدير", f"اتصدّر {ni} فاتورة و{nl} بند.\nتفتح الملف دلوقتي؟"):
                try: os.startfile(f)
                except Exception: pass
        except PermissionError: messagebox.showerror("التصدير", "مش قادر أكتب الملف. اقفله لو مفتوح في إكسيل وجرّب تاني.")
        except Exception as e: self.log("خطأ في التصدير: " + str(e)); messagebox.showerror("التصدير", str(e))

    def do_token(self):
        try:
            certs.check_and_install(self.log)
            r = check_token(self.s_t.pkcs11_dll); self.log(r)
            if "✓" in r: messagebox.showinfo("نجاح", "أداة التوقيع الرقمي جاهزة ومتصلة بنجاح على هذا الجهاز.\n\n" + r.replace("التوكين متوصّل ✓", "").strip(" —"))
            else: messagebox.showwarning("التوكين", r)
        except Exception as e: self.log("فحص التوكين: " + str(e)); messagebox.showerror("التوكين", str(e))

    def do_check(self):
        invs = self.inv["preprod"]
        if not invs: self.log("حمّل ملف الفواتير الأول"); return
        bad = [i for i in invs if i.problems]; warn = [i for i in invs if i.warnings]; miss = {c for i in invs for c, _ in i.missing}
        self.log(f"فحص: {len(invs)} فاتورة — جاهزة للإرسال {sum(i.sendable for i in invs)} — فيها مشاكل {len(bad)} — تنبيهات {len(warn)} — أصناف ناقصة GS1: {len(miss)}")
        for i in bad[:20]: self.log(f"  ✗ {i.internal_id}: {' | '.join(i.problems)}")
        for s in (self.s_t, self.s_r):
            ms = [k for k, v in (("Client ID", s.client_id), ("Secret", s.secret_enc), ("RIN", s.issuer_rin), ("كود النشاط", s.activity_code)) if not v]
            self.log(f"  حساب {'الفعلي' if s.env == 'prod' else 'التجريبي'}: " + ("ناقص " + "، ".join(ms) if ms else "البيانات كاملة ✓"))

    def do_json(self):
        if not self._need("test", "معاينة JSON"): return
        sel = self._chosen("preprod") or self.inv["preprod"][:1]
        if not sel: self.log("حمّل الفواتير الأول"); return
        doc = _prep(self.s_t, sel[0].doc); w = self._track(tk.Toplevel(self)); w.title("معاينة JSON — " + sel[0].internal_id); w.geometry("760x640")
        t = tk.Text(w, font=("Consolas", 10)); t.pack(fill="both", expand=True); t.insert("1.0", json.dumps(doc, ensure_ascii=False, indent=2))

    def do_send(self, env):
        if not self._need("test" if env == "preprod" else "live", "الرفع " + ("التجريبي" if env == "preprod" else "الفعلي")): return
        if not self._env_ok(env, "رفع"): return
        s = self._settings(env)
        try:
            if not self._ready(s): return
            sel = [i for i in self._chosen(env) if i.sendable]
            if not sel: messagebox.showinfo("", "اختار فواتير قابلة للإرسال (مش Valid ومفيهاش مشاكل)"); return
            prod = env == "prod"
            if not messagebox.askyesno("تأكيد الإرسال", f"الشركة: {self.company.get()}\nهتبعت {len(sel)} فاتورة على البيئة " +
                                       ("الفعلية (رسمي — هتتسجّل في المصلحة)" if prod else "التجريبية (للتجربة بس)") + "\nتكمل؟",
                                       icon="warning" if prod else "question", default="no" if prod else "yes"): return
            def ask():
                if not self.pins.get(env): self.pins[env] = ask_pin(self)
                return self.pins[env]
            with signer_for(s, ask) as sg: res = send(s, sel, sg, self.log)
            self._apply(env, res)
        except Exception as e:
            self.pins.pop(env, None); self.log("خطأ: " + str(e)); messagebox.showerror("خطأ", str(e))

    def do_status(self, env):
        if not self._need("test" if env == "preprod" else "live", "فحص الحالة " + ("التجريبي" if env == "preprod" else "الفعلي")): return
        if not self._env_ok(env, "فحص حالة"): return
        try:
            s = self._settings(env)
            if not self._ready(s): return
            res = refresh(s, self.inv[env], self.log)
            if res: self._apply(env, res)
        except Exception as e: self.log("خطأ: " + str(e)); messagebox.showerror("خطأ", str(e))

    def do_pdf(self, env, ids=None):
        if not self._need("test" if env == "preprod" else "live", "تنزيل PDF " + ("التجريبي" if env == "preprod" else "الفعلي")): return
        if not self._env_ok(env, "تنزيل PDF"): return
        try:
            s = self._settings(env)
            if not self._ready(s): return
            by = self._by(env); sel = [by[i] for i in ids if i in by] if ids else (self._chosen(env) or self.inv[env])
            base = s.pdf_dir or os.path.join(os.path.dirname(os.path.abspath(self.xlsx.get())), "PDF")
            folder = os.path.join(base, "فعلي" if env == "prod" else "تجريبي")
            res = download_pdfs(s, sel, folder, self.log); ok = sum(1 for r in res if r["status"] == "PDF")
            self.log(f"اتنزّل {ok} ملف PDF في: {folder}  (كل يوم في فولدر بتاريخه)")
            if ok and hasattr(os, "startfile"): os.startfile(folder)
        except Exception as e: self.log("خطأ: " + str(e)); messagebox.showerror("خطأ", str(e))

    # ---------- GS1 ----------
    def gs1_dialog(self, ids=None):
        """نافذة واحدة بكل البنود (أو بنود الفواتير المحددة): اكتب أكواد GS1 لكلهم واحفظ مرة واحدة."""
        if not self._need("gs1", "تعديل GS1"): return
        invs = [i for i in self.inv["preprod"] if not ids or i.internal_id in ids]
        if not invs: messagebox.showinfo("", "حمّل الفواتير الأول"); return
        items, miss = {}, {c for i in invs for c, _ in i.missing}
        for i in invs:
            for ln in i.doc.get("invoiceLines", []):
                c = str(ln.get("internalCode", "")).strip()
                if c and c not in items: items[c] = (ln.get("description", ""), gs1.clean(ln.get("itemCode", "")))
        for i in invs:
            for c, d in i.missing: items.setdefault(c, (d, ""))
        win = self._track(tk.Toplevel(self)); win.title("إكمال / تعديل كود GS1"); win.geometry("1000x640"); win.configure(bg="white")
        users_ui.set_icon(win)
        head = ("أصناف " + (f"{len(ids)} فاتورة محددة" if ids else "كل الفواتير")) + f" — {len(items)} صنف، الناقص GS1: {len(miss)}"
        tk.Label(win, text=head, bg="white", font=(FONT[0], 11, "bold"), anchor="e").pack(fill="x", padx=12, pady=(10, 2))
        tk.Label(win, text="اكتب كود GS1 لكل صنف (أو الصقه). Tab بينقلك للخانة اللي بعدها. بعد ما تخلص دوس «حفظ الكل» مرة واحدة.", bg="white", fg="#6b7280", anchor="e").pack(fill="x", padx=12)
        bar = tk.Frame(win, bg="white"); bar.pack(fill="x", padx=12, pady=6)
        sf, only_miss = tk.StringVar(), tk.BooleanVar(value=bool(miss))
        ttk.Checkbutton(bar, text="الناقص بس", variable=only_miss).pack(side="right", padx=8)
        ttk.Entry(bar, textvariable=sf, width=36, justify="right").pack(side="right"); tk.Label(bar, text="بحث:", bg="white").pack(side="right", padx=4)
        cnt = tk.StringVar(); tk.Label(bar, textvariable=cnt, bg="white", fg="#4f46e5", font=(FONT[0], 10, "bold")).pack(side="left")
        outer = tk.Frame(win, bg="white"); outer.pack(fill="both", expand=True, padx=12)
        cv = tk.Canvas(outer, bg="white", highlightthickness=0); sb = ttk.Scrollbar(outer, command=cv.yview); cv.configure(yscrollcommand=sb.set)
        sb.pack(side="left", fill="y"); cv.pack(side="left", fill="both", expand=True)
        inner = tk.Frame(cv, bg="white"); cv.create_window((0, 0), window=inner, anchor="nw", tags="w")
        inner.bind("<Configure>", lambda e: cv.configure(scrollregion=cv.bbox("all"))); cv.bind("<Configure>", lambda e: cv.itemconfigure("w", width=e.width))
        cv.bind_all("<MouseWheel>", lambda e: cv.yview_scroll(int(-e.delta / 120), "units"))
        win.bind("<Destroy>", lambda e: cv.unbind_all("<MouseWheel>") if e.widget is win else None)
        def suggest_for(code):
            """اقتراح من ملف المنتجات لأقرب كود صنف (للصنف الناقص بس): (نص الاقتراح, GS1) أو None"""
            if code not in miss: return None
            s_ = gs1.suggest(code, builder._SKU2, 1)
            return (f"اقتراح: {s_[0][0]} ← {s_[0][1]}  (اضغط)", s_[0][1]) if s_ else None
        for c, (t_, w) in enumerate((("الحالة", 14), ("كود GS1", 24), ("البيان", 44), ("كود الصنف", 22), ("أقرب صنف في الملف", 30))):
            tk.Label(inner, text=t_, bg=NAVY, fg="white", font=(FONT[0], 10, "bold"), width=w, pady=5).grid(row=0, column=c, sticky="nsew", padx=1, pady=(0, 2))
        rows = {}

        def state(code, v):
            g_ = gs1.clean(v.get())
            if not g_: return ("ناقص", "#fecaca", "#7f1d1d")
            if len(g_) not in (8, 12, 13, 14): return ("طول غلط", "#fde68a", "#92400e")
            if not gs1.check_digit_ok(g_): return ("رقم تحقق؟", "#fde68a", "#92400e")
            return ("✓ تمام" if g_ != items[code][1] else "✓ جديد", "#bbf7d0", "#14532d")

        def refresh_state(code):
            r = rows[code]; t_, bg, fg = state(code, r["v"]); r["st"].config(text=t_, bg=bg, fg=fg)
            ent_bg = "#ffe4e6" if t_ == "ناقص" else "white"; r["e"].config(bg=ent_bg); count()

        def count():
            ch = sum(1 for c, r in rows.items() if gs1.clean(r["v"].get()) != items[c][1] and gs1.clean(r["v"].get()))
            left = sum(1 for r in rows.values() if not gs1.clean(r["v"].get()))
            cnt.set(f"تعديلات هتتحفظ: {ch}   |   لسه ناقص: {left}")

        for n, code in enumerate(sorted(items, key=lambda x: (x not in miss, x)), 1):
            d, g0 = items[code]; v = tk.StringVar(value=g0)
            st = tk.Label(inner, text="", width=14, font=(FONT[0], 9, "bold")); e = tk.Entry(inner, textvariable=v, width=24, justify="center", font=("Consolas", 11), relief="solid", bd=1)
            lc = tk.Label(inner, text=code, bg="white", anchor="e", width=22); ld = tk.Label(inner, text=d, bg="white", anchor="e", width=44, fg="#374151")
            sg = suggest_for(code); ls = tk.Label(inner, text=sg[0] if sg else "", bg="white", fg="#4f46e5", cursor="hand2" if sg else "", width=30, font=(FONT[0], 9, "underline"))
            if sg: ls.bind("<Button-1>", lambda ev, v=v, g_=sg[1]: v.set(g_))
            rows[code] = dict(v=v, e=e, st=st, w=(st, e, ld, lc, ls), n=n)
            v.trace_add("write", lambda *_, c=code: refresh_state(c))
        for code in rows: refresh_state(code)

        def layout(*_):
            q, om, r_ = sf.get().strip().lower(), only_miss.get(), 1
            for code, r in rows.items():
                show = (not q or q in code.lower() or q in str(items[code][0]).lower()) and (not om or not gs1.clean(r["v"].get()) or code in miss and gs1.clean(r["v"].get()) == "")
                for w in r["w"]: w.grid_forget()
                if show:
                    for c, w in enumerate(r["w"]): w.grid(row=r_, column=c, sticky="nsew", padx=1, pady=1, ipady=3)
                    r_ += 1
        sf.trace_add("write", layout); only_miss.trace_add("write", layout); layout(); count()

        def save_all():
            todo = {c: gs1.clean(r["v"].get()) for c, r in rows.items() if gs1.clean(r["v"].get()) and gs1.clean(r["v"].get()) != items[c][1]}
            if not todo: messagebox.showinfo("", "مفيش تعديلات تتحفظ.", parent=win); return
            bad = [c for c, g_ in todo.items() if len(g_) not in (8, 12, 13, 14)]
            if bad: messagebox.showerror("كود غلط", "الأكواد دي طولها مش صحيح (لازم 13 رقم):\n" + "\n".join(bad[:15]), parent=win); return
            chk = [c for c, g_ in todo.items() if not gs1.check_digit_ok(g_)]
            if chk and not messagebox.askyesno("تنبيه", f"{len(chk)} كود مش مطابق لرقم التحقق (ممكن فيه رقم غلط):\n" + "\n".join(chk[:10]) + "\n\nتحفظ الكل برضو؟", parent=win, default="no"): return
            for c, g_ in todo.items(): gs1.save_override(c, g_)
            try: n = gs1.write_to_excel(self.xlsx.get(), todo); self.log(f"GS1: اتحفظ {len(todo)} صنف واتكتبوا في {n} صف في الإكسيل")
            except Exception as e: self.log(f"GS1 اتحفظ في البرنامج بس: {e}")
            win.destroy(); self.load()
        fb = tk.Frame(win, bg="white"); fb.pack(fill="x", padx=12, pady=10)
        tk.Button(fb, text="✓  حفظ الكل", command=save_all, bg=GREEN, fg="white", font=(FONT[0], 11, "bold"), relief="flat", padx=24, pady=8, cursor="hand2").pack(side="right")
        tk.Button(fb, text="✕  إلغاء", command=win.destroy, relief="flat", font=(FONT[0], 11), padx=14, pady=8, cursor="hand2").pack(side="right", padx=10)
        win.transient(self); win.grab_set()


class SettingsDialog(tk.Toplevel):
    """إعدادات الشركة: تبويب للتجريبي وتبويب للفعلي. بيتحفظوا مع بعض ومحدش بيتمسح."""
    FIELDS = (("client_id", "Client ID"), ("secret", "Client Secret"), ("pin", "باسورد التوكين"), ("issuer_rin", "الرقم الضريبي للمُصدر (RIN)"),
              ("issuer_name", "اسم المُصدر"), ("activity_code", "كود النشاط الضريبي"), ("issuer_governate", "المحافظة"), ("issuer_city", "المدينة / المنطقة"),
              ("issuer_street", "الشارع"), ("issuer_building", "رقم المبنى"))

    def __init__(self, app, company, on_done):
        super().__init__(app); self.title(f"إعدادات الحساب — {company}"); self.geometry("720x780"); self.app, self.on_done, self.company = app, on_done, company
        self.vars = {"preprod": {}, "prod": {}}; self.save_pin = {"preprod": tk.BooleanVar(), "prod": tk.BooleanVar()}
        self.profiles = {"preprod": profile_of(company, "preprod"), "prod": profile_of(company, "prod")}
        nb = ttk.Notebook(self); nb.pack(fill="both", expand=True, padx=8, pady=8)
        for env, title in (("preprod", "الحساب التجريبي"), ("prod", "الحساب الفعلي")):
            f = ttk.Frame(nb, padding=10); nb.add(f, text=title); p = self.profiles[env]
            for r, (k, lab) in enumerate(self.FIELDS):
                ttk.Label(f, text=lab).grid(row=r, column=1, sticky="e", padx=6, pady=3)
                v = tk.StringVar(value="" if k in ("secret", "pin") else getattr(p, k, "")); self.vars[env][k] = v
                ttk.Entry(f, textvariable=v, show="*" if k in ("secret", "pin") else "", width=48).grid(row=r, column=0, sticky="we", pady=3)
                if k == "secret": ttk.Label(f, text="✓ محفوظ — سيبه فاضي" if p.secret_enc else "مش محفوظ — اكتبه", foreground="#059669" if p.secret_enc else "#b45309").grid(row=r, column=2, padx=6)
                if k == "pin":
                    self.save_pin[env].set(bool(p.pin_enc))
                    ttk.Checkbutton(f, text="احفظ (مش مناسب لجهاز مشترك)", variable=self.save_pin[env]).grid(row=r, column=2, padx=6)
            f.columnconfigure(0, weight=1)
        try: nb.select(0 if app.env.get() == "preprod" else 1)
        except Exception: pass
        sh = ttk.LabelFrame(self, text="مشترك بين التجريبي والفعلي", padding=8); sh.pack(fill="x", padx=8)
        base = self.profiles["preprod"]; self.shared = {}
        for r, (k, lab, browse) in enumerate((("products_path", "ملف المنتجات (GS1)", "file"), ("pdf_dir", "فولدر حفظ PDF (فاضي = جنب ملف الفواتير)", "dir"), ("pkcs11_dll", "ملف التوكين DLL (اختياري)", "file"))):
            ttk.Label(sh, text=lab).grid(row=r, column=2, sticky="e", padx=6, pady=3); v = tk.StringVar(value=getattr(base, k, "")); self.shared[k] = v
            ttk.Entry(sh, textvariable=v, width=60).grid(row=r, column=1, sticky="we"); ttk.Button(sh, text="اختيار...", command=lambda v=v, b=browse: self._browse(v, b)).grid(row=r, column=0, padx=4)
        sh.columnconfigure(1, weight=1)
        op = ttk.LabelFrame(self, text="خيارات الإرسال (للحساب التجريبي والفعلي معاً)", padding=8); op.pack(fill="x", padx=8, pady=(6, 0))
        self.v_unit = tk.StringVar(value=getattr(base, "unit_type", "MTK")); self.v_dec = tk.StringVar(value=str(getattr(base, "decimals", 5)))
        self.v_sig = tk.StringVar(value=getattr(base, "sig_profile", "F")); self.v_fb = tk.BooleanVar(value=getattr(base, "sig_fallback", True))
        ttk.Label(op, text="وحدة القياس").grid(row=0, column=3, padx=6, sticky="e")
        ttk.Combobox(op, textvariable=self.v_unit, values=("MTK", "M"), state="readonly", width=8).grid(row=0, column=2)
        ttk.Label(op, text="(MTK متر مربع — الصح للبلاط | M متر طولي)").grid(row=0, column=1, sticky="e")
        ttk.Label(op, text="خانات الأرقام").grid(row=1, column=3, padx=6, sticky="e")
        ttk.Combobox(op, textvariable=self.v_dec, values=("5", "2"), state="readonly", width=8).grid(row=1, column=2)
        ttk.Label(op, text="شكل التوقيع الأساسي").grid(row=2, column=3, padx=6, sticky="e")
        ttk.Combobox(op, textvariable=self.v_sig, values=("F", "G"), state="readonly", width=8).grid(row=2, column=2)
        ttk.Label(op, text="(F شكلنا | G شكل البرنامج القديم)").grid(row=2, column=1, sticky="e")
        ttk.Checkbutton(op, text="لو المصلحة رفضت التوقيع جرّب الشكل التاني أوتوماتيك", variable=self.v_fb).grid(row=3, column=1, columnspan=3, sticky="e")
        bb = ttk.Frame(self, padding=8); bb.pack(fill="x")
        ttk.Button(bb, text="حفظ", command=self.save).pack(side="left"); ttk.Button(bb, text="حذف الشركة", command=self.delete).pack(side="left", padx=8)
        ttk.Button(bb, text="إلغاء", command=self.destroy).pack(side="left")

    def _browse(self, v, kind):
        p = filedialog.askdirectory(parent=self) if kind == "dir" else filedialog.askopenfilename(parent=self)
        if p: v.set(p)

    def save(self):
        for env, p in self.profiles.items():
            for k, v in self.vars[env].items():
                val = v.get().strip()
                if k == "secret":
                    if val: p.secret = val
                elif k == "pin":
                    if self.save_pin[env].get():
                        if val: p.pin = val
                    else: p.pin_enc = ""
                else: setattr(p, k, val)
            for k, v in self.shared.items(): setattr(p, k, v.get().strip())
            p.unit_type = self.v_unit.get(); p.decimals = int(self.v_dec.get()); p.sig_profile = self.v_sig.get(); p.sig_fallback = bool(self.v_fb.get())
            p.save()
        self.app.log("تم حفظ بيانات الشركة: " + self.company); self.destroy(); self.on_done(self.company)

    def delete(self):
        if len(companies()) <= 1: messagebox.showinfo("", "لازم تفضل شركة واحدة على الأقل", parent=self); return
        if not messagebox.askyesno("حذف", f"تحذف الشركة '{self.company}' وكل بياناتها المحفوظة؟", parent=self, default="no"): return
        for p in self.profiles.values(): Settings.delete(p.name)
        self.destroy(); self.on_done("")


def _already_running():
    """Windows: mutex اسمه ثابت. لو موجود يبقى البرنامج شغال بالفعل."""
    if os.name != "nt": return False
    try:
        import ctypes
        h = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\EtaInvoicing_MHN_SingleInstance")
        globals()["_MUTEX"] = h
        return ctypes.windll.kernel32.GetLastError() == 183          # ERROR_ALREADY_EXISTS
    except Exception: return False


def main():
    if _already_running():
        r = tk.Tk(); r.withdraw()
        messagebox.showinfo("البرنامج شغال", "البرنامج مفتوح بالفعل على الجهاز ده.\nشوفه في شريط المهام (الأسفل) أو اقفله الأول.")
        r.destroy(); return
    App().mainloop()
