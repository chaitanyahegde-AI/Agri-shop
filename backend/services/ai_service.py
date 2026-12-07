"""
AI service - connects the Flask app with the ai_engine package.

Full pipeline (runs when a farmer adds produce or presses "Refresh"):
    weekly mandi prices (MySQL) + recorded weather + live forecast + optional leaf photo
        -> leaf health (MobileNetV2)  -> price forecast (XGBoost)
        -> market arrivals (Random Forest) -> selling recommendation (decision engine)
"""
import json
import os
from datetime import date

from flask import current_app

from extensions import db
from models import PricePrediction, DemandPrediction, AIRecommendation, CropAnalysis
from services import market_service, weather_service
from services.notification_service import notify
from utils.helpers import datefmt

from ai_engine.price_prediction.predict import predict_price
from ai_engine.demand_prediction.predict import predict_demand
from ai_engine.crop_detection.predict import analyze_crop_image
from ai_engine.decision_engine.selling_advisor import advise


def price_prediction(crop, state, farmer_price=None, product_id=None, save=True):
    from ai_engine.crops import NO_MANDI_PRICES, PRICE_CROPS
    from ai_engine.price_prediction.seasonal import predict_seasonal
    history = market_service.weekly_history(crop, state)
    if crop in NO_MANDI_PRICES or crop not in PRICE_CROPS:
        # crops the trained model does not cover: simple seasonal-trend forecast on the stored prices
        if not history:                      # e.g. coconut with real data only: mandis use different units
            raise ValueError(f"No mandi price forecast for {crop}. {NO_MANDI_PRICES.get(crop, '')}".strip())
        res = predict_seasonal(crop, state, [(d, p, a) for d, p, a, _ in history])
    else:
        last = history[-1][0] if history else None
        res = predict_price(crop, state, [(d, p, a) for d, p, a, _ in history],
                            market_service.weather_rows(state, last))
    if save:
        db.session.add(PricePrediction(
            product_id=product_id, crop=crop, location=state, current_price=res["market_price"],
            predicted_7_days=res["predicted_7_days"], predicted_15_days=res["predicted_15_days"],
            predicted_30_days=res["predicted_30_days"], confidence=res["confidence"],
            farmer_price=farmer_price, price_date=date.fromisoformat(res["price_date"]),
            details_json=json.dumps({"horizons": res["horizons"], "data_age_weeks": res["data_age_weeks"]}),
            model_version=res["model_version"]))
    return res


def demand_prediction(crop, state, product_id=None, save=True):
    history = market_service.weekly_history(crop, state)
    last = history[-1][0] if history else None
    res = predict_demand(crop, state, history, market_service.weather_rows(state, last))
    if save:
        db.session.add(DemandPrediction(
            product_id=product_id, crop=crop, location=state, expected_quantity=res["expected_quantity"],
            demand_level=res["demand_level"], confidence=res["confidence"],
            details_json=json.dumps({k: res.get(k) for k in ("ratio_vs_normal", "normal_quantity", "week_of",
                                                             "probabilities", "data_age_weeks", "gap_weeks",
                                                             "arrivals_data_until", "tested_accuracy")}),
            model_version=res["model_version"]))
    return res


def crop_analysis(image_rel_path, farmer_id, crop_hint=None, product_id=None, save=True):
    full = os.path.join(current_app.root_path, "static", image_rel_path)
    res = analyze_crop_image(full, crop_hint)
    if save:
        db.session.add(CropAnalysis(farmer_id=farmer_id, product_id=product_id, image_path=image_rel_path,
                                    crop_name=res["crop"], crop_condition=res["condition"], status=res["status"],
                                    confidence=res["confidence"], model_version=res["model_version"]))
    res["image_path"] = image_rel_path
    return res


# The supply forecast only changes the selling advice when the arrival data is recent enough for the model
# to beat the simple "same as now" rule clearly (see by_gap metrics in the demand model).
SUPPLY_MAX_GAP_FOR_ADVICE = 8


def supply_level_for_advice(demand):
    if demand and demand.get("gap_weeks", 99) <= SUPPLY_MAX_GAP_FOR_ADVICE:
        return demand["demand_level"]
    return None


def selling_advice(crop, state, farmer_price, quantity_kg=0, days_since_harvest=0, crop_condition="Healthy",
                   price=None, demand=None, weather=None):
    weather = weather or weather_service.get_weather(state)
    return advise(crop, farmer_price, price["market_price"], price["horizons"],
                  supply_level_for_advice(demand), weather["risk"], crop_condition,
                  quantity_kg, days_since_harvest, price["confidence"])


def full_pipeline(farmer, product, image_rel_path=None):
    """Runs all AI models for a product and stores one combined AI report. Never raises for missing data:
    problems are collected in report['errors'] in simple language."""
    crop, state = product.crop, product.state or "Karnataka"
    report = {"crop": crop, "location": state, "errors": [], "notes": []}

    report["crop_analysis"] = None
    if image_rel_path:
        try:
            report["crop_analysis"] = crop_analysis(image_rel_path, farmer.farmer_id, crop, product.product_id)
        except Exception as e:  # noqa: BLE001
            report["errors"].append(f"Leaf check could not read this photo: {e}")

    weather = weather_service.get_weather(state, farmer.latitude, farmer.longitude)
    report["weather"] = weather
    try:
        report["price"] = price_prediction(crop, state, product.expected_price, product.product_id)
    except (ValueError, RuntimeError) as e:
        report["price"] = None
        report["errors"].append(str(e))
    try:
        report["demand"] = demand_prediction(crop, state, product.product_id)
        if supply_level_for_advice(report["demand"]) is None:
            report["notes"].append(
                "The newest mandi arrival figures are from "
                f"{datefmt(report['demand']['arrivals_data_until'])}, so the supply outlook is a rough seasonal guide "
                "and was not used in the selling advice.")
    except (ValueError, RuntimeError) as e:
        report["demand"] = None
        report["notes"].append(str(e))

    report["advice"] = None
    if report["price"]:
        ca = report["crop_analysis"]
        cond = ca["condition"] if ca and ca.get("status") == "Attention Required" else "Healthy"
        days = (date.today() - product.harvest_date).days if product.harvest_date else 0
        p, d = report["price"], report["demand"]
        adv = selling_advice(crop, state, product.expected_price, product.quantity, max(days, 0), cond, p, d, weather)
        report["advice"] = adv
        db.session.add(AIRecommendation(
            farmer_id=farmer.farmer_id, product_id=product.product_id, crop=crop, location=state,
            current_price=product.expected_price, predicted_price=adv["expected_price"],
            demand_level=d["demand_level"] if d else None, weather_risk=weather["risk"], crop_condition=cond,
            recommendation=adv["label"], confidence=adv["confidence"], reasons=json.dumps(adv["reasons"])))
        notify(farmer.user_id, "ai", f"AI advice ready: {crop}",
               f"Advice: {adv['label']}. Open the report to see why.",
               f"/farmer/produce/{product.product_id}/ai-report")
        first = p["horizons"][0]
        if first["change_pct"] >= 5:
            notify(farmer.user_id, "price_up", f"{crop} price may rise",
                   f"Mandi price in {state} may rise about {first['change_pct']:.0f}% next week.")
        elif first["change_pct"] <= -5:
            notify(farmer.user_id, "price_down", f"{crop} price may fall",
                   f"Mandi price in {state} may fall about {abs(first['change_pct']):.0f}% next week.")
    if weather["risk"] == "HIGH":
        notify(farmer.user_id, "weather", "Weather warning",
               "Heavy rain is likely in the next 3 days. Keep harvested produce covered and dry.")
    return report


_META = None


def model_facts():
    """Test-period results of the trained models, in simple numbers for the website."""
    global _META
    if _META is None:
        path = os.path.join(os.path.dirname(current_app.root_path), "ai_engine", "model_metadata.json")
        try:
            with open(path) as fh:
                _META = json.load(fh)
        except (OSError, ValueError):
            _META = {}
    out = {}
    pm = (_META.get("price_model") or {}).get("metrics") or {}
    if pm.get("test_all_states"):
        t = pm["test_all_states"]
        out["price"] = {"within_10_1w": round(t["1w"]["within_10pct_pct"]), "within_10_2w": round(t["2w"]["within_10pct_pct"]),
                        "direction_4w": round(t["4w"]["direction_accuracy_pct"]),
                        "skill_4w": round(t["4w"]["skill_vs_naive_pct"]), "period": pm.get("test_period"),
                        "n": sum(v["n"] for v in t.values())}
    cm = (_META.get("crop_model") or {}).get("metrics") or {}
    if cm.get("Accuracy"):
        out["leaf"] = {"accuracy": round(cm["Accuracy"] * 100), "n": (_META["crop_model"].get("test_rows") or 0),
                       "classes": len(_META["crop_model"].get("classes") or [])}
    dm = (_META.get("demand_model") or {}).get("metrics") or {}
    if dm.get("by_gap"):
        g1 = dm["by_gap"].get("1w", {})
        out["supply"] = {"accuracy_1w": round(g1.get("model", {}).get("Accuracy", 0) * 100),
                         "accuracy": round(dm.get("Accuracy", 0) * 100)}
    return out
