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
    """Checks that the trained models load on this computer; retrains the ML models from datasets/ if not."""
    import warnings
    try:
        from ai_engine.price_prediction import predict as pp
        from ai_engine.demand_prediction import predict as dp
        with warnings.catch_warnings():
            try:        # a model saved by another scikit-learn version may give wrong answers -> retrain
                from sklearn.exceptions import InconsistentVersionWarning
                warnings.simplefilter("error", InconsistentVersionWarning)
            except ImportError:
                pass
            pp._load()
            dp._load()
    except Exception as e:  # noqa: BLE001
        log.warning("Saved ML models cannot be used on this computer (%s). Re-training them from the datasets "
                    "folder - this takes about 2 minutes...", e)
        subprocess.check_call([sys.executable, os.path.join(ROOT_DIR, "ai_engine", "train_all.py")], cwd=ROOT_DIR)
        from ai_engine.price_prediction import predict as pp
        from ai_engine.demand_prediction import predict as dp
        pp._bundle = None
        dp._bundle = None
    from ai_engine.crop_detection.predict import model_available
    if not model_available():
        log.warning("Leaf health model (models/crop_model.onnx) not found - the leaf check page will explain "
                    "how to train it.")


def sync_model_metadata():
    from models import ModelMetadata
    from ai_engine.metadata import load_metadata
    for key, info in load_metadata().items():
        m = ModelMetadata.query.filter_by(model_key=key).first() or ModelMetadata(model_key=key)
        metrics = info.get("metrics", {})
        m.model_name, m.model_version = info.get("model_name"), info.get("model_version")
        m.training_date = date.fromisoformat(info["training_date"]) if info.get("training_date") else None
        m.accuracy = metrics.get("Accuracy")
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

    from utils.helpers import inr, datefmt, by_category, CROP_CATEGORY, crop_image, site_photo, category_icon
    from utils.auth import current_user
    app.jinja_env.filters["inr"] = inr
    app.jinja_env.filters["datefmt"] = datefmt
    app.jinja_env.filters["by_category"] = by_category
    app.jinja_env.globals["crop_category"] = CROP_CATEGORY
    app.jinja_env.globals["crop_image"] = crop_image
    app.jinja_env.globals["site_photo"] = site_photo
    app.jinja_env.globals["category_icon"] = category_icon

    @app.context_processor
    def inject():
        from models import Notification, CartItem
        u = current_user()
        unread = Notification.query.filter_by(user_id=u.user_id, is_read=False).count() if u else 0
        cart = CartItem.query.filter_by(customer_id=u.customer.customer_id).count() if u and u.role == "customer" else 0
        return {"current_user": u, "unread_count": unread, "cart_count": cart, "now": datetime.now(),
                "sample_prices": _sample_flag()}

    _flag = {"t": 0, "v": False}

    def _sample_flag():
        import time
        if time.time() - _flag["t"] > 60:
            from services.sample_prices import has_sample
            _flag["v"], _flag["t"] = has_sample(), time.time()
        return _flag["v"]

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
        from utils.db_setup import ensure_mysql_database, explain_error
        from sqlalchemy.engine import make_url
        url = app.config["SQLALCHEMY_DATABASE_URI"]
        try:
            if ensure_mysql_database(url):     # MySQL: creates the empty 'agri_shop' database if it is missing
                log.info("Created the MySQL database '%s'.", make_url(url).database)
            db.create_all()                     # creates any missing tables (safe to run every time)
        except Exception as e:  # noqa: BLE001
            u = make_url(url)
            problem, fix = explain_error(e, u.host, u.port or 3306, u.username, u.database)
            print("\n" + "!" * 70)
            print("  COULD NOT CONNECT TO THE DATABASE")
            print("  Problem: " + problem)
            print("  Fix:     " + fix)
            print("  Then test again with:  python database/check_connection.py")
            print("!" * 70 + "\n")
            sys.exit(1)
        ensure_ml_models()
        if os.getenv("AGRI_SKIP_AUTO_SEED") != "1":
            from models import User, MarketPrice
            from seed import ensure_reference_data, load_market_data, seed_demo
            ensure_reference_data()
            if MarketPrice.query.count() == 0:
                log.info("Loading real market prices and weather into the database (first start, ~1 minute)...")
                load_market_data()
            if app.config["DEMO_MODE"]:
                from services import sample_prices
                n = sample_prices.fill() + sample_prices.fill_missing()
                if n:
                    log.info("DEMO_MODE=true - added %s sample price rows up to last week (labelled 'sample').", n)
            if app.config["DEMO_MODE"] and User.query.filter_by(role="farmer").count() == 0:
                log.info("DEMO_MODE=true - adding sample farmers, customers and listings...")
                seed_demo()
        sync_model_metadata()
        if not app.config["DEMO_MODE"]:
            if app.config["SECRET_KEY"].startswith("change-") or app.config["JWT_SECRET_KEY"].startswith("change-"):
                log.warning("SECRET_KEY / JWT_SECRET_KEY in .env still have the example values - change them.")
            if os.getenv("ADMIN_PASSWORD", "admin123") == "admin123":
                log.warning("ADMIN_PASSWORD in .env is the example 'admin123'. If you logged in with it, change it "
                            "now: Admin -> Settings -> Change your password.")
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
