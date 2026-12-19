import tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from . import auth, images, greeting
from .settings import companies


def set_icon(win):
    """أيقونة البرنامج (لوجو فينيسيا) بدل الريشة الافتراضية"""
    try: win._ico = tk.PhotoImage(file=images.asset("app_icon.png")); win.iconphoto(True, win._ico)
    except Exception: pass


def _modal(parent, title, w, h):
    """نافذة حوار. لو النافذة الرئيسية مخبية (وقت الدخول) مننفعش transient وإلا ويندوز بيخبيها كمان"""
    d = tk.Toplevel(parent); d.title(title); d.resizable(False, False)
    x, y = (d.winfo_screenwidth() - w) // 2, (d.winfo_screenheight() - h) // 3; d.geometry(f"{w}x{h}+{x}+{y}")
    try:
        if parent.winfo_viewable(): d.transient(parent)
    except Exception: pass
    d.update_idletasks(); d.deiconify(); d.lift(); d.attributes("-topmost", True); d.after(300, lambda: d.attributes("-topmost", False))
    set_icon(d); d.focus_force(); d.grab_set(); return d


def _show_me(d):
    try: d._me = tk.PhotoImage(file=images.my_photo_path(images.ME_LOGIN_H)); d._melbl.config(image=d._me)
    except Exception: pass


def _change_photo(d):
    f = filedialog.askopenfilename(parent=d, title="اختار صورتك", filetypes=[("صور", "*.png *.jpg *.jpeg *.bmp *.gif *.webp"), ("كل الملفات", "*.*")])
    if not f: return
    try: images.set_image("__me__", f, images.ME_H); _show_me(d)
    except Exception as e: messagebox.showerror("الصورة", f"مقدرتش أفتح الصورة: {e}", parent=d)


def _header(d, sub):
    """صورتك + العنوان عربي/إنجليزي + سطر تعليمات (مشترك بين شاشة الدخول وإنشاء الأدمن)"""
    d._melbl = tk.Label(d, bd=0); d._melbl.pack(pady=(16, 6)); _show_me(d)
    tk.Label(d, text="منظومة إرسال الفواتير الإلكترونية", font=("Segoe UI", 15, "bold")).pack(fill="x", padx=24)
    tk.Label(d, text="ETA E-Invoicing Dispatch System", font=("Segoe UI", 11, "bold"), fg="#4f46e5").pack(fill="x", padx=24, pady=(0, 2))
    tk.Label(d, text=sub, fg="#6b7280").pack(fill="x", padx=24, pady=(4, 12))


def login(root, fail_limit=5):
    """بيرجع (name, user_dict) أو None. أول مرة: بيعمل حساب الأدمن."""
    try: users = auth.load()
    except ValueError as e: messagebox.showerror("المستخدمين", str(e) + "\nاتواصل مع الأدمن / رجّع نسخة الملف users.etausers", parent=root); return None
    res = {}
    if users is None:
        d = _modal(root, "إنشاء حساب الأدمن  |  Create Admin", 480, 790); _header(d, "أول تشغيل: أنشئ حساب الأدمن (إنت المسؤول)")
        n, p1, p2 = tk.StringVar(value="admin"), tk.StringVar(), tk.StringVar()
        for t, v, s in (("اسم الأدمن", n, ""), ("كلمة المرور (6 حروف على الأقل)", p1, "*"), ("أعد كتابة كلمة المرور", p2, "*")):
            tk.Label(d, text=t, anchor="center", font=("Segoe UI", 11, "bold"), fg="#374151").pack(fill="x", padx=24); ttk.Entry(d, textvariable=v, show=s, justify="center", font=("Segoe UI", 16, "bold")).pack(fill="x", padx=24, pady=(2, 10), ipady=6)

        def ok(_=None):
            if not n.get().strip() or p1.get() != p2.get(): messagebox.showerror("خطأ", "الاسم فاضي أو كلمتين المرور مش متطابقين", parent=d); return
            try: auth.save({n.get().strip(): auth.make_user(p1.get(), "admin")})
            except ValueError as e: messagebox.showerror("خطأ", str(e), parent=d); return
            res["u"] = (n.get().strip(), auth.load()[n.get().strip()]); d.destroy()
        bar = tk.Frame(d); bar.pack(fill="x", padx=24, pady=8)
        tk.Button(bar, text="✓  إنشاء ودخول", command=ok, bg="#4f46e5", fg="white", font=("Segoe UI", 11, "bold"), relief="flat", padx=18, pady=8).pack(side="left")
        tk.Button(bar, text="✕  إلغاء وخروج", command=d.destroy, relief="flat", font=("Segoe UI", 11), padx=10, pady=8).pack(side="right")
        d.bind("<Return>", ok); d.protocol("WM_DELETE_WINDOW", d.destroy); root.wait_window(d); return res.get("u")
    d = _modal(root, "التحقق من كلمة المرور  |  Login", 480, 720); n, p, tries = tk.StringVar(), tk.StringVar(), [0]
    if len(users) == 1: n.set(next(iter(users)))
    _header(d, "يرجى إدخال اسم المستخدم وكلمة المرور للمتابعة")
    d.option_add("*TCombobox*Listbox.font", ("Segoe UI", 16, "bold")); d.option_add("*TCombobox*Listbox.justify", "center")
    tk.Label(d, text="👤  اسم المستخدم", anchor="center", font=("Segoe UI", 11, "bold"), fg="#374151").pack(fill="x", padx=24)
    e1 = ttk.Combobox(d, textvariable=n, values=list(users), justify="center", font=("Segoe UI", 16, "bold")); e1.pack(fill="x", padx=24, pady=(2, 12), ipady=6)
    tk.Label(d, text="🔒  كلمة المرور", anchor="center", font=("Segoe UI", 11, "bold"), fg="#374151").pack(fill="x", padx=24)
    e2 = ttk.Entry(d, textvariable=p, show="*", justify="center", font=("Segoe UI", 16, "bold")); e2.pack(fill="x", padx=24, pady=(2, 18), ipady=6)

    def ok(_=None):
        u = auth.verify(users, n.get().strip(), p.get())
        if u: res["u"] = (n.get().strip(), u); d.destroy(); return
        tries[0] += 1; p.set("")
        if tries[0] >= fail_limit: messagebox.showerror("دخول", "محاولات كتير غلط. البرنامج هيقفل.", parent=d); d.destroy(); return
        messagebox.showerror("دخول", f"الاسم أو كلمة المرور غلط ({tries[0]}/{fail_limit})", parent=d)
    bar = tk.Frame(d); bar.pack(fill="x", padx=24)
    tk.Button(bar, text="✓  تسجيل الدخول", command=ok, bg="#4f46e5", fg="white", font=("Segoe UI", 11, "bold"), relief="flat", padx=18, pady=8).pack(side="left")
    tk.Button(bar, text="✕  إلغاء وخروج", command=d.destroy, relief="flat", font=("Segoe UI", 11), padx=10, pady=8).pack(side="right")
    tk.Button(d, text="🖼  تغيير الصورة", command=lambda: _change_photo(d), relief="flat", fg="#6b7280", cursor="hand2").pack(pady=(10, 0))
    d.bind("<Return>", ok); (e2 if n.get() else e1).focus_set()
    d.protocol("WM_DELETE_WINDOW", d.destroy); root.wait_window(d); return res.get("u")


def welcome(root, name, ms=4200):
    """شاشة ترحيب بعد الدخول: العبارة الأولى ← التانية ← صورتك ← يفتح البرنامج. أي ضغطة أو مفتاح بتتخطاها."""
    w = tk.Toplevel(root); w.title("أهلاً بك"); w.configure(bg="#1e1b4b"); w.resizable(False, False)
    W, H = 640, 640; w.geometry(f"{W}x{H}+{(w.winfo_screenwidth() - W) // 2}+{max(10, (w.winfo_screenheight() - H) // 3)}")
    set_icon(w); w.attributes("-topmost", True); w.lift(); w.focus_force()
    tk.Label(w, text="أهلاً، " + name, bg="#1e1b4b", fg="#c7cdf5", font=("Segoe UI", 13)).pack(pady=(26, 10))
    l1 = tk.Label(w, text="", bg="#1e1b4b", fg="#fde68a", font=("Segoe UI", 20, "bold"), wraplength=580); l1.pack(pady=6)
    l2 = tk.Label(w, text="", bg="#1e1b4b", fg="white", font=("Segoe UI", 16), wraplength=580); l2.pack(pady=6)
    ph = tk.Label(w, bg="#1e1b4b", bd=0); ph.pack(pady=14)
    state = {}

    def show_photo():
        try: state["img"] = tk.PhotoImage(file=images.my_photo_path(images.ME_LOGIN_H)); ph.config(image=state["img"])
        except Exception: pass
    w.after(150, lambda: l1.config(text=greeting.LINE1))
    w.after(1300, lambda: l2.config(text=greeting.line2()))
    w.after(2300, show_photo)
    w.after(ms, lambda: w.winfo_exists() and w.destroy())
    for ev in ("<Button-1>", "<Key>"): w.bind(ev, lambda e: w.destroy())
    root.wait_window(w)


def edit_greeting(root):
    """نافذة تعديل العبارة التانية. بترجع النص الجديد (ممكن فاضي) أو None لو اتلغت"""
    d = _modal(root, "تعديل العبارة", 560, 270); res = {}
    tk.Label(d, text=greeting.LINE1, font=("Segoe UI", 12, "bold"), fg="#059669").pack(pady=(18, 2))
    tk.Label(d, text="(العبارة دي ثابتة)", fg="#6b7280").pack()
    tk.Label(d, text="اكتب العبارة التانية (سيبها فاضية لو مش عايز):", anchor="e").pack(fill="x", padx=24, pady=(14, 2))
    v = tk.StringVar(value=greeting.line2()); e = ttk.Entry(d, textvariable=v, justify="right", font=("Segoe UI", 12)); e.pack(fill="x", padx=24); e.focus_set(); e.select_range(0, "end")

    def ok(_=None): res["t"] = v.get(); d.destroy()
    bar = tk.Frame(d); bar.pack(fill="x", padx=24, pady=18)
    tk.Button(bar, text="✓  حفظ", command=ok, bg="#4f46e5", fg="white", font=("Segoe UI", 11, "bold"), relief="flat", padx=22, pady=7).pack(side="left")
    tk.Button(bar, text="✕  إلغاء", command=d.destroy, relief="flat", font=("Segoe UI", 11), padx=12, pady=7).pack(side="right")
    d.bind("<Return>", ok); root.wait_window(d); return res.get("t")


def change_password(root, name):
    users = auth.load(); old = simpledialog.askstring("تغيير الباسورد", "الباسورد الحالي:", show="*", parent=root)
    if old is None: return
    if not auth.verify(users, name, old): messagebox.showerror("خطأ", "الباسورد الحالي غلط", parent=root); return
    new = simpledialog.askstring("تغيير الباسورد", "الباسورد الجديد (6 حروف+):", show="*", parent=root)
    if not new or new != simpledialog.askstring("تغيير الباسورد", "أعد كتابته:", show="*", parent=root): messagebox.showerror("خطأ", "مش متطابق أو فاضي", parent=root); return
    try: auth.set_password(users, name, new); auth.save(users); messagebox.showinfo("تم", "اتغير الباسورد", parent=root)
    except ValueError as e: messagebox.showerror("خطأ", str(e), parent=root)


class UsersDialog(tk.Toplevel):
    """إدارة المستخدمين (للأدمن بس)"""
    def __init__(self, app):
        super().__init__(app); self.title("إدارة المستخدمين"); self.geometry("640x480"); self.transient(app); self.users = auth.load() or {}
        self.lb = tk.Listbox(self, height=8, font=("Segoe UI", 11)); self.lb.pack(fill="x", padx=10, pady=10)
        bar = ttk.Frame(self); bar.pack(fill="x", padx=10)
        for t, c in (("مستخدم جديد", self.add), ("تعديل الصلاحيات", self.edit), ("تغيير باسوورد مستخدم", self.reset), ("حذف", self.delete)): ttk.Button(bar, text=t, command=c).pack(side="right", padx=4)
        self.info = tk.Label(self, justify="right", anchor="e", fg="#374151", wraplength=600); self.info.pack(fill="x", padx=12, pady=10); self.lb.bind("<<ListboxSelect>>", lambda e: self.show()); self.fill()

    def fill(self):
        self.lb.delete(0, "end")
        for n, u in self.users.items(): self.lb.insert("end", f"{n}   —   {'أدمن' if auth.is_admin(u) else 'مستخدم'}")

    def cur(self):
        s = self.lb.curselection(); return list(self.users)[s[0]] if s else None

    def show(self):
        n = self.cur()
        if not n: return
        u = self.users[n]
        if auth.is_admin(u): self.info.config(text="أدمن: كل الصلاحيات على كل الشركات"); return
        cs = "كل الشركات" if u["companies"] == "*" else "، ".join(u["companies"]) or "ولا شركة"
        ps = auth.perms_of(u)
        self.info.config(text="الصلاحيات:\n" + "\n".join(("✔ " if k in ps else "✘ ") + t for k, t, _ in auth.PERMS) + "\nالشركات: " + cs, justify="right")

    def _store(self): auth.save(self.users); self.fill()

    def add(self):
        n = simpledialog.askstring("مستخدم جديد", "اسم المستخدم:", parent=self)
        if not n or not n.strip(): return
        n = n.strip()
        if n in self.users: messagebox.showerror("خطأ", "الاسم موجود", parent=self); return
        pw = simpledialog.askstring("مستخدم جديد", "الباسورد (6 حروف+):", show="*", parent=self)
        try: self.users[n] = auth.make_user(pw or "")
        except ValueError as e: messagebox.showerror("خطأ", str(e), parent=self); return
        self._store(); self.edit(n)

    def edit(self, n=None):
        n = n if isinstance(n, str) else self.cur()
        if not n: return
        u = self.users[n]
        if auth.is_admin(u): messagebox.showinfo("أدمن", "الأدمن عنده كل الصلاحيات", parent=self); return
        d = _modal(self, "صلاحيات " + n, 520, 760)
        ttk.Label(d, text="علّم على اللي المستخدم ده يقدر يشتغل بيه. اللي مش معلّم بيتخفى من عنده ومينفعش يعمله.\n(تغيير الباسورد وفتح الملف وفحص وتطابق متاحين دايمًا. المستخدمين والعبارة للأدمن بس.)", justify="right", wraplength=480).pack(anchor="e", padx=14, pady=8)
        have = auth.perms_of(u); pv = {}
        for k, t, _ in auth.PERMS:
            pv[k] = tk.BooleanVar(value=k in have); ttk.Checkbutton(d, text=t, variable=pv[k]).pack(anchor="e", padx=14, pady=1)
        allv = tk.BooleanVar(value=u["companies"] == "*"); ttk.Checkbutton(d, text="كل الشركات", variable=allv).pack(anchor="e", padx=14, pady=(12, 2))
        cl = companies(); lb = tk.Listbox(d, selectmode="multiple", height=6, exportselection=False); lb.pack(fill="x", padx=14, pady=4)
        for i, c in enumerate(cl):
            lb.insert("end", c)
            if u["companies"] != "*" and c in u["companies"]: lb.selection_set(i)

        def ok():
            u["perms"] = [k for k, v in pv.items() if v.get()]; u["pv"] = 2; u["companies"] = "*" if allv.get() else [cl[i] for i in lb.curselection()]
            self._store(); self.show(); d.destroy()
        ttk.Button(d, text="حفظ", command=ok).pack(pady=12)

    def reset(self):
        n = self.cur()
        if not n: return
        pw = simpledialog.askstring("باسورد جديد", f"باسورد جديد لـ {n}:", show="*", parent=self)
        try: auth.set_password(self.users, n, pw or ""); self._store(); messagebox.showinfo("تم", "اتغير", parent=self)
        except ValueError as e: messagebox.showerror("خطأ", str(e), parent=self)

    def delete(self):
        n = self.cur()
        if not n: return
        if auth.is_admin(self.users[n]) and len(auth.admins(self.users)) <= 1: messagebox.showerror("خطأ", "مينفعش تحذف آخر أدمن", parent=self); return
        if messagebox.askyesno("حذف", f"تحذف {n}؟", parent=self, default="no"): del self.users[n]; self._store(); self.info.config(text="")
