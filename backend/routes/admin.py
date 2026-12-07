import csv
import io
import json
import os
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from flask import Blueprint, render_template, request, redirect, url_for, flash, abort, Response
from sqlalchemy import func

from extensions import db
from models import (User, Farmer, Customer, Product, Category, Order, Payment, Auction, Delivery, MarketPrice,
                    PricePrediction, DemandPrediction, CropAnalysis, AIRecommendation, ModelMetadata, Setting,
                    OrderItem)
from services import logistics_service, market_service
from services.notification_service import notify
from utils.auth import role_required, current_user
from utils.helpers import STATES, CROP_CATEGORY

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.before_request
@role_required("admin")
def _guard():
    pass


def dashboard_stats():
    paid = Payment.query.filter_by(status="SUCCESS")
    revenue = db.session.query(func.coalesce(func.sum(Payment.amount), 0)).filter(Payment.status == "SUCCESS").scalar()
    return {
        "total_farmers": User.query.filter_by(role="farmer").count(),
        "total_customers": User.query.filter_by(role="customer").count(),
        "total_products": Product.query.count(),
        "active_listings": Product.query.filter_by(status="ACTIVE").count(),
        "orders": Order.query.count(),
        "revenue": round(float(revenue), 2),
        "pending_approvals": User.query.filter_by(role="farmer", status="pending").count(),
        "live_auctions": Auction.query.filter_by(status="LIVE").count(),
        "deliveries": Delivery.query.filter(Delivery.status != "Delivered").count(),
        "ai_predictions": PricePrediction.query.count() + DemandPrediction.query.count() + CropAnalysis.query.count(),
        "successful_payments": paid.count(),
    }


@bp.route("/")
@bp.route("/dashboard")
def dashboard():
    stats = dashboard_stats()
    orders = Order.query.all()
    rev = defaultdict(float)
    cnt = defaultdict(int)
    for o in orders:
        m = o.created_at.strftime("%b %Y")
        cnt[m] += 1
        if o.payment_status == "PAID":
            rev[m] += o.total
    months = sorted(set(list(rev) + list(cnt)), key=lambda m: datetime.strptime(m, "%b %Y"))[-8:]
    crops = Counter()
    for it in OrderItem.query.all():
        crops[it.product.crop if it.product else it.product_name] += it.quantity
    status = Counter(o.status for o in orders)
    users = Counter(u.role for u in User.query.all())
    demand = Counter(d.demand_level for d in DemandPrediction.query.all())
    overview = market_service.top_overview("Karnataka", limit=12)
    tomato = market_service.price_series("Tomato", "Karnataka", 52)
    onion = dict((d, p) for d, p, _ in market_service.price_series("Onion", "Karnataka", 52))
    charts = {"months": months, "revenue": [round(rev[m]) for m in months], "orders": [cnt[m] for m in months],
              "crops": crops.most_common(6), "status": list(status.items()), "users": list(users.items()),
              "demand": [demand.get(k, 0) for k in ("LOW", "MEDIUM", "HIGH")],
              "price_labels": [d.strftime("%d %b %y") for d, _, _ in tomato],
              "tomato": [round(p) for _, p, _ in tomato],
              "onion": [round(onion[d]) if d in onion else None for d, _, _ in tomato]}
    return render_template("admin/dashboard.html", stats=stats, charts=charts, overview=overview,
                           recent=Order.query.order_by(Order.created_at.desc()).limit(6).all(),
                           pending=User.query.filter_by(role="farmer", status="pending").all())


# ---------------- Users ----------------
@bp.route("/users")
def users():
    role = request.args.get("role")
    q = User.query
    if role:
        q = q.filter_by(role=role)
    if request.args.get("q"):
        like = f"%{request.args['q']}%"
        q = q.filter(db.or_(User.name.ilike(like), User.email.ilike(like)))
    title = {"farmer": "Farmers", "customer": "Customers"}.get(role, "All Users")
    return render_template("admin/users.html", users=q.order_by(User.created_at.desc()).all(), role=role, title=title)


@bp.route("/farmers")
def farmers():
    return redirect(url_for("admin.users", role="farmer"))


@bp.route("/customers")
def customers():
    return redirect(url_for("admin.users", role="customer"))


@bp.post("/users/<int:uid>/status")
def user_status(uid):
    u = db.session.get(User, uid) or abort(404)
    action = request.form.get("action")
    if u.role == "admin":
        flash("Admin accounts cannot be changed here.", "warning")
    elif action == "approve":
        u.status = "active"
        notify(u.user_id, "approval", "Account approved", "Your farmer account is approved. Start selling!",
               "/farmer/dashboard")
        flash(f"{u.name} approved.", "success")
    elif action == "suspend":
        u.status = "suspended"
        flash(f"{u.name} suspended.", "info")
    elif action == "activate":
        u.status = "active"
        flash(f"{u.name} re-activated.", "success")
    db.session.commit()
    return redirect(request.referrer or url_for("admin.users"))


# ---------------- Products & categories ----------------
@bp.route("/products")
def products():
    q = Product.query
    if request.args.get("status"):
        q = q.filter_by(status=request.args["status"])
    return render_template("admin/products.html", products=q.order_by(Product.created_at.desc()).all())


@bp.post("/products/<int:pid>/status")
def product_status(pid):
    p = db.session.get(Product, pid) or abort(404)
    if request.form.get("status") in ("ACTIVE", "INACTIVE"):
        p.status = request.form["status"]
        db.session.commit()
        flash(f"{p.name} is now {p.status}.", "success")
    return redirect(request.referrer or url_for("admin.products"))


@bp.route("/categories", methods=["GET", "POST"])
def categories():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        if not name:
            flash("Category name required.", "danger")
        elif Category.query.filter_by(name=name).first():
            flash("Category already exists.", "warning")
        else:
            db.session.add(Category(name=name, description=request.form.get("description"),
                                    icon=request.form.get("icon") or "basket"))
            db.session.commit()
            flash("Category added.", "success")
        return redirect(url_for("admin.categories"))
    return render_template("admin/categories.html", categories=Category.query.order_by(Category.name).all())


@bp.post("/categories/<int:cid>/delete")
def delete_category(cid):
    c = db.session.get(Category, cid) or abort(404)
    if c.products.count():
        flash("Cannot delete a category that has products.", "warning")
    else:
        db.session.delete(c)
        db.session.commit()
        flash("Category deleted.", "success")
    return redirect(url_for("admin.categories"))


# ---------------- Orders, payments, auctions, deliveries ----------------
@bp.route("/orders")
def orders():
    q = Order.query
    if request.args.get("status"):
        q = q.filter_by(status=request.args["status"])
    return render_template("admin/orders.html", orders=q.order_by(Order.created_at.desc()).all(),
                           next_step=logistics_service.next_step)


@bp.post("/orders/<int:oid>/next")
def order_next(oid):
    o = db.session.get(Order, oid) or abort(404)
    if o.status == "PLACED":
        o.status = "CONFIRMED"
        logistics_service.create_delivery(o)
    else:
        logistics_service.advance(o)
    db.session.commit()
    flash(f"Order {o.order_number} updated.", "success")
    return redirect(request.referrer or url_for("admin.orders"))


@bp.route("/payments")
def payments():
    items = Payment.query.order_by(Payment.created_at.desc()).all()
    total = sum(p.amount for p in items if p.status == "SUCCESS")
    return render_template("admin/payments.html", payments=items, total=total)


@bp.route("/auctions")
def auctions():
    from routes.auction import close_expired
    close_expired()
    return render_template("admin/auctions.html", auctions=Auction.query.order_by(Auction.created_at.desc()).all())


@bp.post("/auctions/<int:aid>/close")
def close_auction(aid):
    a = db.session.get(Auction, aid) or abort(404)
    a.end_time = datetime.now() - timedelta(seconds=1)
    db.session.commit()
    from routes.auction import close_expired
    close_expired()
    flash("Auction closed.", "info")
    return redirect(url_for("admin.auctions"))


@bp.route("/deliveries")
def deliveries():
    return render_template("admin/deliveries.html", deliveries=Delivery.query.order_by(Delivery.updated_at.desc()).all())


# ---------------- Market data ----------------
@bp.route("/market-data", methods=["GET", "POST"])
def market_data():
    from services import market_import
    if request.method == "POST":
        action = request.form.get("action")
        try:
            if action == "upload":
                f = request.files.get("file")
                if not f or not f.filename:
                    raise market_import.ImportProblem("Please choose a CSV file to upload.")
                if not f.filename.lower().endswith(".csv"):
                    raise market_import.ImportProblem("Please upload a .csv file.")
                rep = market_import.import_csv(f.stream, request.form.get("state") or None)
                flash(f"Imported: {rep['mandi_weeks_added']} new and {rep['mandi_weeks_updated']} updated mandi weeks, "
                      f"{rep['state_weeks_refreshed']} state averages refreshed (newest week {rep['latest_week']}). "
                      f"{rep['removed_outside_sane_range'] + rep['removed_outliers']} doubtful prices were skipped.",
                      "success")
            else:
                d = datetime.strptime(request.form["date"], "%Y-%m-%d").date()
                if d > date.today():
                    raise market_import.ImportProblem("The date cannot be in the future.")
                price = float(request.form["price"])
                arrivals = request.form.get("arrivals", type=float)
                crop, market, state = request.form["crop"], request.form["market"].strip(), request.form["location"]
                if crop not in CROP_CATEGORY or state not in STATES or not market:
                    raise market_import.ImportProblem("Please choose a crop and state and type the mandi name.")
                import pandas as pd
                rep = market_import.import_daily(pd.DataFrame([{
                    "date": pd.Timestamp(d), "crop": crop, "state": state, "district": None, "market": market,
                    "price": price, "arrivals": arrivals}]), "admin-entry")
                if rep["removed_outside_sane_range"]:
                    raise market_import.ImportProblem(
                        f"{price:,.0f} is outside the normal range for {crop} "
                        f"(Rs {market_import.PRICE_RANGE[crop][0]:,} - {market_import.PRICE_RANGE[crop][1]:,} "
                        "per quintal). Check that the price is per quintal, not per kg.")
                flash(f"Saved {crop} at {market} for the week of {rep['latest_week']}.", "success")
        except (KeyError, ValueError) as e:
            db.session.rollback()
            flash(str(e) if isinstance(e, market_import.ImportProblem) else "Please fill all fields with valid values.",
                  "danger")
        return redirect(url_for("admin.market_data"))
    crop = request.args.get("crop")
    q = MarketPrice.query
    if crop:
        q = q.filter_by(crop=crop)
    rows = q.order_by(MarketPrice.date.desc(), MarketPrice.crop).limit(40).all()
    markets = [m for (m,) in db.session.query(MarketPrice.market).filter(
        MarketPrice.market != market_service.STATE_MARKET).distinct().order_by(MarketPrice.market).limit(500).all()]
    return render_template("admin/market_data.html", rows=rows, crops=list(CROP_CATEGORY), states=STATES,
                           markets=markets, crop=crop, today=date.today().isoformat(),
                           total=MarketPrice.query.count(), latest=market_import.freshness_table(),
                           fresh_weeks=market_service.FRESH_WEEKS, facts=market_service.site_facts(),
                           has_key=bool(os.getenv("DATA_GOV_IN_API_KEY")))


# ---------------- AI analytics ----------------
@bp.route("/ai-analytics")
def ai_analytics():
    meta = {m.model_key: (m, json.loads(m.metrics_json) if m.metrics_json else {}) for m in ModelMetadata.query.all()}
    counts = {"Price forecasts": PricePrediction.query.count(),
              "Supply outlooks": DemandPrediction.query.count(),
              "Leaf checks": CropAnalysis.query.count(), "Selling advice given": AIRecommendation.query.count()}
    recs = Counter((r.recommendation or "-").split(" ")[0].replace("CONSIDER", "AUCTION").replace("SELL", "SELL NOW")
                   for r in AIRecommendation.query.all())
    conds = Counter(c.crop_condition for c in CropAnalysis.query.all())
    return render_template("admin/ai_analytics.html", meta=meta, counts=counts, recs=list(recs.items()),
                           conds=list(conds.items()),
                           latest_price=PricePrediction.query.order_by(PricePrediction.prediction_date.desc()).limit(10).all(),
                           latest_demand=DemandPrediction.query.order_by(DemandPrediction.prediction_date.desc()).limit(10).all())


# ---------------- Reports ----------------
@bp.route("/reports")
def reports():
    orders = Order.query.all()
    delivered = [o for o in orders if o.status == "DELIVERED"]
    farmer_sales = defaultdict(float)
    for o in orders:
        if o.payment_status == "PAID":
            farmer_sales[o.farmer.user.name] += o.subtotal
    return render_template("admin/reports.html", orders=len(orders), delivered=len(delivered),
                           gmv=sum(o.total for o in orders if o.payment_status == "PAID"),
                           avg=(sum(o.total for o in orders) / len(orders)) if orders else 0,
                           top_farmers=sorted(farmer_sales.items(), key=lambda x: -x[1])[:10])


@bp.route("/reports/<kind>.csv")
def report_csv(kind):
    out = io.StringIO()
    w = csv.writer(out)
    if kind == "orders":
        w.writerow(["order_number", "date", "customer", "farmer", "status", "payment", "subtotal", "delivery", "total"])
        for o in Order.query.order_by(Order.created_at).all():
            w.writerow([o.order_number, o.created_at, o.customer.user.name, o.farmer.user.name, o.status,
                        o.payment_status, o.subtotal, o.delivery_charge, o.total])
    elif kind == "products":
        w.writerow(["id", "name", "crop", "farmer", "quantity_kg", "price_per_quintal", "quality", "status"])
        for p in Product.query.all():
            w.writerow([p.product_id, p.name, p.crop, p.farmer.user.name, p.quantity, p.expected_price, p.quality, p.status])
    elif kind == "predictions":
        w.writerow(["date", "crop", "location", "mandi_price_now", "in_1_week", "in_2_weeks", "in_4_weeks", "confidence", "model"])
        for p in PricePrediction.query.order_by(PricePrediction.prediction_date).all():
            w.writerow([p.prediction_date, p.crop, p.location, p.current_price, p.predicted_7_days,
                        p.predicted_15_days, p.predicted_30_days, p.confidence, p.model_version])
    else:
        abort(404)
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=agri_shop_{kind}.csv"})


# ---------------- Settings ----------------
@bp.route("/settings", methods=["GET", "POST"])
def settings():
    if request.method == "POST" and request.form.get("action") == "password":
        u = current_user()
        new = request.form.get("new_password", "")
        if not u.check_password(request.form.get("current_password", "")):
            flash("Your current password is not correct.", "danger")
        elif len(new) < 8:
            flash("The new password must have at least 8 characters.", "danger")
        elif new != request.form.get("confirm_password", ""):
            flash("The two new passwords are not the same.", "danger")
        else:
            u.set_password(new)
            db.session.commit()
            flash("Your password has been changed.", "success")
        return redirect(url_for("admin.settings"))
    if request.method == "POST":
        numeric = {"delivery_charge", "delivery_rate_per_kg_km", "free_delivery_above", "free_delivery_km",
                   "commission_percent"}
        bad = []
        for s in Setting.query.all():
            if s.setting_key in request.form:
                v = request.form[s.setting_key].strip()
                if s.setting_key in numeric:
                    try:
                        if float(v) < 0:
                            raise ValueError
                    except ValueError:
                        bad.append(s.setting_key.replace("_", " "))
                        continue
                s.setting_value = v
        if bad:
            db.session.rollback()
            flash("Not saved: these must be numbers of 0 or more: " + ", ".join(bad) + ".", "danger")
            return redirect(url_for("admin.settings"))
        db.session.commit()
        flash("Settings saved.", "success")
        return redirect(url_for("admin.settings"))
    return render_template("admin/settings.html", settings=Setting.query.all())
