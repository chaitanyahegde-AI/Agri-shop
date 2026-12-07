"""
Builds the REAL datasets used to train the Agri Shop AI models.

    python datasets/build_datasets.py            (needs internet, about 5-10 minutes the first time)

1. Mandi prices  - Agmarknet (Directorate of Marketing & Inspection, Government of India),
                   downloaded from public GitHub mirrors of Agmarknet / data.gov.in data
                   (pinned to exact commits so the result is reproducible - see SOURCES below).
2. Weather       - NASA POWER daily satellite weather (temperature, humidity, rainfall) for each state.

Output files (in this datasets/ folder):
    market_prices.csv          one row per crop + state + week   (state price used by the models; all states)
    mandi_prices_weekly.csv.gz one row per crop + mandi + week   (cleaned mandi records, the 5 Agri Shop states)
    weather.csv.gz             one row per state + day           (NASA POWER)
    data_quality_report.json counts, coverage and what was removed during cleaning

Raw downloads are cached in datasets/raw/ (not stored in git).
To add newer prices later, run  python datasets/update_prices.py  (needs a free data.gov.in API key).
"""
import io
import json
import os
import sys
import time
import urllib.request
import zipfile
from datetime import date

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, "..")))
RAW = os.path.join(HERE, "raw")

# The crops sold on Agri Shop -> the exact Agmarknet commodity names used for their mandi price
# crops, Agmarknet commodity names, sanity price ranges and the arecanut variety rule: see ai_engine/crops.py
from ai_engine.crops import CROP_COMMODITIES, COMMODITY_TO_CROP, PRICE_RANGE, keep_variety  # noqa: E402

SOURCES = {
    "top_panel": {
        "url": "https://raw.githubusercontent.com/masroor01/TOP-Digital-Twin/cfa4f0a6b52bbc4483bf451f9abbeb2e32778238/"
               "data/agmarknet_weekly/longhistory/top_weekly_panel_longhistory.csv",
        "about": "Agmarknet weekly arrival-weighted modal prices + arrivals for tomato, onion, potato, 2003-2026 "
                 "(TOP Digital Twin project). Only real (non-imputed) weeks are used."},
    "farmstat_live": {
        "url": "https://raw.githubusercontent.com/Iamshi-vissa/FarmStat/4c53887365a16b499d43c96f3d9061d5f7fda569/"
               "data/live_weekly.csv.gz",
        "about": "data.gov.in daily Agmarknet feed (tomato, onion, potato) aggregated to mandi-weeks, "
                 "Jul-Nov 2026 (FarmStat project, MIT licence)."},
    "datagovin_ap_ka_ts": {
        "url": "https://raw.githubusercontent.com/Neti-Geethika/AgriPrice-Intelligence/"
               "7cff3c3492ed1641c5ad893638af8639196dc50a/data/raw/multi_state_raw_all_years.csv",
        "about": "data.gov.in 'Variety-wise Daily Market Prices Data of Commodity' (Agmarknet), "
                 "Andhra Pradesh, Karnataka, Telangana, 2002-2026."},
    "datagovin_extra": {
        "url": "https://raw.githubusercontent.com/Neti-Geethika/AgriPrice-Intelligence/"
               "7cff3c3492ed1641c5ad893638af8639196dc50a/data/raw/extra_districts.csv",
        "about": "Same data.gov.in resource, additional districts."},
    "datagovin_nashik": {
        "url": "https://raw.githubusercontent.com/Neti-Geethika/AgriPrice-Intelligence/"
               "7cff3c3492ed1641c5ad893638af8639196dc50a/data/raw/maharashtra_nashik_all.csv",
        "about": "Same data.gov.in resource, Nashik (Maharashtra)."},
    "agmarknet_2021": {
        "url": "https://raw.githubusercontent.com/vardhaman-rp/AGMARKNET_Commodity_price_ETL_POSTGRES/"
               "5d57a28c40c590768748e31054c1ead69eb8ef50/Data.zip",
        "about": "Agmarknet daily prices for all states collected from the data.gov.in API, Jan-Dec 2021."},
    "agmarknet_2024_25": {
        "url": "https://raw.githubusercontent.com/SANTANATILAK/Crop-Price-Crash-Predicition/"
               "1810320db7b3c4b57fc6740b30ba84f2027ae054/streamlit_app/price_history.csv",
        "about": "Agmarknet daily modal prices, Aug 2024 - Aug 2025."},
}

# A representative farming location for each state (used for NASA POWER weather)
STATE_POINTS = {
    "Andhra Pradesh": (16.31, 80.44), "Karnataka": (13.60, 76.80), "Maharashtra": (19.99, 73.79),
    "Tamil Nadu": (11.10, 78.00), "Telangana": (17.39, 78.49), "Gujarat": (22.30, 70.80),
    "Madhya Pradesh": (23.26, 77.41), "Uttar Pradesh": (26.85, 80.95), "West Bengal": (22.90, 88.00),
    "Rajasthan": (26.91, 75.79), "Punjab": (30.90, 75.85), "Haryana": (29.15, 76.10), "Bihar": (25.60, 85.14),
    "Odisha": (20.30, 85.82), "Kerala": (10.52, 76.21), "Himachal Pradesh": (31.10, 77.17),
    "Uttarakhand": (30.32, 78.03), "Chattisgarh": (21.25, 81.63), "Jharkhand": (23.34, 85.31),
    "Assam": (26.14, 91.74), "Jammu and Kashmir": (34.08, 74.80), "NCT of Delhi": (28.61, 77.21),
    "Tripura": (23.83, 91.28), "Goa": (15.49, 73.83), "Manipur": (24.81, 93.94),
}
STATE_ALIASES = {"Keralam": "Kerala", "Uttrakhand": "Uttarakhand", "Chhattisgarh": "Chattisgarh",
                 "Orissa": "Odisha", "Delhi": "NCT of Delhi"}
WEATHER_START = "2003-01-01"
APP_STATES = ["Karnataka", "Maharashtra", "Tamil Nadu", "Telangana", "Andhra Pradesh"]   # states served by Agri Shop


def download(name, url):
    os.makedirs(RAW, exist_ok=True)
    path = os.path.join(RAW, name + ("." + url.rsplit(".", 1)[1] if "." in url.rsplit("/", 1)[1] else ""))
    if os.path.exists(path) and os.path.getsize(path) > 0:
        return path
    print(f"  downloading {name} ...")
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "agri-shop-dataset-builder"})
            with urllib.request.urlopen(req, timeout=300) as r, open(path + ".part", "wb") as f:
                f.write(r.read())
            os.replace(path + ".part", path)
            return path
        except Exception as e:  # noqa: BLE001
            print(f"    retry {attempt + 1}: {e}")
            time.sleep(2 ** attempt * 2)
    sys.exit(f"Could not download {url}. Check your internet connection and try again.")


# ------------------------------------------------------------------ load + normalise
def load_top():
    df = pd.read_csv(download("top_panel", SOURCES["top_panel"]["url"]), low_memory=False)
    df = df[df["imputed"] == 0]
    return pd.DataFrame({
        "date": pd.to_datetime(df["week_start"]), "crop": df["crop"].str.title(), "state": df["state"],
        "district": df["district"], "market": df["market"], "price": df["modal_price_weighted"],
        "arrivals_tonnes": df["arrivals_tonnes_week"], "weekly": True, "source": "top_panel"})


def load_farmstat_live():
    df = pd.read_csv(download("farmstat_live", SOURCES["farmstat_live"]["url"]))
    return pd.DataFrame({
        "date": pd.to_datetime(df["week"]), "crop": df["crop"], "state": df["state"], "district": df["district"],
        "market": df["market"], "price": df["price"], "arrivals_tonnes": df["arrivals_t"], "weekly": True,
        "source": "farmstat_live"})


def load_datagovin():
    frames = []
    for key in ("datagovin_ap_ka_ts", "datagovin_extra", "datagovin_nashik"):
        df = pd.read_csv(download(key, SOURCES[key]["url"]))
        frames.append(pd.DataFrame({
            "date": pd.to_datetime(df["Arrival_Date"], format="%d/%m/%Y", errors="coerce"),
            "commodity": df["Commodity"], "state": df["State"], "district": df["District"],
            "market": df["Market"], "price": pd.to_numeric(df["Modal_Price"], errors="coerce"),
            "variety": df["Variety"], "source": key}))
    return pd.concat(frames)


def load_agmarknet_2021():
    path = download("agmarknet_2021", SOURCES["agmarknet_2021"]["url"])
    with zipfile.ZipFile(path) as z:
        df = pd.read_csv(io.BytesIO(z.read("Data/data.csv")), low_memory=False)
    raw = df["arrival_date"].astype(str)
    # rows saved by Excel look like "04/09/21 0:00" (month/day/year); the rest are day/month/year
    d1 = pd.to_datetime(raw.str.split().str[0], format="%m/%d/%y", errors="coerce")
    d2 = pd.to_datetime(raw.str.split().str[0], format="%d/%m/%y", errors="coerce")
    when = np.where(raw.str.contains(":"), d1, d2)
    fetched = pd.to_datetime(pd.to_numeric(df["timestamp"], errors="coerce"), unit="s", errors="coerce")
    out = pd.DataFrame({"date": pd.to_datetime(when), "commodity": df["commodity"], "state": df["state"],
                        "district": df["district"], "market": df["market"],
                        "price": pd.to_numeric(df["modal_price"], errors="coerce"), "variety": df["variety"],
                        "source": "agmarknet_2021"})
    return out[(out["date"] <= fetched.dt.normalize()) | fetched.isna()]   # a price cannot be newer than its download


def load_agmarknet_2024_25():
    df = pd.read_csv(download("agmarknet_2024_25", SOURCES["agmarknet_2024_25"]["url"]))
    return pd.DataFrame({"date": pd.to_datetime(df["price_date"], errors="coerce"), "commodity": df["commodity"],
                         "state": df["state"], "district": None, "market": df["market_name"],
                         "price": pd.to_numeric(df["modal_price"], errors="coerce"),
                         "source": "agmarknet_2024_25"})


def clean_market_names(markets: pd.Series, states: pd.Series) -> pd.Series:
    """One spelling per mandi: removes 'APMC' and extra spaces, 'HINGNA' -> 'Hingna', and when the same mandi is
    written in different ways in one state ('Hingna' / 'HINGNA') keeps the most common spelling.
    (MySQL compares names without case, so two spellings would be the same mandi there.)
    Keep in sync with backend/services/market_import.py -> clean_market_name."""
    m = (markets.astype(str).str.replace(r"\bAPMC\b", " ", case=False, regex=True)
         .str.split().str.join(" ").str.strip(" -,"))
    m = m.where(~m.str.isupper(), m.str.title())
    key = states.astype(str) + "|" + m.str.lower()
    best = (pd.DataFrame({"key": key, "m": m}).groupby(["key", "m"]).size().reset_index(name="n")
            .sort_values(["key", "n", "m"], ascending=[True, False, True]).drop_duplicates("key")
            .set_index("key")["m"])
    return key.map(best)


def build_prices():
    report = {"sources": {}, "cleaning": {}}
    daily = pd.concat([load_datagovin(), load_agmarknet_2021(), load_agmarknet_2024_25()], ignore_index=True)
    daily["crop"] = daily["commodity"].map(COMMODITY_TO_CROP)
    n_before = int(daily["crop"].notna().sum())
    daily = daily[keep_variety(daily["crop"], daily["variety"])]
    report["cleaning"]["arecanut_rows_of_other_varieties"] = n_before - int(daily["crop"].notna().sum())
    daily = daily.dropna(subset=["crop", "date", "price", "market"])
    daily["state"] = daily["state"].replace(STATE_ALIASES)
    daily = daily[daily["state"].isin(STATE_POINTS)]
    daily["market"] = clean_market_names(daily["market"], daily["state"])
    # the same mandi + day can appear in several mirrors -> keep one
    daily = daily.sort_values("source").drop_duplicates(["crop", "state", "market", "date"])
    # daily -> weekly (Monday) per mandi
    daily["week"] = daily["date"] - pd.to_timedelta(daily["date"].dt.day_of_week, unit="D")
    wk_daily = daily.groupby(["crop", "state", "market", "week"]).agg(
        price=("price", "median"), source=("source", "first"), district=("district", "first")).reset_index()
    wk_daily["arrivals_tonnes"] = np.nan

    top = pd.concat([load_top(), load_farmstat_live()], ignore_index=True)
    top = top[top["crop"].isin(CROP_COMMODITIES)]
    # these panels carry no variety column: arecanut rows mix Rashi, Chali and low grades, so they are dropped
    n_areca = int((top["crop"] == "Arecanut").sum())
    top = top[keep_variety(top["crop"], pd.Series(np.nan, index=top.index))]
    report["cleaning"]["arecanut_rows_without_variety"] = n_areca
    top["state"] = top["state"].replace(STATE_ALIASES)
    top = top[top["state"].isin(STATE_POINTS)]
    top["market"] = top["market"].astype(str)
    top = top.rename(columns={"date": "week"}).drop(columns=["weekly"])

    # combine: weekly panels with arrivals win over daily records of the same mandi-week
    allw = pd.concat([top, wk_daily], ignore_index=True)
    allw["market"] = clean_market_names(allw["market"], allw["state"])
    allw["prio"] = allw["source"].map({"top_panel": 0, "farmstat_live": 1}).fillna(2)
    allw = allw.sort_values("prio").drop_duplicates(["crop", "state", "market", "week"]).drop(columns="prio")
    for s, n in allw["source"].value_counts().items():
        report["sources"][s] = {"weekly_mandi_rows": int(n), **SOURCES[s]}

    # ---- cleaning ----
    n0 = len(allw)
    lo = allw["crop"].map(lambda c: PRICE_RANGE[c][0])
    hi = allw["crop"].map(lambda c: PRICE_RANGE[c][1])
    allw = allw[(allw["price"] >= lo) & (allw["price"] <= hi)]
    report["cleaning"]["outside_sane_price_range"] = int(n0 - len(allw))
    # remove a mandi price that is more than 2.5x away from the median of other mandis in that state + week
    med = allw.groupby(["crop", "state", "week"])["price"].transform("median")
    cnt = allw.groupby(["crop", "state", "week"])["price"].transform("size")
    bad = (cnt >= 3) & ((allw["price"] > 2.5 * med) | (allw["price"] < med / 2.5))
    report["cleaning"]["outlier_vs_other_mandis_same_week"] = int(bad.sum())
    allw = allw[~bad]
    # remove a value that jumps more than 3x versus the same mandi's neighbouring weeks (data entry errors)
    allw = allw.sort_values(["crop", "state", "market", "week"])
    roll = allw.groupby(["crop", "state", "market"])["price"].transform(
        lambda s: s.rolling(5, center=True, min_periods=3).median())
    jump = roll.notna() & ((allw["price"] > 3 * roll) | (allw["price"] < roll / 3))
    report["cleaning"]["spike_vs_same_mandi_neighbouring_weeks"] = int(jump.sum())
    allw = allw[~jump]
    allw.loc[allw["arrivals_tonnes"] < 0, "arrivals_tonnes"] = np.nan

    mandi = allw.rename(columns={"week": "week_start"})[
        ["week_start", "crop", "state", "district", "market", "price", "arrivals_tonnes", "source"]]
    mandi = mandi.sort_values(["crop", "state", "market", "week_start"])
    mandi["price"] = mandi["price"].round(0)

    # state weekly series = median mandi price; arrivals = total of mandis that report arrivals
    state = mandi.groupby(["crop", "state", "week_start"]).agg(
        price=("price", "median"), arrivals_tonnes=("arrivals_tonnes", lambda s: s.sum(min_count=1)),
        n_markets=("market", "nunique"), source=("source", lambda s: "+".join(sorted(set(s))))).reset_index()
    state["price"] = state["price"].round(0)
    state["arrivals_tonnes"] = state["arrivals_tonnes"].round(1)
    report["rows"] = {"weekly_mandi_rows": int(len(mandi)), "weekly_state_rows": int(len(state))}
    cov = state[state["state"].isin(APP_STATES)]
    report["coverage_app_states"] = {
        f"{c}|{s}": {"weeks": int(len(g)), "first": g["week_start"].min().date().isoformat(),
                     "last": g["week_start"].max().date().isoformat(),
                     "with_arrivals": int(g["arrivals_tonnes"].notna().sum())}
        for (c, s), g in cov.groupby(["crop", "state"])}
    return mandi, state, report


# ------------------------------------------------------------------ weather
def fetch_weather(states):
    end = (pd.Timestamp.today() - pd.Timedelta(days=7)).strftime("%Y%m%d")
    start = WEATHER_START.replace("-", "")
    frames = []
    for st in states:
        lat, lon = STATE_POINTS[st]
        cache = os.path.join(RAW, f"nasa_power_{st.replace(' ', '_')}.json")
        if not os.path.exists(cache):
            url = ("https://power.larc.nasa.gov/api/temporal/daily/point?parameters=T2M,RH2M,PRECTOTCORR"
                   f"&community=AG&longitude={lon}&latitude={lat}&start={start}&end={end}&format=JSON")
            print(f"  weather {st} ...")
            for attempt in range(4):
                try:
                    with urllib.request.urlopen(url, timeout=300) as r:
                        data = r.read()
                    json.loads(data)
                    with open(cache, "wb") as f:
                        f.write(data)
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"    retry {attempt + 1}: {e}")
                    time.sleep(5 * (attempt + 1))
            else:
                sys.exit("Could not download NASA POWER weather. Check your internet connection.")
        with open(cache) as f:
            p = json.load(f)["properties"]["parameter"]
        df = pd.DataFrame({"date": pd.to_datetime(list(p["T2M"].keys()), format="%Y%m%d"),
                           "temperature": list(p["T2M"].values()), "humidity": list(p["RH2M"].values()),
                           "rainfall_mm": list(p["PRECTOTCORR"].values())})
        df = df.replace(-999.0, np.nan).dropna()
        df["location"] = st
        frames.append(df)
    w = pd.concat(frames)
    w[["temperature", "humidity", "rainfall_mm"]] = w[["temperature", "humidity", "rainfall_mm"]].round(2)
    w["source"] = "NASA POWER"
    return w[["date", "location", "temperature", "humidity", "rainfall_mm", "source"]]


# ------------------------------------------------------------------ places (for distances)
PLACE_SOURCES = {
    "geonames_towns": {"url": "https://raw.githubusercontent.com/lutangar/cities.json/master/cities.json",
                       "about": "GeoNames towns and cities (geonames.org, CC BY 4.0), via the cities.json project."},
    "datameet_districts": {"url": "https://raw.githubusercontent.com/datameet/maps/master/website/docs/data/geojson/"
                                  "dists11.geojson",
                           "about": "Census 2011 district boundaries (DataMeet India, MIT licence); the centre of "
                                    "each district is used."},
}
GEONAMES_STATE = {"19": "Karnataka", "16": "Maharashtra", "25": "Tamil Nadu", "40": "Telangana", "02": "Andhra Pradesh"}
# in the 2011 map these districts are in Andhra Pradesh; since 2014 they are in Telangana
TELANGANA_2011 = {"Adilabad", "Hyderabad", "Karimnagar", "Khammam", "Mahbubnagar", "Medak", "Nalgonda", "Nizamabad",
                  "Rangareddy", "Warangal"}


def _ascii(s):
    import unicodedata
    return unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().strip()


def _centre(geom):
    """Area-weighted centre of a (Multi)Polygon's outer rings, in (lat, lng)."""
    polys = geom["coordinates"] if geom["type"] == "MultiPolygon" else [geom["coordinates"]]
    ax = ay = area = 0.0
    for poly in polys:
        ring = np.array(poly[0], dtype=float)
        x, y = ring[:, 0], ring[:, 1]
        cross = x[:-1] * y[1:] - x[1:] * y[:-1]
        a = cross.sum() / 2
        if a == 0:
            continue
        ax += ((x[:-1] + x[1:]) * cross).sum() / 6
        ay += ((y[:-1] + y[1:]) * cross).sum() / 6
        area += a
    return (ay / area, ax / area) if area else (float(np.mean([p[1] for p in polys[0][0]])),
                                                 float(np.mean([p[0] for p in polys[0][0]])))


def build_places():
    """datasets/places.csv: towns and district centres of the app states, used to measure distances
    (farm -> mandi, farm -> buyer). Small enough to keep in git."""
    rows = []
    with open(download("geonames_towns", PLACE_SOURCES["geonames_towns"]["url"]), encoding="utf-8") as f:
        for x in json.load(f):
            if x.get("country") == "IN" and x.get("admin1") in GEONAMES_STATE:
                rows.append({"state": GEONAMES_STATE[x["admin1"]], "name": _ascii(x["name"]), "kind": "town",
                             "lat": round(float(x["lat"]), 4), "lng": round(float(x["lng"]), 4)})
    with open(download("datameet_districts", PLACE_SOURCES["datameet_districts"]["url"]), encoding="utf-8") as f:
        for x in json.load(f)["features"]:
            p = x["properties"]
            st = p.get("ST_NM")
            if st == "Andhra Pradesh" and p.get("DISTRICT") in TELANGANA_2011:
                st = "Telangana"
            if st in APP_STATES and x.get("geometry"):
                lat, lng = _centre(x["geometry"])
                rows.append({"state": st, "name": _ascii(p["DISTRICT"]), "kind": "district",
                             "lat": round(lat, 4), "lng": round(lng, 4)})
    df = pd.DataFrame(rows).drop_duplicates(["state", "name", "kind"]).sort_values(["state", "kind", "name"])
    df.to_csv(os.path.join(HERE, "places.csv"), index=False)
    return df


def main():
    print("1/3  Mandi prices (Agmarknet) ...")
    mandi, state, report = build_prices()
    mandi[mandi["state"].isin(APP_STATES)].to_csv(os.path.join(HERE, "mandi_prices_weekly.csv.gz"), index=False,
                                                  date_format="%Y-%m-%d")
    out = state.rename(columns={"week_start": "date", "state": "location"})
    out["market"] = "All reporting mandis"
    out[["date", "crop", "market", "location", "price", "arrivals_tonnes", "n_markets", "source"]].to_csv(
        os.path.join(HERE, "market_prices.csv"), index=False, date_format="%Y-%m-%d")
    print(f"     {len(mandi):,} weekly mandi rows, {len(state):,} weekly state rows")

    print("2/3  Weather (NASA POWER) ...")
    w = fetch_weather(sorted(state["state"].unique()))
    w.to_csv(os.path.join(HERE, "weather.csv.gz"), index=False, date_format="%Y-%m-%d")
    report["rows"]["weather_days"] = int(len(w))
    report["weather"] = {"source": "NASA POWER daily (power.larc.nasa.gov), community AG",
                         "points": {s: STATE_POINTS[s] for s in sorted(w["location"].unique())},
                         "first": w["date"].min().date().isoformat(), "last": w["date"].max().date().isoformat()}
    print("3/3  Places (GeoNames towns + DataMeet districts) ...")
    places = build_places()
    report["places"] = {"rows": int(len(places)), "by_kind": places["kind"].value_counts().to_dict(),
                        "sources": PLACE_SOURCES}
    report["built_on"] = date.today().isoformat()
    with open(os.path.join(HERE, "data_quality_report.json"), "w") as f:
        json.dump(report, f, indent=2)
    print("Done. See datasets/data_quality_report.json")


if __name__ == "__main__":
    main()
