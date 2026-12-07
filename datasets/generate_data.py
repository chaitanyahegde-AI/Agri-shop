"""
Generates the PROTOTYPE datasets used to train the Agri Shop ML models.

IMPORTANT: These are SYNTHETIC (simulated) datasets made for an academic
prototype. They follow realistic Indian market patterns (seasonality,
monsoon, arrivals vs price) but they are NOT real market records.
To use real data, replace the CSV files with data from Agmarknet / data.gov.in
(same column names) and re-run the training scripts.

Run:  python datasets/generate_data.py
Creates: market_prices.csv, weather.csv, sales.csv  (in this folder)
"""
import os
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
rng = np.random.default_rng(42)

START, END = "2024-12-01", "2026-11-30"
DATES = pd.date_range(START, END, freq="D")

# crop: (base price Rs/quintal, seasonal amplitude, peak day-of-year, perishable, weekly platform demand kg, category)
CROPS = {
    "Tomato":   (2050, 0.35, 20, True, 1000, "Vegetables"),
    "Onion":    (2200, 0.30, 300, True, 1200, "Vegetables"),
    "Potato":   (1800, 0.15, 240, True, 1300, "Vegetables"),
    "Rice":     (3200, 0.06, 200, False, 1500, "Grains"),
    "Wheat":    (2600, 0.07, 30, False, 1100, "Grains"),
    "Maize":    (2100, 0.08, 220, False, 700, "Grains"),
    "Mango":    (5000, 0.35, 60, True, 600, "Fruits"),
    "Banana":   (2400, 0.12, 100, True, 900, "Fruits"),
    "Chilli":   (14000, 0.12, 180, False, 250, "Spices"),
    "Turmeric": (13000, 0.10, 150, False, 200, "Spices"),
}

# market: (location/state, price factor)
MARKETS = {
    "Bengaluru (KR Market)": ("Karnataka", 1.00),
    "Kolar": ("Karnataka", 0.96),
    "Mysuru": ("Karnataka", 0.98),
    "Hubballi": ("Karnataka", 0.97),
    "Pune": ("Maharashtra", 1.03),
    "Nashik": ("Maharashtra", 0.97),
    "Chennai (Koyambedu)": ("Tamil Nadu", 1.05),
    "Hyderabad": ("Telangana", 1.02),
    "Madanapalle": ("Andhra Pradesh", 0.95),
}

# location: (mean temp, temp amplitude, monsoon type)
LOCATIONS = {
    "Karnataka": (25.0, 3.5, "SW"),
    "Maharashtra": (26.5, 4.5, "SW"),
    "Tamil Nadu": (28.5, 3.0, "NE"),
    "Telangana": (27.5, 5.0, "SW"),
    "Andhra Pradesh": (28.0, 4.0, "NE"),
}


def make_weather():
    rows = []
    doy = DATES.dayofyear.values
    for loc, (tmean, tamp, monsoon) in LOCATIONS.items():
        temp = tmean + tamp * np.cos(2 * np.pi * (doy - 120) / 365) + rng.normal(0, 1.2, len(DATES))
        if monsoon == "SW":
            rain_season = np.exp(-((doy - 205) / 45.0) ** 2)
        else:
            rain_season = 0.5 * np.exp(-((doy - 205) / 45.0) ** 2) + np.exp(-((doy - 315) / 30.0) ** 2)
        rain_prob = np.clip(0.08 + 0.75 * rain_season + rng.normal(0, 0.08, len(DATES)), 0, 0.98)
        rains = rng.random(len(DATES)) < rain_prob
        rainfall = np.where(rains, rng.gamma(2.0, 4 + 10 * rain_season), 0.0)
        humidity = np.clip(50 + 35 * rain_season + rng.normal(0, 6, len(DATES)), 25, 98)
        for i, d in enumerate(DATES):
            rows.append([d.date(), loc, round(temp[i], 1), round(humidity[i], 1),
                         round(rainfall[i], 1), round(rain_prob[i], 2)])
    return pd.DataFrame(rows, columns=["date", "location", "temperature", "humidity",
                                       "rainfall_mm", "rain_probability"])


def make_prices(weather):
    rows = []
    doy = DATES.dayofyear.values
    t_years = np.arange(len(DATES)) / 365.0
    for crop, (base, amp, peak, perishable, _, _) in CROPS.items():
        season = 1 + amp * np.cos(2 * np.pi * (doy - peak) / 365)
        for market, (loc, factor) in MARKETS.items():
            w = weather[weather.location == loc].rainfall_mm.values
            rain7 = pd.Series(w).rolling(7, min_periods=1).mean().values
            shock = 0.004 * np.clip(rain7 - 8, 0, None) if perishable else 0.0
            noise = np.zeros(len(DATES))
            sig = 0.022 if perishable else 0.010
            for i in range(1, len(DATES)):
                noise[i] = 0.92 * noise[i - 1] + rng.normal(0, sig)
            price = base * factor * season * (1 + 0.04 * t_years) * np.exp(noise + shock)
            arrivals = (120 if perishable else 80) * (2 - season) * factor * np.exp(rng.normal(0, 0.12, len(DATES)))
            for i, d in enumerate(DATES):
                rows.append([d.date(), crop, market, loc, round(float(price[i]), 0),
                             round(float(arrivals[i]), 1), "synthetic-prototype"])
    return pd.DataFrame(rows, columns=["date", "crop", "market", "location", "price",
                                       "arrivals_tonnes", "source"])


def make_sales(prices, weather):
    rows = []
    loc_factor = {"Karnataka": 1.0, "Maharashtra": 0.8, "Tamil Nadu": 0.75, "Telangana": 0.6, "Andhra Pradesh": 0.5}
    p = prices.copy()
    p["date"] = pd.to_datetime(p["date"])
    daily = p.groupby(["crop", "location", "date"]).price.mean().reset_index()
    for (crop, loc), g in daily.groupby(["crop", "location"]):
        base_kg = CROPS[crop][4]
        g = g.set_index("date").resample("W-MON", label="left", closed="left").price.mean()
        mean_price = g.mean()
        for wk, avg_price in g.items():
            month = wk.month
            festive = 1.25 if month in (10, 11, 12, 1) else (0.9 if month in (6, 7) else 1.0)
            qty = base_kg * loc_factor[loc] * festive * (avg_price / mean_price) ** -0.6
            qty *= np.exp(rng.normal(0, 0.08))
            rows.append([wk.date(), crop, loc, round(float(avg_price), 0), round(float(qty), 0),
                         int(max(1, qty / rng.uniform(25, 60)))])
    return pd.DataFrame(rows, columns=["week_start", "crop", "location", "avg_price",
                                       "quantity_sold_kg", "orders_count"])


if __name__ == "__main__":
    weather = make_weather()
    prices = make_prices(weather)
    sales = make_sales(prices, weather)
    weather.to_csv(os.path.join(HERE, "weather.csv"), index=False)
    prices.to_csv(os.path.join(HERE, "market_prices.csv"), index=False)
    sales.to_csv(os.path.join(HERE, "sales.csv"), index=False)
    print("weather:", len(weather), "prices:", len(prices), "sales:", len(sales))
