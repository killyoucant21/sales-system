"""مساعد التوقيع: بيتبني نسخة 32-bit ونسخة 64-bit (VeneziaSigner32.exe / VeneziaSigner64.exe).
البرنامج الأساسي بيشغّله لوحده لو ملف التوكن على الجهاز نسخته مختلفة عن البرنامج — من غير شاشة.
البروتوكول: سطر JSON داخل ← سطر JSON طالع."""
import os, sys, json
os.environ["VENEZIA_SIGNER_LOCAL"] = "1"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from eta.token import TokenSigner, PinError, check_token   # noqa: E402


def main():
    sg = None
    for line in sys.stdin:
        try:
            r = json.loads(line); op = r.get("op")
            if op == "open":
                sg = TokenSigner(r["dll"], r["pin"], r.get("thumb", "")).__enter__()
                out = dict(ok=True, cert=sg.cert_der.hex())
            elif op == "sign":
                out = dict(ok=True, sig=sg.sign(bytes.fromhex(r["data"])).hex())
            elif op == "check":
                out = dict(ok=True, text=check_token(r.get("dll", "")))
            elif op == "close":
                if sg: sg.__exit__(None, None, None)
                print(json.dumps(dict(ok=True)), flush=True); return
            else:
                out = dict(ok=False, err=f"أمر مش معروف: {op}")
        except PinError as e:
            out = dict(ok=False, pin=True, err=str(e))
        except Exception as e:
            out = dict(ok=False, err=str(e))
        print(json.dumps(out, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
