from werkzeug.security import generate_password_hash, check_password_hash
from extensions import db
from models.base import TimestampMixin, Serializer


class User(db.Model, TimestampMixin, Serializer):
    __tablename__ = "users"
    user_id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False, index=True)
    phone = db.Column(db.String(15))
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, index=True)          # admin | farmer | customer
    status = db.Column(db.String(20), nullable=False, default="active")   # active | pending | suspended

    __table_args__ = (db.CheckConstraint("role IN ('admin','farmer','customer')", name="ck_user_role"),
                      db.CheckConstraint("status IN ('active','pending','suspended')", name="ck_user_status"))

    farmer = db.relationship("Farmer", backref="user", uselist=False)
    customer = db.relationship("Customer", backref="user", uselist=False)
    admin = db.relationship("Admin", backref="user", uselist=False)

    def set_password(self, pw):
        self.password_hash = generate_password_hash(pw)

    def check_password(self, pw):
        return check_password_hash(self.password_hash, pw)


class Farmer(db.Model, TimestampMixin, Serializer):
    __tablename__ = "farmers"
    farmer_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.user_id", ondelete="CASCADE"), unique=True, nullable=False)
    farm_name = db.Column(db.String(120))
    village = db.Column(db.String(80))
    district = db.Column(db.String(80))
    state = db.Column(db.String(60), default="Karnataka")
    pincode = db.Column(db.String(10))
    farm_size_acres = db.Column(db.Double)
    main_crops = db.Column(db.String(200))
    latitude = db.Column(db.Double)
    longitude = db.Column(db.Double)
    bio = db.Column(db.Text)
    __table_args__ = (db.CheckConstraint("farm_size_acres IS NULL OR farm_size_acres >= 0", name="ck_farm_size"),)

    products = db.relationship("Product", backref="farmer", lazy="dynamic")

    @property
    def location(self):
        return ", ".join([x for x in [self.district, self.state] if x])


class Customer(db.Model, TimestampMixin, Serializer):
    __tablename__ = "customers"
    customer_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.user_id", ondelete="CASCADE"), unique=True, nullable=False)
    customer_type = db.Column(db.String(20), default="individual")   # individual | retailer | wholesaler
    __table_args__ = (db.CheckConstraint("customer_type IN ('individual','retailer','wholesaler')",
                                         name="ck_customer_type"),)
    business_name = db.Column(db.String(120))
    address = db.Column(db.String(255))
    village = db.Column(db.String(80))
    district = db.Column(db.String(80))
    state = db.Column(db.String(60))
    pincode = db.Column(db.String(10))
    latitude = db.Column(db.Double)
    longitude = db.Column(db.Double)


class Admin(db.Model, TimestampMixin, Serializer):
    __tablename__ = "admins"
    admin_id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey("users.user_id", ondelete="CASCADE"), unique=True, nullable=False)
    designation = db.Column(db.String(80), default="Platform Admin")
