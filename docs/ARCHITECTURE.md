# Agri Shop: System Architecture (HLD and LLD)

This document describes how Agri Shop is built:

- **Part A (High-Level Design):** the big picture, meaning who uses the system, its main blocks, how they connect, and how it is deployed.
- **Part B (Low-Level Design):** the inside of each block, meaning modules, database tables, request flows, status machines, algorithms and APIs.

The diagrams use Mermaid, which GitHub shows as pictures. PNG copies for slides are in [`docs/architecture/`](architecture/):

| HLD | LLD |
|---|---|
| 01 System context · 02 Layered architecture · 03 Deployment · 04 Main flows | 05 Module dependencies · 06 ER diagram · 07 Auth flow · 08 Selling advice sequence · 09 Price model choice · 10 Selling advisor rules · 11 Checkout, payment and delivery · 12–14 State machines · 15 Live auction · 16 Market data pipeline · 17 ML training pipeline · 18 Leaf check · 19 Notifications |

---

# Part A: High-Level Design (HLD)

## A1. What the system does

| Who | What they do on Agri Shop |
|---|---|
| **Farmer** | Lists produce; sees mandi prices, a 1/2/4-week price forecast, the market supply outlook and "Sell now or wait?" advice; checks leaf health from a photo; runs auctions; accepts orders; tracks deliveries and earnings |
| **Buyer** (household, shop, wholesaler) | Browses the marketplace and nearby farms, gets recommendations, adds to cart, checks out and pays, bids in auctions, and tracks the order to delivery |
| **Admin** | Approves farmers, manages users, products, categories, orders, payments, auctions and deliveries; imports mandi prices; watches model accuracy; downloads reports |
| **API client** (mobile app, Postman) | Uses the same features over a JSON REST API with a JWT token |

## A2. System context

```mermaid
flowchart LR
    F([Farmer]):::actor
    B([Buyer]):::actor
    A([Admin]):::actor
    C([API client<br/>mobile / Postman]):::actor

    subgraph AS[Agri Shop platform]
      W[Web app<br/>Flask + Jinja]
      API[REST API<br/>/api and /api/ai]
      AI[AI engine<br/>forecasts, supply, leaf check,<br/>advice, recommendations]
      DB[(MySQL 8<br/>25 tables)]
    end

    F & B & A -->|browser, HTTPS| W
    C -->|JSON + JWT| API
    W --> AI
    API --> AI
    W & API & AI --> DB

    AGM[[Agmarknet / data.gov.in<br/>mandi prices and arrivals]]:::ext
    OM[[Open-Meteo<br/>live 7-day weather]]:::ext
    NASA[[NASA POWER<br/>past weather, training]]:::ext
    PV[[PlantVillage<br/>leaf photos, training]]:::ext
    GEO[[GeoNames + DataMeet<br/>place coordinates]]:::ext

    AGM -->|CSV upload or API import| W
    OM -->|weather forecast| W
    NASA -.->|training data| AI
    PV -.->|training data| AI
    GEO -.->|bundled place list| W

    classDef actor fill:#DCFCE7,stroke:#14532D,color:#14532D
    classDef ext fill:#FEF3C7,stroke:#B45309,color:#78350F
```

## A3. Layered architecture

```mermaid
flowchart TB
    subgraph L1[1. Presentation layer: browser]
      direction LR
      T1[Jinja HTML pages<br/>Bootstrap 5 + custom CSS<br/>Tailwind on the About page]
      T2[app.js<br/>Chart.js charts, Leaflet maps,<br/>count-up and scroll animations]
      T3[Socket.IO client<br/>live notifications and bids]
    end
    subgraph L2[2. Web layer: Flask blueprints]
      direction LR
      R1[public]:::r
      R2[auth]:::r
      R3[farmer]:::r
      R4[customer]:::r
      R5[admin]:::r
      R6[auction]:::r
      R7[api]:::r
      R8[ai_api]:::r
    end
    subgraph L3[3. Service layer: business logic]
      direction LR
      S1[market_service<br/>market_import<br/>sample_prices]
      S2[ai_service]
      S3[logistics_service<br/>geo_service]
      S4[payment_service]
      S5[weather_service]
      S6[notification_service]
    end
    subgraph L4[4. AI engine]
      direction LR
      M1[Price forecast<br/>XGBoost + seasonal]
      M2[Market supply<br/>Random Forest]
      M3[Leaf health<br/>MobileNetV2 CNN]
      M4[Selling advisor<br/>rules engine]
      M5[Recommender<br/>cosine similarity]
    end
    subgraph L5[5. Data layer]
      direction LR
      D1[(MySQL 8<br/>SQLAlchemy ORM)]
      D2[/Trained model files<br/>model.pkl, crop_model.keras/]
      D3[/Images<br/>static/images, uploads/]
    end
    L1 <--> L2 --> L3 --> L4
    L3 --> L5
    L4 --> D2
    classDef r fill:#ECFDF5,stroke:#16A34A
```

**Why layers:**
- Routes only read the request and pick a page.
- Business rules live in services.
- The ML code does not know about Flask, so it can be trained and tested on its own.

## A4. Technology stack

| Layer | Technology |
|---|---|
| Front end | HTML5, Jinja2, Bootstrap 5, Bootstrap Icons, custom CSS (Inter font), Tailwind CSS (About page), Chart.js, Leaflet + OpenStreetMap, Socket.IO client |
| Back end | Python 3.11+, Flask 3, Flask-SQLAlchemy, Flask-JWT-Extended, Flask-SocketIO, Flask-CORS, Werkzeug password hashing |
| Database | MySQL 8 (InnoDB, utf8mb4). SQLite works for tests and quick demos |
| Machine learning | pandas, NumPy, scikit-learn (Random Forest), XGBoost, TensorFlow/Keras (MobileNetV2), Pillow |
| Data sources | Agmarknet (data.gov.in), NASA POWER, Open-Meteo, PlantVillage, GeoNames, DataMeet |
| Tooling | pytest, Playwright (UI checks), `run_windows.bat` / `run_mac_linux.sh` one-click start |

## A5. Deployment view

```mermaid
flowchart LR
    U[Browser<br/>laptop or phone] -->|http://localhost:5000| SRV
    subgraph PC[Computer: Windows / macOS / Linux]
      BAT[run_windows.bat<br/>or run_mac_linux.sh] -->|1. venv + pip install<br/>2. check MySQL<br/>3. start| SRV
      SRV[Flask-SocketIO server<br/>backend/app.py<br/>port 5000]
      SRV -->|SQLAlchemy + PyMySQL| MY[(MySQL 8<br/>port 3306<br/>database agri_shop)]
      SRV --> FILES[/trained model files<br/>datasets/ CSV data<br/>static/ images and uploads/]
      ENV[.env<br/>DB password, secret keys,<br/>admin login, DEMO_MODE] -.-> SRV
    end
    SRV -.->|optional, internet| OM[[Open-Meteo API]]
    SRV -.->|optional, admin import| DG[[data.gov.in API]]
```

**What happens at start-up (`app.py`):**
1. Load `.env`.
2. Connect to MySQL and create any missing tables.
3. Load the Agmarknet and NASA CSVs into `market_prices` and `weather_data` (first run only).
4. Create the admin account.
5. When `DEMO_MODE` is on: add the sample farmers and buyers, then fill sample prices for the recent weeks and for crops without mandi data.
6. Load the ML models.
7. Print the AGRI SHOP banner and listen on port 5000.

## A6. Main flows (overview)

```mermaid
flowchart TB
    subgraph FJ[1. Farmer journey]
      direction LR
      f1[Register] --> f2[Admin approves] --> f3[Add produce] --> f4{AI report:<br/>forecast + supply +<br/>weather + advice}
    end
    subgraph SELL[2. Selling options]
      direction LR
      f5[SELL NOW:<br/>listed on marketplace]
      f6[CONSIDER AUCTION:<br/>buyers bid live,<br/>highest bid wins]
      f7[WAIT n weeks:<br/>keep and re-check]
    end
    subgraph BJ[3. Buyer journey]
      direction LR
      b1[Browse, near me,<br/>recommended] --> b2[Cart] --> b3[Checkout:<br/>fee by distance + weight] --> b4[Pay]
    end
    subgraph FUL[4. Fulfilment]
      direction LR
      o1[Farmer accepts] --> o2[Delivery created:<br/>farm, hub, buyer] --> o3[Picked up, in transit,<br/>out for delivery] --> o4[Delivered,<br/>farmer paid]
    end
    f4 --> f5 & f6 & f7
    f5 --> b1
    f6 -->|winner| b4
    b4 --> o1
```

## A7. Non-functional design

| Concern | How it is handled |
|---|---|
| **Security** | Passwords stored as salted hashes; role checks on every page (`role_required`) and API (`api_auth`); JWT for API clients; state changes only through POST; uploads limited to PNG/JPG/WEBP and 5 MB; secrets only in `.env`; payment signatures checked with HMAC-SHA256 |
| **Data integrity** | Foreign keys with ON DELETE rules, CHECK constraints (amounts at least 0, valid statuses), unique emails, indexes on lookup columns; stock checked again at checkout |
| **Performance** | Indexed queries on crop, state and date; models loaded once and kept in memory; the sample-price check is cached for 60 s |
| **Reliability** | If the weather API is down, the app shows the last recorded weather with a warning; if a model file is missing, the page explains it instead of crashing; sample data is replaced automatically when real prices are imported |
| **Honesty of AI** | Every forecast shows a likely range and how often it was within 10% in testing; the advice lists its reasons |
| **Usability** | Plain language for farmers, large touch targets, works on phones, Indian number format (₹1,23,456) |
| **Testability** | 12 end-to-end pytest tests run on both SQLite and MySQL |

---

# Part B: Low-Level Design (LLD)

## B1. Code structure

```
Agri-shop/
├── backend/
│   ├── app.py              app factory, start-up, data loading, banner
│   ├── config.py           settings from .env
│   ├── extensions.py       db, jwt, cors, socketio objects
│   ├── seed.py             demo users, products, categories
│   ├── models/             SQLAlchemy models (25 tables)
│   │   ├── user.py         User, Farmer, Customer, Admin
│   │   ├── product.py      Category, Product, ProductView, CartItem, Review
│   │   ├── order.py        Order, OrderItem, Payment
│   │   ├── auction.py      Auction, AuctionBid
│   │   ├── delivery.py     Delivery, DeliveryTracking
│   │   ├── prediction.py   MarketPrice, WeatherData, PricePrediction, DemandPrediction,
│   │   │                   AIRecommendation, CropAnalysis, ModelMetadata
│   │   └── notification.py Notification, Setting
│   ├── routes/             blueprints: public, auth, farmer, customer, admin, auction, api, ai_api
│   ├── services/           market, market_import, sample_prices, ai, logistics, geo,
│   │                       payment, weather, notification
│   ├── utils/              auth (session + JWT), helpers, banner
│   ├── templates/          Jinja pages per role + partials/macros.html
│   └── static/             css, js, images, vendor libraries
├── ai_engine/
│   ├── crops.py            crop lists (PRICE_CROPS, PERISHABLE, FLOWERS, ...)
│   ├── price_prediction/   preprocess, train, predict (XGBoost), seasonal
│   ├── demand_prediction/  preprocess, train, predict (Random Forest)
│   ├── crop_detection/     preprocess, train, predict (MobileNetV2)
│   ├── decision_engine/    selling_advisor (rules)
│   ├── recommendation/     recommend (content-based)
│   └── train_all.py        retrains every model
├── models/                 leaf model (crop_model.keras) + labels; price and demand models are model.pkl inside ai_engine/
├── datasets/               Agmarknet prices, NASA weather, places
├── database/               schema.sql, seed.sql, export_sql.py, check_connection.py
├── tests/                  pytest end-to-end tests
└── tailwind/               Tailwind build for the About page
```

## B2. Module dependencies

```mermaid
flowchart LR
    subgraph routes
      farmer & customer & admin & public & auction & api & ai_api & auth
    end
    subgraph services
      ai_service & market_service & market_import & sample_prices & logistics_service & geo_service & payment_service & weather_service & notification_service
    end
    subgraph ai_engine
      price[price_prediction<br/>predict + seasonal] & demand[demand_prediction] & leaf[crop_detection] & advisor[decision_engine<br/>selling_advisor] & rec[recommendation]
    end
    farmer --> ai_service & market_service & weather_service & logistics_service
    customer --> payment_service & logistics_service & geo_service & rec
    admin --> market_import & ai_service
    public --> market_service & geo_service
    auction --> notification_service
    api --> payment_service & logistics_service & weather_service
    ai_api --> ai_service & market_service
    auth --> notification_service
    ai_service --> price & demand & leaf & advisor & market_service & weather_service
    market_import --> sample_prices
    logistics_service --> geo_service & notification_service
    services --> M[(models / MySQL)]
```

## B3. Database design (ER diagram)

```mermaid
erDiagram
    USERS ||--o| FARMERS : "is a"
    USERS ||--o| CUSTOMERS : "is a"
    USERS ||--o| ADMINS : "is a"
    USERS ||--o{ NOTIFICATIONS : receives
    FARMERS ||--o{ PRODUCTS : lists
    CATEGORIES ||--o{ PRODUCTS : groups
    PRODUCTS ||--o{ REVIEWS : has
    PRODUCTS ||--o{ PRODUCT_VIEWS : "viewed in"
    CUSTOMERS ||--o{ CART_ITEMS : has
    PRODUCTS ||--o{ CART_ITEMS : "added as"
    CUSTOMERS ||--o{ ORDERS : places
    FARMERS ||--o{ ORDERS : fulfils
    ORDERS ||--|{ ORDER_ITEMS : contains
    PRODUCTS ||--o{ ORDER_ITEMS : "sold as"
    ORDERS ||--o{ PAYMENTS : "paid by"
    ORDERS ||--o| DELIVERIES : "shipped by"
    DELIVERIES ||--o{ DELIVERY_TRACKING : logs
    FARMERS ||--o{ AUCTIONS : runs
    AUCTIONS ||--o{ AUCTION_BIDS : receives
    CUSTOMERS ||--o{ AUCTION_BIDS : places
    FARMERS ||--o{ AI_RECOMMENDATIONS : gets
    PRODUCTS ||--o{ PRICE_PREDICTIONS : for
    PRODUCTS ||--o{ DEMAND_PREDICTIONS : for
    FARMERS ||--o{ CROP_ANALYSIS : uploads

    USERS { int user_id PK
      string email UK
      string password_hash
      string role "farmer|customer|admin"
      string status "active|pending|suspended" }
    FARMERS { int farmer_id PK
      int user_id FK
      string farm_name
      string village
      string district
      string state
      float latitude
      float longitude }
    CUSTOMERS { int customer_id PK
      int user_id FK
      string customer_type
      string address
      string state
      float latitude
      float longitude }
    PRODUCTS { int product_id PK
      int farmer_id FK
      int category_id FK
      string crop
      float quantity "kg"
      string quality "A|B|C|Organic"
      float expected_price "per kg"
      string status }
    ORDERS { int order_id PK
      string order_number UK
      int customer_id FK
      int farmer_id FK
      string status
      float subtotal
      float delivery_charge
      float total
      string payment_status }
    ORDER_ITEMS { int order_item_id PK
      int order_id FK
      int product_id FK
      float quantity
      float price_per_kg
      float line_total }
    PAYMENTS { int payment_id PK
      int order_id FK
      float amount
      string status "PENDING|SUCCESS|FAILED"
      string transaction_ref }
    DELIVERIES { int delivery_id PK
      int order_id FK
      string status
      string hub_name
      float distance_km
      datetime eta }
    AUCTIONS { int auction_id PK
      int farmer_id FK
      string crop_name
      float starting_price
      float current_price
      datetime end_time
      string status "SCHEDULED|LIVE|CLOSED"
      int winner_customer_id FK }
    AUCTION_BIDS { int bid_id PK
      int auction_id FK
      int customer_id FK
      float amount }
    MARKET_PRICES { int market_price_id PK
      string crop
      string market
      string location "state"
      float price "per quintal"
      float arrivals_tonnes
      date date
      string source "agmarknet|admin-upload|sample" }
    WEATHER_DATA { int weather_id PK
      string location
      date date
      float temperature
      float rainfall_mm }
    PRICE_PREDICTIONS { int prediction_id PK
      string crop
      float current_price
      float predicted_7_days
      float predicted_15_days
      float predicted_30_days
      float confidence
      string model_version }
    AI_RECOMMENDATIONS { int recommendation_id PK
      int farmer_id FK
      string recommendation
      string demand_level
      string weather_risk
      text reasons }
```

**Tables not drawn above:**
- `categories`, `reviews`, `product_views`, `cart_items`, `delivery_tracking`, `notifications`.
- `demand_predictions`, `crop_analysis`, `model_metadata`, `settings` (delivery fee rules and other admin settings).

The full SQL is in `database/schema.sql`.

## B4. Authentication and authorisation

```mermaid
sequenceDiagram
    autonumber
    actor U as User
    participant A as auth blueprint
    participant DB as MySQL
    participant R as Protected route
    U->>A: POST /login (email, password)
    A->>DB: find user by email
    A->>A: check_password_hash()
    alt wrong password or suspended
      A-->>U: error message
    else farmer still pending
      A-->>U: redirect /pending (waits for admin approval)
    else OK
      A->>A: session[user_id, role] = ...
      A-->>U: redirect to role dashboard
    end
    U->>R: GET /farmer/...
    R->>R: @role_required("farmer")<br/>wrong role → 403
    R-->>U: page
    Note over U,R: API clients get a JWT instead:<br/>Authorization: Bearer <token><br/>@api_auth accepts the JWT or the browser session
```

## B5. Flow: "Should I sell now?" (farmer AI advice)

This is the core AI flow. It is used by the farmer's AI report, the "Should I sell now?" page and `POST /api/ai/selling-advice`.

```mermaid
sequenceDiagram
    autonumber
    actor F as Farmer
    participant R as farmer route
    participant S as ai_service
    participant MS as market_service
    participant P as Price model
    participant D as Supply model
    participant W as weather_service
    participant ADV as selling_advisor
    participant DB as MySQL

    F->>R: crop, state, my price, quantity, harvest date
    R->>S: selling_advice(...)
    S->>MS: weekly_history(crop, state)
    MS->>DB: SELECT market_prices (weekly averages)
    MS-->>S: dates, prices, arrivals
    alt crop in PRICE_CROPS (39 crops)
      S->>P: predict_price() XGBoost<br/>features: returns, moving averages, season,<br/>volatility, arrivals, past weather
    else coconut, coffee, flowers, greens
      S->>P: predict_seasonal()<br/>seasonal median change + momentum
    end
    P-->>S: +1, +2, +4 weeks: price, change %, likely range, accuracy
    S->>D: predict_demand() Random Forest
    D-->>S: next week arrivals LOW / MEDIUM / HIGH
    S->>W: get_weather(farm location)
    W-->>S: 3-day rain risk LOW / MEDIUM / HIGH / UNKNOWN
    S->>ADV: advise(price, forecast, supply, rain, crop health, quantity)
    ADV-->>S: SELL NOW / WAIT n WEEKS / CONSIDER AUCTION + reasons
    S->>DB: INSERT price_predictions, demand_predictions, ai_recommendations
    S-->>R: result
    R-->>F: advice card, reasons, forecast chart with range
```

### B5.1 Which price model runs

```mermaid
flowchart TD
    A[Request: crop + state] --> B{Any price history<br/>for this crop and state?}
    B -- no --> X[Explain: no mandi data for this crop]
    B -- yes --> C{Crop in PRICE_CROPS<br/>and not in NO_MANDI_PRICES?}
    C -- yes --> D[XGBoost v2.0<br/>23 features, 1 model for all crops<br/>predicts log change for 1, 2, 4 weeks]
    C -- no --> E[Seasonal trend v1<br/>0.6 × same-week seasonal change<br/>+ 0.3 × recent momentum, ±25% cap]
    D --> F[Shrink change by tested factor per crop and horizon<br/>add likely range from test errors]
    E --> F2[Likely range from a 1-year backtest]
    F --> G[Forecast: price, change %, low, high,<br/>within-10% rate]
    F2 --> G
```

**XGBoost features (23):**
- **Crop and place:** crop code, state code, perishable flag, horizon.
- **Season:** week-of-year as sin and cos, month.
- **Recent price movement:** returns over 1, 2, 4 and 8 weeks.
- **Price against its averages:** price vs 4, 12, 26 and 52-week moving averages; year-on-year change.
- **Market noise:** 12-week volatility, data density.
- **Arrivals:** arrivals vs the 52-week normal, 4-week arrivals change.
- **Weather:** 4-week temperature, rain and humidity.

**Training and testing:**
- Train on data up to 2021, validate on 2022, test on 2023 onwards. The model never sees the test years.
- The "within 10%" accuracy shown to farmers comes from the test years.

### B5.2 Selling advisor (rules engine)

```mermaid
flowchart TD
    S([score = 0]) --> P{Best net gain within allowed wait<br/>= price change − storage loss × weeks}
    P -- "≥ 4%" --> P1[score += gain / 4%, max 3<br/>reason: price expected to rise]
    P -- "next week ≤ −3%" --> P2[score −= 2<br/>reason: price expected to fall]
    P -- else --> P3[reason: price stable]
    P1 & P2 & P3 --> Q{Market supply next week}
    Q -- HIGH --> Q1[score −= 1]
    Q -- LOW --> Q2[score += 1]
    Q -- MEDIUM / none --> R
    Q1 & Q2 --> R{Rain in next 3 days}
    R -- HIGH --> R1[score −= 2 perishable, −= 1 others]
    R -- MEDIUM and perishable --> R2[score −= 0.5]
    R -- LOW / UNKNOWN --> H
    R1 & R2 --> H{Crop unhealthy or<br/>long since harvest?}
    H -- yes --> H1[score down: sell soon]
    H -- no --> Dc
    H1 --> Dc{Decide}
    Dc -- "score ≥ 1.5 and gain > 0" --> WAIT[WAIT n WEEKS]
    Dc -- "score ≤ −1" --> SELL[SELL NOW]
    Dc -- otherwise --> AUC[CONSIDER AUCTION]
    SELL --> BIG{quantity ≥ 1000 kg<br/>and healthy?}
    BIG -- yes --> AUC2[suggest auction for a better price]
```

**Storage loss per week and the longest allowed wait (examples):**

| Crop | Storage loss per week | Longest wait |
|---|---|---|
| Tomato | 6% | 1 week |
| Onion | 1.5% | 4 weeks |
| Rice, wheat, arecanut | 0.3% | 4 weeks |
| Flowers, leafy greens | 60% | 0 weeks (always sell now) |

## B6. Flow: buyer checkout, payment and delivery

```mermaid
sequenceDiagram
    autonumber
    actor B as Buyer
    participant C as customer route
    participant L as logistics_service
    participant G as geo_service
    participant Pay as payment_service
    participant N as notification_service
    participant DB as MySQL
    actor F as Farmer

    B->>C: GET /customer/cart
    C->>L: shipment_points + route(farm, buyer)
    L->>G: coordinates of village / district
    L-->>C: road km, hub, fee per farmer
    B->>C: POST /customer/checkout (address, method)
    C->>DB: re-check stock for every item
    C->>DB: INSERT one order per farmer + order_items<br/>reduce product quantity, clear cart
    C->>Pay: create_payments(orders) → PENDING + HMAC signature
    C-->>B: redirect /customer/pay/<ref> (test gateway)
    B->>C: Pay / Simulate failure
    C->>Pay: verify_payment(signature) → mark SUCCESS or FAILED
    C->>N: notify farmer "New order"
    N-->>F: bell + Socket.IO toast
    F->>C: Accept order (PLACED → CONFIRMED)
    C->>L: create_delivery(order)<br/>farm → hub → buyer, ETA, driver
    loop each status step
      F->>L: advance(order)
      L->>DB: deliveries.status + delivery_tracking row
      L->>N: notify buyer
    end
    B->>C: GET /customer/orders/<id> → map + timeline
```

### B6.1 Delivery fee and route algorithm

```
road_km = straight-line km(farm, buyer) × 1.3
if road_km ≤ 60:              route = direct
else:                         hub   = hub minimizing km(farm, hub) + km(hub, buyer)
                              use hub only if it adds ≤ 25% to the trip
fee = 0                       if subtotal ≥ ₹1000 and road_km ≤ 30
fee = ₹49 + ₹0.02 × kg × km   otherwise   (admin can change all four numbers in Settings)
```

## B7. State machines

```mermaid
stateDiagram-v2
    direction LR
    state "Order" as O {
      [*] --> PLACED
      PLACED --> CONFIRMED: farmer accepts
      PLACED --> REJECTED: farmer rejects
      PLACED --> CANCELLED: buyer cancels (stock returned)
      CONFIRMED --> PACKED
      PACKED --> PICKED_UP
      PICKED_UP --> IN_TRANSIT
      IN_TRANSIT --> DELIVERED
      DELIVERED --> [*]
    }
```

```mermaid
stateDiagram-v2
    direction LR
    state "Auction" as A {
      [*] --> SCHEDULED: start time in future
      [*] --> LIVE: start now
      SCHEDULED --> LIVE: start_time reached
      LIVE --> LIVE: bid ≥ current + min increment
      LIVE --> CLOSED: end_time reached<br/>highest bidder = winner
      CLOSED --> [*]
    }
```

```mermaid
stateDiagram-v2
    direction LR
    state "Delivery" as D {
      [*] --> PickupScheduled
      PickupScheduled --> PickedUp
      PickedUp --> InTransit
      InTransit --> OutForDelivery
      OutForDelivery --> Delivered
      Delivered --> [*]
    }
    state "Payment" as P {
      [*] --> PENDING
      PENDING --> SUCCESS: signature valid
      PENDING --> FAILED
    }
```

## B8. Flow: live auction

```mermaid
sequenceDiagram
    autonumber
    actor F as Farmer
    actor B1 as Buyer 1
    actor B2 as Buyer 2
    participant AU as auction routes
    participant IO as Socket.IO room auction_<id>
    participant DB as MySQL
    F->>AU: create auction (crop, kg, start price, increment, end time)
    AU->>DB: INSERT auctions (LIVE or SCHEDULED)
    B1->>IO: join room
    B2->>IO: join room
    B1->>AU: POST bid ₹2,600/q
    AU->>AU: check LIVE, not expired, ≥ current + increment
    AU->>DB: INSERT auction_bids, update current_price
    AU->>IO: emit new_bid
    IO-->>B2: price updates instantly
    Note over AU,DB: close_expired() runs whenever auction pages load:<br/>SCHEDULED → LIVE, LIVE → CLOSED + winner
    AU->>IO: emit auction_closed
    AU-->>F: notification: auction closed, winner
```

## B9. Market data pipeline

```mermaid
flowchart LR
    A1[Agmarknet CSV<br/>datasets/] -->|first start| N
    A2[Admin uploads CSV<br/>/admin/market-data] --> N
    A3[data.gov.in API<br/>fetch_datagovin] --> N
    N[market_import.normalise<br/>map columns, clean mandi names,<br/>₹/quintal, state] --> I[import_daily<br/>weekly average per mandi]
    I --> CL[sample_prices.clear<br/>remove sample rows]
    I --> DB[(market_prices)]
    SP[sample_prices.fill / fill_missing<br/>DEMO_MODE only, source=sample] --> DB
    DB --> MS[market_service<br/>weekly_history, overview,<br/>near_markets, chart_data]
    MS --> UI[Charts, price tables,<br/>forecasts, advice]
```

## B10. ML training pipeline

```mermaid
flowchart LR
    subgraph Data
      d1[Agmarknet prices<br/>and arrivals 2001–2026]
      d2[NASA POWER weather]
      d3[PlantVillage leaf photos]
    end
    d1 & d2 --> p1[price_prediction/preprocess<br/>weekly series, 23 features] --> t1[train.py<br/>XGBoost, time split<br/>2022 valid, 2023+ test] --> m1[/ai_engine/price_prediction/model.pkl/]
    d1 & d2 --> p2[demand_prediction/preprocess<br/>arrivals vs 52-week normal] --> t2[train.py<br/>Random Forest classifier + regressor] --> m2[/ai_engine/demand_prediction/model.pkl/]
    d3 --> p3[crop_detection/preprocess<br/>224×224, augment] --> t3[train.py<br/>MobileNetV2 transfer learning] --> m3[/models/crop_model.keras<br/>+ crop_labels.json/]
    t1 & t2 & t3 --> meta[/ai_engine/model_metadata.json<br/>+ model_metadata table:<br/>version, date, accuracy/]
    meta --> admin[Admin: Model Accuracy page]
```

Retrain everything with `python ai_engine/train_all.py`.

## B11. Leaf health check

```mermaid
flowchart LR
    U[Farmer uploads leaf photo] --> V[check type and size,<br/>save to static/uploads]
    V --> P[resize 224×224, normalise]
    P --> M[MobileNetV2 + softmax head]
    M --> L[top class → crop + condition<br/>e.g. Tomato, Early blight, 92%]
    L --> R{confidence low?}
    R -- yes --> Q[Unclear photo: take a clearer one]
    R -- no --> S[Save crop_analysis row<br/>feeds the selling advice]
```

## B12. Recommendations (buyer)

1. **Product vector:** category one-hot + crop one-hot (weight 2) + location one-hot (0.7) + quality score + normalized price.
2. **Buyer profile:** weighted average of products bought (×3) and viewed (×1).
3. **Ranking:** cosine similarity between the profile and every active product.
4. **Label:** each result shows why it was picked: "Buy again" or "Similar to items you bought".
5. **New buyer (cold start):** best quality and lowest price first, labelled "Popular fresh produce".

## B13. REST API (summary)

| Method | Path | Who | Purpose |
|---|---|---|---|
| GET | `/api/products`, `/api/products/<id>` | anyone | list or view produce |
| POST, PUT, DELETE | `/api/products[/<id>]` | farmer | add, edit or remove produce |
| GET, POST | `/api/orders` | buyer / farmer | list or place orders |
| PUT | `/api/orders/<id>` | farmer | accept or advance an order |
| POST | `/api/payments` | buyer | pay for an order (test gateway) |
| GET | `/api/deliveries`, `/api/deliveries/<id>/tracking` | buyer / farmer | delivery status and timeline |
| GET | `/api/weather` | logged in | weather and rain risk |
| GET | `/api/notifications` | logged in | notifications |
| GET | `/api/admin/dashboard` | admin | platform numbers |
| POST | `/api/ai/price-predict` | farmer | price forecast |
| POST | `/api/ai/demand-predict` | farmer | market supply outlook |
| POST | `/api/ai/selling-advice` | farmer | sell now / wait / auction |
| POST | `/api/ai/crop-analyze` | farmer | leaf health check |
| GET | `/api/ai/recommendations` | buyer | recommended products |
| GET | `/api/ai/market-series` | logged in | weekly prices for charts |

All API routes accept `Authorization: Bearer <JWT>` or the browser session, and return JSON with clear error messages (400 / 401 / 403 / 404 / 422).

## B14. Real-time notifications

```mermaid
flowchart LR
    E[Event: new order, payment,<br/>delivery step, outbid, approval] --> NS[notification_service.notify]
    NS --> DB[(notifications table)]
    NS --> IO[Socket.IO emit to room user_<id>]
    IO --> T[Toast in the browser + bell counter]
    DB --> P[Messages page / GET /api/notifications]
```
