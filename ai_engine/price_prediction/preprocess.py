"""
Feature engineering for the XGBoost price-prediction model (weekly mandi prices).

The SAME function (series_features) builds the inputs for TRAINING (from datasets/market_prices.csv)
and for PREDICTION (from the weekly prices stored in MySQL), so the model always sees inputs made the same way.

Unit of time = one week (Monday). Forecast horizons = 1, 2 and 4 weeks ahead.
All price features are ratios (scale-free), so one model can learn from every crop and state.
"""
import numpy as np
import pandas as pd

CROPS = ["Tomato", "Onion", "Potato", "Rice", "Wheat", "Maize", "Mango", "Banana", "Chilli", "Turmeric"]
APP_STATES = ["Karnataka", "Maharashtra", "Tamil Nadu", "Telangana", "Andhra Pradesh"]
ALL_STATES = ["Andhra Pradesh", "Assam", "Bihar", "Chattisgarh", "Goa", "Gujarat", "Haryana", "Himachal Pradesh",
              "Jammu and Kashmir", "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra", "Manipur",
              "NCT of Delhi", "Odisha", "Punjab", "Rajasthan", "Tamil Nadu", "Telangana", "Tripura",
              "Uttar Pradesh", "Uttarakhand", "West Bengal"]
HORIZONS = [1, 2, 4]                       # weeks ahead
HORIZON_DAYS = {1: 7, 2: 14, 4: 28}
PERISHABLE = {"Tomato", "Onion", "Potato", "Mango", "Banana"}
MAX_GAP_FILL = 2                           # a missing week is filled from the previous week at most 2 times
MAX_STALE_WEEKS = 6                        # do not forecast from prices older than this

FEATURES = [
    "crop_code", "state_code", "perishable", "horizon",
    "woy_sin", "woy_cos", "month",
    "ret_1w", "ret_2w", "ret_4w", "ret_8w",
    "cur_vs_ma4", "cur_vs_ma12", "cur_vs_ma26", "cur_vs_ma52", "yoy",
    "vol_12w", "density_12w",
    "arr_vs_52w", "arr_ret_4w",
    "temp_4w", "rain_4w", "humidity_4w",
]


def crop_code(crop):
    return CROPS.index(crop) if crop in CROPS else -1


def state_code(state):
    return ALL_STATES.index(state) if state in ALL_STATES else -1


def season_of(month: int) -> int:
    """Indian cropping seasons: 0 = Kharif (Jun-Oct), 1 = Rabi (Nov-Mar), 2 = Zaid/Summer (Apr-May)."""
    if 6 <= month <= 10:
        return 0
    if month in (11, 12, 1, 2, 3):
        return 1
    return 2


def week_start(d):
    d = pd.Timestamp(d).normalize()
    return d - pd.Timedelta(days=d.day_of_week)


def regular_weekly(dates, prices, arrivals=None):
    """Puts observations on a regular Monday-by-Monday index (missing weeks = NaN)."""
    idx = pd.DatetimeIndex([week_start(d) for d in dates])
    df = pd.DataFrame({"price": np.asarray(prices, dtype=float),
                       "arrivals": np.asarray(arrivals if arrivals is not None else [np.nan] * len(idx),
                                              dtype=float)}, index=idx)
    df = df.groupby(level=0).mean()
    full = pd.date_range(df.index.min(), df.index.max(), freq="W-MON")
    return df.reindex(full)


def weekly_weather(weather: pd.DataFrame) -> pd.DataFrame:
    """Daily NASA POWER weather -> 4-week trailing features per state and week."""
    w = weather.copy()
    w["date"] = pd.to_datetime(w["date"])
    w["week"] = w["date"] - pd.to_timedelta(w["date"].dt.day_of_week, unit="D")
    wk = w.groupby(["location", "week"]).agg(temp=("temperature", "mean"), hum=("humidity", "mean"),
                                             rain=("rainfall_mm", "sum")).reset_index()
    out = []
    for loc, g in wk.groupby("location"):
        g = g.set_index("week").sort_index().asfreq("W-MON")
        out.append(pd.DataFrame({"location": loc,
                                 "temp_4w": g["temp"].rolling(4, min_periods=2).mean(),
                                 "humidity_4w": g["hum"].rolling(4, min_periods=2).mean(),
                                 "rain_4w": g["rain"].rolling(4, min_periods=2).sum()}, index=g.index))
    res = pd.concat(out)
    res.index.name = "week"
    return res.reset_index()


def series_features(weekly: pd.DataFrame, crop: str, state: str) -> pd.DataFrame:
    """weekly: regular weekly frame with columns price, arrivals (NaN for missing weeks).
    Returns one feature row per week (horizon column is added later)."""
    p_obs = weekly["price"]
    p = p_obs.ffill(limit=MAX_GAP_FILL)
    a = weekly["arrivals"]
    logp = np.log(p)
    f = pd.DataFrame(index=weekly.index)
    f["price"] = p
    f["observed"] = p_obs.notna()
    f["crop_code"] = crop_code(crop)
    f["state_code"] = state_code(state)
    f["perishable"] = int(crop in PERISHABLE)
    woy = weekly.index.isocalendar().week.astype(float).values
    f["woy_sin"] = np.sin(2 * np.pi * woy / 52.18)
    f["woy_cos"] = np.cos(2 * np.pi * woy / 52.18)
    f["month"] = weekly.index.month
    for k in (1, 2, 4, 8):
        f[f"ret_{k}w"] = p / p.shift(k) - 1
    for k, mp in ((4, 2), (12, 6), (26, 10), (52, 20)):
        f[f"cur_vs_ma{k}"] = p / p.rolling(k, min_periods=mp).mean()
    f["yoy"] = p / p.shift(52).rolling(3, center=True, min_periods=1).mean() - 1
    f["vol_12w"] = logp.diff().rolling(12, min_periods=6).std()
    f["density_12w"] = p_obs.notna().rolling(12, min_periods=1).mean()
    a4 = a.rolling(4, min_periods=2).mean()
    f["arr_vs_52w"] = a4 / a.rolling(52, min_periods=20).mean()
    f["arr_ret_4w"] = a4 / a4.shift(4) - 1
    return f.replace([np.inf, -np.inf], np.nan)


def add_weather(f: pd.DataFrame, wweek: pd.DataFrame, state: str) -> pd.DataFrame:
    w = wweek[wweek["location"] == state].set_index("week")[["temp_4w", "rain_4w", "humidity_4w"]]
    return f.join(w, how="left")


def build_training_frame(prices: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    """prices = datasets/market_prices.csv (state weekly), weather = datasets/weather.csv.gz"""
    prices = prices.copy()
    prices["date"] = pd.to_datetime(prices["date"])
    prices = prices[prices["crop"].isin(CROPS) & (prices["price"] > 0)]
    wweek = weekly_weather(weather)
    frames = []
    for (crop, state), g in prices.groupby(["crop", "location"]):
        if len(g) < 30:
            continue
        wk = regular_weekly(g["date"], g["price"], g["arrivals_tonnes"])
        f = add_weather(series_features(wk, crop, state), wweek, state)
        f["crop"], f["state"] = crop, state
        for h in HORIZONS:
            fh = f.copy()
            fh["horizon"] = h
            fh["target"] = np.log(wk["price"].shift(-h) / f["price"])    # only real (observed) future prices
            fh["future_price"] = wk["price"].shift(-h)
            frames.append(fh)
    data = pd.concat(frames)
    data = data[data["observed"] & data["target"].notna() & data["cur_vs_ma12"].notna()]
    data.index.name = "week"
    return data.reset_index()


def features_for_prediction(dates, prices, arrivals, weather_rows, crop, state):
    """Builds the feature rows (one per horizon) from the latest weekly history.
    dates/prices/arrivals: weekly state history oldest -> newest. weather_rows: daily weather DataFrame or None."""
    wk = regular_weekly(dates, prices, arrivals)
    f = series_features(wk, crop, state)
    if weather_rows is not None and len(weather_rows):
        f = add_weather(f, weekly_weather(weather_rows), state)
    else:
        f["temp_4w"] = f["rain_4w"] = f["humidity_4w"] = np.nan
    last = f.iloc[[-1]]
    rows = []
    for h in HORIZONS:
        r = last.copy()
        r["horizon"] = h
        rows.append(r)
    return pd.concat(rows)[FEATURES].astype(float), wk.index[-1]
