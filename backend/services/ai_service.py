"""
AI service - connects the Flask app with the ai_engine package.

Full pipeline (run automatically when a farmer adds produce):
    crop info + market data + historical prices + sales + weather + crop image
        -> crop health (MobileNetV2 / demo)  -> price prediction (XGBoost)
        -> demand prediction (Random Forest) -> selling recommendation (decision engine)
"""
import json
import os
from datetime import date

from flask import current_app

from extensions import db
from models import PricePrediction, DemandPrediction, AIRecommendation, CropAnalysis
from services import market_service, weather_service
from services.notification_service import notify

from ai_engine.price_prediction.predict import predict_price
from ai_engine.demand_prediction.predict import predict_demand
from ai_engine.crop_detection.predict import analyze_crop_image
from ai_engine.decision_engine.selling_advisor import advise


def price_prediction(crop, state, current_price, product_id=None, save=True):
    history, supply = market_service.history_and_supply(crop, state)
    _, _, demand_index = market_service.demand_stats(crop, state)
    w = weather_service.get_weather(state)
    res = predict_price(crop, state, float(current_price), history, supply, demand_index, w["ml_features"],
                        date.today().month)
    if save:
        db.session.add(PricePrediction(product_id=product_id, crop=crop, location=state,
                                       current_price=res["current_price"],
                                       predicted_7_days=res["predicted_7_days"],
                                       predicted_15_days=res["predicted_15_days"],
                                       predicted_30_days=res["predicted_30_days"],
                                       confidence=res["confidence"], model_version=res["model_version"]))
    res["market_price_today"] = round(history[-1]) if history else None
    return res


def demand_prediction(crop, state, product_id=None, save=True):
    history, supply = market_service.history_and_supply(crop, state)
    normal = market_service.normal_price(crop, state) or (history[-1] if history else 1)
    prev, avg, _ = market_service.demand_stats(crop, state)
    w = weather_service.get_weather(state)
    res = predict_demand(crop, state, price_ratio=(history[-1] / normal) if history else 1.0,
                         supply_index=supply, prev_demand=prev, avg_demand=avg, weather=w["ml_features"],
                         month=date.today().month)
    if save:
        db.session.add(DemandPrediction(product_id=product_id, crop=crop, location=state,
                                        expected_quantity=res["expected_quantity"],
                                        demand_level=res["demand_level"], confidence=res["confidence"],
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


def full_pipeline(farmer, product, image_rel_path=None):
    """Runs all AI models for a product and stores one combined AI report."""
    crop, state = product.crop, product.state or "Karnataka"
    report = {"crop": crop, "location": state, "errors": []}

    report["crop_analysis"] = None
    if image_rel_path:
        try:
            report["crop_analysis"] = crop_analysis(image_rel_path, farmer.farmer_id, crop, product.product_id)
        except Exception as e:  # noqa: BLE001
            report["errors"].append(f"Crop analysis failed: {e}")

    weather = weather_service.get_weather(state, farmer.latitude, farmer.longitude)
    report["weather"] = weather
    try:
        report["price"] = price_prediction(crop, state, product.expected_price, product.product_id)
    except Exception as e:  # noqa: BLE001
        report["price"] = None
        report["errors"].append(str(e))
    try:
        report["demand"] = demand_prediction(crop, state, product.product_id)
    except Exception as e:  # noqa: BLE001
        report["demand"] = None
        report["errors"].append(str(e))

    if report["price"] and report["demand"]:
        cond = report["crop_analysis"]["condition"] if report["crop_analysis"] else "Healthy"
        days = (date.today() - product.harvest_date).days if product.harvest_date else 0
        p, d = report["price"], report["demand"]
        adv = advise(crop, product.expected_price, p["predicted_7_days"], p["predicted_15_days"],
                     p["predicted_30_days"], d["demand_level"], weather["risk"], cond, product.quantity,
                     max(days, 0), p["confidence"], d["confidence"])
        report["advice"] = adv
        db.session.add(AIRecommendation(farmer_id=farmer.farmer_id, product_id=product.product_id, crop=crop,
                                        current_price=product.expected_price,
                                        predicted_price=adv["expected_price"] if adv["recommendation"] == "WAIT"
                                        else p["predicted_7_days"],
                                        demand_level=d["demand_level"], weather_risk=weather["risk"],
                                        crop_condition=cond, recommendation=adv["label"],
                                        confidence=adv["confidence"], reasons=json.dumps(adv["reasons"])))
        notify(farmer.user_id, "ai", f"AI report ready: {crop}",
               f"Recommendation: {adv['label']} (confidence {int(adv['confidence'] * 100)}%).",
               f"/farmer/produce/{product.product_id}/ai-report")
        if d["demand_level"] == "HIGH":
            notify(farmer.user_id, "demand", f"High demand for {crop}",
                   f"Expected demand about {d['expected_quantity']:,} kg this week in {state}.")
        if p["predicted_7_days"] > product.expected_price * 1.03:
            notify(farmer.user_id, "price_up", f"{crop} price likely to increase",
                   f"Predicted Rs {p['predicted_7_days']:,}/quintal in 7 days.")
        elif p["predicted_7_days"] < product.expected_price * 0.97:
            notify(farmer.user_id, "price_down", f"{crop} price likely to decrease",
                   f"Predicted Rs {p['predicted_7_days']:,}/quintal in 7 days.")
    else:
        report["advice"] = None
    if weather["risk"] == "HIGH":
        notify(farmer.user_id, "weather", "Weather warning",
               "Heavy rain is likely in the next 3 days. Protect harvested produce.")
    return report
