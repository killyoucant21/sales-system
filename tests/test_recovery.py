import pytest


def test_recovery_key(tmp_path):
    from sales import db, services as sv, recovery
    db.init("sqlite:///" + str(tmp_path / "s.db"))
    sv.create_user("mh", "1234", is_admin=True); sv.create_user("emp", "1234")
    admin, emp = sv.login("mh", "1234"), sv.login("emp", "1234")
    with pytest.raises(PermissionError): recovery.create(emp)
    key = recovery.create(admin); assert recovery.exists() and len(key) == 23
    assert key not in str(sv.get_setting("recovery_hash"))
    with pytest.raises(ValueError): recovery.reset_admin_password("WRONG-KEY", "mh", "newpass1")
    with pytest.raises(ValueError): recovery.reset_admin_password(key, "emp", "newpass1")      # مش أدمن
    recovery.reset_admin_password(key.lower().replace("-", " "), "mh", "newpass1")
    assert sv.login("mh", "newpass1") and not recovery.exists()
    with pytest.raises(ValueError): recovery.reset_admin_password(key, "mh", "again123")         # مرة واحدة بس
    k2 = recovery.create(sv.login("mh", "newpass1"))
    for _ in range(5):
        with pytest.raises(ValueError): recovery.reset_admin_password("AAAAA", "mh", "x123456")
    with pytest.raises(ValueError, match="جرّب تاني"): recovery.reset_admin_password(k2, "mh", "x123456")  # مقفول
