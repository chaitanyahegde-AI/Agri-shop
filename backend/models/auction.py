from extensions import db
from models.base import Serializer, now


class Auction(db.Model, Serializer):
    __tablename__ = "auctions"
    auction_id = db.Column(db.Integer, primary_key=True)
    farmer_id = db.Column(db.Integer, db.ForeignKey("farmers.farmer_id", ondelete="CASCADE"), index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.product_id", ondelete="SET NULL"), nullable=True)
    crop_name = db.Column(db.String(100), nullable=False)
    quantity_kg = db.Column(db.Double, nullable=False)
    quality = db.Column(db.String(20), default="A")
    starting_price = db.Column(db.Double, nullable=False)     # Rs per quintal
    min_increment = db.Column(db.Double, default=20)
    current_price = db.Column(db.Double)
    start_time = db.Column(db.DateTime, nullable=False)
    end_time = db.Column(db.DateTime, nullable=False, index=True)
    status = db.Column(db.String(20), default="LIVE", index=True)   # SCHEDULED | LIVE | CLOSED
    winner_customer_id = db.Column(db.Integer, db.ForeignKey("customers.customer_id"), nullable=True)
    is_demo = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=now)

    __table_args__ = (db.CheckConstraint("quantity_kg > 0 AND starting_price > 0 AND min_increment > 0",
                                         name="ck_auction_values"),
                      db.CheckConstraint("end_time > start_time", name="ck_auction_times"),
                      db.CheckConstraint("status IN ('SCHEDULED','LIVE','CLOSED')", name="ck_auction_status"))

    farmer = db.relationship("Farmer")
    product = db.relationship("Product")
    bids = db.relationship("AuctionBid", backref="auction", lazy="dynamic", cascade="all, delete-orphan",
                           order_by="AuctionBid.amount.desc()")


class AuctionBid(db.Model, Serializer):
    __tablename__ = "auction_bids"
    bid_id = db.Column(db.Integer, primary_key=True)
    auction_id = db.Column(db.Integer, db.ForeignKey("auctions.auction_id", ondelete="CASCADE"), index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.customer_id", ondelete="CASCADE"))
    amount = db.Column(db.Double, nullable=False)
    created_at = db.Column(db.DateTime, default=now)
    customer = db.relationship("Customer")
    __table_args__ = (db.CheckConstraint("amount > 0", name="ck_bid_amount"),)
