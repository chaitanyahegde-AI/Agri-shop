import re
from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_jwt_extended import create_access_token

from extensions import db
from models import User, Farmer, Customer
from services.geo_service import place
from services.notification_service import notify_admins
from utils.auth import login_user, current_user
from utils.helpers import STATES

bp = Blueprint("auth", __name__)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def home_for(user):
    return {"admin": "admin.dashboard", "farmer": "farmer.dashboard", "customer": "customer.dashboard"}[user.role]


def _register(data):
    """Shared validation for the web form and the REST API. Returns (user, error)."""
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    phone = (data.get("phone") or "").strip()
    password = data.get("password") or ""
    role = data.get("role") or "customer"
    if role not in ("farmer", "customer"):
        return None, "Invalid role."
    if len(name) < 2:
        return None, "Please enter your full name."
    if not EMAIL_RE.match(email):
        return None, "Please enter a valid email address."
    if phone and not re.fullmatch(r"[6-9]\d{9}", phone):
        return None, "Phone must be a valid 10-digit Indian mobile number."
    if len(password) < 6:
        return None, "Password must be at least 6 characters."
    if User.query.filter_by(email=email).first():
        return None, "An account with this email already exists."
    user = User(name=name, email=email, phone=phone, role=role,
                status="pending" if role == "farmer" else "active")
    user.set_password(password)
    db.session.add(user)
    db.session.flush()
    district = (data.get("district") or "").strip()
    state = data.get("state") if data.get("state") in STATES else "Karnataka"
    lat, lng = place(state, (data.get("village") or "").strip(), district) or (None, None)
    if role == "farmer":
        db.session.add(Farmer(user_id=user.user_id, farm_name=data.get("farm_name") or f"{name}'s Farm",
                              village=data.get("village"), district=district, state=state,
                              pincode=data.get("pincode"), latitude=lat, longitude=lng))
        notify_admins("approval", "New farmer awaiting approval", f"{name} ({district}, {state}) registered.",
                      "/admin/farmers")
    else:
        db.session.add(Customer(user_id=user.user_id, customer_type=data.get("customer_type") or "individual",
                                business_name=data.get("business_name"), village=data.get("village"),
                                district=district, state=state, pincode=data.get("pincode"),
                                latitude=lat, longitude=lng))
    db.session.commit()
    return user, None


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        user, err = _register(request.form)
        if err:
            flash(err, "danger")
            return render_template("auth/register.html", form=request.form, states=STATES)
        if user.role == "farmer":
            flash("Registration successful! Your farmer account will be active after admin approval.", "success")
        else:
            flash("Registration successful! Please log in.", "success")
        return redirect(url_for("auth.login"))
    return render_template("auth/register.html", form={"role": request.args.get("role", "customer")}, states=STATES)


@bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user():
        return redirect(url_for(home_for(current_user())))
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        user = User.query.filter_by(email=email).first()
        if not user or not user.check_password(request.form.get("password") or ""):
            flash("Invalid login: wrong email or password.", "danger")
            return render_template("auth/login.html", email=email)
        if user.status == "suspended":
            flash("This account has been suspended. Contact the admin.", "danger")
            return render_template("auth/login.html", email=email)
        login_user(user)
        nxt = request.args.get("next")
        if nxt and nxt.startswith("/") and not nxt.startswith("//"):
            return redirect(nxt)
        return redirect(url_for(home_for(user)))
    return render_template("auth/login.html")


@bp.route("/logout")
def logout():
    from flask import session
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("public.landing"))


@bp.route("/pending")
def pending():
    return render_template("auth/pending.html")


# ---------------- REST API ----------------
@bp.post("/api/auth/register")
def api_register():
    user, err = _register(request.get_json(silent=True) or {})
    if err:
        return jsonify({"error": err}), 400
    return jsonify({"message": "Registered", "user": user.to_dict()}), 201


@bp.post("/api/auth/login")
def api_login():
    data = request.get_json(silent=True) or {}
    user = User.query.filter_by(email=(data.get("email") or "").strip().lower()).first()
    if not user or not user.check_password(data.get("password") or ""):
        return jsonify({"error": "Invalid login"}), 401
    if user.status != "active":
        return jsonify({"error": f"Account is {user.status}"}), 403
    token = create_access_token(identity=str(user.user_id), additional_claims={"role": user.role})
    return jsonify({"access_token": token, "role": user.role, "name": user.name})
