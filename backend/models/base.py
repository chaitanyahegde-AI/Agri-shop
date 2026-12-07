from datetime import datetime
from extensions import db


def now():
    return datetime.now().replace(microsecond=0)


class TimestampMixin:
    created_at = db.Column(db.DateTime, default=now, nullable=False)
    updated_at = db.Column(db.DateTime, default=now, onupdate=now, nullable=False)


class Serializer:
    def to_dict(self):
        out = {}
        for c in self.__table__.columns:
            v = getattr(self, c.name)
            if hasattr(v, "isoformat"):
                v = v.isoformat()
            elif v is not None and not isinstance(v, (int, float, str, bool)):
                v = float(v)
            out[c.name] = v
        out.pop("password_hash", None)
        return out
