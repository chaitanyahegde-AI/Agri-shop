# High Level Design — Agri Shop

```
USERS (Farmer · Customer/Retailer/Wholesaler · Admin)
        │  browser (HTML5, CSS3, JS, Bootstrap, Chart.js, Leaflet, Socket.IO client)
        ▼
FRONTEND  — Jinja templates served by Flask (backend/templates, backend/static)
        ▼
API GATEWAY / FLASK  (backend/app.py, blueprints in backend/routes)
        ▼
AUTHENTICATION  — session login for pages, JWT (Bearer) for REST APIs, role-based access
        ▼
BUSINESS SERVICES
  ├── User Service        routes/auth.py, routes/admin.py
  ├── Product Service     routes/farmer.py, routes/api.py
  ├── Order Service       routes/customer.py, routes/api.py
  ├── Payment Service     services/payment_service.py (test-mode gateway, HMAC verification)
  ├── Auction Service     routes/auction.py (+ Flask-SocketIO real-time bids)
  ├── Delivery Service    services/logistics_service.py
  └── AI Service          services/ai_service.py  ──►  ai_engine/
        ├── Price Prediction   XGBoost
        ├── Demand Prediction  Random Forest
        ├── Recommendation     Content-based filtering
        └── Crop Analysis      MobileNetV2 (transfer learning)
        ▼
MYSQL (25 tables, SQLAlchemy ORM)
```

External services: Open-Meteo weather API (no key, falls back to stored weather), payment gateway (test mode),
OpenStreetMap tiles via Leaflet. Real-time: Flask-SocketIO (auction bids, notifications).

## AI pipeline (runs when a farmer adds produce)
```
crop info + market prices + price history + sales + weather + crop image
                         │
                     AI ENGINE
   ┌──────────────┬──────────────┬──────────────┐
   crop health     price 7/15/30d  demand level    (MobileNetV2 / XGBoost / Random Forest)
   └──────────────┴──────┬───────┴──────────────┘
                 selling_advisor.py (rules)
                         │
          SELL NOW · WAIT x DAYS · CONSIDER AUCTION  + confidence
                         │
       stored in price_predictions, demand_predictions, crop_analysis, ai_recommendations
```
