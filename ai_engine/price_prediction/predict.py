"""
Price prediction (inference) used by the website and POST /api/ai/price-predict.

predict_price(...) forecasts the MANDI price (Rs per quintal) 1, 2 and 4 weeks after the latest market week,
with a likely range (from the model's real errors on 2023-2026 test data) and a reliability score.
"""
import os
from datetime import date

import joblib
import numpy as np
import pandas as pd

from ai_engine.price_prediction.preprocess import (features_for_prediction, CROPS, HORIZONS, HORIZON_DAYS,
                                                    MAX_STALE_WEEKS, week_start)

HERE = os.path.dirname(os.path.abspath(__file__))
_bundle = None
MIN_RECENT_WEEKS = 8           # real prices needed in the last 26 weeks


def _load():
    global _bundle
    if _bundle is None:
        path = os.path.join(HERE, "model.pkl")
        if not os.path.exists(path):
            raise RuntimeError("Price model not trained. Run: python ai_engine/train_all.py")
        bundle = joblib.load(path)
        if "model_ubj" in bundle:            # XGBoost's portable model format
            from xgboost import XGBRegressor
            model = XGBRegressor()
            model.load_model(bytearray(bundle["model_ubj"]))
            bundle["model"] = model
        _bundle = bundle
    return _bundle


def model_version():
    return _load()["version"]


def reliability(crop, horizon):
    rel = _load()["reliability"]
    return rel.get(f"{crop}|{horizon}") or rel[f"ALL|{horizon}"]


def predict_price(crop, state, history, weather_rows=None, today=None):
    """
    crop, state  : e.g. "Tomato", "Karnataka"
    history      : list of (week_date, price_rs_per_quintal, arrivals_tonnes_or_None), oldest -> newest
    weather_rows : DataFrame(date, location, temperature, humidity, rainfall_mm) for this state, or None
    """
    if crop not in CROPS:
        raise ValueError(f"Price forecast is not available for '{crop}'. Available crops: {', '.join(CROPS)}.")
    if not history:
        raise ValueError(f"No market prices are stored for {crop} in {state} yet.")
    today = pd.Timestamp(today or date.today())
    dates = [h[0] for h in history]
    last_week = week_start(max(dates))
    age_weeks = int((week_start(today) - last_week).days // 7)
    if age_weeks > MAX_STALE_WEEKS:
        raise ValueError(f"Market prices for {crop} in {state} were last updated on "
                         f"{last_week.strftime('%d %b %Y')}. A forecast needs prices from the last "
                         f"{MAX_STALE_WEEKS} weeks - please ask the admin to update market prices.")
    recent = [d for d in dates if pd.Timestamp(d) > last_week - pd.Timedelta(weeks=26)]
    if len(recent) < MIN_RECENT_WEEKS:
        raise ValueError(f"Not enough recent market prices for {crop} in {state} to make a reliable forecast "
                         f"(found {len(recent)} weeks in the last 6 months, need {MIN_RECENT_WEEKS}).")

    b = _load()
    X, anchor = features_for_prediction(dates, [h[1] for h in history], [h[2] for h in history],
                                        weather_rows, crop, state)
    change = b["model"].predict(X[b["features"]])
    shrink = b.get("shrink", {})
    market_now = float(pd.Series([h[1] for h in history], index=pd.to_datetime(dates)).sort_index().iloc[-1])

    out = {"crop": crop, "location": state, "market_price": int(round(market_now)),
           "price_date": anchor.date().isoformat(), "data_age_weeks": age_weeks,
           "model_version": b["version"], "horizons": []}
    for h, c in zip(HORIZONS, change):
        c = float(c) * shrink.get(f"{crop}|{h}", shrink.get(f"ALL|{h}", 1.0))
        rel = reliability(crop, h)
        # for this crop and horizon the model did worse than "no change" on the test years -> do not use it
        no_change = rel.get("skill", 0) < 0 and rel.get("n", 0) >= 20 and f"{crop}|{h}" in b["reliability"]
        if no_change:
            c = 0.0
        price = market_now * np.exp(c)
        out["horizons"].append({
            "weeks": h, "days": HORIZON_DAYS[h],
            "date": (anchor + pd.Timedelta(weeks=h)).date().isoformat(),
            "price": int(round(price / 10.0) * 10),
            "change_pct": round(float(np.exp(c) - 1) * 100, 1),
            "low": int(round(market_now * np.exp(c + rel["q10"]) / 10.0) * 10),
            "high": int(round(market_now * np.exp(c + rel["q90"]) / 10.0) * 10),
            "within_10pct": round(float(rel["within_10pct"]), 2),
            "typical_error_pct": round(float(rel["mape"]) * 100, 1),
            "no_change": bool(no_change),
        })
    by_h = {x["weeks"]: x for x in out["horizons"]}
    out["predicted_7_days"], out["predicted_15_days"], out["predicted_30_days"] = (
        by_h[1]["price"], by_h[2]["price"], by_h[4]["price"])
    # confidence = share of past 2-week forecasts for this crop that were within 10% of the real price,
    # reduced when the latest market data is a few weeks old
    conf = reliability(crop, 2)["within_10pct"] * (1 - 0.05 * age_weeks)
    out["confidence"] = round(float(np.clip(conf, 0.2, 0.95)), 2)
    out["current_price"] = out["market_price"]
    return out
