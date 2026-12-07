"""AI REST APIs: price prediction, demand prediction, crop image analysis, recommendations."""
from flask import Blueprint, request, jsonify, g

from extensions import db
from services import ai_service
from utils.auth import api_auth
from utils.helpers import save_image, STATES, base_crop

bp = Blueprint("ai_api", __name__, url_prefix="/api/ai")


@bp.post("/price-predict")
@api_auth("farmer", "admin")
def price_predict():
    """{"crop":"Tomato","quantity":500,"location":"Karnataka","quality":"A","current_price":2400}"""
    d = request.get_json(silent=True) or {}
    crop = base_crop(d.get("crop"))
    state = d.get("location") if d.get("location") in STATES else "Karnataka"
    try:
        price = float(d.get("current_price"))
        if price <= 0:
            raise ValueError
    except (TypeError, ValueError):
        return jsonify({"error": "current_price must be a positive number (Rs per quintal)"}), 400
    try:
        res = ai_service.price_prediction(crop, state, price)
        db.session.commit()
    except (ValueError, RuntimeError) as e:
        return jsonify({"error": str(e)}), 422
    return jsonify(res)


@bp.post("/demand-predict")
@api_auth("farmer", "admin")
def demand_predict():
    """{"crop":"Tomato","location":"Karnataka"}"""
    d = request.get_json(silent=True) or {}
    crop = base_crop(d.get("crop"))
    state = d.get("location") if d.get("location") in STATES else "Karnataka"
    try:
        res = ai_service.demand_prediction(crop, state)
        db.session.commit()
    except (ValueError, RuntimeError) as e:
        return jsonify({"error": str(e)}), 422
    return jsonify(res)


@bp.post("/selling-advice")
@api_auth("farmer", "admin")
def selling_advice():
    """Combined: price + demand + weather + (optional) crop condition -> SELL NOW / WAIT / CONSIDER AUCTION"""
    from ai_engine.decision_engine.selling_advisor import advise
    from services import weather_service
    d = request.get_json(silent=True) or {}
    crop = base_crop(d.get("crop"))
    state = d.get("location") if d.get("location") in STATES else "Karnataka"
    try:
        price = float(d.get("current_price"))
        p = ai_service.price_prediction(crop, state, price, save=False)
        dm = ai_service.demand_prediction(crop, state, save=False)
    except (TypeError, ValueError, RuntimeError) as e:
        return jsonify({"error": f"Prediction unavailable: {e}"}), 422
    w = weather_service.get_weather(state)
    adv = advise(crop, price, p["predicted_7_days"], p["predicted_15_days"], p["predicted_30_days"],
                 dm["demand_level"], w["risk"], d.get("crop_condition", "Healthy"), float(d.get("quantity") or 0),
                 0, p["confidence"], dm["confidence"])
    return jsonify({"price": p, "demand": dm, "weather_risk": w["risk"], "advice": adv})


@bp.post("/crop-analyze")
@api_auth("farmer", "admin")
def crop_analyze():
    """multipart/form-data with field 'image' (+ optional 'crop')"""
    img = request.files.get("image")
    try:
        path = save_image(img, "analysis")
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    farmer_id = g.user.farmer.farmer_id if g.user.role == "farmer" else None
    try:
        res = ai_service.crop_analysis(path, farmer_id, request.form.get("crop") or None)
        db.session.commit()
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": f"Invalid crop image or analysis failed: {e}"}), 422
    return jsonify(res)


@bp.get("/recommendations")
@api_auth("customer")
def recommendations():
    from routes.customer import recommended_products
    g.customer = g.user.customer
    recs = recommended_products(int(request.args.get("limit", 8)))
    return jsonify([{"product_id": p.product_id, "name": p.name, "price_per_kg": p.price_per_kg,
                     "farmer": p.farmer.user.name, "location": p.location, "score": s, "reason": r}
                    for p, s, r in recs])


@bp.get("/market-series")
@api_auth("farmer", "admin")
def market_series():
    from services import market_service
    crop = base_crop(request.args.get("crop", "Tomato"))
    state = request.args.get("location") if request.args.get("location") in STATES else "Karnataka"
    s = market_service.price_series(crop, state, int(request.args.get("days", 60)))
    return jsonify({"labels": [d.strftime("%d %b") for d, _, _ in s], "prices": [round(p) for _, p, _ in s],
                    "supply": [round(a, 1) for _, _, a in s]})
