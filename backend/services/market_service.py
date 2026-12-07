"""Market data from the database: weekly Agmarknet prices, mandi comparison, market overview, weather history."""
from datetime import date, timedelta

import pandas as pd
from sqlalchemy import func

from extensions import db
from models import MarketPrice, WeatherData, STATE_MARKET

CROPS = ["Tomato", "Onion", "Potato", "Rice", "Wheat", "Maize", "Mango", "Banana", "Chilli", "Turmeric"]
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


def market_overview(state="Karnataka"):
    """Latest weekly price and 4-week change for every crop that has data in this state."""
    out = []
    for crop in CROPS:
        s = price_series(crop, state, 10)
        if not s:
            continue
        now_d, now_p, _ = s[-1]
        before = [p for d, p, _ in s if d <= now_d - timedelta(weeks=4)]
        chg = (now_p - before[-1]) / before[-1] * 100 if before else None
        age = (date.today() - now_d).days // 7
        out.append({"crop": crop, "price": round(now_p), "change_pct": round(chg, 1) if chg is not None else None,
                    "trend": "flat" if chg is None else ("up" if chg > 3 else ("down" if chg < -3 else "flat")),
                    "date": now_d, "fresh": age <= FRESH_WEEKS})
    return out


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
                         func.max(MarketPrice.date))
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
