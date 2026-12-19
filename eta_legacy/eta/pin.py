import os
def ask_pin(parent=None):
    if os.environ.get("ETA_PIN"): return os.environ["ETA_PIN"]
    try:
        import tkinter as tk
        from tkinter import simpledialog
        root = parent
        if root is None: root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
        pin = simpledialog.askstring("التوكين", "اكتب باسورد (PIN) التوكين:", show="*", parent=root)
        if parent is None: root.destroy()
        return pin
    except Exception:
        import getpass; return getpass.getpass("PIN التوكين: ")


def confirm(msg, danger=False):
    """نافذة تأكيد قبل الإرسال (الفعلي: التحذير أقوى والاختيار الافتراضي 'لا')"""
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk(); root.withdraw(); root.attributes("-topmost", True)
        ok = messagebox.askyesno("تأكيد الإرسال", msg, icon="warning" if danger else "question",
                                 default="no" if danger else "yes", parent=root)
        root.destroy(); return ok
    except Exception:
        return input(msg + " (y/n): ").strip().lower() == "y"
