import json
import os
from collections import defaultdict
from datetime import date, datetime, timedelta

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, g

from extensions import db
from models import (Product, Category, Order, AIRecommendation, PricePrediction, DemandPrediction,
                    CropAnalysis, Auction, Delivery, Payment)
from services import ai_service, market_service, weather_service, logistics_service, geo_service
from services.notification_service import notify
from utils.auth import role_required, current_user
from ai_engine.crops import NO_MANDI_PRICES
from utils.helpers import save_image, CROP_CATEGORY, STATES, state_from_location, datefmt, crop_image, base_crop, \
    by_category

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


def _my_crops(f):
    """Crops this farmer grows or sells (main crops in the profile + active listings)."""
    names = [c for c in (f.main_crops or "").split(",") if c.strip()]
    names += [p.crop for p in Product.query.filter_by(farmer_id=f.farmer_id, status="ACTIVE").all()]
    return {base_crop(n) for n in names}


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
    state = (rec.location if rec else None) or (rec.product.state if rec and rec.product else None) \
        or f.state or "Karnataka"
    pred = None
    if rec and rec.product_id:
        pred = PricePrediction.query.filter_by(product_id=rec.product_id).order_by(
            PricePrediction.prediction_date.desc()).first()
    horizons = (pred.details or {}).get("horizons") if pred else None
    weather = weather_service.get_weather(f.state or "Karnataka", f.latitude, f.longitude)
    return render_template("farmer/dashboard.html", greeting=_greeting(), stats=stats, rec=rec, pred=pred,
                           horizons=horizons, crop=crop, state=state, weather=weather,
                           reasons=json.loads(rec.reasons) if rec and rec.reasons else [],
                           chart=market_service.chart_data(crop, state, 26, horizons),
                           recent_orders=orders.order_by(Order.created_at.desc()).limit(5).all(),
                           overview=market_service.top_overview(f.state or "Karnataka", _my_crops(f), 10))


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
        p.image = image_path or crop_image(p.crop)
        db.session.add(p)
        db.session.flush()
        report = ai_service.full_pipeline(g.farmer, p, image_path)
        db.session.commit()
        flash("Your produce is saved as a draft. Read the advice below, then press "
              "'List in marketplace' when you are ready to sell.", "success")
        for msg in report["errors"]:
            flash(msg, "warning")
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
    state = p.state or "Karnataka"
    weather = weather_service.get_weather(state, g.farmer.latitude, g.farmer.longitude)
    horizons = (price.details or {}).get("horizons") if price else None
    reasons = json.loads(rec.reasons) if rec and rec.reasons else []
    problem = None
    if not rec:
        try:
            ai_service.price_prediction(p.crop, state, save=False)
        except (ValueError, RuntimeError) as e:
            problem = str(e)
    return render_template("farmer/ai_report.html", p=p, rec=rec, price=price, demand=demand, analysis=analysis,
                           weather=weather, horizons=horizons, reasons=reasons, problem=problem,
                           fresh=market_service.freshness(p.crop, state),
                           chart=market_service.chart_data(p.crop, state, 52, horizons))


@bp.post("/produce/<int:pid>/reanalyze")
def reanalyze(pid):
    p = _own_product(pid)
    img = p.image if p.image and p.image.startswith("uploads/") else None
    report = ai_service.full_pipeline(g.farmer, p, img)
    db.session.commit()
    if report["errors"]:
        for msg in report["errors"]:
            flash(msg, "warning")
    else:
        flash("Advice updated with the latest market and weather data.", "success")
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
SAMPLE_LEAVES = {"tomato_early_blight": "Tomato", "potato_late_blight": "Potato", "tomato_healthy": "Tomato",
                 "maize_common_rust": "Maize"}
CONDITIONS = ["Healthy", "Some damage or spots", "Diseased"]


def _num(value, lo=None, hi=None):
    """Parses an optional number from a form; returns None when empty, raises ValueError when invalid."""
    if value in (None, ""):
        return None
    v = float(value)
    if (lo is not None and v < lo) or (hi is not None and v > hi):
        raise ValueError
    return v


def _crop_state(default_crop=None):
    crop = request.args.get("crop") or default_crop
    state = request.args.get("state") or g.farmer.state or "Karnataka"
    if state not in STATES:
        state = "Karnataka"
    return crop, state


def chart_has(crop, state):
    return bool(market_service.weekly_history(crop, state, 4))


@bp.route("/market-prices")
def market_prices():
    crop, state = _crop_state("Tomato")
    if crop not in CROPS:
        crop = "Tomato"
    overview = market_service.market_overview(state)
    groups = [cat for cat, _ in by_category([m["crop"] for m in overview])]
    cat = request.args.get("cat") or CROP_CATEGORY.get(crop)
    if cat != "All" and cat not in groups:
        cat = "All"
    shown = [m for m in overview if cat == "All" or CROP_CATEGORY.get(m["crop"]) == cat]
    farm = geo_service.person_point(g.farmer)
    sort = request.args.get("sort") or "price"
    if sort == "near" and farm:
        markets = market_service.near_markets(crop, farm)
    else:
        sort = "price"
        markets = market_service.with_distance(market_service.compare_markets(crop, state), farm)
    return render_template("farmer/market_prices.html", crops=CROPS, states=STATES, crop=crop, state=state,
                           markets=markets, sort=sort, farm=farm, groups=groups, cat=cat,
                           overview=shown,
                           fresh=market_service.freshness(crop, state),
                           chart=market_service.chart_data(crop, state, 104),
                           no_data=NO_MANDI_PRICES.get(crop) if not chart_has(crop, state) else None)


@bp.route("/ai/price")
def price_page():
    crop, state = _crop_state()
    result = error = chart = None
    my_price = None
    if crop:
        try:
            my_price = _num(request.args.get("my_price"), 1, 1_000_000)
        except ValueError:
            error = "Please enter your price as a number of rupees per quintal (for example 2400), or leave it empty."
        if crop not in CROPS:
            error = "Please choose a crop from the list."
        if not error:
            try:
                result = ai_service.price_prediction(crop, state, my_price)
                db.session.commit()
            except (ValueError, RuntimeError) as e:
                error = str(e)
        if crop in CROPS:
            chart = market_service.chart_data(crop, state, 52, result["horizons"] if result else None)
    hist = PricePrediction.query.join(Product, isouter=True).filter(
        db.or_(Product.farmer_id == g.farmer.farmer_id, PricePrediction.product_id.is_(None))).order_by(
        PricePrediction.prediction_date.desc()).limit(10).all()
    return render_template("farmer/price_prediction.html", crops=CROPS, states=STATES, hist=hist, crop=crop,
                           state=state, my_price=my_price, result=result, error=error, chart=chart)


@bp.route("/ai/demand")
def demand_page():
    from ai_engine.demand_prediction.preprocess import ARRIVAL_CROPS
    crop, state = _crop_state()
    result = error = chart = None
    if crop:
        if crop not in ARRIVAL_CROPS:
            error = (f"Mandi arrival records are published only for {', '.join(ARRIVAL_CROPS)}, "
                     f"so a supply outlook is not available for {crop}.")
        else:
            try:
                result = ai_service.demand_prediction(crop, state)
                db.session.commit()
            except (ValueError, RuntimeError) as e:
                error = str(e)
            rows = [h for h in market_service.weekly_history(crop, state, 520) if h[2]][-78:]
            chart = {"labels": [d.strftime("%d %b %y") for d, *_ in rows],
                     "arrivals": [round(a) for _, _, a, _ in rows]}
    hist = DemandPrediction.query.join(Product, isouter=True).filter(
        db.or_(Product.farmer_id == g.farmer.farmer_id, DemandPrediction.product_id.is_(None))).order_by(
        DemandPrediction.prediction_date.desc()).limit(10).all()
    return render_template("farmer/demand_prediction.html", crops=ARRIVAL_CROPS, states=STATES, hist=hist,
                           crop=crop, state=state, result=result, error=error, chart=chart)


@bp.route("/ai-insights")
def ai_insights():
    """'Should I sell now?' - price forecast + market supply + weather + crop condition -> clear advice."""
    crop, state = _crop_state()
    form = {"crop": crop, "state": state, "my_price": request.args.get("my_price", ""),
            "quantity": request.args.get("quantity", ""), "unit": request.args.get("unit", "quintal"),
            "days": request.args.get("days", "0"), "condition": request.args.get("condition", "Healthy")}
    weather = weather_service.get_weather(state, g.farmer.latitude, g.farmer.longitude)
    out = {"error": None}
    if crop:
        try:
            if crop not in CROPS:
                raise ValueError("Please choose a crop from the list.")
            try:
                my_price = _num(form["my_price"], 1, 1_000_000)
                qty = _num(form["quantity"], 0, 10_000_000) or 0
                days = int(_num(form["days"], 0, 365) or 0)
            except ValueError:
                raise ValueError("Please check the numbers: price and quantity must be positive numbers, "
                                 "and days since harvest must be between 0 and 365.")
            condition = form["condition"] if form["condition"] in CONDITIONS else "Healthy"
            qty_kg = qty * UNIT_TO_KG.get(form["unit"], 100)
            price = ai_service.price_prediction(crop, state, my_price, save=False)
            demand, supply_note = None, None
            try:
                demand = ai_service.demand_prediction(crop, state, save=False)
                if ai_service.supply_level_for_advice(demand) is None:
                    supply_note = (f"The newest mandi arrival figures are from "
                                   f"{datefmt(demand['arrivals_data_until'])}, so the supply outlook is only a rough "
                                   f"seasonal guide and was not used in this advice.")
            except (ValueError, RuntimeError) as e:
                supply_note = str(e)
            farmer_price = my_price or price["market_price"]
            adv = ai_service.selling_advice(crop, state, farmer_price, qty_kg, days, condition, price, demand, weather)
            db.session.add(AIRecommendation(
                farmer_id=g.farmer.farmer_id, crop=crop, location=state, current_price=farmer_price,
                predicted_price=adv["expected_price"],
                demand_level=demand["demand_level"] if demand else None, weather_risk=weather["risk"],
                crop_condition=condition, recommendation=adv["label"], confidence=adv["confidence"],
                reasons=json.dumps(adv["reasons"])))
            db.session.commit()
            out.update(price=price, demand=demand, supply_note=supply_note, advice=adv, farmer_price=farmer_price,
                       chart=market_service.chart_data(crop, state, 26, price["horizons"]))
        except (ValueError, RuntimeError) as e:
            out["error"] = str(e)
    return render_template("farmer/ai_insights.html", crops=CROPS, states=STATES, form=form, conditions=CONDITIONS,
                           weather=weather, overview=market_service.top_overview(state, _my_crops(g.farmer), 12), **out)


@bp.route("/crop-analysis", methods=["GET", "POST"])
def crop_analysis():
    from ai_engine.crop_detection.predict import model_available
    result = None
    if request.method == "POST":
        crop_hint = request.form.get("crop") or None
        try:
            sample = request.form.get("sample")
            if sample:
                if sample not in SAMPLE_LEAVES:
                    abort(400)
                path = _copy_sample(sample)
                crop_hint = SAMPLE_LEAVES[sample]
            else:
                path = save_image(request.files.get("image"), "analysis")
            result = ai_service.crop_analysis(path, g.farmer.farmer_id, crop_hint)
            db.session.commit()
        except ValueError as e:
            flash(str(e), "danger")
        except RuntimeError as e:
            flash(str(e), "danger")
    hist = CropAnalysis.query.filter_by(farmer_id=g.farmer.farmer_id).order_by(CropAnalysis.created_at.desc()).limit(12).all()
    return render_template("farmer/crop_analysis.html", crops=["Tomato", "Potato", "Maize"], hist=hist,
                           result=result, samples=SAMPLE_LEAVES, ready=model_available())


def _copy_sample(name):
    import shutil
    import uuid
    from flask import current_app
    folder = os.path.join(current_app.config["UPLOAD_FOLDER"], "analysis")
    os.makedirs(folder, exist_ok=True)
    fname = f"sample_{name}_{uuid.uuid4().hex[:8]}.jpg"
    shutil.copy(os.path.join(current_app.root_path, "static", "images", "samples", f"{name}.jpg"),
                os.path.join(folder, fname))
    return f"uploads/analysis/{fname}"


@bp.route("/ai/recommendations")
def recommendations():
    recs = AIRecommendation.query.filter_by(farmer_id=g.farmer.farmer_id).order_by(
        AIRecommendation.created_at.desc()).limit(60).all()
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
        f.latitude, f.longitude = geo_service.place(f.state or "", f.village or "", f.district or "") or (None, None)
        if request.form.get("new_password"):
            if len(request.form["new_password"]) < 6:
                flash("New password must be at least 6 characters.", "danger")
                return redirect(url_for("farmer.profile"))
            u.set_password(request.form["new_password"])
        db.session.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("farmer.profile"))
    return render_template("farmer/profile.html", f=f, u=u, states=STATES)
