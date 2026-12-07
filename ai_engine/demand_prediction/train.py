"""
Trains the market-arrivals (supply & demand) models on REAL Agmarknet weekly arrivals.
  * RandomForestClassifier -> arrivals level of a target week  LOW / MEDIUM / HIGH  (vs the normal 52-week level)
  * RandomForestRegressor  -> arrivals of the target week as a ratio of normal (-> tonnes)
  Target week = 1 to 26 weeks after the latest arrival data (see preprocess.py).

Run from project root:  python ai_engine/demand_prediction/train.py
Time-based split: train before 2022, validation 2022, test 2023 onwards (never used for training).
Metrics: Accuracy, Precision, Recall, F1, Confusion matrix - compared with two simple baselines:
         "same level as the latest 4 weeks" and "same level as the same week last year".
"""
import datetime as dt
import os
import sys

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import accuracy_score, precision_recall_fscore_support, confusion_matrix

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)

from ai_engine.demand_prediction.preprocess import build_training_frame, FEATURES, LEVELS, GAPS  # noqa: E402
from ai_engine.metadata import update_metadata  # noqa: E402

MODEL_VERSION = "Random Forest v2.0 (Agmarknet arrivals)"
TEST_START = pd.Timestamp("2023-01-01")


def fill(X):
    """Random Forest cannot use empty values: fill with -1 (a value the real features never take)."""
    return X.fillna(-1.0)


def scores(y, yp):
    p, r, f1, _ = precision_recall_fscore_support(y, yp, labels=LEVELS, average="macro", zero_division=0)
    return {"Accuracy": round(float(accuracy_score(y, yp)), 4), "Precision": round(float(p), 4),
            "Recall": round(float(r), 4), "F1": round(float(f1), 4)}


def main():
    ds = os.path.join(ROOT, "datasets")
    data = build_training_frame(pd.read_csv(os.path.join(ds, "market_prices.csv")))
    data = data[data["week"] >= pd.Timestamp("2005-01-01")]
    target_week = data["week"] + pd.to_timedelta(data["gap_weeks"] * 7, unit="D")
    train = data[target_week < TEST_START]
    test = data[data["week"] >= TEST_START]
    print(f"rows  train {len(train):,}  test {len(test):,}")

    clf = RandomForestClassifier(n_estimators=150, max_depth=12, min_samples_leaf=40, class_weight="balanced",
                                 random_state=42, n_jobs=4)
    clf.fit(fill(train[FEATURES]), train["target_level"])
    reg = RandomForestRegressor(n_estimators=100, max_depth=12, min_samples_leaf=40, random_state=42, n_jobs=4)
    reg.fit(fill(train[FEATURES]), np.log(train["target_ratio"]))

    y_pred = clf.predict(fill(test[FEATURES]))
    model_scores = scores(test["target_level"], y_pred)
    base_scores = scores(test["target_level"], test["persist_level"])
    seasonal_scores = scores(test["target_level"], test["seasonal_level"])
    by_gap = {}
    for gap in GAPS:
        m = test["gap_weeks"].values == gap
        by_gap[f"{gap}w"] = {"model": scores(test["target_level"][m], y_pred[m]),
                             "baseline_same_as_now": scores(test["target_level"][m], test["persist_level"][m]),
                             "baseline_same_week_last_year": scores(test["target_level"][m], test["seasonal_level"][m]),
                             "n": int(m.sum())}
        print(f"  gap {gap:2d}w  model acc {by_gap[f'{gap}w']['model']['Accuracy']:.3f}  "
              f"same-as-now {by_gap[f'{gap}w']['baseline_same_as_now']['Accuracy']:.3f}  "
              f"last-year {by_gap[f'{gap}w']['baseline_same_week_last_year']['Accuracy']:.3f}")
    cm = confusion_matrix(test["target_level"], y_pred, labels=LEVELS).tolist()
    ratio_pred = np.exp(reg.predict(fill(test[FEATURES])))
    # median error (weeks with almost no arrivals make the mean percentage error meaningless)
    mape = float(np.median(np.abs(ratio_pred - test["target_ratio"]) / test["target_ratio"]) * 100)
    base_mape = float(np.median(np.abs(test["arr_4w"] - test["target_ratio"]) / test["target_ratio"]) * 100)
    by_crop = {c: {**scores(g["target_level"], y_pred[test["crop"].values == c]), "n": int(len(g))}
               for c, g in test.groupby("crop")}
    print("model   ", model_scores)
    print("baseline same-as-now", base_scores)
    print("baseline same-week-last-year", seasonal_scores)
    print("by crop ", by_crop)
    print(f"arrivals median abs % error {mape:.1f}%  (baseline {base_mape:.1f}%)")

    # final models on all data
    clf_f = RandomForestClassifier(**{**clf.get_params()}).fit(fill(data[FEATURES]), data["target_level"])
    reg_f = RandomForestRegressor(**{**reg.get_params()}).fit(fill(data[FEATURES]), np.log(data["target_ratio"]))

    metrics = {**model_scores, "baseline_same_as_latest": base_scores,
               "baseline_same_week_last_year": seasonal_scores, "by_gap": by_gap,
               "Confusion_matrix": {"labels": LEVELS, "matrix": cm}, "by_crop": by_crop,
               "arrivals_median_abs_pct_error": round(mape, 1), "baseline_arrivals_median_abs_pct_error": round(base_mape, 1),
               "test_period": f"{TEST_START.date()} to {test['week'].max().date()}"}
    covered = sorted({f"{c}|{st}" for c, st in zip(data["crop"], data["state"])})
    joblib.dump({"classifier": clf_f, "regressor": reg_f, "features": FEATURES, "version": MODEL_VERSION,
                 "metrics": metrics, "covered": covered}, os.path.join(HERE, "model.pkl"), compress=3)
    update_metadata("demand_model", {
        "model_name": "Market Arrivals - Supply & Demand (Random Forest)", "model_version": MODEL_VERSION,
        "training_date": dt.date.today().isoformat(),
        "dataset_version": "Agmarknet weekly arrivals (tomato, onion, potato) 2005-2026",
        "metrics": metrics, "train_rows": int(len(train)), "test_rows": int(len(test)), "final_rows": int(len(data))})
    print("Saved model.pkl")


if __name__ == "__main__":
    main()
