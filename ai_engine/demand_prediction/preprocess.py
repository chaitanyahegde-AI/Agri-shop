"""Feature engineering for the Random Forest demand-prediction models."""
import pandas as pd

from ai_engine.price_prediction.preprocess import crop_code, location_code, season_of

FEATURES = ["crop_code", "location_code", "month", "season_code", "price_ratio",
            "supply_index", "temperature", "rainfall", "prev_demand", "prev_demand_ratio"]
LEVELS = ["LOW", "MEDIUM", "HIGH"]


def level_from_ratio(r):
    """Demand level vs the normal (average) weekly demand for that crop & location."""
    if r >= 1.10:
        return "HIGH"
    if r <= 0.90:
        return "LOW"
    return "MEDIUM"


def build_training_frame(sales: pd.DataFrame, prices: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    sales = sales.drop_duplicates().dropna().copy()
    sales["week_start"] = pd.to_datetime(sales["week_start"])
    prices = prices.copy()
    prices["date"] = pd.to_datetime(prices["date"])
    weather = weather.copy()
    weather["date"] = pd.to_datetime(weather["date"])

    frames = []
    for (crop, loc), g in sales.groupby(["crop", "location"]):
        g = g.sort_values("week_start").set_index("week_start")
        mean_qty = g["quantity_sold_kg"].mean()
        mean_price = g["avg_price"].mean()
        arr = prices[(prices.crop == crop) & (prices.location == loc)].groupby("date")["arrivals_tonnes"].mean()
        arr_w = (arr.rolling(7).mean() / arr.rolling(90).mean()).reindex(g.index, method="ffill")
        w = weather[weather.location == loc].set_index("date").sort_index()
        f = pd.DataFrame(index=g.index)
        f["crop"], f["location"] = crop, loc
        f["crop_code"], f["location_code"] = crop_code(crop), location_code(loc)
        f["month"] = g.index.month
        f["season_code"] = [season_of(m) for m in g.index.month]
        f["price_ratio"] = g["avg_price"] / mean_price
        f["supply_index"] = arr_w
        f["temperature"] = w["temperature"].rolling(7).mean().reindex(g.index)
        f["rainfall"] = w["rainfall_mm"].rolling(7).mean().reindex(g.index)
        f["prev_demand"] = g["quantity_sold_kg"].shift(1)
        f["prev_demand_ratio"] = f["prev_demand"] / mean_qty
        f["quantity"] = g["quantity_sold_kg"]
        f["level"] = (g["quantity_sold_kg"] / mean_qty).apply(level_from_ratio)
        frames.append(f)
    return pd.concat(frames).dropna().reset_index()
