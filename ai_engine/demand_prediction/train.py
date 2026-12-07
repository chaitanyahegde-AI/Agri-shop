"""
Trains the demand-prediction models (Random Forest).
  * RandomForestClassifier -> demand level  LOW / MEDIUM / HIGH
  * RandomForestRegressor  -> expected demand quantity (kg per week)

Run from project root:  python ai_engine/demand_prediction/train.py
Metrics: Accuracy, Precision, Recall, F1, Confusion matrix (+ MAE for quantity)
"""
import os
import sys
import datetime as dt

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor
from sklearn.metrics import (accuracy_score, precision_recall_fscore_support, confusion_matrix,
                             mean_absolute_error)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)

from ai_engine.demand_prediction.preprocess import build_training_frame, FEATURES, LEVELS  # noqa: E402
from ai_engine.metadata import update_metadata  # noqa: E402

MODEL_VERSION = "Random Forest v1.0"


def main():
    ds = os.path.join(ROOT, "datasets")
    sales = pd.read_csv(os.path.join(ds, "sales.csv"))
    prices = pd.read_csv(os.path.join(ds, "market_prices.csv"))
    weather = pd.read_csv(os.path.join(ds, "weather.csv"))
    data = build_training_frame(sales, prices, weather)

    cutoff = data["week_start"].quantile(0.8)
    train, test = data[data["week_start"] <= cutoff], data[data["week_start"] > cutoff]
    print(f"Training rows: {len(train)}  Test rows: {len(test)}")

    clf = RandomForestClassifier(n_estimators=150, max_depth=10, random_state=42, n_jobs=4,
                                 class_weight="balanced")
    clf.fit(train[FEATURES], train["level"])
    reg = RandomForestRegressor(n_estimators=150, max_depth=10, min_samples_leaf=3, random_state=42, n_jobs=4)
    reg.fit(train[FEATURES], train["quantity"])

    y_pred = clf.predict(test[FEATURES])
    acc = accuracy_score(test["level"], y_pred)
    p, r, f1, _ = precision_recall_fscore_support(test["level"], y_pred, average="macro", zero_division=0)
    cm = confusion_matrix(test["level"], y_pred, labels=LEVELS).tolist()
    qty_mae = mean_absolute_error(test["quantity"], reg.predict(test[FEATURES]))
    metrics = {"Accuracy": round(float(acc), 4), "Precision": round(float(p), 4),
               "Recall": round(float(r), 4), "F1": round(float(f1), 4),
               "Confusion_matrix": {"labels": LEVELS, "matrix": cm},
               "Quantity_MAE_kg": round(float(qty_mae), 1)}
    print("Test metrics:", metrics)

    joblib.dump({"classifier": clf, "regressor": reg, "features": FEATURES, "version": MODEL_VERSION,
                 "metrics": metrics}, os.path.join(HERE, "model.pkl"), compress=3)
    update_metadata("demand_model", {
        "model_name": "Demand Prediction (Random Forest)", "model_version": MODEL_VERSION,
        "training_date": dt.date.today().isoformat(), "dataset_version": "synthetic-prototype-v1",
        "metrics": metrics, "train_rows": int(len(train)), "test_rows": int(len(test)),
    })
    print("Saved model.pkl")


if __name__ == "__main__":
    main()
