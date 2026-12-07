"""
Price prediction (inference) used by POST /api/ai/price-predict.

predict_price(...) returns 7 / 15 / 30 day predicted prices + a confidence score.
"""
import os
import datetime as dt

import joblib
import numpy as np
import pandas as pd

from ai_engine.price_prediction.preprocess import features_from_history, CROPS

HERE = os.path.dirname(os.path.abspath(__file__))
_bundle = None


def _load():
    global _bundle
    if _bundle is None:
        path = os.path.join(HERE, "model.pkl")
        if not os.path.exists(path):
            raise RuntimeError("Price model not trained. Run: python ai_engine/price_prediction/train.py")
        _bundle = joblib.load(path)
    return _bundle


def model_version():
    return _load()["version"]


def predict_price(crop, location, current_price, history, supply_index=1.0, demand_index=1.0,
                  weather=None, month=None):
    """
    crop, location   : e.g. "Tomato", "Karnataka"
    current_price    : farmer's current/expected price in Rs per quintal
    history          : recent daily market prices for this crop+location (oldest -> newest)
    """
    if crop not in CROPS:
        raise ValueError(f"Prediction unavailable for '{crop}'. Supported crops: {', '.join(CROPS)}")
    if not history or len(history) < 8:
        raise ValueError("Prediction unavailable: not enough market price history for this crop/location.")
    b = _load()
    weather = weather or {}
    month = month or dt.date.today().month

    rows = [features_from_history(crop, location, history, supply_index, demand_index, weather, month, h)
            for h in b["horizons"]]
    pct = b["model"].predict(pd.DataFrame(rows, columns=b["features"], dtype=float))

    result = {"current_price": round(float(current_price))}
    errs = []
    for h, p in zip(b["horizons"], pct):
        result[f"predicted_{h}_days"] = int(round(current_price * (1 + float(p)) / 10.0) * 10)
        errs.append(b["mape_table"].get(f"{crop}|{h}", 0.05))
    # confidence: 1 - scaled average validation error for this crop (bounded 0.55 .. 0.97)
    confidence = float(np.clip(1 - 2.5 * np.mean(errs), 0.55, 0.97))
    result["confidence"] = round(confidence, 2)
    result["model_version"] = b["version"]
    return result
