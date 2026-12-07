"""Market arrivals (supply & demand) forecast - inference used by the website and POST /api/ai/demand-predict."""
import os
from datetime import date

import joblib
import numpy as np
import pandas as pd

from ai_engine.demand_prediction.preprocess import (ARRIVAL_CROPS, MAX_GAP, anchor_features, target_features,
                                                    level_from_ratio, per_mandi)
from ai_engine.price_prediction.preprocess import regular_weekly, week_start

HERE = os.path.dirname(os.path.abspath(__file__))
_bundle = None


def _load():
    global _bundle
    if _bundle is None:
        path = os.path.join(HERE, "model.pkl")
        if not os.path.exists(path):
            raise RuntimeError("Demand model not trained. Run: python ai_engine/train_all.py")
        _bundle = joblib.load(path)
    return _bundle


def model_version():
    return _load()["version"]


def _gap_reliability(b, gap):
    """Test-period accuracy of the model for the nearest trained gap (weeks between data and forecast)."""
    by_gap = (b.get("metrics") or {}).get("by_gap") or {}
    if not by_gap:
        return None
    nearest = min(by_gap, key=lambda k: abs(int(k[:-1]) - gap))
    return by_gap[nearest]["model"].get("Accuracy")


def predict_demand(crop, state, history, weather_rows=None, today=None):
    """
    history: list of (week_date, price, arrivals_tonnes, n_markets) for this crop + state, oldest -> newest
    Returns next week's market arrivals level (LOW / MEDIUM / HIGH) with probabilities.
    weather_rows is accepted for API compatibility; the supply model does not use weather.
    """
    if crop not in ARRIVAL_CROPS:
        raise ValueError(f"Market arrival data is published only for {', '.join(ARRIVAL_CROPS)}, "
                         f"so a supply forecast is not available for {crop}.")
    rows = [h for h in history if h[2] is not None and h[2] == h[2] and h[2] > 0 and h[3]]
    if not rows:
        raise ValueError(f"No market arrival records are stored for {crop} in {state}.")
    today = pd.Timestamp(today or date.today())
    last = week_start(max(h[0] for h in rows))
    target = week_start(today) + pd.Timedelta(weeks=1)                 # next week
    gap = int((target - last).days // 7)
    if gap > MAX_GAP:
        raise ValueError(f"Market arrival data for {crop} in {state} was last updated on "
                         f"{last.strftime('%d %b %Y')} - too old for a supply forecast. "
                         f"Please ask the admin to update market data.")
    recent = [h for h in rows if pd.Timestamp(h[0]) > last - pd.Timedelta(weeks=52)]
    if len(recent) < 26:
        raise ValueError(f"Not enough arrival history for {crop} in {state} (need 26 of the last 52 weeks, "
                         f"found {len(recent)}).")
    b = _load()
    df = pd.DataFrame(rows, columns=["date", "price", "arrivals_tonnes", "n_markets"])
    wk = regular_weekly(df["date"], df["price"], per_mandi(df))
    a = wk["arrivals"]
    f = target_features(a, anchor_features(a), gap, crop, state)
    x = f.iloc[[-1]][b["features"]].astype(float).fillna(-1.0)
    probs = b["classifier"].predict_proba(x)[0]
    classes = list(b["classifier"].classes_)
    level = classes[int(np.argmax(probs))]
    ratio = float(np.exp(b["regressor"].predict(x)[0]))
    mandis = float(np.mean([h[3] for h in recent[-12:]]))
    normal_total = float(f["normal"].iloc[-1]) * mandis
    acc = _gap_reliability(b, gap)
    return {"demand_level": level, "ratio_vs_normal": round(ratio, 2),
            "ratio_level": level_from_ratio(ratio),
            "expected_quantity": int(round(ratio * normal_total)),          # tonnes per week, all reporting mandis
            "normal_quantity": int(round(normal_total)),
            "week_of": target.date().isoformat(),
            "arrivals_data_until": last.date().isoformat(),
            "data_age_weeks": gap - 1,
            "gap_weeks": gap,
            "tested_accuracy": round(float(acc), 2) if acc is not None else None,
            "confidence": round(float(np.max(probs)), 2),
            "probabilities": {c: round(float(p), 2) for c, p in zip(classes, probs)},
            "model_version": b["version"]}
