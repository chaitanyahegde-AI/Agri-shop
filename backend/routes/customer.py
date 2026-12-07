import re
from collections import defaultdict

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, g

from extensions import db
from models import (Product, CartItem, Order, OrderItem, Payment, Review, ProductView, Setting, Auction)
from services import payment_service, logistics_service, geo_service
from services.notification_service import notify
from utils.auth import role_required, current_user
from utils.helpers import new_ref, STATES

bp = Blueprint("customer", __name__, url_prefix="/customer")


@bp.before_request
@role_required("customer")
def _guard():
    g.customer = current_user().customer


def setting(key, default):
    s = db.session.get(Setting, key)
    try:
        return float(s.setting_value) if s else default
    except ValueError:
        return default


def recommended_products(limit=8):
    from ai_engine.recommendation.recommend import recommend
    products = Product.query.filter(Product.status == "ACTIVE", Product.quantity > 0).all()
    data = [{"id": p.product_id, "name": p.crop, "category": p.category.name, "location": p.state or "",
             "quality": p.quality, "price": p.price_per_kg} for p in products]
    bought = [it.product_id for o in Order.query.filter_by(customer_id=g.customer.customer_id).all()
              for it in o.items if it.product_id]
    viewed = [v.product_id for v in ProductView.query.filter_by(customer_id=g.customer.customer_id)
              .order_by(ProductView.viewed_at.desc()).limit(30).all()]
    ranked = recommend(data, bought, viewed, top_n=limit)
    by_id = {p.product_id: p for p in products}
    return [(by_id[pid], score, reason) for pid, score, reason in ranked]


@bp.route("/")
@bp.route("/dashboard")
def dashboard():
    orders = Order.query.filter_by(customer_id=g.customer.customer_id).order_by(Order.created_at.desc())
    live = Auction.query.filter_by(status="LIVE").order_by(Auction.end_time).limit(3).all()
    # spending per month (last 6 months, cancelled/rejected orders left out) and what the buyer buys most
    from datetime import date
    today = date.today()
    months = [date(today.year + (today.month - 1 - i) // 12, (today.month - 1 - i) % 12 + 1, 1) for i in range(5, -1, -1)]
    spend, kinds, saved = {m: 0.0 for m in months}, defaultdict(float), 0.0
    for o in orders.filter(Order.status.notin_(["REJECTED", "CANCELLED"])).all():
        m = date(o.created_at.year, o.created_at.month, 1)
        if m in spend:
            spend[m] += o.total
        for it in o.items:
            cat = it.product.category.name if it.product and it.product.category else "Other"
            kinds[cat] += it.line_total
    top = sorted(kinds.items(), key=lambda x: -x[1])
    if len(top) > 5:
        top = top[:5] + [("Other", sum(v for _, v in top[5:]))]
    charts = {"months": [m.strftime("%b") for m in months], "spend": [round(spend[m]) for m in months],
              "kinds": [[k, round(v)] for k, v in top]}
    return render_template("customer/dashboard.html", recs=recommended_products(4), charts=charts,
                           total_spent=sum(kinds.values()),
                           orders=orders.limit(5).all(), orders_count=orders.count(),
                           active_count=orders.filter(Order.status.notin_(["DELIVERED", "REJECTED", "CANCELLED"])).count(),
                           cart_count=CartItem.query.filter_by(customer_id=g.customer.customer_id).count(),
                           live_auctions=live)


@bp.route("/recommendations")
def recommendations():
    return render_template("customer/recommendations.html", recs=recommended_products(12))


# ---------------- Cart ----------------
def cart_summary(ship=None):
    """Cart grouped by farmer (one shipment each). ship = (state, village, district) of the delivery address;
    by default the buyer's saved address. Each shipment's fee depends on its weight and road distance."""
    cust = g.customer
    items = CartItem.query.filter_by(customer_id=cust.customer_id).all()
    groups = defaultdict(list)
    for it in items:
        groups[it.product.farmer].append(it)
    ship = ship or (cust.state, cust.village, cust.district)
    shipments, subtotal, delivery = [], 0, 0
    for farmer, its in groups.items():
        sub = sum(i.quantity * i.product.price_per_kg for i in its)
        kg = sum(i.quantity for i in its)
        pick, drop = logistics_service.shipment_points(farmer, *ship, customer=cust)
        dist = logistics_service.route(pick, drop)[1] if drop else None
        dc = logistics_service.delivery_fee(sub, kg, dist)
        shipments.append({"farmer": farmer, "items": its, "subtotal": sub, "delivery": dc, "km": dist, "kg": kg})
        subtotal += sub
        delivery += dc
    rules = logistics_service.fee_rules()
    return {"shipments": shipments, "subtotal": subtotal, "delivery": delivery, "total": subtotal + delivery,
            "count": len(items), "free_above": rules["free_delivery_above"], "rules": rules}


@bp.route("/cart")
def cart():
    return render_template("customer/cart.html", cart=cart_summary())


@bp.post("/cart/add")
def cart_add():
    p = db.session.get(Product, request.form.get("product_id", type=int))
    qty = request.form.get("quantity", 1, type=float) or 1
    if not p or p.status != "ACTIVE":
        flash("This product is not available.", "danger")
        return redirect(url_for("public.marketplace"))
    item = CartItem.query.filter_by(customer_id=g.customer.customer_id, product_id=p.product_id).first()
    new_qty = (item.quantity if item else 0) + qty
    if new_qty > p.quantity:
        flash(f"Insufficient quantity: only {p.quantity:g} kg of {p.name} available.", "danger")
        return redirect(request.referrer or url_for("public.marketplace"))
    if item:
        item.quantity = new_qty
    else:
        db.session.add(CartItem(customer_id=g.customer.customer_id, product_id=p.product_id, quantity=qty))
    db.session.commit()
    if request.form.get("buy_now"):
        return redirect(url_for("customer.checkout"))
    flash(f"Added {qty:g} kg {p.name} to cart.", "success")
    return redirect(request.referrer or url_for("customer.cart"))


@bp.post("/cart/<int:item_id>/update")
def cart_update(item_id):
    it = db.session.get(CartItem, item_id)
    if not it or it.customer_id != g.customer.customer_id:
        abort(404)
    action = request.form.get("action")
    step = 5 if it.quantity >= 20 else 1
    if action == "inc":
        if it.quantity + step > it.product.quantity:
            flash("Insufficient quantity available.", "warning")
        else:
            it.quantity += step
    elif action == "dec":
        it.quantity = max(1, it.quantity - step)
    elif action == "remove":
        db.session.delete(it)
    elif action == "set":
        q = request.form.get("quantity", type=float)
        if q and 0 < q <= it.product.quantity:
            it.quantity = q
        else:
            flash("Invalid or insufficient quantity.", "warning")
    db.session.commit()
    return redirect(url_for("customer.cart"))


# ---------------- Checkout & payment ----------------
@bp.route("/checkout", methods=["GET", "POST"])
def checkout():
    c = cart_summary()
    if not c["count"]:
        flash("Your cart is empty.", "info")
        return redirect(url_for("public.marketplace"))
    cust, u = g.customer, current_user()
    if request.method == "POST":
        f = request.form
        errors = []
        if len((f.get("name") or "").strip()) < 2:
            errors.append("Name is required.")
        if not re.fullmatch(r"[6-9]\d{9}", (f.get("phone") or "").strip()):
            errors.append("Enter a valid 10-digit mobile number.")
        if not re.fullmatch(r"\d{6}", (f.get("pincode") or "").strip()):
            errors.append("Enter a valid 6-digit pincode.")
        for fld in ("address", "district", "state"):
            if not (f.get(fld) or "").strip():
                errors.append(f"{fld.title()} is required.")
        method = f.get("payment_method")
        if method not in ("UPI", "CARD", "NETBANKING", "COD"):
            errors.append("Choose a payment method.")
        for s in c["shipments"]:
            for it in s["items"]:
                if it.product.status != "ACTIVE" or it.quantity > it.product.quantity:
                    errors.append(f"Insufficient quantity: {it.product.name} has only {it.product.quantity:g} kg left.")
        if errors:
            for e in errors:
                flash(e, "danger")
            return render_template("customer/checkout.html", cart=c, form=f, states=STATES)

        c = cart_summary((f["state"], f.get("village"), f["district"]))   # fees for the address entered
        ref = new_ref("CHK")
        orders = []
        for s in c["shipments"]:
            o = Order(order_number=new_ref("AGS"), checkout_ref=ref, customer_id=cust.customer_id,
                      farmer_id=s["farmer"].farmer_id, status="PLACED", subtotal=round(s["subtotal"], 2),
                      delivery_charge=s["delivery"], total=round(s["subtotal"] + s["delivery"], 2),
                      payment_method=method, payment_status="PENDING", ship_name=f["name"].strip(),
                      ship_phone=f["phone"].strip(), ship_address=f["address"].strip(), ship_village=f.get("village"),
                      ship_district=f["district"].strip(), ship_state=f["state"], ship_pincode=f["pincode"].strip())
            db.session.add(o)
            db.session.flush()
            for it in s["items"]:
                p = it.product
                db.session.add(OrderItem(order_id=o.order_id, product_id=p.product_id, product_name=p.name,
                                         quantity=it.quantity, price_per_kg=p.price_per_kg,
                                         line_total=round(it.quantity * p.price_per_kg, 2)))
                p.quantity -= it.quantity
                if p.quantity <= 0:
                    p.quantity, p.status = 0, "SOLD_OUT"
                db.session.delete(it)
            orders.append(o)
        payment_service.create_payments(orders, method)
        # remember address for next time
        cust.address, cust.village, cust.district = f["address"], f.get("village"), f["district"]
        cust.state, cust.pincode = f["state"], f["pincode"]
        db.session.commit()
        if method == "COD":
            for o in orders:
                notify(o.farmer.user_id, "new_order", f"New order {o.order_number}",
                       f"{u.name} ordered produce worth Rs {o.subtotal:,.0f} (Cash on Delivery).", "/farmer/orders")
            db.session.commit()
            flash("Order placed successfully! Pay cash on delivery.", "success")
            return redirect(url_for("customer.orders"))
        return redirect(url_for("customer.pay", ref=ref))
    form = {"name": u.name, "phone": u.phone, "address": cust.address, "village": cust.village,
            "district": cust.district, "state": cust.state or "Karnataka", "pincode": cust.pincode}
    return render_template("customer/checkout.html", cart=c, form=form, states=STATES)


def _orders_for_ref(ref):
    orders = Order.query.filter_by(checkout_ref=ref, customer_id=g.customer.customer_id).all()
    if not orders:
        abort(404)
    return orders


@bp.route("/pay/<ref>", methods=["GET", "POST"])
def pay(ref):
    orders = _orders_for_ref(ref)
    unpaid = [o for o in orders if o.payment_status != "PAID" and o.status not in ("CANCELLED", "REJECTED")]
    if not unpaid:
        return redirect(url_for("customer.orders"))
    pays = []
    for o in unpaid:
        p = o.payments.filter_by(status="PENDING").order_by(Payment.payment_id.desc()).first()
        if not p:
            p = payment_service.create_payments([o], o.payment_method)[0]
        pays.append(p)
    db.session.commit()
    amount = sum(p.amount for p in pays)
    if request.method == "POST":
        success = request.form.get("result") == "success"
        for p in pays:
            # verify signature generated by the server for each payment (prevents tampering)
            if not payment_service.verify_payment(p, request.form.get(f"sig_{p.payment_id}")):
                flash("Payment verification failed.", "danger")
                return redirect(url_for("customer.pay", ref=ref))
            payment_service.mark(p, success)
        if success:
            u = current_user()
            for o in unpaid:
                notify(o.farmer.user_id, "new_order", f"New order {o.order_number}",
                       f"{u.name} ordered and paid Rs {o.total:,.0f}.", "/farmer/orders")
            notify(u.user_id, "payment", "Payment successful", f"Rs {amount:,.2f} paid for your order.",
                   "/customer/orders")
            db.session.commit()
            flash("Payment successful! Your order has been sent to the farmer.", "success")
            return redirect(url_for("customer.orders"))
        db.session.commit()
        flash("Payment failure: the (test) payment was declined. You can try again.", "danger")
        return redirect(url_for("customer.pay", ref=ref))
    sigs = {p.payment_id: payment_service.signature(p.transaction_ref, p.amount) for p in pays}
    return render_template("customer/payment.html", orders=unpaid, pays=pays, sigs=sigs, amount=amount, ref=ref,
                           method=unpaid[0].payment_method)


# ---------------- Orders ----------------
@bp.route("/orders")
def orders():
    items = Order.query.filter_by(customer_id=g.customer.customer_id).order_by(Order.created_at.desc()).all()
    return render_template("customer/orders.html", orders=items)


@bp.route("/orders/<int:oid>")
def order_detail(oid):
    o = db.session.get(Order, oid)
    if not o or o.customer_id != g.customer.customer_id:
        abort(404)
    prog = logistics_service.progress(o.delivery) if o.delivery else 0
    return render_template("customer/order_detail.html", o=o, progress=prog)


@bp.post("/orders/<int:oid>/cancel")
def cancel_order(oid):
    o = db.session.get(Order, oid)
    if not o or o.customer_id != g.customer.customer_id:
        abort(404)
    if o.status != "PLACED":
        flash("Only orders that are not yet confirmed can be cancelled.", "warning")
    else:
        o.status = "CANCELLED"
        for it in o.items:
            if it.product:
                it.product.quantity += it.quantity
                if it.product.status == "SOLD_OUT":
                    it.product.status = "ACTIVE"
        if o.payment_status == "PAID":
            o.payment_status = "REFUNDED"
        notify(o.farmer.user_id, "order_cancelled", f"Order {o.order_number} cancelled",
               "The customer cancelled this order.", "/farmer/orders")
        db.session.commit()
        flash("Order cancelled.", "info")
    return redirect(url_for("customer.order_detail", oid=oid))


@bp.post("/review/<int:pid>")
def review(pid):
    rating = request.form.get("rating", type=int)
    if not rating or not 1 <= rating <= 5:
        flash("Rating must be between 1 and 5.", "danger")
    elif Review.query.filter_by(product_id=pid, customer_id=g.customer.customer_id).first():
        flash("You have already reviewed this product.", "info")
    else:
        db.session.add(Review(product_id=pid, customer_id=g.customer.customer_id, rating=rating,
                              comment=(request.form.get("comment") or "").strip()[:500]))
        db.session.commit()
        flash("Thank you for your review!", "success")
    return redirect(url_for("public.product_detail", pid=pid))


@bp.route("/profile", methods=["GET", "POST"])
def profile():
    c, u = g.customer, current_user()
    if request.method == "POST":
        u.name = request.form.get("name", u.name).strip() or u.name
        u.phone = request.form.get("phone", u.phone)
        for fld in ("customer_type", "business_name", "address", "village", "district", "pincode"):
            setattr(c, fld, request.form.get(fld, getattr(c, fld)))
        if c.customer_type not in ("individual", "retailer", "wholesaler"):
            c.customer_type = "individual"
        if request.form.get("state") in STATES:
            c.state = request.form["state"]
        c.latitude, c.longitude = geo_service.place(c.state or "", c.village or "", c.district or "") or (None, None)
        if request.form.get("new_password"):
            if len(request.form["new_password"]) < 6:
                flash("New password must be at least 6 characters.", "danger")
                return redirect(url_for("customer.profile"))
            u.set_password(request.form["new_password"])
        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("customer.profile"))
    return render_template("customer/profile.html", c=c, u=u, states=STATES)
