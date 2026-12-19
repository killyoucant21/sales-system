import os
from .settings import Settings
from .builder import load_invoices
from .engine import send, refresh, write_tsv, download_pdfs, check_env
from .token import signer_for
from .pin import ask_pin, confirm

HDR = "#cols\tرقم الفاتورة\tحالة الضرائب\tكود الضرائب (UUID)\tرقم الإرسال (Submission ID)\tأخطاء / ملاحظات الرد\n"

def _fail(out, msg):
    with open(out, "w", encoding="utf-8", newline="") as f:
        f.write(HDR + "\tError\t\t\t" + msg.replace("\n", " ").replace("\t", " ") + "\n")

def run(argv):
    """EtaInvoicing.exe --cli send|refresh|pdf <xlsx> <results.tsv> [اسم الحساب] [فولدر PDF]   (بيستخدمه إكسيل)"""
    mode, xlsx, out = argv[2], argv[3], argv[4]
    prof = argv[5] if len(argv) > 5 else ""
    pdfdir = argv[6] if len(argv) > 6 else ""
    try:
        s = Settings.get(prof) if prof else Settings.load()
        if not s.client_id or not s.secret: _fail(out, f"افتح البرنامج واكتب Client ID و Secret للحساب '{s.name}'"); return 2
        invs = load_invoices(xlsx, s)
        if mode == "refresh":
            res = refresh(s, invs, lambda m: None)
        elif mode == "pdf":
            folder = pdfdir or s.pdf_dir or os.path.join(os.path.dirname(os.path.abspath(xlsx)), "PDF")
            res = download_pdfs(s, invs, folder, lambda m: None)
        else:
            check_env(s)
            todo = [i for i in invs if i.status not in ("Valid", "Submitted")]
            n = sum(1 for i in todo if not i.problems); prod = s.env == "prod"
            env_name = "الفعلية (رسمي — هتتسجّل في المصلحة)" if prod else "التجريبية (للتجربة بس)"
            if not confirm(f"الحساب: {s.name}\nهتبعت {n} فاتورة على البيئة {env_name}.\nتكمل؟", danger=prod):
                _fail(out, "اتلغى الإرسال"); return 3
            with signer_for(s, ask_pin) as sg:
                res = send(s, todo, sg, lambda m: None)
        write_tsv(out, invs, res); return 0
    except Exception as e:
        _fail(out, f"{type(e).__name__}: {e}"); return 1
