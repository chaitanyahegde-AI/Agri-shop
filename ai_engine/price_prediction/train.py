"""
Trains the XGBoost price-prediction model on REAL Agmarknet weekly mandi prices + NASA POWER weather.

Run from the project root:   python ai_engine/price_prediction/train.py
Output: ai_engine/price_prediction/model.pkl  (+ metrics in ai_engine/model_metadata.json)

Pipeline
  1. data: datasets/market_prices.csv (weekly state prices) + datasets/weather.csv.gz
  2. cleaning (done in datasets/build_datasets.py) -> regular weekly series, short gaps filled (max 2 weeks)
  3. feature engineering (preprocess.py): momentum, moving averages, same-week-last-year, volatility,
     market arrivals, season, 4-week weather
  4. target: log(price after h weeks / price now), h = 1, 2, 4 weeks (only real future prices are used)
  5. time-based split - nothing from the future is used to train:
        train  : weeks before 2022-01-01
        valid  : 2022 (early stopping)
        test   : 2023-01-01 onwards (never seen during training or tuning)
  6. evaluation on the test years against the honest baseline "price stays the same" (naive forecast)
  7. the final model is re-fitted on all weeks with the same settings and saved
"""
import datetime as dt
import os
import sys

import joblib
import numpy as np
import pandas as pd
from xgboost import XGBRegressor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)

from ai_engine.price_prediction.preprocess import (build_training_frame, FEATURES, HORIZONS, CROPS,  # noqa: E402
                                                    APP_STATES)
from ai_engine.metadata import update_metadata  # noqa: E402

MODEL_VERSION = "XGBoost v2.0 (Agmarknet weekly)"
VALID_START, TEST_START = pd.Timestamp("2022-01-01"), pd.Timestamp("2023-01-01")
PARAMS = dict(n_estimators=2000, max_depth=5, learning_rate=0.03, subsample=0.8, colsample_bytree=0.8,
              min_child_weight=20, reg_lambda=2.0, objective="reg:absoluteerror", tree_method="hist",
              random_state=42, n_jobs=4)


def evaluate(df, pred_log):
    """Metrics in rupees, compared with the naive 'no change' forecast."""
    now, true = df["price"].values, df["future_price"].values
    pred = now * np.exp(pred_log)
    err, naive_err = np.abs(pred - true), np.abs(now - true)
    move = true / now - 1
    pmove = pred / now - 1
    big = np.abs(move) >= 0.02                 # direction only matters when the price really moved
    return {
        "n": int(len(df)),
        "MAE_rs": round(float(err.mean()), 1),
        "MAPE_pct": round(float((err / true).mean() * 100), 2),
        "naive_MAE_rs": round(float(naive_err.mean()), 1),
        "naive_MAPE_pct": round(float((naive_err / true).mean() * 100), 2),
        "skill_vs_naive_pct": round(float((1 - err.mean() / naive_err.mean()) * 100), 1),
        "direction_accuracy_pct": round(float((np.sign(move[big]) == np.sign(pmove[big])).mean() * 100), 1)
        if big.any() else None,
        "within_10pct_pct": round(float((err / true <= 0.10).mean() * 100), 1),
    }


def main():
    ds = os.path.join(ROOT, "datasets")
    prices = pd.read_csv(os.path.join(ds, "market_prices.csv"))
    weather = pd.read_csv(os.path.join(ds, "weather.csv.gz"))
    data = build_training_frame(prices, weather)
    data = data[data["week"] >= pd.Timestamp("2005-01-01")]
    train = data[data["week"] < VALID_START]
    valid = data[(data["week"] >= VALID_START) & (data["week"] < TEST_START)]
    test = data[data["week"] >= TEST_START]
    # targets that end after the split date would leak future prices into training
    train = train[train["week"] + pd.to_timedelta(train["horizon"] * 7, unit="D") < VALID_START]
    valid = valid[valid["week"] + pd.to_timedelta(valid["horizon"] * 7, unit="D") < TEST_START]
    print(f"rows  train {len(train):,}  valid {len(valid):,}  test {len(test):,}")

    model = XGBRegressor(**PARAMS, early_stopping_rounds=100)
    model.fit(train[FEATURES], train["target"], eval_set=[(valid[FEATURES], valid["target"])], verbose=False)
    best_n = int(model.best_iteration) + 1
    print(f"best number of trees: {best_n}")

    # shrinkage: on the validation year, find how much of the predicted change to keep (per crop + horizon).
    # 1.0 = trust the model fully, 0.0 = "price stays the same". Markets are noisy, so this avoids over-reacting.
    val_pred = model.predict(valid[FEATURES])
    grid = np.linspace(0, 1, 21)

    def best_alpha(mask):
        y, p = valid["target"].values[mask], val_pred[mask]
        return float(grid[int(np.argmin([np.abs(y - a * p).mean() for a in grid]))])

    shrink = {}
    for h in HORIZONS:
        mh = valid["horizon"].values == h
        shrink[f"ALL|{h}"] = best_alpha(mh)
        for crop in CROPS:
            m = mh & (valid["crop"].values == crop)
            if m.sum() >= 60:
                shrink[f"{crop}|{h}"] = best_alpha(m)
    print("shrinkage:", shrink)

    def alpha_for(crops, horizons):
        return np.array([shrink.get(f"{c}|{h}", shrink[f"ALL|{h}"]) for c, h in zip(crops, horizons)])

    test_pred = model.predict(test[FEATURES]) * alpha_for(test["crop"].values, test["horizon"].values)

    # ---- evaluation on the test years (2023 onwards) ----
    overall = {f"{h}w": evaluate(test[test["horizon"] == h], test_pred[test["horizon"].values == h])
               for h in HORIZONS}
    print("Test (2023+), all states:")
    for k, v in overall.items():
        print(f"  {k}: {v}")
    app = test["state"].isin(APP_STATES).values
    app_metrics = {f"{h}w": evaluate(test[app & (test["horizon"].values == h)],
                                     test_pred[app & (test["horizon"].values == h)]) for h in HORIZONS}
    by_crop = {}
    reliability = {}
    for crop in CROPS:
        for h in HORIZONS:
            m = app & (test["crop"].values == crop) & (test["horizon"].values == h)
            if m.sum() < 20:
                continue
            ev = evaluate(test[m], test_pred[m])
            by_crop[f"{crop}|{h}w"] = ev
            # error band from the real test errors -> shown to the farmer as "likely range"
            resid = np.log(test["future_price"].values[m] / test["price"].values[m]) - test_pred[m]
            reliability[f"{crop}|{h}"] = {
                "n": int(m.sum()), "mape": ev["MAPE_pct"] / 100, "within_10pct": ev["within_10pct_pct"] / 100,
                "skill": ev["skill_vs_naive_pct"] / 100,
                "q10": float(np.quantile(resid, 0.10)), "q90": float(np.quantile(resid, 0.90))}
    for h in HORIZONS:          # fallback band for crops with little test data
        m = app & (test["horizon"].values == h)
        resid = np.log(test["future_price"].values[m] / test["price"].values[m]) - test_pred[m]
        reliability[f"ALL|{h}"] = {"n": int(m.sum()), "mape": app_metrics[f"{h}w"]["MAPE_pct"] / 100,
                                   "within_10pct": app_metrics[f"{h}w"]["within_10pct_pct"] / 100,
                                   "skill": app_metrics[f"{h}w"]["skill_vs_naive_pct"] / 100,
                                   "q10": float(np.quantile(resid, 0.10)), "q90": float(np.quantile(resid, 0.90))}
    for k, v in by_crop.items():
        print(f"  {k:14s} MAPE {v['MAPE_pct']:5.1f}%  naive {v['naive_MAPE_pct']:5.1f}%  "
              f"skill {v['skill_vs_naive_pct']:5.1f}%  dir {v['direction_accuracy_pct']}%  n={v['n']}")

    importance = sorted(zip(FEATURES, model.feature_importances_.tolist()), key=lambda x: -x[1])

    # ---- final model on all data (same settings, tree count found above) ----
    final = XGBRegressor(**{**PARAMS, "n_estimators": best_n})
    final.fit(data[FEATURES], data["target"])

    metrics = {"test_period": f"{TEST_START.date()} to {test['week'].max().date()}",
               "test_all_states": overall, "test_app_states": app_metrics, "test_by_crop": by_crop,
               "shrinkage": shrink, "MAE": app_metrics["1w"]["MAE_rs"], "MAPE": app_metrics["1w"]["MAPE_pct"],
               "Skill_vs_naive_1w": app_metrics["1w"]["skill_vs_naive_pct"],
               "feature_importance": [[f, round(v, 4)] for f, v in importance]}
    # the XGBoost model is stored in XGBoost's own portable format (UBJSON), not as a Python pickle,
    # so it loads on other XGBoost versions too
    joblib.dump({"model_ubj": bytes(final.get_booster().save_raw(raw_format="ubj")), "features": FEATURES, "horizons": HORIZONS, "reliability": reliability,
                 "shrink": shrink,
                 "version": MODEL_VERSION, "metrics": metrics, "trained_until": data["week"].max().date().isoformat()},
                os.path.join(HERE, "model.pkl"), compress=3)
    update_metadata("price_model", {
        "model_name": "Price Prediction (XGBoost, weekly)", "model_version": MODEL_VERSION,
        "training_date": dt.date.today().isoformat(),
        "dataset_version": f"Agmarknet weekly mandi prices 2005-{data['week'].max().year} + NASA POWER weather",
        "metrics": metrics, "train_rows": int(len(train)), "valid_rows": int(len(valid)),
        "test_rows": int(len(test)), "final_rows": int(len(data))})
    print("Saved model.pkl")


if __name__ == "__main__":
    main()
