"""شات داخلي بسيط بين المستخدمين — رسائل متخزّنة ومشتركة بين كل الأجهزة على نفس قاعدة البيانات."""
from __future__ import annotations
import datetime as dt
from sqlalchemy import select, or_, and_, func, update
from . import db
from .models import ChatMessage, User


def users(exclude_id=None):
    """كل المستخدمين المفعّلين (للاختيار في الشات)."""
    with db.session() as s:
        st = select(User).where(User.active == True).order_by(User.full_name, User.username)  # noqa
        return [dict(id=u.id, name=u.full_name or u.username, username=u.username, is_admin=u.is_admin)
                for u in s.scalars(st) if u.id != exclude_id]


def send(sender_id, recipient_id, body):
    body = (body or "").strip()
    if not body: raise ValueError("اكتب رسالة")
    if sender_id == recipient_id: raise ValueError("ماينفعش تبعت لنفسك")
    with db.session() as s:
        m = ChatMessage(sender_id=sender_id, recipient_id=recipient_id, body=body)
        s.add(m); s.commit(); return m.id


def conversation(user_id, peer_id, limit=300):
    """رسائل الاتنين مع بعض بالترتيب الزمني."""
    with db.session() as s:
        st = (select(ChatMessage).where(or_(
                and_(ChatMessage.sender_id == user_id, ChatMessage.recipient_id == peer_id),
                and_(ChatMessage.sender_id == peer_id, ChatMessage.recipient_id == user_id)))
              .order_by(ChatMessage.created_at).limit(limit))
        return [dict(id=m.id, mine=(m.sender_id == user_id), body=m.body, at=m.created_at, read=bool(m.read_at))
                for m in s.scalars(st)]


def mark_read(user_id, peer_id):
    """علّم رسائل الطرف التاني كمقروءة."""
    with db.session() as s:
        s.execute(update(ChatMessage).where(ChatMessage.recipient_id == user_id, ChatMessage.sender_id == peer_id,
                                            ChatMessage.read_at.is_(None)).values(read_at=dt.datetime.now()))
        s.commit()


def unread_total(user_id):
    with db.session() as s:
        return int(s.scalar(select(func.count(ChatMessage.id)).where(
            ChatMessage.recipient_id == user_id, ChatMessage.read_at.is_(None))) or 0)


def unread_by_peer(user_id):
    """{peer_id: عدد غير المقروء} — لإظهار البادچ جنب كل مستخدم."""
    with db.session() as s:
        rows = s.execute(select(ChatMessage.sender_id, func.count(ChatMessage.id)).where(
            ChatMessage.recipient_id == user_id, ChatMessage.read_at.is_(None)).group_by(ChatMessage.sender_id)).all()
        return {sid: int(n) for sid, n in rows}


def last_times(user_id):
    """{peer_id: آخر وقت رسالة} — لترتيب المستخدمين بالأحدث."""
    out = {}
    with db.session() as s:
        rows = s.execute(select(ChatMessage.sender_id, ChatMessage.recipient_id, ChatMessage.created_at).where(
            or_(ChatMessage.sender_id == user_id, ChatMessage.recipient_id == user_id))).all()
    for sid, rid, at in rows:
        peer = rid if sid == user_id else sid
        if peer not in out or at > out[peer]: out[peer] = at
    return out
