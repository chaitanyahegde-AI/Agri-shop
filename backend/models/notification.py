from extensions import db
from models.base import Serializer, now


class Notification(db.Model, Serializer):
    __tablename__ = "notifications"
    notification_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.user_id", ondelete="CASCADE"), index=True)
    type = db.Column(db.String(30))           # new_order, order_accepted, payment, delivery, bid, auction_won, ai, price_up, price_down, demand, weather
    title = db.Column(db.String(120))
    message = db.Column(db.String(500))
    link = db.Column(db.String(255))
    is_read = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=now)


class Setting(db.Model, Serializer):
    __tablename__ = "settings"
    setting_key = db.Column(db.String(60), primary_key=True)
    setting_value = db.Column(db.String(255))
    description = db.Column(db.String(255))
