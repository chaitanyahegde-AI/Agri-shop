"""Sample mandi prices for the demo (DEMO_MODE=true only).

The real Agmarknet history ends at different weeks for different crops (arecanut in 2021, most crops in
Aug 2026). So that every page works in a demo, this continues each crop's REAL weekly series up to last week
with a plausible random walk: it follows the crop's own seasonal level from past years, with weekly moves as
big as the real ones. Every generated row has source="sample", the app labels these prices as sample data,
and they are deleted as soon as real prices are imported (admin upload or data.gov.in).
"""
import hashlib
import math
import random
from datetime import date, timedelta

from sqlalchemy import func

from extensions import db
from models import MarketPrice, STATE_MARKET

SAMPLE = "sample"
MAX_MANDIS = 8              # mandis per crop and state that get sample rows (for "compare mandis")
# today's typical level (Rs/quintal) where the real series is years old
CURRENT_LEVEL = {"Arecanut": 48000, "Tur (Red Gram)": 7400}
# main mandis for crops that have no recent mandi-level rows: (market, district, usual price ratio)
KNOWN_MANDIS = {("Arecanut", "Karnataka"): [("Shimoga", "Shimoga", 1.04), ("Sirsi", "Uttara Kannada", 1.02),
                                            ("Puttur", "Dakshina Kannada", 0.98), ("Sagar", "Shimoga", 1.01),
                                            ("Channagiri", "Davangere", 1.0), ("Thirthahalli", "Shimoga", 1.03),
                                            ("Mangalore", "Dakshina Kannada", 0.97), ("Yellapur", "Uttara Kannada", 1.0)]}


def last_week():
    t = date.today()
    return t - timedelta(days=t.weekday() + 7)


def clear():
    n = MarketPrice.query.filter_by(source=SAMPLE).delete(synchronize_session=False)
    db.session.commit()
    return n


def has_sample():
    return db.session.query(MarketPrice.market_price_id).filter_by(source=SAMPLE).first() is not None


def real_until():
    """Latest week of real (non-sample) state prices, for the 'sample data after ...' note."""
    return db.session.query(func.max(MarketPrice.date)).filter(
        MarketPrice.market == STATE_MARKET, MarketPrice.source != SAMPLE,
        MarketPrice.crop.notin_(["Tomato", "Onion", "Potato"])).scalar()


def _rng(*key):
    return random.Random(int(hashlib.md5("|".join(map(str, key)).encode()).hexdigest()[:8], 16))


def fill():
    """Adds sample weeks after the last stored week of every crop and state. Safe to run at every start."""
    end = last_week()
    latest = db.session.query(MarketPrice.crop, MarketPrice.location, func.max(MarketPrice.date)).filter(
        MarketPrice.market == STATE_MARKET).group_by(MarketPrice.crop, MarketPrice.location).all()
    rows = []
    for crop, state, last in latest:
        if last >= end:
            continue
        hist = (MarketPrice.query.filter_by(crop=crop, location=state, market=STATE_MARKET)
                .order_by(MarketPrice.date).all())
        if not hist:
            continue
        rng = _rng(crop, state)
        prices = [h.price for h in hist]
        moves = [math.log(b / a) for a, b in zip(prices, prices[1:]) if a > 0 and b > 0]
        sigma = min(0.07, max(0.015, (sum(m * m for m in moves[-104:]) / max(1, len(moves[-104:]))) ** 0.5 * 0.7))
        recent = hist[-156:]                                   # last ~3 years set the seasonal level
        med = lambda xs: sorted(xs)[len(xs) // 2]
        base = med([h.price for h in recent])                  # typical price over those years
        level = med(prices[-12:])                              # where the price stood lately
        scale = CURRENT_LEVEL.get(crop, level) / level
        arr = [h.arrivals_tonnes for h in recent if h.arrivals_tonnes]
        arr_med = sorted(arr)[len(arr) // 2] if arr else None
        n_mk = hist[-1].n_markets or 1
        # mandis seen in the last 8 real weeks, with their usual price ratio to the state average
        mandis = (db.session.query(MarketPrice.market, MarketPrice.district, func.avg(MarketPrice.price),
                                   func.avg(MarketPrice.arrivals_tonnes))
                  .filter(MarketPrice.crop == crop, MarketPrice.location == state, MarketPrice.market != STATE_MARKET,
                          MarketPrice.date > last - timedelta(weeks=8))
                  .group_by(MarketPrice.market, MarketPrice.district)
                  .order_by(func.count().desc()).limit(MAX_MANDIS).all())
        state_avg = sum(prices[-8:]) / len(prices[-8:])
        if not mandis:
            if (crop, state) in KNOWN_MANDIS:
                mandis = [(m, d, state_avg * r, None) for m, d, r in KNOWN_MANDIS[(crop, state)]]
            else:       # busiest mandis of the state (any crop), around the state average
                busy = (db.session.query(MarketPrice.market, MarketPrice.district)
                        .filter(MarketPrice.location == state, MarketPrice.market != STATE_MARKET,
                                MarketPrice.source != SAMPLE)
                        .group_by(MarketPrice.market, MarketPrice.district)
                        .order_by(func.count().desc()).limit(5).all())
                mandis = [(m, d, state_avg * rng.uniform(0.9, 1.1), None) for m, d in busy]
        p = prices[-1] * (scale if crop in CURRENT_LEVEL else 1)
        wk = last + timedelta(weeks=1)
        while wk <= end:
            woy = wk.isocalendar()[1]
            same = [h.price for h in recent if abs(h.date.isocalendar()[1] - woy) <= 2] or [base]
            target = level * scale * min(1.3, max(0.77, med(same) / base))      # recent level x season
            p = p * math.exp(0.12 * math.log(target / p) + rng.gauss(0, sigma))
            a = round(arr_med * rng.uniform(0.75, 1.25), 1) if arr_med else None
            rows.append(dict(crop=crop, market=STATE_MARKET, district=None, location=state, price=round(p),
                             arrivals_tonnes=a, n_markets=n_mk, date=wk, source=SAMPLE))
            for m, dist, mp, ma in mandis:
                ratio = (mp or state_avg) / state_avg
                rows.append(dict(crop=crop, market=m, district=dist, location=state,
                                 price=round(p * ratio * rng.uniform(0.95, 1.05)),
                                 arrivals_tonnes=round(ma * rng.uniform(0.7, 1.3), 1) if ma else None,
                                 n_markets=None, date=wk, source=SAMPLE))
            wk += timedelta(weeks=1)
    for i in range(0, len(rows), 2000):
        db.session.bulk_insert_mappings(MarketPrice, rows[i:i + 2000])
    db.session.commit()
    return len(rows)


# Typical price (Rs per quintal) for crops that have no mandi series at all; used only for demo sample data.
TYPICAL = {"Coconut": 3800, "Coffee": 32000, "Cardamom": 240000, "Marigold": 4500, "Jasmine": 42000,
           "Rose": 11000, "Chrysanthemum": 8000, "Crossandra": 52000, "Tuberose": 16000,
           "Coriander Leaves": 3200, "Spinach": 2200, "Methi Leaves": 2600}
VOLATILE = {"Marigold", "Jasmine", "Rose", "Chrysanthemum", "Crossandra", "Tuberose",
            "Coriander Leaves", "Spinach", "Methi Leaves"}


def fill_missing(weeks=156):
    """Demo: gives every crop sold on Agri Shop a 3-year sample price series in every state where it has none,
    so every crop shows a chart and a forecast. Level: the crop's own prices in other states, else TYPICAL."""
    from utils.helpers import CROP_CATEGORY, STATES
    end = last_week()
    have = set(db.session.query(MarketPrice.crop, MarketPrice.location).filter(
        MarketPrice.market == STATE_MARKET).distinct().all())
    rows = []
    for crop in CROP_CATEGORY:
        for state in STATES:
            if (crop, state) in have:
                continue
            other = [p for (p,) in db.session.query(MarketPrice.price).filter(
                MarketPrice.crop == crop, MarketPrice.market == STATE_MARKET,
                MarketPrice.date > end - timedelta(weeks=26)).all()]
            base = sorted(other)[len(other) // 2] if other else TYPICAL.get(crop)
            if not base:
                continue
            rng = _rng("missing", crop, state)
            base *= rng.uniform(0.92, 1.08)                      # states differ a little
            sigma = 0.09 if crop in VOLATILE else 0.035
            amp = 0.25 if crop in VOLATILE else 0.10
            phase = rng.uniform(0, 52)
            mandis = (db.session.query(MarketPrice.market, MarketPrice.district)
                      .filter(MarketPrice.location == state, MarketPrice.market != STATE_MARKET,
                              MarketPrice.source != SAMPLE)
                      .group_by(MarketPrice.market, MarketPrice.district)
                      .order_by(func.count().desc()).limit(5).all())
            ratios = [rng.uniform(0.9, 1.1) for _ in mandis]
            p = base
            for i in range(weeks, -1, -1):
                wk = end - timedelta(weeks=i)
                season = 1 + amp * math.sin(2 * math.pi * (wk.isocalendar()[1] - phase) / 52)
                p = p * math.exp(0.15 * math.log(base * season / p) + rng.gauss(0, sigma))
                rows.append(dict(crop=crop, market=STATE_MARKET, district=None, location=state, price=round(p),
                                 arrivals_tonnes=None, n_markets=len(mandis) or 1, date=wk, source=SAMPLE))
                for (m, dist), r in zip(mandis, ratios):
                    rows.append(dict(crop=crop, market=m, district=dist, location=state,
                                     price=round(p * r * rng.uniform(0.96, 1.04)), arrivals_tonnes=None,
                                     n_markets=None, date=wk, source=SAMPLE))
    for i in range(0, len(rows), 2000):
        db.session.bulk_insert_mappings(MarketPrice, rows[i:i + 2000])
    db.session.commit()
    return len(rows)
