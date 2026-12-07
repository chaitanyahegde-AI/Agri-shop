"""Market data from the database: weekly Agmarknet prices, mandi comparison, market overview, weather history."""
import time
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import func

from extensions import db
from models import MarketPrice, WeatherData, STATE_MARKET

from ai_engine.crops import PRICE_CROPS as CROPS  # noqa: E402  crops with mandi prices
FRESH_WEEKS = 6          # prices older than this are shown as "out of date"


def _state_rows(crop, state, weeks):
    latest = latest_date(crop, state)
    if not latest:
        return []
    return (MarketPrice.query.filter(MarketPrice.crop == crop, MarketPrice.location == state,
                                     MarketPrice.market == STATE_MARKET,
                                     MarketPrice.date > latest - timedelta(weeks=weeks))
            .order_by(MarketPrice.date).all())


def latest_date(crop, state):
    return db.session.query(func.max(MarketPrice.date)).filter(
        MarketPrice.crop == crop, MarketPrice.location == state, MarketPrice.market == STATE_MARKET).scalar()


def weekly_history(crop, state, weeks=260):
    """[(week, price, arrivals, n_markets)] oldest -> newest, for the AI models."""
    return [(r.date, r.price, r.arrivals_tonnes, r.n_markets) for r in _state_rows(crop, state, weeks)]


def price_series(crop, state="Karnataka", weeks=26):
    """[(week, price, arrivals)] for charts."""
    return [(r.date, r.price, r.arrivals_tonnes) for r in _state_rows(crop, state, weeks)]


def freshness(crop, state):
    d = latest_date(crop, state)
    if not d:
        return {"date": None, "age_weeks": None, "fresh": False}
    age = (date.today() - d).days // 7
    return {"date": d, "age_weeks": age, "fresh": age <= FRESH_WEEKS}


_OVERVIEW_CACHE = {}


def market_overview(state="Karnataka"):
    """Latest weekly price and 4-week change for every crop that has data in this state.
    Cached for 5 minutes; any new price row (newer max id) refreshes it at once."""
    key = (state, db.session.query(func.max(MarketPrice.market_price_id)).scalar())
    hit = _OVERVIEW_CACHE.get(key)
    if hit and time.time() - hit[0] < 300:
        return list(hit[1])
    out = _overview(state)
    _OVERVIEW_CACHE.clear()  if len(_OVERVIEW_CACHE) > 20 else None
    _OVERVIEW_CACHE[key] = (time.time(), out)
    return list(out)


def top_overview(state, prefer=(), limit=12):
    """The most useful part of the overview for small panels: the given crops first, then fresh prices first."""
    prefer = set(prefer or ())
    ov = sorted(market_overview(state), key=lambda m: (m["crop"] not in prefer, not m["fresh"], -m["date"].toordinal()))
    return ov[:limit]


def _overview(state):
    out = []
    for crop in CROPS:
        s = weekly_history(crop, state, 10)
        if not s:
            continue
        now_d, now_p, _, now_n = s[-1]
        before = [(p, n) for d, p, _, n in s if d <= now_d - timedelta(weeks=4)]
        if before and min(now_n or 0, before[-1][1] or 0) >= 8:     # many mandis both weeks: state average is stable
            chg = (now_p - before[-1][0]) / before[-1][0] * 100
        else:                                                    # few mandis: compare like-for-like mandis only
            chg = same_mandi_change(crop, state, now_d)
        age = (date.today() - now_d).days // 7
        out.append({"crop": crop, "price": round(now_p), "change_pct": round(chg, 1) if chg is not None else None,
                    "trend": "flat" if chg is None else ("up" if chg > 3 else ("down" if chg < -3 else "flat")),
                    "date": now_d, "fresh": age <= FRESH_WEEKS})
    return out


def same_mandi_change(crop, state, latest, weeks=4):
    """Median 4-week % change over mandis that reported both now and ~4 weeks earlier.

    A plain change of the state average is misleading when different mandis report in different weeks
    (e.g. only cheap rural mandis report one week), so only like-for-like mandis are compared."""
    rows = (MarketPrice.query.with_entities(MarketPrice.market, MarketPrice.date, MarketPrice.price)
            .filter(MarketPrice.crop == crop, MarketPrice.location == state, MarketPrice.market != STATE_MARKET,
                    MarketPrice.date > latest - timedelta(weeks=weeks + 5), MarketPrice.date <= latest)
            .order_by(MarketPrice.date).all())
    by_mandi = {}
    for m, d, p in rows:
        by_mandi.setdefault(m, []).append((d, p))
    changes = []
    for series in by_mandi.values():
        d_now, p_now = series[-1]
        if d_now <= latest - timedelta(weeks=2):
            continue
        old = [p for d, p in series if latest - timedelta(weeks=weeks + 4) <= d <= d_now - timedelta(weeks=weeks)]
        if old and old[-1] > 0:
            changes.append((p_now - old[-1]) / old[-1] * 100)
    return float(pd.Series(changes).median()) if changes else None


def compare_markets(crop, state=None, limit=25):
    """Latest price at each mandi (within the last 4 weeks of data) with the change over 4 weeks."""
    q = MarketPrice.query.filter(MarketPrice.crop == crop, MarketPrice.market != STATE_MARKET)
    if state:
        q = q.filter(MarketPrice.location == state)
    latest = q.with_entities(func.max(MarketPrice.date)).scalar()
    if not latest:
        return []
    rows = q.filter(MarketPrice.date > latest - timedelta(weeks=4)).order_by(MarketPrice.date).all()
    last = {}
    for r in rows:
        last[(r.market, r.location)] = r
    old = {(r.market, r.location): r.price for r in q.filter(
        MarketPrice.date > latest - timedelta(weeks=9), MarketPrice.date <= latest - timedelta(weeks=4)).all()}
    out = []
    for key, r in last.items():
        prev = old.get(key)
        out.append({"market": r.market, "district": r.district, "location": r.location, "price": round(r.price),
                    "date": r.date, "arrivals": r.arrivals_tonnes,
                    "change_4w": round((r.price - prev) / prev * 100, 1) if prev else None})
    return sorted(out, key=lambda x: -x["price"])[:limit]


def with_distance(markets, origin):
    """Adds 'km' (approx. road distance from origin, None if the mandi cannot be placed) to each mandi row."""
    from services.geo_service import mandi_point, road_km
    for m in markets:
        m["km"] = road_km(origin, mandi_point(m["market"], m["district"], m["location"])) if origin else None
    return markets


def near_markets(crop, origin, radius_km=150, limit=15, states=None):
    """Mandis with recent prices for this crop nearest to origin (lat, lng), in any app state."""
    from utils.helpers import STATES
    rows = []
    for st in states or STATES:
        rows += compare_markets(crop, st, limit=10_000)
    rows = [m for m in with_distance(rows, origin) if m["km"] is not None and m["km"] <= radius_km]
    return sorted(rows, key=lambda m: m["km"])[:limit]


def normal_price(crop, state):
    s = price_series(crop, state, 52)
    return sum(p for _, p, _ in s) / len(s) if s else None


def weather_rows(state, end=None, days=70):
    """Recorded daily weather (NASA POWER) for the model features."""
    q = WeatherData.query.filter(WeatherData.location == state)
    if end:
        q = q.filter(WeatherData.date <= end + timedelta(days=6))
    rows = q.order_by(WeatherData.date.desc()).limit(days).all()
    if not rows:
        return None
    return pd.DataFrame([{"date": r.date, "location": r.location, "temperature": r.temperature,
                          "humidity": r.humidity, "rainfall_mm": r.rainfall_mm} for r in rows])


def data_summary():
    """For the admin page: rows, latest week and freshness per crop + state."""
    rows = db.session.query(MarketPrice.crop, MarketPrice.location, func.max(MarketPrice.date),
                            func.count(MarketPrice.market_price_id)).filter(
        MarketPrice.market == STATE_MARKET).group_by(MarketPrice.crop, MarketPrice.location).all()
    out = []
    for crop, state, last, n in rows:
        age = (date.today() - last).days // 7
        out.append({"crop": crop, "state": state, "last": last, "weeks": n, "age_weeks": age,
                    "fresh": age <= FRESH_WEEKS})
    return sorted(out, key=lambda x: (x["crop"], x["state"]))


def site_facts():
    """Real numbers about the stored market data (shown on the home page)."""
    q = db.session.query(func.count(MarketPrice.market_price_id), func.min(MarketPrice.date),
                         func.max(MarketPrice.date)).filter(MarketPrice.source != "sample")
    rows, first, last = q.first()
    mandis = db.session.query(func.count(func.distinct(MarketPrice.market))).filter(
        MarketPrice.market != STATE_MARKET).scalar() or 0
    crops = db.session.query(func.count(func.distinct(MarketPrice.crop))).scalar() or 0
    states = db.session.query(func.count(func.distinct(MarketPrice.location))).scalar() or 0
    return {"rows": rows or 0, "first": first, "last": last, "mandis": mandis, "crops": crops, "states": states}


def chart_data(crop, state, weeks=52, horizons=None):
    """Weekly price history (+ forecast points with their likely range) in the format used by AG.forecastChart."""
    s = price_series(crop, state, weeks)
    out = {"labels": [d.strftime("%d %b %y") for d, _, _ in s], "prices": [round(p) for _, p, _ in s],
           "arrivals": [round(a, 1) if a is not None else None for _, _, a in s]}
    if horizons and s:
        n, last = len(s), round(s[-1][1])
        pad = [None] * (n - 1)
        out["labels"] += [date.fromisoformat(h["date"]).strftime("%d %b %y") for h in horizons]
        out["prices"] += [None] * len(horizons)
        out["forecast"] = pad + [last] + [h["price"] for h in horizons]
        out["low"] = pad + [last] + [h["low"] for h in horizons]
        out["high"] = pad + [last] + [h["high"] for h in horizons]
    return out
