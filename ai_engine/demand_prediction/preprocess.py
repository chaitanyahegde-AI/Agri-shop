"""
Feature engineering for the market-arrivals (supply & demand) model.

Agmarknet records how many tonnes of each crop arrive at (and are traded in) every mandi each day.
This is the real, public measure of market volume. The model forecasts the arrivals in a state for a
target week, compared with the normal level of the 52 weeks before the latest data:
    LOW    (< 80 % of normal)  -> less produce reaching markets, buyers compete, prices tend to hold or rise
    MEDIUM (80 - 120 %)
    HIGH   (> 120 % of normal) -> markets are crowded, prices tend to come under pressure
Arrival data is published for tomato, onion and potato, so those are the crops this model covers.

Arrival figures are not part of the free daily data.gov.in feeds, so the newest arrival data can be weeks
old. The model is therefore trained for gaps of 1 to 26 weeks between the latest arrival data and the
target week, using the arrivals of the same weeks in earlier years (seasonality) - and its accuracy is
measured separately for every gap.
"""
import numpy as np
import pandas as pd

from ai_engine.price_prediction.preprocess import crop_code, state_code, regular_weekly

ARRIVAL_CROPS = ["Tomato", "Onion", "Potato"]
LEVELS = ["LOW", "MEDIUM", "HIGH"]
LOW_CUT, HIGH_CUT = 0.80, 1.20
GAPS = [1, 2, 4, 8, 13, 20, 26]          # weeks between the latest arrival data and the week being forecast
MAX_GAP = 26
FEATURES = ["crop_code", "state_code", "gap_weeks", "t_woy_sin", "t_woy_cos", "t_month",
            "arr_now", "arr_4w", "arr_12w", "arr_trend",
            "t_last_year", "t_two_years_ago", "t_seasonal_avg"]


def level_from_ratio(r):
    if r < LOW_CUT:
        return "LOW"
    if r > HIGH_CUT:
        return "HIGH"
    return "MEDIUM"


def per_mandi(df):
    """Arrivals per reporting mandi (removes the effect of how many mandis happened to report)."""
    n = df["n_markets"].where(df["n_markets"] > 0)
    return df["arrivals_tonnes"] / n


def anchor_features(a: pd.Series):
    """a: regular weekly arrivals per mandi. Features known at each anchor week."""
    normal = a.rolling(52, min_periods=26).mean()
    f = pd.DataFrame(index=a.index)
    f["normal"] = normal
    f["arr_now"] = a / normal
    f["arr_4w"] = a.rolling(4, min_periods=2).mean() / normal
    f["arr_12w"] = a.rolling(12, min_periods=6).mean() / normal
    f["arr_trend"] = a.rolling(4, min_periods=2).mean() / a.shift(4).rolling(4, min_periods=2).mean() - 1
    return f


def target_features(a: pd.Series, f: pd.DataFrame, gap: int, crop: str, state: str):
    """Adds what is known about the TARGET week (anchor + gap) from earlier years."""
    g = f.copy()
    g["crop_code"], g["state_code"], g["gap_weeks"] = crop_code(crop), state_code(state), gap
    tdates = g.index + pd.Timedelta(weeks=gap)
    woy = tdates.isocalendar().week.astype(float).values
    g["t_woy_sin"], g["t_woy_cos"], g["t_month"] = np.sin(2 * np.pi * woy / 52.18), np.cos(2 * np.pi * woy / 52.18), \
        tdates.month
    sm = a.rolling(3, center=True, min_periods=1).mean()        # smoothed arrivals around a week
    g["t_last_year"] = sm.shift(52 - gap) / g["normal"]
    g["t_two_years_ago"] = sm.shift(104 - gap) / g["normal"]
    g["t_seasonal_avg"] = g[["t_last_year", "t_two_years_ago"]].mean(axis=1)
    return g.replace([np.inf, -np.inf], np.nan)


def build_training_frame(prices: pd.DataFrame, weather: pd.DataFrame = None) -> pd.DataFrame:
    prices = prices.copy()
    prices["date"] = pd.to_datetime(prices["date"])
    prices = prices[prices["crop"].isin(ARRIVAL_CROPS) & prices["arrivals_tonnes"].notna()
                    & (prices["arrivals_tonnes"] > 0)]
    frames = []
    for (crop, state), g in prices.groupby(["crop", "location"]):
        if len(g) < 80:
            continue
        wk = regular_weekly(g["date"], g["price"], per_mandi(g))
        a = wk["arrivals"]
        f = anchor_features(a)
        for gap in GAPS:
            t = target_features(a, f, gap, crop, state)
            t["crop"], t["state"] = crop, state
            t["target_ratio"] = a.shift(-gap) / t["normal"]
            frames.append(t.iloc[::2])                     # every 2nd anchor week keeps training quick
    data = pd.concat(frames)
    data = data[data["target_ratio"].notna() & (data["target_ratio"] > 0) & data["arr_now"].notna()
                & data["arr_4w"].notna()]
    data["target_level"] = data["target_ratio"].apply(level_from_ratio)
    data["persist_level"] = data["arr_4w"].apply(level_from_ratio)
    data["seasonal_level"] = data["t_last_year"].apply(lambda r: level_from_ratio(r) if pd.notna(r) else "MEDIUM")
    data.index.name = "week"
    return data.reset_index()
