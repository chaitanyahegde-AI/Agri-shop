import json
from collections import defaultdict
from datetime import date, datetime, timedelta

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, g

from extensions import db
from models import (Product, Category, Order, AIRecommendation, PricePrediction, DemandPrediction,
                    CropAnalysis, Auction, Delivery, Payment)
from services import ai_service, market_service, weather_service, logistics_service
from services.notification_service import notify
from utils.auth import role_required, current_user
from utils.helpers import save_image, CROP_CATEGORY, STATES, state_from_location

bp = Blueprint("farmer", __name__, url_prefix="/farmer")
CROPS = list(CROP_CATEGORY.keys())
UNIT_TO_KG = {"kg": 1, "quintal": 100, "tonne": 1000}


@bp.before_request
@role_required("farmer")
def _guard():
    g.farmer = current_user().farmer


def _own_product(pid):
    p = db.session.get(Product, pid)
    if not p or p.farmer_id != g.farmer.farmer_id:
        abort(404)
    return p


def _greeting():
    h = datetime.now().hour
    return "Good Morning" if h < 12 else ("Good Afternoon" if h < 17 else "Good Evening")


@bp.route("/")
@bp.route("/dashboard")
def dashboard():
    f = g.farmer
    orders = Order.query.filter_by(farmer_id=f.farmer_id)
    paid = orders.filter(Order.payment_status == "PAID").all()
    stats = {
        "total_sales": orders.filter(Order.status == "DELIVERED").count(),
        "active_listings": Product.query.filter_by(farmer_id=f.farmer_id, status="ACTIVE").count(),
        "pending_orders": orders.filter(Order.status == "PLACED").count(),
        "earnings": sum(o.subtotal for o in paid),
    }
    rec = AIRecommendation.query.filter_by(farmer_id=f.farmer_id).order_by(AIRecommendation.created_at.desc()).first()
    crop = rec.crop if rec else "Tomato"
    series = market_service.price_series(crop, f.state or "Karnataka", 60)
    pred = PricePrediction.query.filter_by(crop=crop, product_id=rec.product_id if rec else None).order_by(
        PricePrediction.prediction_date.desc()).first() if rec else None
    chart = {"labels": [d.strftime("%d %b") for d, _, _ in series], "hist": [round(p) for _, p, _ in series]}
    if pred and series:
        last = series[-1][0]
        chart["pred_labels"] = [(last + timedelta(days=k)).strftime("%d %b") for k in (7, 15, 30)]
        chart["pred"] = [pred.predicted_7_days, pred.predicted_15_days, pred.predicted_30_days]
        chart["current"] = pred.current_price
    weather = weather_service.get_weather(f.state or "Karnataka", f.latitude, f.longitude)
    return render_template("farmer/dashboard.html", greeting=_greeting(), stats=stats, rec=rec, pred=pred,
                           crop=crop, chart=chart, weather=weather,
                           recent_orders=orders.order_by(Order.created_at.desc()).limit(5).all(),
                           overview=market_service.market_overview(f.state or "Karnataka"))


# ---------------- Produce ----------------
@bp.route("/produce")
def produce():
    items = Product.query.filter_by(farmer_id=g.farmer.farmer_id).order_by(Product.created_at.desc()).all()
    return render_template("farmer/produce_list.html", items=items)


def _apply_form(p, form):
    crop = form.get("crop")
    if crop not in CROPS:
        raise ValueError("Please choose a crop from the list.")
    qty = float(form.get("quantity") or 0)
    unit = form.get("unit", "kg")
    price = float(form.get("expected_price") or 0)
    if qty <= 0:
        raise ValueError("Quantity must be greater than zero.")
    if price <= 0:
        raise ValueError("Expected price must be greater than zero.")
    if form.get("quality") not in ("A", "B", "C", "Organic"):
        raise ValueError("Invalid quality grade.")
    hd = form.get("harvest_date")
    harvest = datetime.strptime(hd, "%Y-%m-%d").date() if hd else date.today()
    if harvest > date.today() + timedelta(days=60):
        raise ValueError("Harvest date is too far in the future.")
    cat = Category.query.filter_by(name="Organic Produce" if form.get("quality") == "Organic"
                                   else CROP_CATEGORY[crop]).first() or Category.query.first()
    p.crop = crop
    p.name = (form.get("name") or "").strip() or f"Fresh {crop}"
    p.category_id = cat.category_id
    p.quantity = qty * UNIT_TO_KG.get(unit, 1)
    p.unit = "kg"
    p.quality = form.get("quality")
    p.harvest_date = harvest
    p.location = (form.get("location") or g.farmer.location).strip()
    p.state = form.get("state") if form.get("state") in STATES else state_from_location(p.location, g.farmer.state)
    p.expected_price = price
    p.description = (form.get("description") or "").strip()


@bp.route("/produce/add", methods=["GET", "POST"])
def add_produce():
    if request.method == "POST":
        p = Product(farmer_id=g.farmer.farmer_id, status="DRAFT")
        try:
            _apply_form(p, request.form)
            img = request.files.get("image")
            image_path = save_image(img, "crops") if img and img.filename else None
        except ValueError as e:
            flash(str(e), "danger")
            return render_template("farmer/produce_form.html", form=request.form, crops=CROPS, states=STATES,
                                   mode="add")
        p.image = image_path or f"images/products/{p.crop.lower()}.svg"
        db.session.add(p)
        db.session.flush()
        ai_service.full_pipeline(g.farmer, p, image_path)
        db.session.commit()
        return redirect(url_for("farmer.ai_report", pid=p.product_id))
    form = {"location": g.farmer.location, "state": g.farmer.state, "harvest_date": date.today().isoformat(),
            "unit": "kg", "quality": "A"}
    return render_template("farmer/produce_form.html", form=form, crops=CROPS, states=STATES, mode="add")


@bp.route("/produce/<int:pid>/edit", methods=["GET", "POST"])
def edit_produce(pid):
    p = _own_product(pid)
    if request.method == "POST":
        try:
            _apply_form(p, request.form)
            img = request.files.get("image")
            if img and img.filename:
                p.image = save_image(img, "crops")
        except ValueError as e:
            flash(str(e), "danger")
            return redirect(url_for("farmer.edit_produce", pid=pid))
        db.session.commit()
        flash("Produce updated.", "success")
        return redirect(url_for("farmer.produce"))
    form = {"crop": p.crop, "name": p.name, "quantity": p.quantity, "unit": "kg", "quality": p.quality,
            "harvest_date": p.harvest_date.isoformat() if p.harvest_date else "", "location": p.location,
            "state": p.state, "expected_price": p.expected_price, "description": p.description}
    return render_template("farmer/produce_form.html", form=form, crops=CROPS, states=STATES, mode="edit", p=p)


@bp.post("/produce/<int:pid>/delete")
def delete_produce(pid):
    p = _own_product(pid)
    if Order.query.join(Order.items).filter_by(product_id=pid).count():
        p.status = "INACTIVE"
        flash("This produce has orders, so it was hidden instead of deleted.", "info")
    else:
        db.session.delete(p)
        flash("Produce deleted.", "success")
    db.session.commit()
    return redirect(url_for("farmer.produce"))


@bp.post("/produce/<int:pid>/status")
def produce_status(pid):
    p = _own_product(pid)
    new = request.form.get("status")
    if new in ("ACTIVE", "INACTIVE"):
        p.status = new
        db.session.commit()
        flash("Produce is now listed in the marketplace." if new == "ACTIVE" else "Produce unlisted.", "success")
    return redirect(request.referrer or url_for("farmer.produce"))


@bp.route("/produce/<int:pid>/ai-report")
def ai_report(pid):
    p = _own_product(pid)
    rec = AIRecommendation.query.filter_by(product_id=pid).order_by(AIRecommendation.created_at.desc()).first()
    price = PricePrediction.query.filter_by(product_id=pid).order_by(PricePrediction.prediction_date.desc()).first()
    demand = DemandPrediction.query.filter_by(product_id=pid).order_by(DemandPrediction.prediction_date.desc()).first()
    analysis = CropAnalysis.query.filter_by(product_id=pid).order_by(CropAnalysis.created_at.desc()).first()
    weather = weather_service.get_weather(p.state or "Karnataka", g.farmer.latitude, g.farmer.longitude)
    series = market_service.price_series(p.crop, p.state or "Karnataka", 60)
    chart = {"labels": [d.strftime("%d %b") for d, _, _ in series], "hist": [round(x) for _, x, _ in series]}
    if price and series:
        last = series[-1][0]
        chart["pred_labels"] = [(last + timedelta(days=k)).strftime("%d %b") for k in (7, 15, 30)]
        chart["pred"] = [price.predicted_7_days, price.predicted_15_days, price.predicted_30_days]
        chart["current"] = price.current_price
    reasons = json.loads(rec.reasons) if rec and rec.reasons else []
    return render_template("farmer/ai_report.html", p=p, rec=rec, price=price, demand=demand, analysis=analysis,
                           weather=weather, chart=chart, reasons=reasons)


@bp.post("/produce/<int:pid>/reanalyze")
def reanalyze(pid):
    p = _own_product(pid)
    img = p.image if p.image and p.image.startswith("uploads/") else None
    ai_service.full_pipeline(g.farmer, p, img)
    db.session.commit()
    flash("AI analysis refreshed with the latest market and weather data.", "success")
    return redirect(url_for("farmer.ai_report", pid=pid))


# ---------------- Orders ----------------
@bp.route("/orders")
def orders():
    status = request.args.get("status")
    q = Order.query.filter_by(farmer_id=g.farmer.farmer_id)
    if status:
        q = q.filter_by(status=status)
    return render_template("farmer/orders.html", orders=q.order_by(Order.created_at.desc()).all(), status=status,
                           next_step=logistics_service.next_step)


def _own_order(oid):
    o = db.session.get(Order, oid)
    if not o or o.farmer_id != g.farmer.farmer_id:
        abort(404)
    return o


@bp.post("/orders/<int:oid>/accept")
def accept_order(oid):
    o = _own_order(oid)
    if o.status != "PLACED":
        flash("Only new orders can be accepted.", "warning")
    elif o.payment_method != "COD" and o.payment_status != "PAID":
        flash("Wait until the customer's payment is completed.", "warning")
    else:
        o.status = "CONFIRMED"
        logistics_service.create_delivery(o)
        notify(o.customer.user_id, "order_accepted", f"Order {o.order_number} accepted",
               f"{g.farmer.user.name} accepted your order. Pickup has been scheduled.", f"/customer/orders/{oid}")
        db.session.commit()
        flash(f"Order {o.order_number} accepted. Delivery tracking has started.", "success")
    return redirect(url_for("farmer.orders"))


@bp.post("/orders/<int:oid>/reject")
def reject_order(oid):
    o = _own_order(oid)
    if o.status != "PLACED":
        flash("Only new orders can be rejected.", "warning")
        return redirect(url_for("farmer.orders"))
    o.status = "REJECTED"
    for it in o.items:
        if it.product:
            it.product.quantity += it.quantity
            if it.product.status == "SOLD_OUT":
                it.product.status = "ACTIVE"
    if o.payment_status == "PAID":
        o.payment_status = "REFUNDED"
    notify(o.customer.user_id, "order_rejected", f"Order {o.order_number} was declined",
           "The farmer could not fulfil this order. Any payment will be refunded.", f"/customer/orders/{oid}")
    db.session.commit()
    flash("Order rejected and stock restored.", "info")
    return redirect(url_for("farmer.orders"))


@bp.post("/orders/<int:oid>/next")
def next_order_step(oid):
    o = _own_order(oid)
    if logistics_service.advance(o):
        db.session.commit()
        flash(f"Order {o.order_number} updated: {o.delivery.status if o.delivery else o.status}.", "success")
    return redirect(request.referrer or url_for("farmer.orders"))


# ---------------- Market & AI ----------------
@bp.route("/market-prices")
def market_prices():
    crop = request.args.get("crop", "Tomato")
    state = request.args.get("state", g.farmer.state or "Karnataka")
    series = market_service.price_series(crop, state, 90)
    return render_template("farmer/market_prices.html", crops=CROPS, states=STATES, crop=crop, state=state,
                           markets=market_service.compare_markets(crop),
                           overview=market_service.market_overview(state),
                           chart={"labels": [d.strftime("%d %b") for d, _, _ in series],
                                  "prices": [round(p) for _, p, _ in series],
                                  "supply": [round(a, 1) for _, _, a in series]})


@bp.route("/ai-insights")
def ai_insights():
    state = g.farmer.state or "Karnataka"
    return render_template("farmer/ai_insights.html", crops=CROPS, states=STATES, state=state,
                           overview=market_service.market_overview(state),
                           weather=weather_service.get_weather(state, g.farmer.latitude, g.farmer.longitude))


@bp.route("/ai/price")
def price_page():
    hist = PricePrediction.query.join(Product, isouter=True).filter(
        db.or_(Product.farmer_id == g.farmer.farmer_id, PricePrediction.product_id.is_(None))).order_by(
        PricePrediction.prediction_date.desc()).limit(15).all()
    return render_template("farmer/price_prediction.html", crops=CROPS, states=STATES, hist=hist,
                           state=g.farmer.state)


@bp.route("/ai/demand")
def demand_page():
    hist = DemandPrediction.query.order_by(DemandPrediction.prediction_date.desc()).limit(15).all()
    return render_template("farmer/demand_prediction.html", crops=CROPS, states=STATES, hist=hist,
                           state=g.farmer.state)


@bp.route("/crop-analysis")
def crop_analysis():
    hist = CropAnalysis.query.filter_by(farmer_id=g.farmer.farmer_id).order_by(CropAnalysis.created_at.desc()).all()
    return render_template("farmer/crop_analysis.html", crops=CROPS, hist=hist)


@bp.route("/ai/recommendations")
def recommendations():
    recs = AIRecommendation.query.filter_by(farmer_id=g.farmer.farmer_id).order_by(
        AIRecommendation.created_at.desc()).all()
    return render_template("farmer/recommendations.html", recs=recs, loads=json.loads)


# ---------------- Auctions ----------------
@bp.route("/auctions", methods=["GET", "POST"])
def auctions():
    from routes.auction import close_expired
    close_expired()
    if request.method == "POST":
        try:
            qty = float(request.form["quantity_kg"])
            start_price = float(request.form["starting_price"])
            inc = float(request.form.get("min_increment") or 20)
            start = datetime.strptime(request.form["start_time"], "%Y-%m-%dT%H:%M")
            end = datetime.strptime(request.form["end_time"], "%Y-%m-%dT%H:%M")
            if qty <= 0 or start_price <= 0 or inc <= 0:
                raise ValueError("Quantity, price and minimum bid must be positive.")
            if end <= start or end <= datetime.now():
                raise ValueError("End time must be after the start time and in the future.")
        except (KeyError, ValueError) as e:
            flash(f"Could not create auction: {e}", "danger")
            return redirect(url_for("farmer.auctions"))
        pid = request.form.get("product_id", type=int)
        prod = _own_product(pid) if pid else None
        a = Auction(farmer_id=g.farmer.farmer_id, product_id=prod.product_id if prod else None,
                    crop_name=prod.name if prod else request.form.get("crop_name", "Produce"),
                    quality=prod.quality if prod else "A", quantity_kg=qty, starting_price=start_price,
                    min_increment=inc, current_price=start_price, start_time=start, end_time=end,
                    status="LIVE" if start <= datetime.now() else "SCHEDULED")
        db.session.add(a)
        db.session.commit()
        flash("Auction created.", "success")
        return redirect(url_for("auction.detail", aid=a.auction_id))
    items = Auction.query.filter_by(farmer_id=g.farmer.farmer_id).order_by(Auction.created_at.desc()).all()
    products = Product.query.filter_by(farmer_id=g.farmer.farmer_id).filter(Product.status != "INACTIVE").all()
    now = datetime.now()
    return render_template("farmer/auctions.html", auctions=items, products=products,
                           default_start=now.strftime("%Y-%m-%dT%H:%M"),
                           default_end=(now + timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M"))


# ---------------- Deliveries / earnings / profile ----------------
@bp.route("/deliveries")
def deliveries():
    items = Delivery.query.join(Order).filter(Order.farmer_id == g.farmer.farmer_id).order_by(
        Delivery.updated_at.desc()).all()
    return render_template("farmer/deliveries.html", deliveries=items)


@bp.route("/earnings")
def earnings():
    orders = Order.query.filter_by(farmer_id=g.farmer.farmer_id).all()
    paid = [o for o in orders if o.payment_status == "PAID"]
    monthly, by_crop = defaultdict(float), defaultdict(float)
    for o in paid:
        monthly[o.created_at.strftime("%Y-%m")] += o.subtotal
        for it in o.items:
            by_crop[it.product_name] += it.line_total
    months = sorted(monthly)[-12:]
    pending = sum(o.subtotal for o in orders if o.payment_status == "PENDING" and o.status not in ("REJECTED",))
    payments = Payment.query.join(Order).filter(Order.farmer_id == g.farmer.farmer_id).order_by(
        Payment.created_at.desc()).limit(20).all()
    return render_template("farmer/earnings.html", total=sum(o.subtotal for o in paid), pending=pending,
                           orders_count=len(paid), months=months, monthly=[round(monthly[m]) for m in months],
                           by_crop=sorted(by_crop.items(), key=lambda x: -x[1]), payments=payments)


@bp.route("/profile", methods=["GET", "POST"])
def profile():
    f, u = g.farmer, current_user()
    if request.method == "POST":
        u.name = request.form.get("name", u.name).strip() or u.name
        u.phone = request.form.get("phone", u.phone)
        for field in ("farm_name", "village", "district", "pincode", "main_crops", "bio"):
            setattr(f, field, request.form.get(field, getattr(f, field)))
        if request.form.get("state") in STATES:
            f.state = request.form["state"]
        try:
            f.farm_size_acres = float(request.form.get("farm_size_acres") or 0) or None
        except ValueError:
            pass
        lat, lng = logistics_service.coords(f.district, f.state)
        f.latitude, f.longitude = lat, lng
        if request.form.get("new_password"):
            if len(request.form["new_password"]) < 6:
                flash("New password must be at least 6 characters.", "danger")
                return redirect(url_for("farmer.profile"))
            u.set_password(request.form["new_password"])
        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("farmer.profile"))
    return render_template("farmer/profile.html", f=f, u=u, states=STATES)
