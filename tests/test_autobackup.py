import os


def test_autobackup(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "app"))
    from sales import db, services as sv, autobackup as ab
    db.init("sqlite:///" + db.db_path())
    sv.create_user("mh", "1234", is_admin=True)
    sv.set_settings({"backup_dir": str(tmp_path / "bk"), "backup_keep": "30"})
    assert ab.due()
    p = ab.tick("mh"); assert p and os.path.exists(p) and os.path.getsize(p) > 0
    assert not ab.due() and ab.tick("mh") is None          # مرة واحدة في اليوم
    import sqlite3
    c = sqlite3.connect(p); assert c.execute("select count(*) from users").fetchone()[0] == 1; c.close()
    old = tmp_path / "bk" / "sales_2000-01-01_0000.db"; old.write_bytes(b"x"); os.utime(old, (0, 0))
    ab.run_now("mh"); assert not old.exists()             # الأقدم من 30 يوم اتشالت
