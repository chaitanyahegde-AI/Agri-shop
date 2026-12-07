"""Live agricultural produce auctions with real-time bidding (Flask-SocketIO)."""
from datetime import datetime

from flask import Blueprint, render_template, request, jsonify, abort, g, session
from flask_socketio import join_room

from extensions import db, socketio
from models import Auction, AuctionBid, Product
from services.notification_service import notify
from utils.auth import role_required, api_auth, current_user

bp = Blueprint("auction", __name__)


def close_expired():
    now = datetime.now()
    for a in Auction.query.filter(Auction.status == "SCHEDULED", Auction.start_time <= now).all():
        a.status = "LIVE"
    for a in Auction.query.filter(Auction.status == "LIVE", Auction.end_time <= now).all():
        a.status = "CLOSED"
        top = a.bids.first()
        if top:
            a.winner_customer_id = top.customer_id
            notify(top.customer.user_id, "auction_won", f"You won the auction: {a.crop_name}",
                   f"Winning bid Rs {top.amount:,.0f}/quintal for {a.quantity_kg:,.0f} kg. The farmer will contact you.",
                   f"/auctions/{a.auction_id}")
            notify(a.farmer.user_id, "auction_closed", f"Auction closed: {a.crop_name}",
                   f"Highest bid Rs {top.amount:,.0f}/quintal by Buyer #{top.customer_id}.", f"/auctions/{a.auction_id}")
        else:
            notify(a.farmer.user_id, "auction_closed", f"Auction closed: {a.crop_name}", "No bids were placed.")
        socketio.emit("auction_closed", {"auction_id": a.auction_id}, to=f"auction_{a.auction_id}")
    db.session.commit()


def place_bid(a, customer, amount):
    """Validates and stores a bid. Returns (bid, error)."""
    if a.status != "LIVE" or a.end_time <= datetime.now():
        return None, "Auction expired or not live."
    minimum = (a.current_price or a.starting_price) + (a.min_increment if a.bids.count() else 0)
    if amount < minimum:
        return None, f"Your bid must be at least Rs {minimum:,.0f}/quintal."
    prev = a.bids.first()
    bid = AuctionBid(auction_id=a.auction_id, customer_id=customer.customer_id, amount=amount)
    a.current_price = amount
    db.session.add(bid)
    notify(a.farmer.user_id, "bid", f"New bid on {a.crop_name}", f"Rs {amount:,.0f}/quintal by Buyer #{customer.customer_id}",
           f"/auctions/{a.auction_id}")
    if prev and prev.customer_id != customer.customer_id:
        notify(prev.customer.user_id, "outbid", f"You were outbid on {a.crop_name}",
               f"New highest bid: Rs {amount:,.0f}/quintal.", f"/auctions/{a.auction_id}")
    db.session.commit()
    socketio.emit("new_bid", {"auction_id": a.auction_id, "amount": amount, "bidder": f"Buyer #{customer.customer_id}",
                              "time": bid.created_at.strftime("%H:%M:%S"), "count": a.bids.count()},
                  to=f"auction_{a.auction_id}")
    return bid, None


@bp.route("/auctions")
@role_required()
def list_auctions():
    close_expired()
    live = Auction.query.filter_by(status="LIVE").order_by(Auction.end_time).all()
    upcoming = Auction.query.filter_by(status="SCHEDULED").order_by(Auction.start_time).all()
    closed = Auction.query.filter_by(status="CLOSED").order_by(Auction.end_time.desc()).limit(10).all()
    return render_template("auction/list.html", live=live, upcoming=upcoming, closed=closed)


@bp.route("/auctions/<int:aid>", methods=["GET", "POST"])
@role_required()
def detail(aid):
    close_expired()
    a = db.session.get(Auction, aid) or abort(404)
    u = current_user()
    if request.method == "POST":  # non-JS fallback for placing a bid
        from flask import flash, redirect, url_for
        if u.role != "customer":
            abort(403)
        _, err = place_bid(a, u.customer, request.form.get("amount", type=float) or 0)
        flash(err or "Bid placed!", "danger" if err else "success")
        return redirect(url_for("auction.detail", aid=aid))
    bids = a.bids.limit(20).all()
    top = bids[0] if bids else None
    return render_template("auction/detail.html", a=a, bids=bids, top=top, now=datetime.now())


# ---------------- REST API ----------------
@bp.get("/api/auctions")
@api_auth()
def api_list():
    close_expired()
    status = request.args.get("status")
    q = Auction.query
    if status:
        q = q.filter_by(status=status.upper())
    return jsonify([dict(a.to_dict(), bids=a.bids.count()) for a in q.order_by(Auction.end_time).all()])


@bp.post("/api/auctions")
@api_auth("farmer")
def api_create():
    d = request.get_json(silent=True) or {}
    try:
        start = datetime.fromisoformat(d.get("start_time")) if d.get("start_time") else datetime.now()
        end = datetime.fromisoformat(d["end_time"])
        qty, price = float(d["quantity_kg"]), float(d["starting_price"])
    except (KeyError, ValueError, TypeError):
        return jsonify({"error": "Required: crop_name, quantity_kg, starting_price, end_time (ISO format)"}), 400
    if end <= start or qty <= 0 or price <= 0:
        return jsonify({"error": "Invalid auction values"}), 400
    pid = d.get("product_id")
    if pid:
        p = db.session.get(Product, pid)
        if not p or p.farmer_id != g.user.farmer.farmer_id:
            return jsonify({"error": "Product not found"}), 404
    a = Auction(farmer_id=g.user.farmer.farmer_id, product_id=pid, crop_name=d.get("crop_name", "Produce"),
                quantity_kg=qty, starting_price=price, current_price=price,
                min_increment=float(d.get("min_increment", 20)), start_time=start, end_time=end,
                status="LIVE" if start <= datetime.now() else "SCHEDULED")
    db.session.add(a)
    db.session.commit()
    return jsonify(a.to_dict()), 201


@bp.post("/api/auctions/<int:aid>/bid")
@api_auth("customer")
def api_bid(aid):
    close_expired()
    a = db.session.get(Auction, aid)
    if not a:
        return jsonify({"error": "Auction not found"}), 404
    try:
        amount = float((request.get_json(silent=True) or {}).get("amount") or request.form.get("amount"))
    except (TypeError, ValueError):
        return jsonify({"error": "Enter a valid bid amount"}), 400
    bid, err = place_bid(a, g.user.customer, amount)
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"message": "Bid placed", "bid": bid.to_dict(), "current_price": a.current_price})


# ---------------- Socket.IO events ----------------
@socketio.on("connect")
def on_connect():
    uid = session.get("user_id")
    if uid:
        join_room(f"user_{uid}")


@socketio.on("join_auction")
def on_join(data):
    try:
        join_room(f"auction_{int(data.get('auction_id'))}")
    except (TypeError, ValueError):
        pass
