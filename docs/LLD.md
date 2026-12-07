# Low Level Design — Agri Shop

```
agri-shop/
├── backend/
│   ├── app.py              create_app(): config, extensions, blueprints, error pages, startup tasks
│   ├── config.py           reads .env (DB, secrets, options)
│   ├── extensions.py       db (SQLAlchemy), jwt, cors, socketio
│   ├── seed.py             loads the real market data + admin; sample data when DEMO_MODE=true
│   ├── models/             user.py (User, Farmer, Customer, Admin) · product.py (Category, Product, CartItem,
│   │                       Review, ProductView) · order.py (Order, OrderItem, Payment) · auction.py ·
│   │                       delivery.py · prediction.py (MarketPrice, WeatherData, PricePrediction,
│   │                       DemandPrediction, AIRecommendation, CropAnalysis, ModelMetadata) · notification.py
│   ├── routes/             auth · public · farmer · customer · admin · auction · api · ai_api
│   ├── services/           ai_service · market_service · market_import (new prices) · weather_service ·
│   │                       payment_service · logistics_service · geo_service (places, distances) · notification_service
│   ├── utils/              auth.py (role_required, api_auth) · helpers.py (uploads, formatting) ·
│   │                       db_setup.py (creates the MySQL database, plain-language connection errors)
│   ├── templates/          public/, auth/, farmer/, customer/, admin/, auction/, errors/, partials/
│   └── static/             css/style.css, js/app.js, vendor/ (offline libraries), images/, uploads/
├── ai_engine/
│   ├── price_prediction/   preprocess.py · train.py · predict.py · model.pkl
│   ├── demand_prediction/  preprocess.py · train.py · predict.py · model.pkl
│   ├── crop_detection/     preprocess.py · train.py · predict.py   (model → models/crop_model.onnx)
│   ├── recommendation/     recommend.py
│   ├── decision_engine/    selling_advisor.py
│   ├── metadata.py, model_metadata.json, train_all.py
├── database/  schema.sql · seed.sql · check_connection.py · create_app_user.sql · export_sql.py · migrations/
├── datasets/  build_datasets.py · market_prices.csv · mandi_prices_weekly.csv.gz · weather.csv.gz ·
│              places.csv · data_quality_report.json · update_prices.py · download_plantvillage.py · crop_dataset/
├── models/    crop_model.onnx · crop_labels.json
├── docs/      this documentation
└── tests/     test_app.py
```

## Key flows
**Add produce:** `farmer.add_produce` → validate → save image (`utils.helpers.save_image`) → `Product(status=DRAFT)` →
`ai_service.full_pipeline()` (price forecast + supply + leaf check + selling advice, saved with the product)
→ redirect to AI report → farmer clicks *List* → `status=ACTIVE`.

**Checkout:** cart grouped by farmer → one `Order` per farmer (shared `checkout_ref`) → stock reduced →
`Payment(PENDING)` → COD: done · online: test gateway page → server verifies HMAC signature → `PAID` → farmer notified.

**Order states:** PLACED → CONFIRMED → PACKED → PICKED_UP → IN_TRANSIT → DELIVERED (also REJECTED / CANCELLED).
**Delivery states:** Pickup Scheduled → Picked Up → In Transit → Out for Delivery → Delivered (`delivery_tracking` rows).

**Delivery fee** (per farmer shipment, `logistics_service.delivery_fee`): `delivery_charge + delivery_rate_per_kg_km ×
weight (kg) × road km`; free when the shipment is above `free_delivery_above` and the farm is within
`free_delivery_km`. All four values are admin settings (defaults ₹49, ₹0.02, ₹1,000, 30 km). Road km = straight line
× 1.3. Trips up to 60 km, or where every hub would add more than 25%, go direct (no hub); otherwise via the hub
that gives the shortest trip.

**Locations** (`geo_service`): saved latitude/longitude first, else the village, else the district centre, from
`datasets/places.csv` (GeoNames towns + Census 2011 district centres). Names are matched leniently (Thiruvallur /
Tiruvallur). A town more than 100 km from its own district is treated as a namesake and the district centre is used.

**Auction:** bid via `POST /api/auctions/<id>/bid` → validated (live, ≥ current + increment) → saved →
`socketio.emit("new_bid")` to room `auction_<id>` → all open pages update. Expired auctions close lazily and notify the winner.

**Should I sell now? (farmer, no listing needed):** `farmer.ai_insights` (GET form: crop, state, my price, quantity,
days since harvest, condition) → `ai_service.price_prediction` + `demand_prediction` + `selling_advice` →
`AIRecommendation` saved with the state → shown on the page and in *My Advice History*.

**New mandi prices:** Admin → Market Data (CSV upload or one manual price) or `datasets/update_prices.py` →
`market_import.normalise()` → `import_daily()` (weekly median per mandi, sanity range, outliers, mandi name
cleaning) → `refresh_state_rows()` recomputes the state averages → forecasts use them immediately.
