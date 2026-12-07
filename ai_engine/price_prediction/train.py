"""
Trains the XGBoost price-prediction model.

Run from the project root:   python ai_engine/price_prediction/train.py
Output: ai_engine/price_prediction/model.pkl  (+ metrics in ai_engine/model_metadata.json)

Pipeline: data collection -> cleaning -> missing values -> feature engineering
          -> time-based train/test split -> XGBoost training -> evaluation (MAE, RMSE, R2) -> save
"""
import os
import sys
import json
import datetime as dt

import joblib
import numpy as np
import pandas as pd
from xgboost import XGBRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, ROOT)

from ai_engine.price_prediction.preprocess import build_training_frame, FEATURES, HORIZONS  # noqa: E402
from ai_engine.metadata import update_metadata  # noqa: E402

MODEL_VERSION = "XGBoost v1.0"


def main():
    ds = os.path.join(ROOT, "datasets")
    prices = pd.read_csv(os.path.join(ds, "market_prices.csv"))
    weather = pd.read_csv(os.path.join(ds, "weather.csv"))
    sales = pd.read_csv(os.path.join(ds, "sales.csv"))

    data = build_training_frame(prices, weather, sales)
    data = data.iloc[::2]                       # every 2nd day is enough, keeps training fast
    cutoff = data["date"].quantile(0.8)         # time-based split: last 20% of dates = test set
    train, test = data[data["date"] <= cutoff], data[data["date"] > cutoff]
    print(f"Training rows: {len(train)}  Test rows: {len(test)}")

    model = XGBRegressor(n_estimators=400, max_depth=6, learning_rate=0.05, subsample=0.9,
                         colsample_bytree=0.9, random_state=42, n_jobs=4)
    model.fit(train[FEATURES], train["target"])

    pred_pct = model.predict(test[FEATURES])
    true_price = test["price"] * (1 + test["target"])
    pred_price = test["price"] * (1 + pred_pct)
    mae = mean_absolute_error(true_price, pred_price)
    rmse = float(np.sqrt(mean_squared_error(true_price, pred_price)))
    r2 = r2_score(true_price, pred_price)

    # error per horizon & crop -> used to give each prediction a confidence score
    test = test.assign(abs_pct_err=np.abs(pred_pct - test["target"]))
    mape_by = test.groupby(["crop", "horizon"])["abs_pct_err"].mean().round(4)
    mape_table = {f"{c}|{h}": float(v) for (c, h), v in mape_by.items()}
    mape_by_h = {int(h): float(v) for h, v in test.groupby("horizon")["abs_pct_err"].mean().items()}

    metrics = {"MAE": round(float(mae), 2), "RMSE": round(rmse, 2), "R2": round(float(r2), 4),
               "MAPE_by_horizon": mape_by_h}
    print("Test metrics:", metrics)

    joblib.dump({"model": model, "features": FEATURES, "horizons": HORIZONS,
                 "mape_table": mape_table, "version": MODEL_VERSION, "metrics": metrics},
                os.path.join(HERE, "model.pkl"))

    update_metadata("price_model", {
        "model_name": "Price Prediction (XGBoost Regressor)", "model_version": MODEL_VERSION,
        "training_date": dt.date.today().isoformat(), "dataset_version": "synthetic-prototype-v1",
        "metrics": metrics, "train_rows": int(len(train)), "test_rows": int(len(test)),
    })
    print("Saved model.pkl")


if __name__ == "__main__":
    main()
