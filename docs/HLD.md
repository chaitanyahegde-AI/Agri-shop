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
  ├── Delivery Service    services/logistics_service.py (fee by weight x road distance, farm → hub → buyer or direct)
  ├── Location Service    services/geo_service.py (towns + district centres; distances to mandis, farms, buyers)
  ├── Market Data Service services/market_service.py, services/market_import.py (Agmarknet CSV / data.gov.in)
  └── AI Service          services/ai_service.py  ──►  ai_engine/
        ├── Price forecast     XGBoost (1, 2, 4 weeks + likely range)
        ├── Market supply      Random Forest (mandi arrivals LOW / NORMAL / HIGH)
        ├── Recommendation     Content-based filtering
        └── Leaf health check  MobileNetV2 (transfer learning, run with ONNX Runtime)
        ▼
MYSQL (25 tables, SQLAlchemy ORM) — real weekly Agmarknet prices + NASA POWER weather + marketplace data
```

External services: Open-Meteo weather forecast (no key; if unreachable, the last recorded NASA POWER day is shown
and rain risk is reported as "not checked"), payment gateway (test mode), OpenStreetMap tiles via Leaflet,
optional data.gov.in API for newer mandi prices. Real-time: Flask-SocketIO (auction bids, notifications).

## AI pipeline (runs when a farmer adds produce)
```
crop + state + farmer's price + weekly mandi prices & arrivals (MySQL) + weather + leaf photo
                         │
                     AI ENGINE
   ┌──────────────┬────────────────┬────────────────┐
   leaf health     price 1/2/4 wks   mandi supply      (MobileNetV2 / XGBoost / Random Forest)
   └──────────────┴───────┬────────┴────────────────┘
                 selling_advisor.py (explainable rules)
                         │
          SELL NOW · WAIT 1/2/4 WEEKS · CONSIDER AUCTION  + reasons + confidence
                         │
       stored in price_predictions, demand_predictions, crop_analysis, ai_recommendations
```
