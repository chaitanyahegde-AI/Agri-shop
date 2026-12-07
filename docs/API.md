# REST API

All responses are JSON. Errors look like `{"error": "plain-language message"}`, with status
400 (bad input), 401 (not logged in), 403 (wrong role), 404 (not found), 422 (cannot answer, e.g. data too old)
or 503 (model not available).

**Log in.** Send `POST /api/auth/login` with `{"email": "farmer1@agrishop.com", "password": "farmer123"}`.
The reply is `{"access_token": "...", "name": "...", "role": "farmer"}`. Send the token on every call as the header
`Authorization: Bearer <token>`. When you are logged in through the browser, the session cookie also works.

**Units.** Prices are in **₹ per quintal** (100 kg) unless a field says otherwise; product quantities are in **kg**;
mandi arrivals are in **tonnes per week**. Weeks start on Monday, and dates are ISO (`2026-11-30`).

| Method | URL | Role | Body / query |
|---|---|---|---|
| POST | `/api/auth/register` | – | `{name, email, password, role: "farmer"\|"customer", phone, district, state}` |
| POST | `/api/auth/login` | – | `{email, password}` → JWT |
| GET | `/api/products` | – | `q, category, location, quality, max_price (₹/kg), fresh, sort, page` |
| GET | `/api/products/{id}` | – | |
| POST | `/api/products` | farmer | `{crop, name, quantity, expected_price, quality, state, harvest_date}` |
| PUT / DELETE | `/api/products/{id}` | farmer (own) / admin | |
| GET | `/api/orders` | any | own orders (admin: all) |
| POST | `/api/orders` | customer | `{items: [{product_id, quantity}], payment_method, address, district, state, pincode}` |
| PUT | `/api/orders/{id}` | farmer / admin | `{action: "accept"\|"reject"\|"next"}` |
| POST | `/api/payments` | customer | test mode: `{order_id, simulate: "success"\|"failure"}` |
| GET / POST | `/api/auctions` | any / farmer | create: `{crop_name, quantity_kg, starting_price, end_time}` |
| POST | `/api/auctions/{id}/bid` | customer | `{amount}` (₹/quintal) |
| POST | `/api/ai/price-predict` | farmer / admin | `{crop, location, current_price?}` |
| POST | `/api/ai/demand-predict` | farmer / admin | `{crop, location}` |
| POST | `/api/ai/selling-advice` | farmer / admin | `{crop, location, current_price?, quantity?, days_since_harvest?, crop_condition?}` |
| POST | `/api/ai/crop-analyze` | farmer / admin | multipart form: `image` (+ optional `crop`) |
| GET | `/api/ai/market-series` | farmer / admin | `?crop=Tomato&location=Karnataka&weeks=26` |
| GET | `/api/ai/recommendations` | customer | |
| GET | `/api/weather` | – | `?location=Karnataka` |
| GET | `/api/deliveries` · `/api/deliveries/{id}/tracking` | any | own deliveries |
| GET | `/api/notifications` | any | |
| GET | `/api/admin/dashboard` | admin | |

`location` must be one of: Karnataka, Maharashtra, Tamil Nadu, Telangana, Andhra Pradesh.
Crops (`ai_engine/crops.py`): Tomato, Onion, Potato, Rice, Wheat, Maize, Mango, Banana, Chilli, Turmeric, Arecanut,
Copra, Black Pepper, Ginger, Groundnut, Ragi, Jowar, Tur (Red Gram), Cotton, Jaggery, Beans, Brinjal, Cabbage,
Cauliflower, Carrot, Lady Finger, Capsicum, Cucumber, Beetroot, Green Chilli, Drumstick, Bitter Gourd, Bottle Gourd,
Ridge Gourd, Radish, Pumpkin, Green Peas, Garlic, Sweet Potato. Flowers, leafy greens, Coconut, Coffee and Cardamom
return a 422 error that explains why there are no mandi prices for them. Each forecast horizon has `no_change: true`
when the model did worse than "no change" for that crop in tests (today's price is then the expected price).

## Examples (real responses)

### Price forecast

```
POST /api/ai/price-predict   {"crop": "Tomato", "location": "Karnataka", "current_price": 1800}
```
```json
{
  "crop": "Tomato", "location": "Karnataka",
  "market_price": 1545, "price_date": "2026-11-30", "data_age_weeks": 1,
  "horizons": [
    {"weeks": 1, "days": 7,  "date": "2026-12-07", "price": 1600, "low": 1240, "high": 2010,
     "change_pct": 3.6, "within_10pct": 0.42, "typical_error_pct": 15.4},
    {"weeks": 2, "days": 14, "date": "2026-12-14", "price": 1580, "low": 1120, "high": 2290,
     "change_pct": 2.5, "within_10pct": 0.28, "typical_error_pct": 23.4},
    {"weeks": 4, "days": 28, "date": "2026-12-28", "price": 1570, "low": 960,  "high": 2590,
     "change_pct": 1.5, "within_10pct": 0.22, "typical_error_pct": 32.9}
  ],
  "predicted_7_days": 1600, "predicted_15_days": 1580, "predicted_30_days": 1570,
  "confidence": 0.27, "model_version": "XGBoost v2.0 (Agmarknet weekly)"
}
```

Field meanings:
- `market_price` is the latest weekly state mandi price, and `price_date` is the Monday of that week.
- In each `horizons` entry, `date` is the Monday of the forecast week, and `low`–`high` is the likely range
  (8 in 10 past outcomes fell inside it). `within_10pct` is the share of past test forecasts for this crop
  and horizon that were within 10%.
- `predicted_7/15/30_days` are kept for older clients. They now mean 1, 2 and 4 weeks.

When the stored prices are too old, the reply is `422`:
`{"error": "Market prices for Wheat in Karnataka were last updated on 03 Aug 2026. A forecast needs prices from the last 6 weeks - please ask the admin to update market prices."}`

### Market supply (arrivals)

```
POST /api/ai/demand-predict   {"crop": "Onion", "location": "Maharashtra"}
```
```json
{
  "demand_level": "MEDIUM", "ratio_vs_normal": 0.87,
  "expected_quantity": 108732, "normal_quantity": 124295,
  "week_of": "2026-12-14", "arrivals_data_until": "2026-07-20", "data_age_weeks": 20, "gap_weeks": 21,
  "tested_accuracy": 0.5, "confidence": 0.4,
  "probabilities": {"LOW": 0.32, "MEDIUM": 0.4, "HIGH": 0.29},
  "model_version": "Random Forest v2.0 (Agmarknet arrivals)"
}
```

Field meanings:
- `demand_level` is the expected mandi arrivals for the week `week_of`: LOW / MEDIUM (normal) / HIGH,
  compared with the normal level.
- `expected_quantity` and `normal_quantity` are in **tonnes per week**, summed over the reporting mandis.
- `gap_weeks` is the number of weeks between the newest arrivals data and the target week. `tested_accuracy`
  is the model's test accuracy at that gap.
- Available for Tomato and Onion. Other crops return `422`.

### Selling advice

```
POST /api/ai/selling-advice   {"crop": "Tomato", "location": "Karnataka", "current_price": 1800, "quantity": 500}
```
```json
{
  "advice": {
    "recommendation": "CONSIDER AUCTION", "label": "CONSIDER AUCTION", "color": "amber",
    "wait_weeks": 0, "expected_price": 1800, "expected_increase_pct": 0.0, "confidence": 0.27,
    "reasons": [
      "Mandi price is expected to stay about the same in the coming weeks.",
      "The live weather forecast could not be reached, so rain risk was not checked - look at the local forecast before deciding.",
      "Signals are mixed - an auction lets buyers compete, so you can get a fair price quickly."
    ]
  },
  "price":  { "...": "same as /price-predict" },
  "demand": { "...": "same as /demand-predict" }
}
```

### Leaf health check

```
POST /api/ai/crop-analyze   (multipart form, field "image" = a photo of one leaf)
```
```json
{
  "crop": "Potato", "condition": "Late Blight", "confidence": 1.0, "status": "Attention Required",
  "recommendation": "Dark, wet-looking patches that spread fast in cool, damp weather. Act quickly: remove affected plants and contact your agriculture officer (KVK) for a fungicide.",
  "alternatives": [{"crop": "Potato", "condition": "Healthy", "confidence": 0.0},
                   {"crop": "Tomato", "condition": "Early Blight", "confidence": 0.0}],
  "mode": "deep-learning", "model_version": "MobileNetV2 v2.0 (PlantVillage)",
  "disclaimer": "AI-assisted leaf check. Not a replacement for an agricultural expert."
}
```

Below 60% confidence, `status` is `"Unclear photo"` and the reply asks for a clearer photo instead of guessing.

### Weekly price history

```
GET /api/ai/market-series?crop=Tomato&location=Karnataka&weeks=3
```
```json
{"crop": "Tomato", "location": "Karnataka", "unit": "Rs per quintal (weekly average)",
 "weeks": ["2026-11-16", "2026-11-23", "2026-11-30"], "prices": [1680, 2066, 1545],
 "arrivals_tonnes": [null, null, null]}
```
