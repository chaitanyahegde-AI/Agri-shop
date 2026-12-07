from extensions import db
from models.base import TimestampMixin, Serializer, now


class Delivery(db.Model, TimestampMixin, Serializer):
    __tablename__ = "deliveries"
    delivery_id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.order_id", ondelete="CASCADE"), unique=True)
    status = db.Column(db.String(30), default="Pickup Scheduled", index=True)
    pickup_location = db.Column(db.String(150))
    pickup_lat = db.Column(db.Double)
    pickup_lng = db.Column(db.Double)
    hub_name = db.Column(db.String(100))
    hub_lat = db.Column(db.Double)
    hub_lng = db.Column(db.Double)
    drop_location = db.Column(db.String(150))
    drop_lat = db.Column(db.Double)
    drop_lng = db.Column(db.Double)
    vehicle = db.Column(db.String(50))
    driver_name = db.Column(db.String(80))
    driver_phone = db.Column(db.String(15))
    distance_km = db.Column(db.Double)
    eta = db.Column(db.DateTime)

    tracking = db.relationship("DeliveryTracking", backref="delivery", cascade="all, delete-orphan",
                               order_by="DeliveryTracking.created_at")


class DeliveryTracking(db.Model, Serializer):
    __tablename__ = "delivery_tracking"
    tracking_id = db.Column(db.Integer, primary_key=True)
    delivery_id = db.Column(db.Integer, db.ForeignKey("deliveries.delivery_id", ondelete="CASCADE"), index=True)
    status = db.Column(db.String(30), nullable=False)
    location = db.Column(db.String(150))
    note = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, default=now)
