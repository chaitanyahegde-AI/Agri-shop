# REST API

Get a token: `POST /api/auth/login` `{"email":"farmer1@agrishop.com","password":"farmer123"}` →
`{"access_token": "..."}` then send header `Authorization: Bearer <token>`.
(When logged in through the browser, the session cookie also works.)

| Method | URL | Role | Notes |
|---|---|---|---|
| POST | /api/auth/register | – | `{name,email,password,role:"farmer"\|"customer",phone,district,state}` |
| POST | /api/auth/login | – | returns JWT |
| GET | /api/products | – | filters: `q, category, location, quality, max_price (₹/kg), fresh, sort, page` |
| GET | /api/products/{id} | – | |
| POST | /api/products | farmer | `{crop,name,quantity,expected_price,quality,state,harvest_date}` |
| PUT | /api/products/{id} | farmer/admin | |
| DELETE | /api/products/{id} | farmer/admin | |
| GET | /api/orders | any | own orders (admin: all) |
| POST | /api/orders | customer | `{items:[{product_id,quantity}],payment_method,address,district,state,pincode}` |
| PUT | /api/orders/{id} | farmer/admin | `{action:"accept"\|"reject"\|"next"}` |
| POST | /api/payments | customer | test mode: `{order_id, simulate:"success"\|"failure"}` |
| GET / POST | /api/auctions | any / farmer | create: `{crop_name,quantity_kg,starting_price,end_time}` |
| POST | /api/auctions/{id}/bid | customer | `{amount}` (₹/quintal) |
| POST | /api/ai/price-predict | farmer/admin | see below |
| POST | /api/ai/demand-predict | farmer/admin | `{crop,location}` |
| POST | /api/ai/selling-advice | farmer/admin | `{crop,location,current_price,quantity}` |
| POST | /api/ai/crop-analyze | farmer/admin | multipart: `image` (+ `crop`) |
| GET | /api/ai/recommendations | customer | |
| GET | /api/weather?location=Karnataka | – | |
| GET | /api/deliveries · /api/deliveries/{id}/tracking | any | own deliveries |
| GET | /api/notifications | any | |
| GET | /api/admin/dashboard | admin | |

### Example: price prediction
```
POST /api/ai/price-predict
{"crop":"Tomato","quantity":500,"location":"Karnataka","quality":"A","current_price":2400}
→ {"current_price":2400,"predicted_7_days":2420,"predicted_15_days":2480,"predicted_30_days":2530,
   "confidence":0.86,"model_version":"XGBoost v1.0","market_price_today":2664}
```
### Example: demand prediction
```
→ {"demand_level":"MEDIUM","expected_quantity":1110,"confidence":0.64,"probabilities":{...}}
```
### Example: crop analysis
```
→ {"crop":"Tomato","condition":"Healthy","confidence":0.934,"status":"Good Quality",
   "recommendation":"...","disclaimer":"AI-assisted crop analysis. Not a replacement for an agricultural expert."}
```
Errors are JSON: `{"error": "Insufficient quantity for Red Onion"}` with status 400/401/403/404/422.
