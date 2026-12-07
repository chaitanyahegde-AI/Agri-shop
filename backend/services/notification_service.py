from extensions import db, socketio
from models import Notification, User


def notify(user_id, ntype, title, message, link=None, commit=False):
    n = Notification(user_id=user_id, type=ntype, title=title, message=message, link=link)
    db.session.add(n)
    if commit:
        db.session.commit()
    try:  # real-time push to the user's browser (if connected)
        socketio.emit("notification", {"title": title, "message": message, "link": link}, to=f"user_{user_id}")
    except Exception:
        pass
    return n


def notify_admins(ntype, title, message, link=None):
    for u in User.query.filter_by(role="admin").all():
        notify(u.user_id, ntype, title, message, link)
