"""
Loads data into the database.

  * Reference data  : categories, settings and the admin account (always).
  * Market data     : REAL weekly Agmarknet mandi prices + NASA POWER weather from datasets/ (always).
  * Sample accounts : sample farmers, customers, listings and orders so you can try every feature
                      (only when DEMO_MODE=true in .env). Clearly sample data - delete it before real use.

Runs automatically the first time the app starts with an empty database.
Manual commands (from the project folder):
    python backend/seed.py --reset              delete EVERYTHING and load fresh data
    python backend/seed.py --load-market-data   (re)load market prices + weather from datasets/
"""
import os
import sys
import random
from datetime import datetime, timedelta, date

BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR = os.path.abspath(os.path.join(BACKEND_DIR, ".."))
for p in (BACKEND_DIR, ROOT_DIR):
    if p not in sys.path:
        sys.path.insert(0, p)

import pandas as pd  # noqa: E402

from extensions import db  # noqa: E402
from utils.helpers import crop_image  # noqa: E402
from models import (User, Farmer, Customer, Admin, Category, Product, Order, OrderItem, Payment, Review,  # noqa: E402
                    Auction, AuctionBid, Delivery, DeliveryTracking, MarketPrice, WeatherData, Notification,
                    Setting, ProductView)

random.seed(7)
NOW = datetime.now().replace(microsecond=0)

CATEGORIES = [("Vegetables", "Tomato, onion, beans, brinjal, gourds, leafy greens and more", "basket"), ("Fruits", "Seasonal fruits", "apple"),
              ("Grains", "Rice, wheat, maize and millets", "flower2"), ("Pulses", "Dal and legumes", "circle"),
              ("Spices", "Chilli, turmeric, pepper, ginger and more", "fire"),
              ("Organic Produce", "Certified / natural farming", "tree"),
              ("Plantation Crops", "Arecanut, coconut, copra and coffee", "tree-fill"),
              ("Oilseeds", "Groundnut and other oilseeds", "droplet"),
              ("Commercial Crops", "Cotton and jaggery", "building"),
              ("Flowers", "Marigold, jasmine, rose, chrysanthemum and more", "flower1")]
SETTINGS = [("platform_name", "Agri Shop", "Name shown across the app"),
            ("delivery_charge", "49", "Base delivery charge per farmer shipment (Rs)"),
            ("free_delivery_above", "1000", "Free delivery when a shipment is above this amount (Rs)..."),
            ("free_delivery_km", "30", "...and the farm is at most this many road km away"),
            ("delivery_rate_per_kg_km", "0.02", "Delivery rate per kg per km (Rs); 0.02 = Rs 2 per 100 kg per km"),
            ("commission_percent", "2", "Platform commission on each sale (%)"),
            ("support_phone", "1800-123-4567", "Farmer helpline number")]

FARMERS = [
    ("Ramesh Gowda", "farmer1@agrishop.com", "9845012345", "Gowda Organic Farms", "Malur", "Kolar", "Karnataka",
     "563130", 12.5, "Tomato, Onion, Chilli", 13.0037, 77.9383, "active"),
    ("Lakshmi Devi", "farmer2@agrishop.com", "9900123456", "Cauvery Fields", "Srirangapatna", "Mandya", "Karnataka",
     "571438", 8.0, "Rice, Banana, Turmeric, Mango", 12.4141, 76.7046, "active"),
    ("Suresh Patil", "farmer3@agrishop.com", "9822098765", "Patil Agro", "Pimpalgaon", "Nashik", "Maharashtra",
     "422209", 20.0, "Onion, Wheat, Maize, Potato", 20.1667, 73.9833, "active"),
    ("Manjunath Reddy", "farmer4@agrishop.com", "9740011223", "Reddy Farms", "Gauribidanur", "Chikkaballapur",
     "Karnataka", "561208", 5.0, "Potato, Tomato", 13.6114, 77.5156, "pending"),
    ("Prakash Bhat", "farmer5@agrishop.com", "9449011556", "Netravati Gardens", "Puttur", "Dakshina Kannada",
     "Karnataka", "574201", 6.5, "Arecanut, Coconut, Black Pepper", 12.7600, 75.2000, "active"),
    ("Kavitha Naik", "farmer6@agrishop.com", "9480022778", "Kavitha Flower Farm", "Doddaballapur", "Bengaluru Rural",
     "Karnataka", "561203", 3.0, "Marigold, Chrysanthemum, Jasmine, Beans, Carrot", 13.2957, 77.5364, "active"),
]
CUSTOMERS = [
    ("Priya Sharma", "customer@agrishop.com", "9886543210", "individual", None, "12, 4th Cross, Jayanagar 4th Block",
     "Jayanagar", "Bengaluru", "Karnataka", "560011", 12.9250, 77.5938),
    ("FreshMart Retail", "retailer@agrishop.com", "9741234567", "retailer", "FreshMart Supermarket",
     "Sayyaji Rao Road", "Devaraja Mohalla", "Mysuru", "Karnataka", "570001", 12.3086, 76.6522),
    ("Karnataka Agro Wholesale", "wholesaler@agrishop.com", "9632587410", "wholesaler", "KA Agro Wholesale Traders",
     "APMC Yard, Yeshwanthpur", "Yeshwanthpur", "Bengaluru", "Karnataka", "560022", 13.0280, 77.5400),
]
# farmer index, name, crop, category, kg, quality, asking price/quintal, days since harvest, description
PRODUCTS = [
    (0, "Fresh Tomato (Hybrid)", "Tomato", "Vegetables", 800, "A", 1800, 1,
     "Firm, deep-red hybrid tomatoes harvested at the right ripeness. Hand-sorted and crate-packed."),
    (0, "Red Onion", "Onion", "Vegetables", 1200, "A", 3900, 5, "Medium-size red onions, well cured for long shelf life."),
    (0, "Byadgi Chilli (Dry)", "Chilli", "Spices", 250, "A", 22000, 20, "Sun-dried Byadgi chillies - deep colour, mild heat."),
    (1, "Sona Masoori Rice", "Rice", "Grains", 2000, "A", 3600, 25, "Aged Sona Masoori raw rice from the Cauvery belt."),
    (1, "Yelakki Banana", "Banana", "Fruits", 450, "A", 4200, 2, "Small, sweet Yelakki bananas. Naturally ripened."),
    (1, "Organic Turmeric", "Turmeric", "Organic Produce", 400, "Organic", 18000, 30,
     "Naturally farmed turmeric with high curcumin. No chemical fertilisers."),
    (0, "Potato (Kufri Jyoti)", "Potato", "Vegetables", 600, "A", 2300, 6, "Clean, medium-size potatoes from Kolar."),
    (2, "Nashik Red Onion", "Onion", "Vegetables", 3000, "A", 3000, 6, "Famous Nashik red onions - bulk lots available."),
    (2, "Sharbati Wheat", "Wheat", "Grains", 1500, "A", 3400, 40, "Golden Sharbati wheat, cleaned and graded."),
    (2, "Yellow Maize", "Maize", "Grains", 2500, "B", 2300, 30, "Feed / food grade yellow maize, moisture below 14%."),
    (2, "Potato (Jyoti)", "Potato", "Vegetables", 1000, "A", 1500, 8, "Clean, medium-size Jyoti potatoes."),
    (0, "Country Tomato", "Tomato", "Vegetables", 300, "B", 1650, 2, "Local country variety - tangy, ideal for cooking."),
    (4, "Arecanut (Rashi, dry)", "Arecanut", "Plantation Crops", 500, "A", 48000, 60,
     "Well-dried Rashi arecanut from Puttur, sorted and packed in 50 kg bags."),
    (4, "Coconut (dehusked)", "Coconut", "Plantation Crops", 1000, "A", 4800, 4,
     "Mature, dehusked coconuts from our garden - good kernel, fresh water."),
    (4, "Black Pepper", "Black Pepper", "Spices", 150, "A", 68000, 45, "Sun-dried Malnad black pepper, bold berries."),
    (1, "Ragi (Finger Millet)", "Ragi", "Grains", 1500, "A", 4200, 35, "Clean, sun-dried ragi from Mandya. Stone-free."),
    (1, "Mandya Jaggery", "Jaggery", "Commercial Crops", 600, "A", 4800, 10,
     "Chemical-free sugarcane jaggery blocks made in our own alemane."),
    (0, "Brinjal (Purple, round)", "Brinjal", "Vegetables", 300, "A", 2400, 1, "Glossy purple brinjal, picked this morning."),
    (0, "Green Chilli", "Green Chilli", "Vegetables", 200, "A", 3800, 1, "Fresh, medium-hot green chillies."),
    (1, "Drumstick", "Drumstick", "Vegetables", 150, "A", 5000, 2, "Long, tender drumsticks from our own trees."),
    (5, "Marigold (orange)", "Marigold", "Flowers", 300, "A", 6000, 0, "Fresh orange marigold, loose, for garlands and pooja."),
    (5, "Chrysanthemum (Sevanthige, yellow)", "Chrysanthemum", "Flowers", 200, "A", 9000, 0,
     "Fresh yellow sevanthige, picked at dawn."),
    (5, "Jasmine (Mallige) buds", "Jasmine", "Flowers", 40, "A", 45000, 0, "Fragrant jasmine buds, picked early morning."),
    (5, "French Beans", "Beans", "Vegetables", 400, "A", 4200, 1, "Tender, stringless french beans."),
    (5, "Carrot (Ooty type)", "Carrot", "Vegetables", 500, "A", 3600, 2, "Washed, bright orange carrots."),
    (5, "Coriander Leaves (Kothambari)", "Coriander Leaves", "Vegetables", 80, "A", 4000, 0, "Fresh green coriander bunches."),
]
REVIEWS = ["Very fresh, exactly as described.", "Good quality and fair price. Will buy again.",
           "Delivered on time, well packed.", "Great taste, much better than the local market.",
           "Quality was good, a few pieces were slightly soft.", "Excellent produce directly from the farm!"]


def _user(name, email, phone, role, pw, status="active", created=None):
    u = User(name=name, email=email, phone=phone, role=role, status=status, created_at=created or NOW - timedelta(days=200))
    u.set_password(pw)
    db.session.add(u)
    db.session.flush()
    return u


APP_STATES = ["Karnataka", "Maharashtra", "Tamil Nadu", "Telangana", "Andhra Pradesh"]
MANDI_ROWS_SINCE = "2025-01-01"      # individual mandi rows (for "compare mandis"); state averages: all years
WEATHER_SINCE = "2024-01-01"


def _bulk(model, rows, chunk=2000):
    for i in range(0, len(rows), chunk):
        db.session.bulk_insert_mappings(model, rows[i:i + chunk])
        db.session.commit()


def _none(v):
    return None if pd.isna(v) else v


def load_market_data(replace=False):
    """Loads REAL weekly Agmarknet prices and NASA POWER weather (datasets/) into the database."""
    from models import STATE_MARKET
    if replace:
        MarketPrice.query.filter(MarketPrice.source != "admin-entry").delete(synchronize_session=False)
        WeatherData.query.delete(synchronize_session=False)
        db.session.commit()
    ds = os.path.join(ROOT_DIR, "datasets")
    st = pd.read_csv(os.path.join(ds, "market_prices.csv"))
    st = st[st["location"].isin(APP_STATES)]
    rows = [{"crop": r.crop, "market": STATE_MARKET, "district": None, "location": r.location,
             "price": float(r.price), "arrivals_tonnes": _none(r.arrivals_tonnes), "n_markets": int(r.n_markets),
             "date": pd.Timestamp(r.date).date(), "source": "Agmarknet"} for r in st.itertuples()]
    md = pd.read_csv(os.path.join(ds, "mandi_prices_weekly.csv.gz"))
    md = md[(md["week_start"] >= MANDI_ROWS_SINCE) & md["state"].isin(APP_STATES)]
    md = md.drop_duplicates(["crop", "market", "state", "week_start"])
    rows += [{"crop": r.crop, "market": str(r.market)[:80], "district": _none(r.district), "location": r.state,
              "price": float(r.price), "arrivals_tonnes": _none(r.arrivals_tonnes), "n_markets": None,
              "date": pd.Timestamp(r.week_start).date(), "source": "Agmarknet"} for r in md.itertuples()]
    _bulk(MarketPrice, rows)
    w = pd.read_csv(os.path.join(ds, "weather.csv.gz"))
    w = w[w["location"].isin(APP_STATES) & (w["date"] >= WEATHER_SINCE)]
    _bulk(WeatherData, [{"location": r.location, "date": pd.Timestamp(r.date).date(),
                         "temperature": float(r.temperature), "humidity": float(r.humidity),
                         "rainfall_mm": float(r.rainfall_mm),
                         "weather_condition": "Rainy" if r.rainfall_mm >= 2.5 else "Dry",
                         "source": "NASA POWER"} for r in w.itertuples()])
    print(f"Market data loaded: {len(rows):,} price rows, {len(w):,} weather days.")


def _make_order(cust, farmer, lines, created, status, method="UPI", tracking=True):
    from services.logistics_service import route, delivery_fee
    sub = sum(p.price_per_kg * q for p, q in lines)
    pick = (farmer.latitude, farmer.longitude)
    drop = (cust.latitude, cust.longitude)
    hub, dist = route(pick, drop)
    dc = delivery_fee(sub, sum(q for _, q in lines), dist)
    num = f"AGS{created.strftime('%y%m%d')}{random.randint(0x100000, 0xFFFFFF):06X}"
    o = Order(order_number=num, checkout_ref="CHK" + num[3:], customer_id=cust.customer_id,
              farmer_id=farmer.farmer_id, status=status, subtotal=round(sub, 2), delivery_charge=dc,
              total=round(sub + dc, 2), payment_method=method,
              payment_status="PAID" if (method != "COD" or status == "DELIVERED") else "PENDING",
              ship_name=cust.user.name, ship_phone=cust.user.phone, ship_address=cust.address,
              ship_village=cust.village, ship_district=cust.district, ship_state=cust.state,
              ship_pincode=cust.pincode, created_at=created, updated_at=created)
    db.session.add(o)
    db.session.flush()
    for p, q in lines:
        db.session.add(OrderItem(order_id=o.order_id, product_id=p.product_id, product_name=p.name, quantity=q,
                                 price_per_kg=p.price_per_kg, line_total=round(q * p.price_per_kg, 2)))
    db.session.add(Payment(order_id=o.order_id, method=method, amount=o.total,
                           status="SUCCESS" if o.payment_status == "PAID" else "PENDING",
                           transaction_ref=f"TXN{random.randint(10**11, 10**12 - 1)}",
                           gateway="COD" if method == "COD" else "TEST-GATEWAY", created_at=created))
    if status in ("PLACED", "REJECTED", "CANCELLED") or not tracking:
        return o
    flow = ["Pickup Scheduled", "Packed", "Picked Up", "In Transit", "Out for Delivery", "Delivered"]
    upto = {"CONFIRMED": 1, "PACKED": 2, "PICKED_UP": 3, "IN_TRANSIT": 5, "DELIVERED": 6}[status]
    d_status = {"CONFIRMED": "Pickup Scheduled", "PACKED": "Pickup Scheduled", "PICKED_UP": "Picked Up",
                "IN_TRANSIT": "Out for Delivery" if upto == 5 else "In Transit", "DELIVERED": "Delivered"}[status]
    d = Delivery(order_id=o.order_id, status=d_status,
                 pickup_location=f"{farmer.village} {farmer.district}, {farmer.state}", pickup_lat=pick[0],
                 pickup_lng=pick[1], hub_name=hub[0] if hub else None, hub_lat=hub[1] if hub else None,
                 hub_lng=hub[2] if hub else None,
                 drop_location=f"{cust.village} {cust.district}, {cust.state}", drop_lat=drop[0], drop_lng=drop[1],
                 vehicle="Tata Ace KA-01-AB-4521", driver_name=random.choice(["Manjunath K", "Ravi Kumar", "Prakash S"]),
                 driver_phone="9845077" + str(random.randint(100, 999)),
                 distance_km=dist,
                 eta=created + timedelta(hours=20), created_at=created, updated_at=created + timedelta(hours=upto * 3))
    db.session.add(d)
    db.session.flush()
    locs = {"Pickup Scheduled": d.pickup_location, "Packed": d.pickup_location, "Picked Up": d.pickup_location,
            "In Transit": hub[0] if hub else "On the way", "Out for Delivery": d.drop_location,
            "Delivered": d.drop_location}
    for i, s in enumerate(flow[:upto]):
        db.session.add(DeliveryTracking(delivery_id=d.delivery_id, status=s, location=locs[s],
                                        note=f"{s} - {locs[s]}", created_at=created + timedelta(hours=1 + i * 3)))
    return o


def ensure_reference_data():
    """Categories, settings and the admin account - created only if missing (safe to run every start)."""
    for name, desc, icon in CATEGORIES:
        if not Category.query.filter_by(name=name).first():
            db.session.add(Category(name=name, description=desc, icon=icon))
    for k, v, d in SETTINGS:
        if not db.session.get(Setting, k):
            db.session.add(Setting(setting_key=k, setting_value=v, description=d))
    if not User.query.filter_by(role="admin").first():
        email = os.getenv("ADMIN_EMAIL", "admin@agrishop.com").strip().lower()
        pw = os.getenv("ADMIN_PASSWORD", "admin123")
        admin = _user("Platform Admin", email, "9000000001", "admin", pw)
        db.session.add(Admin(user_id=admin.user_id, designation="Super Admin"))
    _fix_default_locations()
    db.session.commit()


def _fix_default_locations():
    """Older versions saved Bengaluru's coordinates for any district they did not know. Locate those farms and
    buyers again from their village / district (only rows still holding exactly that default point)."""
    from services.geo_service import place
    for p in Farmer.query.filter_by(latitude=12.9716, longitude=77.5946).all() + \
            Customer.query.filter_by(latitude=12.9716, longitude=77.5946).all():
        where = f"{p.village or ''} {p.district or ''}".lower()
        if "bengaluru" in where or "bangalore" in where:
            continue
        p.latitude, p.longitude = place(p.state or "", p.village or "", p.district or "") or (None, None)


def seed_demo():
    """Sample farmers, customers, listings, orders and auctions (DEMO_MODE=true only)."""
    cats = {c.name: c for c in Category.query.all()}
    admin = User.query.filter_by(role="admin").first()

    farmers = []
    for (name, email, phone, farm, village, district, state, pin, size, crops, lat, lng, status) in FARMERS:
        u = _user(name, email, phone, "farmer", "farmer123", status,
                  NOW - timedelta(days=2) if status == "pending" else None)
        f = Farmer(user_id=u.user_id, farm_name=farm, village=village, district=district, state=state, pincode=pin,
                   farm_size_acres=size, main_crops=crops, latitude=lat, longitude=lng,
                   bio=f"Farming in {district} for over 15 years. Grows {crops.lower()}.")
        db.session.add(f)
        db.session.flush()
        farmers.append(f)

    customers = []
    for (name, email, phone, ctype, biz, addr, village, district, state, pin, lat, lng) in CUSTOMERS:
        u = _user(name, email, phone, "customer", "customer123")
        c = Customer(user_id=u.user_id, customer_type=ctype, business_name=biz, address=addr, village=village,
                     district=district, state=state, pincode=pin, latitude=lat, longitude=lng)
        db.session.add(c)
        db.session.flush()
        customers.append(c)

    products = []
    for (fi, name, crop, cat, kg, q, price, age, desc) in PRODUCTS:
        f = farmers[fi]
        p = Product(farmer_id=f.farmer_id, category_id=cats[cat].category_id, name=name, crop=crop, description=desc,
                    quantity=kg, unit="kg", quality=q, harvest_date=date.today() - timedelta(days=age),
                    location=f"{f.district}, {f.state}", state=f.state, expected_price=price,
                    image=crop_image(crop), status="ACTIVE",
                    created_at=NOW - timedelta(days=age, hours=random.randint(1, 20)))
        db.session.add(p)
        products.append(p)
    db.session.flush()

    # ---- historical orders (delivered) for the last 6 months ----
    for i in range(26):
        cust = random.choice(customers)
        farmer = random.choice(farmers[:3])
        own = [p for p in products if p.farmer_id == farmer.farmer_id]
        lines = [(p, random.choice([5, 10, 20, 25, 50]) * (4 if cust.customer_type != "individual" else 1))
                 for p in random.sample(own, k=min(len(own), random.randint(1, 2)))]
        created = NOW - timedelta(days=random.randint(8, 175), hours=random.randint(0, 12))
        o = _make_order(cust, farmer, lines, created, "DELIVERED", random.choice(["UPI", "UPI", "CARD", "COD"]))
        if random.random() < 0.6:
            for p, _ in lines:
                if not Review.query.filter_by(product_id=p.product_id, customer_id=cust.customer_id).first():
                    db.session.add(Review(product_id=p.product_id, customer_id=cust.customer_id,
                                          rating=random.choice([4, 5, 5, 4, 3, 5]), comment=random.choice(REVIEWS),
                                          created_at=created + timedelta(days=2)))
                    db.session.flush()

    priya, retailer, wholesaler = customers
    ramesh, lakshmi, suresh = farmers[:3]
    # in-transit order (to show live tracking)
    o1 = _make_order(priya, ramesh, [(products[0], 10), (products[1], 5)], NOW - timedelta(hours=20), "IN_TRANSIT", "UPI")
    # confirmed order
    _make_order(retailer, lakshmi, [(products[4], 40), (products[3], 100)], NOW - timedelta(hours=6), "CONFIRMED", "CARD")
    # new orders waiting for the farmer
    o3 = _make_order(wholesaler, ramesh, [(products[1], 200)], NOW - timedelta(hours=2), "PLACED", "COD")
    _make_order(wholesaler, suresh, [(products[7], 500)], NOW - timedelta(hours=1), "PLACED", "COD")
    # plantation-crop orders for the Puttur farmer
    prakash = farmers[4]
    areca = next(p for p in products if p.crop == "Arecanut")
    coconut = next(p for p in products if p.crop == "Coconut")
    _make_order(wholesaler, prakash, [(areca, 200)], NOW - timedelta(hours=3), "PLACED", "UPI")
    _make_order(retailer, prakash, [(coconut, 150)], NOW - timedelta(days=12), "DELIVERED", "UPI")

    for p in products[:6]:
        db.session.add(ProductView(customer_id=priya.customer_id, product_id=p.product_id, viewed_at=NOW - timedelta(days=1)))

    # ---- auctions ----
    demo = Auction(farmer_id=ramesh.farmer_id, product_id=products[0].product_id, crop_name="Tomato (Grade A)",
                   quantity_kg=500, quality="A", starting_price=2200, min_increment=20, current_price=2580,
                   start_time=NOW - timedelta(hours=3), end_time=NOW + timedelta(hours=2, minutes=14, seconds=38),
                   status="LIVE", is_demo=True, created_at=NOW - timedelta(hours=3))
    db.session.add(demo)
    db.session.flush()
    for k, (cust, amt) in enumerate([(retailer, 2240), (wholesaler, 2300), (retailer, 2380), (wholesaler, 2450),
                                     (retailer, 2510), (wholesaler, 2580)]):
        db.session.add(AuctionBid(auction_id=demo.auction_id, customer_id=cust.customer_id, amount=amt,
                                  created_at=NOW - timedelta(hours=3) + timedelta(minutes=20 * (k + 1))))
    db.session.add(Auction(farmer_id=suresh.farmer_id, product_id=products[7].product_id, crop_name="Nashik Red Onion (Bulk)",
                           quantity_kg=2000, quality="A", starting_price=2000, min_increment=25, current_price=2000,
                           start_time=NOW + timedelta(days=1), end_time=NOW + timedelta(days=2), status="SCHEDULED",
                           created_at=NOW))
    closed = Auction(farmer_id=lakshmi.farmer_id, product_id=products[3].product_id, crop_name="Sona Masoori Rice",
                     quantity_kg=1000, quality="A", starting_price=3200, min_increment=25, current_price=3475,
                     start_time=NOW - timedelta(days=10), end_time=NOW - timedelta(days=9), status="CLOSED",
                     winner_customer_id=wholesaler.customer_id, created_at=NOW - timedelta(days=10))
    db.session.add(closed)
    db.session.flush()
    for amt, cust in [(3250, retailer), (3350, wholesaler), (3400, retailer), (3475, wholesaler)]:
        db.session.add(AuctionBid(auction_id=closed.auction_id, customer_id=cust.customer_id, amount=amt,
                                  created_at=NOW - timedelta(days=9, hours=5)))

    # ---- notifications ----
    for uid, t, title, msg, link in [
        (ramesh.user_id, "new_order", f"New order {o3.order_number}", "Karnataka Agro Wholesale ordered 200 kg Red Onion (COD).", "/farmer/orders"),
        (ramesh.user_id, "bid", "New bid on Tomato (Grade A)", "Rs 2,580/quintal by Buyer #3", f"/auctions/{demo.auction_id}"),
        (ramesh.user_id, "weather", "Weather update", "Light rain possible this week. Keep harvested produce covered.", None),
        (priya.user_id, "delivery", f"Order {o1.order_number}: Out for Delivery", "Your order is arriving today.", f"/customer/orders/{o1.order_id}"),
        (admin.user_id, "approval", "New farmer awaiting approval", "Manjunath Reddy (Chikkaballapur) registered.", "/admin/users?role=farmer"),
    ]:
        db.session.add(Notification(user_id=uid, type=t, title=title, message=msg, link=link, created_at=NOW - timedelta(minutes=30)))
    db.session.commit()

    # ---- run the real AI pipeline for the sample listings so the dashboards show real AI results ----
    from services import ai_service
    for p in (products[0], products[1], products[6], products[7]):
        try:
            ai_service.full_pipeline(p.farmer, p, None)
            db.session.commit()
        except Exception as e:  # noqa: BLE001
            db.session.rollback()
            print(f"AI report for {p.name} skipped: {e}")
    print("Sample accounts loaded.")


def seed_all(demo=True):
    ensure_reference_data()
    if MarketPrice.query.count() == 0:
        load_market_data()
    if demo:
        seed_demo()


if __name__ == "__main__":
    os.environ.setdefault("AGRI_SKIP_AUTO_SEED", "1")
    from app import app
    with app.app_context():
        if "--reset" in sys.argv:
            db.drop_all()
            db.create_all()
            seed_all(demo=app.config["DEMO_MODE"])
        elif "--load-market-data" in sys.argv:
            load_market_data(replace=True)
        else:
            print(__doc__)
