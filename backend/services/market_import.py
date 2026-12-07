"""
Keeps mandi prices up to date.

Two ways to add new prices (both use the same weekly rules as datasets/build_datasets.py, so the AI models
see exactly the same kind of numbers they were trained on):

  1. Admin -> Market Data -> "Upload a price file": a CSV downloaded from agmarknet.gov.in or data.gov.in.
  2. python datasets/update_prices.py   - downloads the newest daily prices from the free data.gov.in API
     (needs a free API key in .env: DATA_GOV_IN_API_KEY=...).

Rules: daily mandi prices -> weekly (week starts Monday) median per mandi -> sanity checks -> saved per mandi
-> the state's weekly row ("All mandis (state average)") = median of the mandi prices of that week.
"""
import re
import time
from datetime import date

import pandas as pd
import requests
from sqlalchemy import func

from extensions import db
from models import MarketPrice, STATE_MARKET
from utils.helpers import STATES

# Agmarknet commodity name -> crop used in Agri Shop
COMMODITY_TO_CROP = {"tomato": "Tomato", "onion": "Onion", "potato": "Potato", "rice": "Rice", "wheat": "Wheat",
                     "maize": "Maize", "mango": "Mango", "banana": "Banana", "dry chillies": "Chilli",
                     "turmeric": "Turmeric"}
# Sanity range for a modal price in Rs per quintal (removes typing errors such as prices entered per kg)
PRICE_RANGE = {"Tomato": (100, 15000), "Onion": (100, 15000), "Potato": (100, 10000), "Rice": (1000, 20000),
               "Wheat": (800, 10000), "Maize": (500, 6000), "Mango": (500, 40000), "Banana": (300, 15000),
               "Chilli": (2000, 80000), "Turmeric": (2000, 60000)}
STATE_ALIASES = {"Orissa": "Odisha", "Chattisgarh": "Chhattisgarh", "Pondicherry": "Puducherry",
                 "Andhra pradesh": "Andhra Pradesh", "Tamilnadu": "Tamil Nadu", "Keralam": "Kerala"}
# mandi-level rows are stored in the database from this date (older weeks keep their stored state average)
MANDI_ROWS_SINCE = date(2025, 1, 1)

COLUMN_NAMES = {
    "date": ["arrival_date", "price date", "reported date", "date", "arrival date"],
    "commodity": ["commodity", "commodity name"],
    "state": ["state", "state name"],
    "district": ["district", "district name"],
    "market": ["market", "market name", "mandi"],
    "price": ["modal_price", "modal price (rs./quintal)", "modal price", "modal price(rs./quintal)", "price"],
    "arrivals": ["arrivals (tonnes)", "arrivals_tonnes", "arrivals", "arrival (tonnes)"],
}


class ImportProblem(ValueError):
    pass


def _find(cols, names):
    for n in names:
        if n in cols:
            return cols[n]
    return None


def clean_market_name(name) -> str:
    """'KOLAR  APMC' -> 'Kolar'. Same rule as datasets/build_datasets.py -> clean_market_names."""
    s = " ".join(re.sub(r"\bAPMC\b", " ", str(name), flags=re.I).split()).strip(" -,")
    return s.title() if s.isupper() else s


def normalise(df: pd.DataFrame, default_state=None) -> pd.DataFrame:
    """Any Agmarknet / data.gov.in table -> daily rows: date, crop, state, district, market, price, arrivals."""
    cols = {str(c).strip().lower(): c for c in df.columns}
    found = {k: _find(cols, v) for k, v in COLUMN_NAMES.items()}
    missing = [k for k in ("date", "commodity", "market", "price") if not found[k]]
    if missing:
        raise ImportProblem("The file needs these columns: Arrival Date (or Price Date), Commodity, Market and "
                            f"Modal Price. Missing: {', '.join(missing)}.")
    if not found["state"] and default_state not in STATES:
        raise ImportProblem("The file has no State column. Please choose the state in the form.")
    out = pd.DataFrame({
        "date": pd.to_datetime(df[found["date"]].astype(str).str.strip().str.replace("/", "-"), dayfirst=True,
                               errors="coerce"),
        "crop": df[found["commodity"]].astype(str).str.strip().str.lower().map(COMMODITY_TO_CROP),
        "state": (df[found["state"]].astype(str).str.strip().replace(STATE_ALIASES)
                  if found["state"] else default_state),
        "district": df[found["district"]].astype(str).str.strip() if found["district"] else None,
        "market": df[found["market"]].map(clean_market_name),
        "price": pd.to_numeric(df[found["price"]].astype(str).str.replace(",", ""), errors="coerce"),
        "arrivals": (pd.to_numeric(df[found["arrivals"]].astype(str).str.replace(",", ""), errors="coerce")
                     if found["arrivals"] else None),
    })
    return out


def import_daily(daily: pd.DataFrame, source="admin-upload") -> dict:
    """Saves daily mandi prices as weekly rows and refreshes the state averages. Returns a short report."""
    rep = {"rows_in_file": int(len(daily))}
    d = daily.dropna(subset=["date", "crop", "market", "price"])
    d = d[d["state"].isin(STATES) & (d["date"] <= pd.Timestamp(date.today()))]
    rep["rows_for_app_crops_and_states"] = int(len(d))
    if d.empty:
        raise ImportProblem("No usable rows: the file must contain prices for "
                            f"{', '.join(sorted(PRICE_RANGE))} in {', '.join(STATES)}.")
    lo = d["crop"].map(lambda c: PRICE_RANGE[c][0])
    hi = d["crop"].map(lambda c: PRICE_RANGE[c][1])
    ok = (d["price"] >= lo) & (d["price"] <= hi)
    rep["removed_outside_sane_range"] = int((~ok).sum())
    d = d[ok].copy()
    d["week"] = (d["date"] - pd.to_timedelta(d["date"].dt.day_of_week, unit="D")).dt.date
    # use the spelling already stored for a mandi ('Hingna' and 'HINGNA' are the same mandi)
    d = d[d["market"].astype(str).str.len() > 0]
    known = {(st, m.lower()): m for st, m in db.session.query(MarketPrice.location, MarketPrice.market)
             .filter(MarketPrice.location.in_(sorted(set(d["state"]))), MarketPrice.market != STATE_MARKET)
             .distinct()}
    first = d.groupby([d["state"], d["market"].str.lower()])["market"].first().to_dict()
    d["market"] = [known.get((st, m.lower()), first[(st, m.lower())])[:80] for st, m in zip(d["state"], d["market"])]
    wk = d.groupby(["crop", "state", "market", "week"]).agg(
        price=("price", "median"), arrivals=("arrivals", lambda s: s.sum(min_count=1)),
        district=("district", "first")).reset_index()
    med = wk.groupby(["crop", "state", "week"])["price"].transform("median")
    cnt = wk.groupby(["crop", "state", "week"])["price"].transform("size")
    bad = (cnt >= 3) & ((wk["price"] > 2.5 * med) | (wk["price"] < med / 2.5))
    rep["removed_outliers"] = int(bad.sum())
    wk = wk[~bad]

    added = updated = 0
    for r in wk.itertuples(index=False):
        row = MarketPrice.query.filter_by(crop=r.crop, market=r.market, location=r.state, date=r.week).first()
        arrivals = float(r.arrivals) if pd.notna(r.arrivals) and r.arrivals >= 0 else None
        district = r.district if isinstance(r.district, str) and r.district not in ("", "None", "nan") else None
        if row:
            row.price, row.source = round(float(r.price)), source
            row.arrivals_tonnes = arrivals if arrivals is not None else row.arrivals_tonnes
            updated += 1
        else:
            db.session.add(MarketPrice(crop=r.crop, market=r.market, district=district, location=r.state,
                                       date=r.week, price=round(float(r.price)), arrivals_tonnes=arrivals,
                                       n_markets=1, source=source))
            added += 1
    db.session.flush()
    rep["mandi_weeks_added"], rep["mandi_weeks_updated"] = added, updated
    rep["state_weeks_refreshed"] = refresh_state_rows(set(map(tuple, wk[["crop", "state", "week"]].values)), source)
    db.session.commit()
    rep["latest_week"] = max(wk["week"]).isoformat() if len(wk) else None
    return rep


def refresh_state_rows(keys, source="admin-upload"):
    """Recomputes the state average row of each (crop, state, week) from the stored mandi rows."""
    n = 0
    for crop, state, week in keys:
        existing = MarketPrice.query.filter_by(crop=crop, market=STATE_MARKET, location=state, date=week).first()
        if existing and week < MANDI_ROWS_SINCE:
            continue                    # older state averages were built from the full archive; keep them
        rows = MarketPrice.query.filter(MarketPrice.crop == crop, MarketPrice.location == state,
                                        MarketPrice.date == week, MarketPrice.market != STATE_MARKET).all()
        if not rows:
            continue
        prices = sorted(r.price for r in rows)
        arr = [r.arrivals_tonnes for r in rows if r.arrivals_tonnes is not None]
        median = float(pd.Series(prices).median())
        values = {"price": round(median), "arrivals_tonnes": round(sum(arr), 1) if arr else None,
                  "n_markets": len(rows)}
        if existing:
            for k, v in values.items():
                setattr(existing, k, v)
            existing.source = f"Agmarknet ({source})"
        else:
            db.session.add(MarketPrice(crop=crop, market=STATE_MARKET, location=state, date=week,
                                       source=f"Agmarknet ({source})", **values))
        n += 1
    return n


def import_csv(file_storage, default_state=None) -> dict:
    try:
        df = pd.read_csv(file_storage, dtype=str, encoding_errors="replace")
    except Exception:  # noqa: BLE001
        raise ImportProblem("The file could not be read. Please upload a .csv file (comma separated).")
    if df.empty:
        raise ImportProblem("The file is empty.")
    return import_daily(normalise(df, default_state), "admin-upload")


# ---------------------------------------------------------------- data.gov.in (free API key needed)
API = "https://api.data.gov.in/resource/"
HISTORY = "35985678-0d79-46b4-9ed6-6f13308a1d24"   # Variety-wise daily market prices (filter by State + date)
CURRENT = "9ef84268-d588-465a-a308-a864a43d0070"   # Current daily price of various commodities (latest day)


def _records(resource, filters, api_key, limit=1000, max_pages=40):
    out, offset = [], 0
    for _ in range(max_pages):
        params = {"api-key": api_key, "format": "json", "limit": limit, "offset": offset}
        params.update({f"filters[{k}]": v for k, v in filters.items()})
        for attempt in range(4):
            try:
                r = requests.get(API + resource, params=params, timeout=60)
                if r.status_code in (401, 403):
                    raise ImportProblem("data.gov.in refused the API key. Check DATA_GOV_IN_API_KEY in .env.")
                r.raise_for_status()
                page = r.json()
                break
            except (requests.RequestException, ValueError) as e:
                if isinstance(e, ImportProblem) or attempt == 3:
                    raise
                time.sleep(2 ** attempt * 2)
        recs = page.get("records", [])
        out.extend(recs)
        offset += len(recs)
        if len(recs) < limit or offset >= int(page.get("total") or 0):
            break
    return out


def fetch_datagovin(api_key, days_back=14, states=None, log=print) -> pd.DataFrame:
    """Daily mandi prices of the last `days_back` days for the app states (data.gov.in has no arrivals)."""
    states = states or STATES
    recs = []
    for state in states:
        today = _records(CURRENT, {"state.keyword": state}, api_key) or _records(CURRENT, {"state": state}, api_key)
        log(f"  {state}: {len(today)} records for the latest day")
        recs += today
        for k in range(1, days_back + 1):
            day = (pd.Timestamp(date.today()) - pd.Timedelta(days=k)).strftime("%d/%m/%Y")
            got = _records(HISTORY, {"State": state, "Arrival_Date": day}, api_key)
            log(f"  {state} {day}: {len(got)} records")
            recs += got
    if not recs:
        return pd.DataFrame(columns=["date", "crop", "state", "district", "market", "price", "arrivals"])
    df = pd.DataFrame([{k.lower(): v for k, v in r.items()} for r in recs])
    daily = normalise(df)
    return daily.drop_duplicates(["date", "crop", "state", "market", "price"])


def freshness_table():
    """Latest week per crop and state (state averages) for the admin page."""
    rows = db.session.query(MarketPrice.crop, MarketPrice.location, func.max(MarketPrice.date)).filter(
        MarketPrice.market == STATE_MARKET).group_by(MarketPrice.crop, MarketPrice.location).all()
    return {(c, s): d for c, s, d in rows}
