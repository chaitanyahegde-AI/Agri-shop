"""
Weather.
  * Live 7-day forecast from the free Open-Meteo API (no API key needed).
  * If the internet is not available, the page says so honestly and shows the last RECORDED weather
    (NASA POWER data stored in MySQL) - it never pretends that old data is a forecast.
"""
import time

import requests
from flask import current_app

from models import WeatherData

STATE_COORDS = {
    "Karnataka": (12.9716, 77.5946), "Maharashtra": (18.5204, 73.8567), "Tamil Nadu": (13.0827, 80.2707),
    "Telangana": (17.3850, 78.4867), "Andhra Pradesh": (15.9129, 79.7400),
}
WMO = {0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Cloudy", 45: "Fog", 48: "Fog",
       51: "Light drizzle", 53: "Drizzle", 55: "Heavy drizzle", 61: "Light rain", 63: "Rain", 65: "Heavy rain",
       80: "Rain showers", 81: "Rain showers", 82: "Heavy showers", 95: "Thunderstorm", 96: "Thunderstorm",
       99: "Thunderstorm"}
_cache = {}
_offline_until = 0.0        # after a failed call, do not retry for a few minutes (keeps pages fast offline)


def weather_risk(daily):
    nxt = daily[:3]
    if not nxt:
        return "UNKNOWN"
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
    return {"source": "Open-Meteo live forecast", "live": True,
            "current": {"temperature": c["temperature_2m"], "humidity": c["relative_humidity_2m"],
                        "rainfall_mm": c["precipitation"], "condition": WMO.get(c["weather_code"], "Cloudy")},
            "daily": daily}


def _recorded(state):
    r = WeatherData.query.filter_by(location=state).order_by(WeatherData.date.desc()).first()
    if not r:
        return {"source": "No weather data", "live": False, "current": None, "daily": [], "recorded_date": None}
    cond = "Rainy" if (r.rainfall_mm or 0) >= 2.5 else "Dry"
    return {"source": f"{r.source or 'Recorded'} (last recorded day)", "live": False,
            "current": {"temperature": round(r.temperature, 1), "humidity": round(r.humidity),
                        "rainfall_mm": round(r.rainfall_mm or 0, 1), "condition": cond},
            "daily": [], "recorded_date": r.date.isoformat()}


def get_weather(state="Karnataka", lat=None, lng=None):
    lat, lng = (lat, lng) if lat and lng else STATE_COORDS.get(state, STATE_COORDS["Karnataka"])
    key = (round(lat, 2), round(lng, 2))
    if key in _cache and time.time() - _cache[key][0] < 1800:
        return _cache[key][1]
    global _offline_until
    data = None
    if current_app.config.get("WEATHER_API_ENABLED", True) and time.time() >= _offline_until:
        try:
            data = _from_api(lat, lng)
        except Exception:  # noqa: BLE001  (no internet / API down)
            data = None
            _offline_until = time.time() + 300
    if data is None:
        data = _recorded(state)
    data["risk"] = weather_risk(data["daily"])
    data["location"] = state
    if data["live"]:
        _cache[key] = (time.time(), data)
    return data
