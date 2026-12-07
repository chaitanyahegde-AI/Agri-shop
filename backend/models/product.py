from extensions import db
from models.base import TimestampMixin, Serializer, now


class Category(db.Model, Serializer):
    __tablename__ = "categories"
    category_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(60), unique=True, nullable=False)
    description = db.Column(db.String(255))
    icon = db.Column(db.String(10))
    created_at = db.Column(db.DateTime, default=now)
    products = db.relationship("Product", backref="category", lazy="dynamic")


class Product(db.Model, TimestampMixin, Serializer):
    __tablename__ = "products"
    product_id = db.Column(db.Integer, primary_key=True)
    farmer_id = db.Column(db.Integer, db.ForeignKey("farmers.farmer_id", ondelete="CASCADE"), nullable=False, index=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.category_id"), nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False, index=True)
    crop = db.Column(db.String(50), nullable=False, index=True)       # base crop used by the AI models
    description = db.Column(db.Text)
    quantity = db.Column(db.Double, nullable=False)                     # available stock, always in kg
    unit = db.Column(db.String(10), default="kg")
    quality = db.Column(db.String(20), default="A")                    # A | B | C | Organic
    harvest_date = db.Column(db.Date)
    location = db.Column(db.String(120))                               # "Kolar, Karnataka"
    state = db.Column(db.String(60), default="Karnataka")
    expected_price = db.Column(db.Double, nullable=False)               # Rs per quintal (100 kg)
    image = db.Column(db.String(255))
    status = db.Column(db.String(20), default="ACTIVE", index=True)   # DRAFT | ACTIVE | SOLD_OUT | INACTIVE

    __table_args__ = (db.CheckConstraint("quantity >= 0", name="ck_product_qty_nonneg"),
                      db.CheckConstraint("expected_price > 0", name="ck_product_price_positive"),
                      db.CheckConstraint("quality IN ('A','B','C','Organic')", name="ck_product_quality"),
                      db.CheckConstraint("status IN ('DRAFT','ACTIVE','SOLD_OUT','INACTIVE')", name="ck_product_status"))

    reviews = db.relationship("Review", backref="product", lazy="dynamic", cascade="all, delete-orphan")

    @property
    def price_per_kg(self):
        return round(self.expected_price / 100.0, 2)

    @property
    def rating(self):
        rs = [r.rating for r in self.reviews]
        return round(sum(rs) / len(rs), 1) if rs else None

    @property
    def image_url(self):
        from utils.helpers import best_image
        return best_image(self.image or "images/products/default.svg")


class ProductView(db.Model):
    """Browsing history - used by the recommendation engine."""
    __tablename__ = "product_views"
    view_id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.customer_id", ondelete="CASCADE"), index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.product_id", ondelete="CASCADE"), index=True)
    viewed_at = db.Column(db.DateTime, default=now)


class CartItem(db.Model):
    __tablename__ = "cart_items"
    cart_item_id = db.Column(db.Integer, primary_key=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.customer_id", ondelete="CASCADE"), index=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.product_id", ondelete="CASCADE"))
    quantity = db.Column(db.Double, nullable=False, default=1)          # kg
    added_at = db.Column(db.DateTime, default=now)
    product = db.relationship("Product")
    __table_args__ = (db.UniqueConstraint("customer_id", "product_id", name="uq_cart_customer_product"),
                      db.CheckConstraint("quantity > 0", name="ck_cart_qty_positive"))


class Review(db.Model, Serializer):
    __tablename__ = "reviews"
    review_id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.product_id", ondelete="CASCADE"), index=True)
    customer_id = db.Column(db.Integer, db.ForeignKey("customers.customer_id", ondelete="CASCADE"))
    rating = db.Column(db.Integer, nullable=False)
    comment = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=now)
    customer = db.relationship("Customer")
    __table_args__ = (db.UniqueConstraint("product_id", "customer_id", name="uq_review_product_customer"),
                      db.CheckConstraint("rating BETWEEN 1 AND 5", name="ck_review_rating"))
