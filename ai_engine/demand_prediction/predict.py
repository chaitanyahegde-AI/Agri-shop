"""Demand prediction (inference) used by POST /api/ai/demand-predict."""
import os
import datetime as dt

import joblib
import numpy as np
import pandas as pd

from ai_engine.price_prediction.preprocess import crop_code, location_code, season_of, CROPS

HERE = os.path.dirname(os.path.abspath(__file__))
_bundle = None


def _load():
    global _bundle
    if _bundle is None:
        path = os.path.join(HERE, "model.pkl")
        if not os.path.exists(path):
            raise RuntimeError("Demand model not trained. Run: python ai_engine/demand_prediction/train.py")
        _bundle = joblib.load(path)
    return _bundle


def model_version():
    return _load()["version"]


def predict_demand(crop, location, price_ratio=1.0, supply_index=1.0, prev_demand=None,
                   avg_demand=None, weather=None, month=None):
    """
    price_ratio : current market price / normal (average) price
    prev_demand : last week's quantity sold (kg) on the platform for this crop & location
    avg_demand  : normal weekly quantity sold (kg)
    """
    if crop not in CROPS:
        raise ValueError(f"Prediction unavailable for '{crop}'.")
    b = _load()
    weather = weather or {}
    month = month or dt.date.today().month
    prev_demand = prev_demand or 1000.0
    avg_demand = avg_demand or prev_demand
    row = pd.DataFrame([[crop_code(crop), location_code(location), month, season_of(month), price_ratio,
                     supply_index, weather.get("temperature", 27.0), weather.get("rainfall", 2.0),
                     prev_demand, prev_demand / avg_demand]], columns=b["features"], dtype=float)
    probs = b["classifier"].predict_proba(row)[0]
    classes = list(b["classifier"].classes_)
    level = classes[int(np.argmax(probs))]
    qty = float(b["regressor"].predict(row)[0])
    return {"demand_level": level, "expected_quantity": int(round(qty / 10.0) * 10),
            "confidence": round(float(np.max(probs)), 2),
            "probabilities": {c: round(float(p), 2) for c, p in zip(classes, probs)},
            "model_version": b["version"]}
