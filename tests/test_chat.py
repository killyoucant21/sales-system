import pytest
from sales import db, services as sv, chat


@pytest.fixture
def app(tmp_path):
    db.init(f"sqlite:///{tmp_path}/s.db")
    sv.create_user("mh", "1234", is_admin=True, full_name="محمد")
    sv.create_user("hossam", "1234", full_name="حسام")
    yield


def _ids():
    u = {p["username"]: p["id"] for p in chat.users()}
    return u["mh"], u["hossam"]


def test_send_and_conversation(app):
    mh, ho = _ids()
    chat.send(ho, mh, "رسالة 1"); chat.send(ho, mh, "رسالة 2"); chat.send(mh, ho, "رد")
    conv = chat.conversation(mh, ho)
    assert [c["body"] for c in conv] == ["رسالة 1", "رسالة 2", "رد"]
    assert conv[0]["mine"] is False and conv[2]["mine"] is True


def test_unread_and_mark_read(app):
    mh, ho = _ids()
    chat.send(ho, mh, "1"); chat.send(ho, mh, "2")
    assert chat.unread_total(mh) == 2
    assert chat.unread_by_peer(mh) == {ho: 2}
    chat.mark_read(mh, ho)
    assert chat.unread_total(mh) == 0


def test_cannot_send_self(app):
    mh, _ = _ids()
    with pytest.raises(ValueError): chat.send(mh, mh, "hi")
    with pytest.raises(ValueError): chat.send(mh, _ids()[1], "   ")
