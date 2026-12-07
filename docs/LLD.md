# Low Level Design — Agri Shop

```
agri-shop/
├── backend/
│   ├── app.py              create_app(): config, extensions, blueprints, error pages, startup tasks
│   ├── config.py           reads .env (DB, secrets, options)
│   ├── extensions.py       db (SQLAlchemy), jwt, cors, socketio
│   ├── seed.py             demo data
│   ├── models/             user.py (User, Farmer, Customer, Admin) · product.py (Category, Product, CartItem,
│   │                       Review, ProductView) · order.py (Order, OrderItem, Payment) · auction.py ·
│   │                       delivery.py · prediction.py (MarketPrice, WeatherData, PricePrediction,
│   │                       DemandPrediction, AIRecommendation, CropAnalysis, ModelMetadata) · notification.py
│   ├── routes/             auth · public · farmer · customer · admin · auction · api · ai_api
│   ├── services/           ai_service · market_service · weather_service · payment_service ·
│   │                       logistics_service · notification_service
│   ├── utils/              auth.py (role_required, api_auth) · helpers.py (uploads, formatting)
│   ├── templates/          public/, auth/, farmer/, customer/, admin/, auction/, errors/, partials/
│   └── static/             css/style.css, js/app.js, vendor/ (offline libraries), images/, uploads/
├── ai_engine/
│   ├── price_prediction/   preprocess.py · train.py · predict.py · model.pkl
│   ├── demand_prediction/  preprocess.py · train.py · predict.py · model.pkl
│   ├── crop_detection/     preprocess.py · train.py · predict.py   (model → models/crop_model.keras)
│   ├── recommendation/     recommend.py
│   ├── decision_engine/    selling_advisor.py
│   ├── metadata.py, model_metadata.json, train_all.py
├── database/  schema.sql · seed.sql · export_sql.py · migrations/
├── datasets/  market_prices.csv · sales.csv · weather.csv · generate_data.py · crop_dataset/
├── models/    crop_model.keras (after DL training)
├── docs/      this documentation
└── tests/     test_app.py
```

## Key flows
**Add produce:** `farmer.add_produce` → validate → save image (`utils.helpers.save_image`) → `Product(status=DRAFT)` →
`ai_service.full_pipeline()` → redirect to AI report → farmer clicks *List* → `status=ACTIVE`.

**Checkout:** cart grouped by farmer → one `Order` per farmer (shared `checkout_ref`) → stock reduced →
`Payment(PENDING)` → COD: done · online: test gateway page → server verifies HMAC signature → `PAID` → farmer notified.

**Order states:** PLACED → CONFIRMED → PACKED → PICKED_UP → IN_TRANSIT → DELIVERED (also REJECTED / CANCELLED).
**Delivery states:** Pickup Scheduled → Picked Up → In Transit → Out for Delivery → Delivered (`delivery_tracking` rows).

**Auction:** bid via `POST /api/auctions/<id>/bid` → validated (live, ≥ current + increment) → saved →
`socketio.emit("new_bid")` to room `auction_<id>` → all open pages update. Expired auctions close lazily and notify the winner.
