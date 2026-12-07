"""
Simple seasonal-trend forecast for crops the trained XGBoost model does not cover (coconut, coffee, cardamom,
flowers, leafy greens). Same output format as predict.predict_price.

Expected change over h weeks = 60% of the usual change for this time of year (median of past years)
+ 30% of the recent 4-week momentum, limited to +-25%. The likely range and the "within 10%" score come from
testing this same rule on the crop's own last year of prices.
"""
from datetime import date

import numpy as np
import pandas as pd

HORIZONS = (1, 2, 4)
HORIZON_DAYS = {1: 7, 2: 15, 4: 30}
VERSION = "Seasonal trend v1"


def _change(lp, i, h, woy):
    """Expected log change from week i to i+h, using only prices up to week i."""
    past = [lp[j + h] - lp[j] for j in range(max(0, i - 160), i - h + 1)
            if abs(woy[j] - woy[i]) <= 1 or abs(woy[j] - woy[i]) >= 51]
    season = float(np.median(past)) if past else 0.0
    mom = lp[i] - np.mean(lp[max(0, i - 4):i]) if i >= 1 else 0.0
    return float(np.clip(0.6 * season + 0.3 * mom * h / 4, -0.25, 0.25))


def predict_seasonal(crop, state, history, today=None):
    if not history or len(history) < 30:
        raise ValueError(f"Not enough market prices for {crop} in {state} to make a forecast.")
    s = pd.Series([h[1] for h in history], index=pd.to_datetime([h[0] for h in history])).sort_index()
    s = s[s > 0]
    lp = np.log(s.values)
    woy = [d.isocalendar()[1] for d in s.index]
    n = len(lp)
    today = pd.Timestamp(today or date.today())
    anchor = s.index[-1]
    market_now = float(s.iloc[-1])
    out = {"crop": crop, "location": state, "market_price": int(round(market_now)),
           "price_date": anchor.date().isoformat(), "data_age_weeks": int((today - anchor).days // 7),
           "model_version": VERSION, "horizons": []}
    for h in HORIZONS:
        # test the rule on the last year: errors give the range and the reliability
        errs = [lp[i + h] - (lp[i] + _change(lp, i, h, woy)) for i in range(max(60, n - 52 - h), n - h)]
        errs = np.array(errs) if errs else np.array([0.1, -0.1])
        q10, q90 = np.quantile(errs, [0.1, 0.9])
        within = float(np.mean(np.abs(np.exp(errs) - 1) <= 0.10))
        c = _change(lp, n - 1, h, woy)
        out["horizons"].append({
            "weeks": h, "days": HORIZON_DAYS[h], "date": (anchor + pd.Timedelta(weeks=h)).date().isoformat(),
            "price": int(round(market_now * np.exp(c) / 10.0) * 10),
            "change_pct": round(float(np.exp(c) - 1) * 100, 1),
            "low": int(round(market_now * np.exp(c + q10) / 10.0) * 10),
            "high": int(round(market_now * np.exp(c + q90) / 10.0) * 10),
            "within_10pct": round(min(0.95, max(0.05, within)), 2),
            "typical_error_pct": round(float(np.mean(np.abs(np.exp(errs) - 1))) * 100, 1),
            "no_change": False,
        })
    by_h = {x["weeks"]: x for x in out["horizons"]}
    out["predicted_7_days"], out["predicted_15_days"], out["predicted_30_days"] = (
        by_h[1]["price"], by_h[2]["price"], by_h[4]["price"])
    out["confidence"] = round(float(np.clip(by_h[2]["within_10pct"], 0.2, 0.9)), 2)
    out["current_price"] = out["market_price"]
    return out
