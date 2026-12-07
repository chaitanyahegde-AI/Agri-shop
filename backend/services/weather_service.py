"""
Weather integration.
Uses the free Open-Meteo API (no API key needed). If the internet is not available,
it falls back to the weather_data table so the demo always works.
"""
import time
from datetime import date, timedelta

import requests
from flask import current_app

from models import WeatherData

STATE_COORDS = {
    "Karnataka": (12.9716, 77.5946), "Maharashtra": (18.5204, 73.8567), "Tamil Nadu": (13.0827, 80.2707),
    "Telangana": (17.3850, 78.4867), "Andhra Pradesh": (15.9129, 79.7400),
}
WMO = {0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog", 48: "Fog",
       51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain",
       80: "Rain showers", 81: "Rain showers", 82: "Violent showers", 95: "Thunderstorm", 96: "Thunderstorm",
       99: "Thunderstorm"}
_cache = {}


def _condition(rain_prob, rainfall):
    if rainfall >= 15:
        return "Heavy rain"
    if rain_prob >= 0.6:
        return "Rain likely"
    if rain_prob >= 0.3:
        return "Partly cloudy"
    return "Sunny"


def weather_risk(daily):
    nxt = daily[:3]
    if not nxt:
        return "LOW"
    max_prob = max(d["rain_probability"] for d in nxt)
    total_rain = sum(d["rainfall_mm"] for d in nxt)
    if max_prob >= 70 or total_rain >= 25:
        return "HIGH"
    if max_prob >= 40 or total_rain >= 10:
        return "MEDIUM"
    return "LOW"


def _from_api(lat, lng):
    url = "https://api.open-meteo.com/v1/forecast"
    params = {"latitude": lat, "longitude": lng, "timezone": "auto", "forecast_days": 7,
              "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code",
              "daily": "temperature_2m_max,temperature_2m_min,precipitation_sum,"
                       "precipitation_probability_max,weather_code"}
    r = requests.get(url, params=params, timeout=4)
    r.raise_for_status()
    j = r.json()
    c, d = j["current"], j["daily"]
    daily = [{"date": d["time"][i], "temp_max": d["temperature_2m_max"][i], "temp_min": d["temperature_2m_min"][i],
              "rainfall_mm": d["precipitation_sum"][i] or 0,
              "rain_probability": d["precipitation_probability_max"][i] or 0,
              "condition": WMO.get(d["weather_code"][i], "Cloudy")} for i in range(len(d["time"]))]
    return {"source": "Open-Meteo (live)",
            "current": {"temperature": c["temperature_2m"], "humidity": c["relative_humidity_2m"],
                        "rainfall_mm": c["precipitation"], "condition": WMO.get(c["weather_code"], "Cloudy")},
            "daily": daily}


def _from_db(state):
    rows = WeatherData.query.filter_by(location=state).order_by(WeatherData.date.desc()).limit(7).all()
    rows = list(reversed(rows))
    if not rows:
        return {"source": "default", "current": {"temperature": 27, "humidity": 65, "rainfall_mm": 0,
                                                 "condition": "Partly cloudy"}, "daily": []}
    today = date.today()
    last = rows[-1]
    # use the most recent stored days as a simple forecast for the coming days
    daily = [{"date": (today + timedelta(days=i)).isoformat(), "temp_max": round(r.temperature + 3, 1),
              "temp_min": round(r.temperature - 4, 1), "rainfall_mm": r.rainfall_mm,
              "rain_probability": round((r.rain_probability or 0) * 100),
              "condition": r.weather_condition or _condition(r.rain_probability or 0, r.rainfall_mm or 0)}
             for i, r in enumerate(rows)]
    return {"source": "Stored weather data (offline mode)",
            "current": {"temperature": last.temperature, "humidity": last.humidity,
                        "rainfall_mm": last.rainfall_mm,
                        "condition": last.weather_condition or _condition(last.rain_probability or 0,
                                                                          last.rainfall_mm or 0)},
            "daily": daily}


def get_weather(state="Karnataka", lat=None, lng=None):
    lat, lng = (lat, lng) if lat and lng else STATE_COORDS.get(state, STATE_COORDS["Karnataka"])
    key = (round(lat, 2), round(lng, 2))
    if key in _cache and time.time() - _cache[key][0] < 1800:
        return _cache[key][1]
    data = None
    if current_app.config.get("WEATHER_API_ENABLED", True):
        try:
            data = _from_api(lat, lng)
        except Exception:
            data = None
    if data is None:
        data = _from_db(state)
    data["risk"] = weather_risk(data["daily"])
    recent = data["daily"][:3] or [{"rainfall_mm": 0}]
    data["ml_features"] = {"temperature": data["current"]["temperature"], "humidity": data["current"]["humidity"],
                           "rainfall": sum(d["rainfall_mm"] for d in recent) / len(recent)}
    data["location"] = state
    _cache[key] = (time.time(), data)
    return data
