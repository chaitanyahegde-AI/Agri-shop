"""Market data: price history, supply/demand indicators, market overview, market comparison."""
import os
from collections import defaultdict
from datetime import timedelta
from functools import lru_cache

import pandas as pd
from sqlalchemy import func

from config import ROOT_DIR
from extensions import db
from models import MarketPrice

CROPS = ["Tomato", "Onion", "Potato", "Rice", "Wheat", "Maize", "Mango", "Banana", "Chilli", "Turmeric"]


def _rows(crop, state, days):
    latest = db.session.query(func.max(MarketPrice.date)).filter(
        MarketPrice.crop == crop, MarketPrice.location == state).scalar()
    if not latest:
        return []
    return (MarketPrice.query.filter(MarketPrice.crop == crop, MarketPrice.location == state,
                                     MarketPrice.date > latest - timedelta(days=days))
            .order_by(MarketPrice.date).all())


@lru_cache(maxsize=1)
def _csv_prices():
    path = os.path.join(ROOT_DIR, "datasets", "market_prices.csv")
    return pd.read_csv(path) if os.path.exists(path) else pd.DataFrame()


@lru_cache(maxsize=1)
def _csv_sales():
    path = os.path.join(ROOT_DIR, "datasets", "sales.csv")
    return pd.read_csv(path) if os.path.exists(path) else pd.DataFrame()


def price_series(crop, state="Karnataka", days=120):
    """Daily average market price (Rs/quintal) for a crop in a state -> [(date, price, arrivals)]"""
    by_date = defaultdict(list)
    for r in _rows(crop, state, days):
        by_date[r.date].append((r.price, r.arrivals_tonnes or 0))
    series = [(d, sum(p for p, _ in v) / len(v), sum(a for _, a in v) / len(v)) for d, v in sorted(by_date.items())]
    if len(series) < 31:   # fall back to the training CSV if the DB has little data
        df = _csv_prices()
        if not df.empty:
            g = df[(df.crop == crop) & (df.location == state)].groupby("date").agg(
                price=("price", "mean"), arr=("arrivals_tonnes", "mean")).tail(days)
            series = [(pd.to_datetime(d).date(), float(r.price), float(r.arr)) for d, r in g.iterrows()]
    return series


def history_and_supply(crop, state):
    s = price_series(crop, state, 120)
    prices = [p for _, p, _ in s]
    arr = [a for _, _, a in s]
    supply = (sum(arr[-7:]) / 7) / (sum(arr[-90:]) / len(arr[-90:])) if len(arr) >= 14 else 1.0
    return prices, round(supply, 3)


def demand_stats(crop, state):
    """Last week's quantity sold + normal weekly quantity (kg) for this crop/state."""
    df = _csv_sales()
    if df.empty:
        return 1000.0, 1000.0, 1.0
    g = df[(df.crop == crop) & (df.location == state)].sort_values("week_start")
    if g.empty:
        return 1000.0, 1000.0, 1.0
    prev = float(g.quantity_sold_kg.iloc[-1])
    avg = float(g.quantity_sold_kg.mean())
    return prev, avg, prev / avg


def market_overview(state="Karnataka"):
    """30-day % price change for each crop."""
    out = []
    for crop in CROPS:
        s = price_series(crop, state, 45)
        if len(s) < 31:
            continue
        now, before = s[-1][1], s[-31][1]
        chg = (now - before) / before * 100
        out.append({"crop": crop, "price": round(now), "change_pct": round(chg, 1),
                    "trend": "up" if chg > 1.5 else ("down" if chg < -1.5 else "flat")})
    return out


def compare_markets(crop):
    latest = db.session.query(func.max(MarketPrice.date)).filter(MarketPrice.crop == crop).scalar()
    if not latest:
        return []
    rows = MarketPrice.query.filter(MarketPrice.crop == crop, MarketPrice.date == latest).order_by(
        MarketPrice.price.desc()).all()
    week = {r.market: r.price for r in MarketPrice.query.filter(
        MarketPrice.crop == crop, MarketPrice.date == latest - timedelta(days=7)).all()}
    return [{"market": r.market, "location": r.location, "price": round(r.price), "date": r.date.isoformat(),
             "arrivals": r.arrivals_tonnes,
             "change_7d": round((r.price - week[r.market]) / week[r.market] * 100, 1) if r.market in week else None}
            for r in rows]


def normal_price(crop, state):
    s = price_series(crop, state, 120)
    return sum(p for _, p, _ in s) / len(s) if s else None
