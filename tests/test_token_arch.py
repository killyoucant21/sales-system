import os, sys, stat, textwrap
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "eta_legacy"))


def _pe(path, machine):
    b = bytearray(512); b[0:2] = b"MZ"; b[0x3C:0x40] = (128).to_bytes(4, "little"); b[128:132] = b"PE\0\0"
    b[132:134] = machine.to_bytes(2, "little"); open(path, "wb").write(bytes(b))


def test_pe_bits_and_preference(tmp_path, monkeypatch):
    from eta import token as t
    a32, a64 = tmp_path / "eps2003csp11.dll", tmp_path / "x" / "eps2003csp11.dll"
    a64.parent.mkdir(); _pe(a32, 0x14C); _pe(a64, 0x8664)
    assert t.pe_bits(a32) == 32 and t.pe_bits(a64) == 64
    monkeypatch.setattr(t, "_system_dirs", lambda: [str(tmp_path), str(a64.parent)])
    monkeypatch.setattr(t, "process_bits", lambda: 64)
    assert t.resolve_dll("") == (str(a64), 64)                  # برنامج 64 → يختار الـ 64
    monkeypatch.setattr(t, "process_bits", lambda: 32)
    assert t.resolve_dll("") == (str(a32), 32)                  # برنامج 32 → يختار الـ 32


import pytest


@pytest.mark.skipif(os.name == "nt", reason="السكريبت الوهمي للمساعد بيشتغل على لينكس بس")
def test_remote_helper_used_on_mismatch(tmp_path, monkeypatch):
    from eta import token as t
    dll = tmp_path / "eps2003csp11.dll"; _pe(dll, 0x14C)
    fake = tmp_path / "fake.py"
    fake.write_text(textwrap.dedent('''
        import sys, json
        for line in sys.stdin:
            r = json.loads(line)
            if r["op"] == "open":
                print(json.dumps({"ok": r["pin"] == "1234", "cert": "c0ffee", "pin": r["pin"] != "1234", "err": "PIN غلط"}), flush=True)
            elif r["op"] == "sign": print(json.dumps({"ok": True, "sig": r["data"][::-1]}), flush=True)
            elif r["op"] == "check": print(json.dumps({"ok": True, "text": "التوكين متوصّل"}), flush=True)
            else: print(json.dumps({"ok": True}), flush=True); break
    '''), encoding="utf-8")
    exe = tmp_path / "VeneziaSigner32.exe"; exe.write_text(f"#!/bin/sh\nexec {sys.executable} {fake}\n"); exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setattr(t, "process_bits", lambda: 64)
    monkeypatch.setattr(t, "helper_exe", lambda bits: str(exe) if bits == 32 else None)
    with t.TokenSigner(str(dll), "1234") as sg:
        assert sg.remote and sg.cert_der == bytes.fromhex("c0ffee")
        assert sg.sign(bytes.fromhex("0102")) == bytes.fromhex("2010")
    import pytest
    with pytest.raises(t.PinError):
        with t.TokenSigner(str(dll), "0000"): pass
    assert "المساعد" in t.check_token(str(dll))
    monkeypatch.setattr(t, "helper_exe", lambda bits: None)
    with pytest.raises(t.ArchMismatch):
        with t.TokenSigner(str(dll), "1234"): pass
