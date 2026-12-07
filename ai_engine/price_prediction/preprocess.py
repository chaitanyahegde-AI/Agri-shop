"""
Feature engineering for the XGBoost price-prediction model.

The same feature definitions are used for TRAINING (vectorised on the CSV
data) and for PREDICTION (from the recent price history stored in MySQL),
so the model always sees inputs built the same way.
"""
import numpy as np
import pandas as pd

CROPS = ["Tomato", "Onion", "Potato", "Rice", "Wheat", "Maize", "Mango", "Banana", "Chilli", "Turmeric"]
LOCATIONS = ["Karnataka", "Maharashtra", "Tamil Nadu", "Telangana", "Andhra Pradesh"]
HORIZONS = [7, 15, 30]

FEATURES = [
    "crop_code", "location_code", "horizon", "month", "season_code",
    "ret_7", "ret_30", "cur_vs_ma30", "cur_vs_ma90",
    "supply_index", "demand_index",
    "temperature", "rainfall", "humidity",
]


def season_of(month: int) -> int:
    """Indian cropping seasons: 0 = Kharif (Jun-Oct), 1 = Rabi (Nov-Mar), 2 = Zaid/Summer (Apr-May)."""
    if 6 <= month <= 10:
        return 0
    if month in (11, 12, 1, 2, 3):
        return 1
    return 2


def crop_code(crop: str) -> int:
    return CROPS.index(crop) if crop in CROPS else -1


def location_code(location: str) -> int:
    return LOCATIONS.index(location) if location in LOCATIONS else 0


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Data cleaning + missing-value handling."""
    df = df.drop_duplicates()
    df = df[df["price"] > 0]
    df["price"] = df.groupby(["crop", "location"])["price"].transform(lambda s: s.fillna(s.median()))
    return df


def build_training_frame(prices: pd.DataFrame, weather: pd.DataFrame, sales: pd.DataFrame) -> pd.DataFrame:
    prices = clean(prices.copy())
    prices["date"] = pd.to_datetime(prices["date"])
    weather = weather.copy()
    weather["date"] = pd.to_datetime(weather["date"])
    sales = sales.copy()
    sales["week_start"] = pd.to_datetime(sales["week_start"])

    daily = prices.groupby(["crop", "location", "date"]).agg(price=("price", "mean"),
                                                             arrivals=("arrivals_tonnes", "mean")).reset_index()
    frames = []
    for (crop, loc), g in daily.groupby(["crop", "location"]):
        g = g.sort_values("date").set_index("date")
        p = g["price"]
        f = pd.DataFrame(index=g.index)
        f["price"] = p
        f["ret_7"] = p / p.shift(7) - 1
        f["ret_30"] = p / p.shift(30) - 1
        f["cur_vs_ma30"] = p / p.rolling(30).mean()
        f["cur_vs_ma90"] = p / p.rolling(90).mean()
        f["supply_index"] = g["arrivals"].rolling(7).mean() / g["arrivals"].rolling(90).mean()

        w = weather[weather.location == loc].set_index("date").sort_index()
        f["temperature"] = w["temperature"].rolling(7).mean().reindex(f.index)
        f["rainfall"] = w["rainfall_mm"].rolling(7).mean().reindex(f.index)
        f["humidity"] = w["humidity"].rolling(7).mean().reindex(f.index)

        s = sales[(sales.crop == crop) & (sales.location == loc)].set_index("week_start").sort_index()
        di = (s["quantity_sold_kg"] / s["quantity_sold_kg"].mean()).reindex(f.index, method="ffill")
        f["demand_index"] = di

        f["crop_code"] = crop_code(crop)
        f["location_code"] = location_code(loc)
        f["month"] = f.index.month
        f["season_code"] = [season_of(m) for m in f.index.month]
        f["crop"] = crop
        f["location"] = loc
        for h in HORIZONS:
            fh = f.copy()
            fh["horizon"] = h
            fh["target"] = p.shift(-h) / p - 1      # % change after h days
            frames.append(fh)
    data = pd.concat(frames).dropna()
    data = data.reset_index().rename(columns={"index": "date"})
    return data


def features_from_history(crop, location, history, supply_index, demand_index, weather, month, horizon):
    """Builds one feature row for prediction.
    history: list of daily market prices for this crop+location, oldest -> newest (>= 31 values ideal)
    weather: dict(temperature, rainfall, humidity) averaged over recent days
    """
    p = np.array(history, dtype=float)
    now = p[-1]
    ret_7 = now / p[-8] - 1 if len(p) >= 8 else 0.0
    ret_30 = now / p[-31] - 1 if len(p) >= 31 else ret_7
    ma30 = p[-30:].mean()
    ma90 = p[-90:].mean()
    return [
        crop_code(crop), location_code(location), horizon, month, season_of(month),
        ret_7, ret_30, now / ma30, now / ma90,
        supply_index, demand_index,
        weather.get("temperature", 27.0), weather.get("rainfall", 2.0), weather.get("humidity", 65.0),
    ]
