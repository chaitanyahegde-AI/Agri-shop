# Machine Learning

## Data (`datasets/`)
`market_prices.csv` (daily price + arrivals for 10 crops × 9 markets × 2 years), `weather.csv` (5 states),
`sales.csv` (weekly quantity sold). **Simulated for the prototype** with realistic patterns: crop seasonality,
monsoon rain, rain shocks for perishables, price–demand elasticity, festive season demand. Generator:
`datasets/generate_data.py`. Replace with real Agmarknet data (same columns) and retrain.

Pipeline: collection → cleaning (duplicates, invalid prices) → missing values (median fill / forward fill)
→ feature engineering → **time-based** train/test split (last 20% of dates = test) → training → evaluation → save → Flask API.

## 1. Price prediction — XGBoost Regressor (`ai_engine/price_prediction`)
Target: % price change after *h* days (h = 7, 15, 30), so one model serves every crop and price level.
Features: crop, location, horizon, month, season (Kharif/Rabi/Zaid), 7-day return, 30-day return, price/30-day avg,
price/90-day avg, supply index (arrivals), demand index (sales), temperature, rainfall, humidity.
Prediction = current price × (1 + predicted change). Confidence = 1 − 2.5 × validation error for that crop.

| Metric (test set) | Value |
|---|---|
| MAE | ₹149 / quintal |
| RMSE | ₹235 / quintal |
| R² | 0.997 |
| Mean abs % error | 7d 2.8% · 15d 3.6% · 30d 4.5% |

## 2. Demand prediction — Random Forest (`ai_engine/demand_prediction`)
Classifier → LOW / MEDIUM / HIGH (vs normal weekly demand: <0.9× low, >1.1× high). Regressor → expected kg.
Features: crop, location, month, season, price ratio, supply index, temperature, rainfall, previous week demand.

| Metric (test) | Value |
|---|---|
| Accuracy | 70.2% |
| Precision (macro) | 69.0% |
| Recall (macro) | 71.0% |
| F1 (macro) | 69.6% |
| Quantity MAE | 58 kg |

Confusion matrix is shown in **Admin → AI Analytics**.

## 3. Recommendation — content-based filtering (`ai_engine/recommendation/recommend.py`)
Product vector = category one-hot + crop one-hot + location one-hot + quality score + normalised price.
User profile = weighted mean of purchased (×3) and viewed (×1) products. Ranking = cosine similarity.
Cold start: best quality / lowest price.

## 4. Selling advisor (`ai_engine/decision_engine/selling_advisor.py`)
Score from price trend, demand, weather risk (stronger for perishables), crop condition and days since harvest →
**WAIT** (best price within 7/15 days for perishables, up to 30 days for grains/spices), **SELL NOW**, or **CONSIDER AUCTION**.
Reasons are shown to the farmer.

Retrain: `python ai_engine/train_all.py`. Versions & metrics: `ai_engine/model_metadata.json` and the `model_metadata` table.
