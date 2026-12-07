"""Login + role-based authorisation helpers.

Web pages use a secure server-side session cookie.
REST API calls (e.g. from Postman) can use a JWT:  Authorization: Bearer <token>
"""
from functools import wraps
from flask import session, redirect, url_for, flash, abort, jsonify, g, request
from flask_jwt_extended import verify_jwt_in_request, get_jwt_identity, get_jwt
from extensions import db
from models import User


def current_user():
    if "user" in g:
        return g.user
    uid = session.get("user_id")
    g.user = db.session.get(User, uid) if uid else None
    if g.user and g.user.status == "suspended":
        session.clear()
        g.user = None
    return g.user


def login_user(user):
    session.clear()
    session["user_id"] = user.user_id
    session["role"] = user.role
    session.permanent = True


def role_required(*roles):
    """For HTML pages."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            u = current_user()
            if not u:
                flash("Please log in to continue.", "warning")
                return redirect(url_for("auth.login", next=request.path))
            if roles and u.role not in roles:
                abort(403)
            if u.role == "farmer" and u.status == "pending":
                return redirect(url_for("auth.pending"))
            return fn(*a, **kw)
        return wrapper
    return deco


def api_auth(*roles):
    """For JSON APIs: accepts a JWT (Bearer token) OR the logged-in browser session."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*a, **kw):
            user = None
            try:
                verify_jwt_in_request(optional=True)
                ident = get_jwt_identity()
                if ident:
                    user = db.session.get(User, int(ident))
            except Exception:
                return jsonify({"error": "Invalid or expired token"}), 401
            if user is None:
                user = current_user()
            if user is None or user.status == "suspended":
                return jsonify({"error": "Unauthorized access. Please log in."}), 401
            if roles and user.role not in roles:
                return jsonify({"error": "Unauthorized access: your role cannot use this API."}), 403
            g.user = user
            return fn(*a, **kw)
        return wrapper
    return deco
