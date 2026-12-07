"""REST API (JSON). Use a JWT from POST /api/auth/login:  Authorization: Bearer <token>"""
from datetime import date, datetime

from flask import Blueprint, request, jsonify, g
from sqlalchemy import func

from extensions import db
from models import (Product, Category, Order, OrderItem, Payment, Delivery, User, Auction, Notification,
                    PricePrediction, DemandPrediction, CropAnalysis)
from routes.public import filtered_products
from services import weather_service, logistics_service
from services.notification_service import notify
from utils.auth import api_auth
from utils.helpers import CROP_CATEGORY, STATES, new_ref, crop_image

bp = Blueprint("api", __name__, url_prefix="/api")


def product_json(p):
    d = p.to_dict()
    d.update(price_per_kg=p.price_per_kg, farmer=p.farmer.user.name, category=p.category.name, rating=p.rating)
    return d


# ---------------- Products ----------------
@bp.get("/products")
def products():
    page = request.args.get("page", 1, type=int)
    pag = filtered_products(request.args).paginate(page=page, per_page=50, error_out=False)
    return jsonify({"items": [product_json(p) for p in pag.items], "total": pag.total, "page": page})


@bp.get("/products/<int:pid>")
def product(pid):
    p = db.session.get(Product, pid)
    if not p or p.status not in ("ACTIVE", "SOLD_OUT"):
        return jsonify({"error": "Product not found"}), 404
    return jsonify(product_json(p))


def _validate_product(d, p):
    crop = d.get("crop", p.crop)
    if crop not in CROP_CATEGORY:
        raise ValueError(f"crop must be one of {', '.join(CROP_CATEGORY)}")
    qty = float(d.get("quantity", p.quantity or 0))
    price = float(d.get("expected_price", p.expected_price or 0))
    if qty <= 0 or price <= 0:
        raise ValueError("quantity and expected_price must be positive")
    quality = d.get("quality", p.quality or "A")
    if quality not in ("A", "B", "C", "Organic"):
        raise ValueError("quality must be A, B, C or Organic")
    cat = Category.query.filter_by(name=CROP_CATEGORY[crop]).first()
    p.crop, p.name = crop, d.get("name", p.name) or f"Fresh {crop}"
    p.category_id, p.quantity, p.expected_price, p.quality = cat.category_id, qty, price, quality
    p.location = d.get("location", p.location) or g.user.farmer.location
    p.state = d.get("state", p.state) if d.get("state", p.state) in STATES else (g.user.farmer.state or "Karnataka")
    p.description = d.get("description", p.description)
    hd = d.get("harvest_date")
    p.harvest_date = date.fromisoformat(hd) if hd else (p.harvest_date or date.today())
    p.image = p.image or crop_image(crop)


@bp.post("/products")
@api_auth("farmer")
def create_product():
    p = Product(farmer_id=g.user.farmer.farmer_id, status="ACTIVE")
    try:
        _validate_product(request.get_json(silent=True) or {}, p)
    except (ValueError, TypeError) as e:
        return jsonify({"error": str(e)}), 400
    db.session.add(p)
    db.session.commit()
    return jsonify(product_json(p)), 201


@bp.put("/products/<int:pid>")
@api_auth("farmer", "admin")
def update_product(pid):
    p = db.session.get(Product, pid)
    if not p or (g.user.role == "farmer" and p.farmer_id != g.user.farmer.farmer_id):
        return jsonify({"error": "Product not found"}), 404
    d = request.get_json(silent=True) or {}
    try:
        if g.user.role == "farmer":
            _validate_product(d, p)
        if d.get("status") in ("ACTIVE", "INACTIVE", "DRAFT"):
            p.status = d["status"]
    except (ValueError, TypeError) as e:
        return jsonify({"error": str(e)}), 400
    db.session.commit()
    return jsonify(product_json(p))


@bp.delete("/products/<int:pid>")
@api_auth("farmer", "admin")
def delete_product(pid):
    p = db.session.get(Product, pid)
    if not p or (g.user.role == "farmer" and p.farmer_id != g.user.farmer.farmer_id):
        return jsonify({"error": "Product not found"}), 404
    if OrderItem.query.filter_by(product_id=pid).count():
        p.status = "INACTIVE"
    else:
        db.session.delete(p)
    db.session.commit()
    return jsonify({"message": "Deleted"})


# ---------------- Orders ----------------
def order_json(o):
    d = o.to_dict()
    d["items"] = [i.to_dict() for i in o.items]
    d["delivery_status"] = o.delivery.status if o.delivery else None
    return d


@bp.get("/orders")
@api_auth()
def list_orders():
    q = Order.query
    if g.user.role == "farmer":
        q = q.filter_by(farmer_id=g.user.farmer.farmer_id)
    elif g.user.role == "customer":
        q = q.filter_by(customer_id=g.user.customer.customer_id)
    return jsonify([order_json(o) for o in q.order_by(Order.created_at.desc()).all()])


@bp.post("/orders")
@api_auth("customer")
def create_order():
    """Body: {"items":[{"product_id":1,"quantity":10}], "payment_method":"COD", "address":..., "district":..., "state":..., "pincode":..., "phone":...}"""
    d = request.get_json(silent=True) or {}
    items = d.get("items") or []
    if not items:
        return jsonify({"error": "items required"}), 400
    by_farmer = {}
    for it in items:
        p = db.session.get(Product, it.get("product_id"))
        qty = float(it.get("quantity") or 0)
        if not p or p.status != "ACTIVE":
            return jsonify({"error": f"Product {it.get('product_id')} not available"}), 400
        if qty <= 0 or qty > p.quantity:
            return jsonify({"error": f"Insufficient quantity for {p.name}"}), 400
        by_farmer.setdefault(p.farmer_id, []).append((p, qty))
    method = d.get("payment_method", "COD")
    if method not in ("UPI", "CARD", "NETBANKING", "COD"):
        return jsonify({"error": "invalid payment_method"}), 400
    ref, out = new_ref("CHK"), []
    cust = g.user.customer
    for fid, lines in by_farmer.items():
        sub = sum(p.price_per_kg * q for p, q in lines)
        pick, drop = logistics_service.shipment_points(lines[0][0].farmer, d.get("state") or cust.state,
                                                       d.get("village"), d.get("district") or cust.district, cust)
        dc = logistics_service.delivery_fee(sub, sum(q for _, q in lines),
                                            logistics_service.route(pick, drop)[1] if drop else None)
        o = Order(order_number=new_ref("AGS"), checkout_ref=ref, customer_id=g.user.customer.customer_id,
                  farmer_id=fid, subtotal=round(sub, 2), delivery_charge=dc, total=round(sub + dc, 2),
                  payment_method=method, ship_name=g.user.name, ship_phone=d.get("phone", g.user.phone),
                  ship_address=d.get("address"), ship_district=d.get("district"), ship_state=d.get("state"),
                  ship_pincode=d.get("pincode"))
        db.session.add(o)
        db.session.flush()
        for p, q in lines:
            db.session.add(OrderItem(order_id=o.order_id, product_id=p.product_id, product_name=p.name, quantity=q,
                                     price_per_kg=p.price_per_kg, line_total=round(q * p.price_per_kg, 2)))
            p.quantity -= q
            if p.quantity <= 0:
                p.quantity, p.status = 0, "SOLD_OUT"
        db.session.add(Payment(order_id=o.order_id, method=method, amount=o.total, status="PENDING",
                               transaction_ref="TXN" + new_ref("")[-10:], gateway="COD" if method == "COD" else "TEST-GATEWAY"))
        notify(o.farmer.user_id, "new_order", f"New order {o.order_number}", f"Order worth Rs {sub:,.0f}", "/farmer/orders")
        out.append(o)
    db.session.commit()
    return jsonify({"checkout_ref": ref, "orders": [order_json(o) for o in out]}), 201


@bp.put("/orders/<int:oid>")
@api_auth("farmer", "admin")
def update_order(oid):
    """Body: {"action": "accept" | "reject" | "next"}"""
    o = db.session.get(Order, oid)
    if not o or (g.user.role == "farmer" and o.farmer_id != g.user.farmer.farmer_id):
        return jsonify({"error": "Order not found"}), 404
    action = (request.get_json(silent=True) or {}).get("action")
    if action == "accept" and o.status == "PLACED":
        o.status = "CONFIRMED"
        logistics_service.create_delivery(o)
        notify(o.customer.user_id, "order_accepted", f"Order {o.order_number} accepted", "Pickup scheduled.")
    elif action == "reject" and o.status == "PLACED":
        o.status = "REJECTED"
        for it in o.items:
            if it.product:
                it.product.quantity += it.quantity
    elif action == "next":
        if not logistics_service.advance(o):
            return jsonify({"error": "No next step for this order"}), 400
    else:
        return jsonify({"error": "Invalid action for current order status"}), 400
    db.session.commit()
    return jsonify(order_json(o))


# ---------------- Payments ----------------
@bp.post("/payments")
@api_auth("customer")
def payments():
    """Test-mode payment. Body: {"order_id": 1, "simulate": "success"|"failure"}"""
    d = request.get_json(silent=True) or {}
    o = db.session.get(Order, d.get("order_id"))
    if not o or o.customer_id != g.user.customer.customer_id:
        return jsonify({"error": "Order not found"}), 404
    if o.payment_status == "PAID":
        return jsonify({"error": "Order already paid"}), 400
    p = o.payments.filter_by(status="PENDING").first() or Payment(order_id=o.order_id, method=o.payment_method,
                                                                  amount=o.total, transaction_ref="TXN" + new_ref("")[-10:])
    db.session.add(p)
    ok = d.get("simulate", "success") == "success"
    p.status, o.payment_status = ("SUCCESS", "PAID") if ok else ("FAILED", "FAILED")
    db.session.commit()
    if not ok:
        return jsonify({"error": "Payment failure (test mode)", "payment": p.to_dict()}), 402
    return jsonify({"message": "Payment successful (test mode)", "payment": p.to_dict()})


# ---------------- Weather ----------------
@bp.get("/weather")
def weather():
    state = request.args.get("location", "Karnataka")
    lat, lng = request.args.get("lat", type=float), request.args.get("lng", type=float)
    return jsonify(weather_service.get_weather(state if state in STATES else "Karnataka", lat, lng))


# ---------------- Deliveries ----------------
def _delivery_allowed(d):
    u = g.user
    return (u.role == "admin" or (u.role == "farmer" and d.order.farmer_id == u.farmer.farmer_id)
            or (u.role == "customer" and d.order.customer_id == u.customer.customer_id))


@bp.get("/deliveries")
@api_auth()
def deliveries():
    items = [d for d in Delivery.query.order_by(Delivery.updated_at.desc()).all() if _delivery_allowed(d)]
    return jsonify([dict(d.to_dict(), order_number=d.order.order_number) for d in items])


@bp.get("/deliveries/<int:did>/tracking")
@api_auth()
def tracking(did):
    d = db.session.get(Delivery, did)
    if not d or not _delivery_allowed(d):
        return jsonify({"error": "Delivery not found"}), 404
    return jsonify({"delivery": d.to_dict(), "progress": logistics_service.progress(d),
                    "timeline": [t.to_dict() for t in d.tracking],
                    "route": [{"name": "Farmer pickup", "lat": d.pickup_lat, "lng": d.pickup_lng},
                              {"name": d.hub_name, "lat": d.hub_lat, "lng": d.hub_lng},
                              {"name": "Customer", "lat": d.drop_lat, "lng": d.drop_lng}]})


# ---------------- Notifications ----------------
@bp.get("/notifications")
@api_auth()
def notifications():
    items = Notification.query.filter_by(user_id=g.user.user_id).order_by(Notification.created_at.desc()).limit(30)
    return jsonify([n.to_dict() for n in items])


# ---------------- Admin ----------------
@bp.get("/admin/dashboard")
@api_auth("admin")
def admin_dashboard():
    from routes.admin import dashboard_stats
    return jsonify(dashboard_stats())
