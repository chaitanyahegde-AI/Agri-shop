"""AI REST APIs: price prediction, demand prediction, crop image analysis, recommendations."""
from flask import Blueprint, request, jsonify, g

from extensions import db
from services import ai_service
from utils.auth import api_auth
from utils.helpers import save_image, STATES, base_crop

bp = Blueprint("ai_api", __name__, url_prefix="/api/ai")


def _crop_state(d):
    crop = base_crop(d.get("crop"))
    state = d.get("location") or d.get("state") or "Karnataka"
    if state not in STATES:
        raise ValueError(f"location must be one of: {', '.join(STATES)}")
    return crop, state


def _opt_price(d, key="current_price"):
    v = d.get(key)
    if v in (None, ""):
        return None
    try:
        v = float(v)
    except (TypeError, ValueError):
        raise ValueError(f"{key} must be a number (Rs per quintal)")
    if v <= 0:
        raise ValueError(f"{key} must be greater than zero (Rs per quintal)")
    return v


@bp.post("/price-predict")
@api_auth("farmer", "admin")
def price_predict():
    """{"crop":"Tomato","location":"Karnataka","current_price":2400}   (current_price = your price, optional)
    -> latest weekly mandi price and the forecast for 1, 2 and 4 weeks with likely ranges."""
    d = request.get_json(silent=True) or {}
    try:
        crop, state = _crop_state(d)
        price = _opt_price(d)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    try:
        res = ai_service.price_prediction(crop, state, price)
        db.session.commit()
    except (ValueError, RuntimeError) as e:
        return jsonify({"error": str(e)}), 422
    return jsonify(res)


@bp.post("/demand-predict")
@api_auth("farmer", "admin")
def demand_predict():
    """{"crop":"Tomato","location":"Karnataka"} -> market arrivals level (LOW / MEDIUM / HIGH) for next week."""
    d = request.get_json(silent=True) or {}
    try:
        crop, state = _crop_state(d)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    try:
        res = ai_service.demand_prediction(crop, state)
        db.session.commit()
    except (ValueError, RuntimeError) as e:
        return jsonify({"error": str(e)}), 422
    return jsonify(res)


@bp.post("/selling-advice")
@api_auth("farmer", "admin")
def selling_advice():
    """{"crop":"Onion","location":"Maharashtra","current_price":1800,"quantity":2000,
        "days_since_harvest":2,"crop_condition":"Healthy"}
    Combined: price forecast + market supply + weather + crop condition -> SELL NOW / WAIT n WEEKS / CONSIDER AUCTION"""
    from services import weather_service
    d = request.get_json(silent=True) or {}
    try:
        crop, state = _crop_state(d)
        my_price = _opt_price(d)
        qty = float(d.get("quantity") or 0)
        days = int(d.get("days_since_harvest") or 0)
        if qty < 0 or not 0 <= days <= 365:
            raise ValueError("quantity must be >= 0 kg and days_since_harvest between 0 and 365")
    except (TypeError, ValueError) as e:
        return jsonify({"error": str(e)}), 400
    try:
        p = ai_service.price_prediction(crop, state, my_price, save=False)
    except (ValueError, RuntimeError) as e:
        return jsonify({"error": str(e)}), 422
    try:
        dm = ai_service.demand_prediction(crop, state, save=False)
    except (ValueError, RuntimeError):
        dm = None
    w = weather_service.get_weather(state)
    adv = ai_service.selling_advice(crop, state, my_price or p["market_price"], qty, days,
                                    d.get("crop_condition") or "Healthy", p, dm, w)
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
    except RuntimeError as e:
        return jsonify({"error": str(e)}), 503
    except Exception as e:  # noqa: BLE001
        return jsonify({"error": f"The photo could not be checked: {e}"}), 422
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
    try:
        weeks = max(1, min(int(request.args.get("weeks", 26)), 520))
    except ValueError:
        return jsonify({"error": "weeks must be a whole number"}), 400
    s = market_service.price_series(crop, state, weeks)
    return jsonify({"crop": crop, "location": state, "unit": "Rs per quintal (weekly average)",
                    "weeks": [d.isoformat() for d, _, _ in s], "prices": [round(p) for _, p, _ in s],
                    "arrivals_tonnes": [round(a, 1) if a is not None else None for _, _, a in s]})
