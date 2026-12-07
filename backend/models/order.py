from extensions import db
from models.base import TimestampMixin, Serializer, now

ORDER_FLOW = ["PLACED", "CONFIRMED", "PACKED", "PICKED_UP", "IN_TRANSIT", "DELIVERED"]


class Order(db.Model, TimestampMixin, Serializer):
    __tablename__ = "orders"
    order_id = db.Column(db.Integer, primary_key=True)
    order_number = db.Column(db.String(20), unique=True, nullable=False)
    checkout_ref = db.Column(db.String(20), index=True)     # one checkout can create orders for several farmers
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.customer_id"), nullable=False, index=True)
    farmer_id = db.Column(db.Integer, db.ForeignKey("farmers.farmer_id"), nullable=False, index=True)
    status = db.Column(db.String(20), default="PLACED", index=True)
    subtotal = db.Column(db.Double, nullable=False)
    delivery_charge = db.Column(db.Double, default=0)
    total = db.Column(db.Double, nullable=False)
    payment_method = db.Column(db.String(20))
    payment_status = db.Column(db.String(20), default="PENDING")   # PENDING | PAID | FAILED | REFUNDED
    ship_name = db.Column(db.String(100))
    ship_phone = db.Column(db.String(15))
    ship_address = db.Column(db.String(255))
    ship_village = db.Column(db.String(80))
    ship_district = db.Column(db.String(80))
    ship_state = db.Column(db.String(60))
    ship_pincode = db.Column(db.String(10))

    __table_args__ = (
        db.CheckConstraint("status IN ('PLACED','CONFIRMED','PACKED','PICKED_UP','IN_TRANSIT','DELIVERED',"
                           "'REJECTED','CANCELLED')", name="ck_order_status"),
        db.CheckConstraint("payment_status IN ('PENDING','PAID','FAILED','REFUNDED')", name="ck_order_pay_status"),
        db.CheckConstraint("subtotal >= 0 AND total >= 0 AND delivery_charge >= 0", name="ck_order_amounts"))

    items = db.relationship("OrderItem", backref="order", cascade="all, delete-orphan")
    customer = db.relationship("Customer")
    farmer = db.relationship("Farmer")
    delivery = db.relationship("Delivery", backref="order", uselist=False)
    payments = db.relationship("Payment", backref="order", lazy="dynamic")

    @property
    def step_index(self):
        return ORDER_FLOW.index(self.status) if self.status in ORDER_FLOW else -1


class OrderItem(db.Model, Serializer):
    __tablename__ = "order_items"
    order_item_id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.order_id", ondelete="CASCADE"), index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.product_id", ondelete="SET NULL"), nullable=True)
    product_name = db.Column(db.String(100))
    quantity = db.Column(db.Double, nullable=False)       # kg
    price_per_kg = db.Column(db.Double, nullable=False)
    line_total = db.Column(db.Double, nullable=False)
    product = db.relationship("Product")
    __table_args__ = (db.CheckConstraint("quantity > 0 AND price_per_kg >= 0", name="ck_order_item_values"),)


class Payment(db.Model, Serializer):
    __tablename__ = "payments"
    payment_id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey("orders.order_id", ondelete="CASCADE"), index=True)
    method = db.Column(db.String(20))                     # UPI | CARD | NETBANKING | COD
    amount = db.Column(db.Double, nullable=False)
    status = db.Column(db.String(20), default="PENDING")  # PENDING | SUCCESS | FAILED
    transaction_ref = db.Column(db.String(40), unique=True)
    gateway = db.Column(db.String(30), default="TEST-GATEWAY")
    created_at = db.Column(db.DateTime, default=now)
    __table_args__ = (db.CheckConstraint("amount >= 0", name="ck_payment_amount"),
                      db.CheckConstraint("status IN ('PENDING','SUCCESS','FAILED')", name="ck_payment_status"))
