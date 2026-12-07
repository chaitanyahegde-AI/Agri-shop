"""
AGRI SHOP - Intelligent Agricultural Marketplace
Run:   python backend/app.py      then open  http://localhost:5000
"""
import os
import sys
import json
import logging
import subprocess
from datetime import datetime, timedelta, date

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(BACKEND_DIR, ".."))
for p in (BACKEND_DIR, ROOT_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

from flask import Flask, render_template, request, jsonify  # noqa: E402

from config import Config  # noqa: E402
from extensions import db, jwt, cors, socketio  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("agri-shop")


def ensure_ml_models():
    """Trains the ML models automatically if they are missing or cannot be loaded on this computer."""
    try:
        from ai_engine.price_prediction import predict as pp
        from ai_engine.demand_prediction import predict as dp
        pp._load()
        dp._load()
    except Exception as e:  # noqa: BLE001
        log.warning("ML models not usable (%s). Training them now - this takes about 30 seconds...", e)
        subprocess.check_call([sys.executable, os.path.join(ROOT_DIR, "ai_engine", "train_all.py")], cwd=ROOT_DIR)
        from ai_engine.price_prediction import predict as pp
        from ai_engine.demand_prediction import predict as dp
        pp._bundle = None
        dp._bundle = None


def sync_model_metadata():
    from models import ModelMetadata
    from ai_engine.metadata import load_metadata
    for key, info in load_metadata().items():
        m = ModelMetadata.query.filter_by(model_key=key).first() or ModelMetadata(model_key=key)
        metrics = info.get("metrics", {})
        m.model_name, m.model_version = info.get("model_name"), info.get("model_version")
        m.training_date = date.fromisoformat(info["training_date"]) if info.get("training_date") else None
        m.accuracy = metrics.get("Accuracy", metrics.get("R2"))
        m.metrics_json = json.dumps(metrics)
        m.dataset_version = info.get("dataset_version")
        db.session.add(m)
    db.session.commit()


def refresh_demo_auctions():
    """DEMO_MODE: keeps the seeded demo auction live so the demonstration always works."""
    from models import Auction
    now = datetime.now()
    for a in Auction.query.filter_by(is_demo=True).all():
        if a.end_time <= now or a.status == "CLOSED":
            a.status, a.winner_customer_id = "LIVE", None
            a.start_time, a.end_time = now - timedelta(hours=1), now + timedelta(hours=2, minutes=15)
    db.session.commit()


def create_app():
    app = Flask(__name__, template_folder="templates", static_folder="static")
    app.config.from_object(Config)
    db.init_app(app)
    jwt.init_app(app)
    cors.init_app(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}}, supports_credentials=True)
    socketio.init_app(app)

    from routes import auth, public, farmer, customer, admin, auction, api, ai_api
    for bp in (public.bp, auth.bp, farmer.bp, customer.bp, admin.bp, auction.bp, api.bp, ai_api.bp):
        app.register_blueprint(bp)

    from utils.helpers import inr
    from utils.auth import current_user
    app.jinja_env.filters["inr"] = inr

    @app.context_processor
    def inject():
        from models import Notification, CartItem
        u = current_user()
        unread = Notification.query.filter_by(user_id=u.user_id, is_read=False).count() if u else 0
        cart = CartItem.query.filter_by(customer_id=u.customer.customer_id).count() if u and u.role == "customer" else 0
        return {"current_user": u, "unread_count": unread, "cart_count": cart, "now": datetime.now()}

    def _err(code, title, msg):
        if request.path.startswith("/api/"):
            return jsonify({"error": msg}), code
        return render_template("errors/error.html", code=code, title=title, message=msg), code

    app.register_error_handler(404, lambda e: _err(404, "Page not found", "The page you are looking for does not exist."))
    app.register_error_handler(403, lambda e: _err(403, "Access denied", "You do not have permission to view this page."))
    app.register_error_handler(413, lambda e: _err(413, "File too large", "Images must be smaller than 5 MB."))

    @app.errorhandler(500)
    def server_error(e):
        log.exception("Server error: %s", e)
        db.session.rollback()
        return _err(500, "Something went wrong", "An unexpected error occurred. Please try again.")

    with app.app_context():
        import models  # noqa: F401
        try:
            db.create_all()                     # creates any missing tables (safe to run every time)
        except Exception as e:  # noqa: BLE001
            print("\n" + "!" * 70)
            print("  COULD NOT CONNECT TO THE DATABASE")
            print("  1. Is MySQL running?   2. Is DB_PASSWORD in the .env file correct?")
            print("  3. Did you create the database? (run database/schema.sql in MySQL Workbench)")
            print("  No MySQL? Put this line in .env to use a simple file database instead:")
            print("     DATABASE_URL=sqlite:///agri_shop.db")
            print("  Error detail:", str(e).splitlines()[0][:200])
            print("!" * 70 + "\n")
            sys.exit(1)
        ensure_ml_models()
        from models import User
        if User.query.count() == 0:
            log.info("Empty database - loading demo data...")
            from seed import seed_all
            seed_all()
        sync_model_metadata()
        if app.config["DEMO_MODE"]:
            refresh_demo_auctions()
    return app


app = create_app()

if __name__ == "__main__":
    port = app.config["PORT"]
    print("\n" + "=" * 60)
    print(f"  AGRI SHOP is running!  Open:  http://localhost:{port}")
    print("  Press CTRL + C to stop.")
    print("=" * 60 + "\n")
    socketio.run(app, host=os.getenv("HOST", "127.0.0.1"), port=port, debug=False, allow_unsafe_werkzeug=True)
