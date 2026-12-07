"""
Automated tests: pages, security, REST APIs, the real AI models and the full demo flow.
Run from the project root:   python -m pytest tests -v
Uses a temporary SQLite database (loaded with the real market data), so your MySQL data is never touched.

To run the same tests on MySQL, use a separate database whose name ends in _test (it is emptied first):
    TEST_DATABASE_URL="mysql+pymysql://root:PASSWORD@localhost:3306/agri_shop_test" python -m pytest tests -v
"""
import io
import os
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_mysql = os.getenv("TEST_DATABASE_URL")
if _mysql:
    import pymysql
    from sqlalchemy.engine import make_url
    _u = make_url(_mysql)
    assert _u.database and _u.database.endswith("_test"), "TEST_DATABASE_URL must name a database ending in _test"
    _c = pymysql.connect(host=_u.host or "localhost", port=_u.port or 3306, user=_u.username,
                         password=_u.password or "")
    with _c.cursor() as _cur:
        _cur.execute(f"DROP DATABASE IF EXISTS `{_u.database}`")
    _c.close()
    os.environ["DATABASE_URL"] = _mysql
else:
    _db = os.path.join(tempfile.gettempdir(), "agri_shop_test.db")
    if os.path.exists(_db):
        os.remove(_db)
    os.environ["DATABASE_URL"] = "sqlite:///" + _db
os.environ["WEATHER_API_ENABLED"] = "false"
os.environ["DEMO_MODE"] = "true"
sys.path.insert(0, os.path.join(ROOT, "backend"))
sys.path.insert(0, ROOT)

import pytest  # noqa: E402
from PIL import Image  # noqa: E402

from app import app  # noqa: E402
from extensions import db  # noqa: E402
from models import Product, Order  # noqa: E402


@pytest.fixture()
def client():
    app.config["TESTING"] = True
    return app.test_client()


def login(c, email, pw):
    return c.post("/login", data={"email": email, "password": pw}, follow_redirects=True)


SAMPLES = os.path.join(ROOT, "backend", "static", "images", "samples")


def sample_leaf(name="tomato_early_blight"):
    with open(os.path.join(SAMPLES, f"{name}.jpg"), "rb") as fh:
        return io.BytesIO(fh.read())


def tomato_image():
    img = Image.new("RGB", (300, 300), "white")
    for x in range(60, 240):
        for y in range(60, 240):
            if (x - 150) ** 2 + (y - 150) ** 2 < 85 ** 2:
                img.putpixel((x, y), (215, 30, 25))
    buf = io.BytesIO()
    img.save(buf, "JPEG")
    buf.seek(0)
    return buf


PUBLIC = ["/", "/about", "/marketplace", "/marketplace?category=Vegetables&sort=price_asc", "/login", "/register",
          "/product/1"]
FARMER = ["/farmer/dashboard", "/farmer/produce", "/farmer/produce/add", "/farmer/orders", "/farmer/market-prices",
          "/farmer/ai-insights", "/farmer/ai/price", "/farmer/ai/demand", "/farmer/crop-analysis",
          "/farmer/ai-insights?crop=Onion&state=Maharashtra&quantity=20&unit=quintal&days=1&condition=Healthy",
          "/farmer/ai/price?crop=Tomato&state=Karnataka&my_price=2000", "/farmer/ai/demand?crop=Onion&state=Maharashtra",
          "/farmer/market-prices?crop=Potato&state=Karnataka",
          "/farmer/ai/recommendations", "/farmer/auctions", "/farmer/deliveries", "/farmer/earnings",
          "/farmer/profile", "/notifications", "/auctions/1", "/farmer/produce/1/ai-report", "/farmer/produce/1/edit"]
CUSTOMER = ["/customer/dashboard", "/marketplace", "/product/1", "/customer/recommendations", "/customer/cart",
            "/customer/orders", "/customer/profile", "/auctions", "/auctions/1", "/notifications"]
ADMIN = ["/admin/dashboard", "/admin/users", "/admin/users?role=farmer", "/admin/users?role=customer", "/admin/products",
         "/admin/categories", "/admin/orders", "/admin/payments", "/admin/auctions", "/admin/deliveries",
         "/admin/market-data", "/admin/ai-analytics", "/admin/reports", "/admin/settings", "/admin/reports/orders.csv",
         "/admin/reports/predictions.csv"]


def test_public_pages(client):
    for url in PUBLIC:
        assert client.get(url).status_code == 200, url
    assert client.get("/nope").status_code == 404


def test_role_pages(client):
    for email, pw, urls in [("farmer1@agrishop.com", "farmer123", FARMER), ("customer@agrishop.com", "customer123", CUSTOMER),
                            ("admin@agrishop.com", "admin123", ADMIN)]:
        login(client, email, pw)
        for url in urls:
            r = client.get(url)
            assert r.status_code == 200, (email, url, r.status_code)
        client.get("/logout")


def test_security(client):
    assert client.get("/farmer/dashboard").status_code == 302          # not logged in
    login(client, "customer@agrishop.com", "customer123")
    assert client.get("/admin/dashboard").status_code == 403           # wrong role
    assert client.post("/api/ai/price-predict", json={}).status_code == 403
    r = login(client, "customer@agrishop.com", "wrong")
    assert b"Invalid login" in r.data or r.status_code == 200


def test_api_jwt(client):
    r = client.post("/api/auth/login", json={"email": "farmer1@agrishop.com", "password": "farmer123"})
    tok = r.get_json()["access_token"]
    h = {"Authorization": f"Bearer {tok}"}
    r = client.post("/api/ai/price-predict", headers=h,
                    json={"crop": "Tomato", "location": "Karnataka", "current_price": 2400})
    d = r.get_json()
    assert r.status_code == 200, d
    assert {"predicted_7_days", "predicted_15_days", "predicted_30_days", "confidence", "horizons", "market_price"} <= set(d)
    assert [x["weeks"] for x in d["horizons"]] == [1, 2, 4]
    for x in d["horizons"]:
        assert x["low"] <= x["price"] <= x["high"] and 0 < x["within_10pct"] < 1
    assert d["predicted_7_days"] == d["horizons"][0]["price"]
    # forecasts are refused (with a clear message) when the stored prices are too old
    from services import sample_prices
    with client.application.app_context():
        assert sample_prices.has_sample()          # DEMO_MODE fills recent weeks with labelled sample prices
        sample_prices.clear()
    r = client.post("/api/ai/price-predict", headers=h, json={"crop": "Wheat", "location": "Telangana"})
    assert r.status_code == 422 and "last" in r.get_json()["error"].lower()
    with client.application.app_context():
        assert sample_prices.fill() > 0
    assert client.post("/api/ai/price-predict", headers=h, json={"crop": "Tomato", "location": "Mars"}).status_code == 400
    assert client.post("/api/ai/price-predict", headers=h,
                       json={"crop": "Tomato", "location": "Karnataka", "current_price": -5}).status_code == 400
    r = client.post("/api/ai/demand-predict", headers=h, json={"crop": "Tomato", "location": "Karnataka"})
    dd = r.get_json()
    assert r.status_code == 200 and dd["demand_level"] in ("LOW", "MEDIUM", "HIGH"), dd
    assert abs(sum(dd["probabilities"].values()) - 1) < 0.02 and dd["expected_quantity"] > 0
    r = client.post("/api/ai/demand-predict", headers=h, json={"crop": "Rice", "location": "Karnataka"})
    assert r.status_code == 422
    r = client.post("/api/ai/selling-advice", headers=h, json={"crop": "Onion", "location": "Maharashtra",
                                                              "current_price": 2500, "quantity": 2000})
    adv = r.get_json()
    assert r.status_code == 200, adv
    assert adv["advice"]["recommendation"] in ("SELL NOW", "WAIT", "CONSIDER AUCTION") and adv["advice"]["reasons"]
    r = client.post("/api/ai/crop-analyze", headers=h, data={"image": (sample_leaf(), "leaf.jpg"), "crop": "Tomato"},
                    content_type="multipart/form-data")
    res = r.get_json()
    assert r.status_code == 200 and res["crop"] == "Tomato" and res["condition"] == "Early Blight", res
    r = client.post("/api/ai/crop-analyze", headers=h, data={"image": (sample_leaf("potato_late_blight"), "p.jpg")},
                    content_type="multipart/form-data")
    assert r.get_json()["condition"] == "Late Blight"
    r = client.post("/api/ai/crop-analyze", headers=h, data={"image": (tomato_image(), "t.jpg"), "crop": "Tomato"},
                    content_type="multipart/form-data")
    assert r.status_code == 200 and r.get_json()["condition"]
    r = client.post("/api/ai/crop-analyze", headers=h, data={"image": (io.BytesIO(b"notanimage"), "x.jpg")},
                    content_type="multipart/form-data")
    assert r.status_code == 400
    r = client.get("/api/ai/market-series?crop=Onion&location=Maharashtra&weeks=10", headers=h)
    assert r.status_code == 200 and len(r.get_json()["prices"]) == 10
    assert client.get("/api/products").status_code == 200
    assert client.get("/api/weather?location=Karnataka").status_code == 200
    assert client.get("/api/orders", headers=h).status_code == 200


def test_forecasts_come_from_the_data():
    """The models use the stored mandi prices: different crops give different answers, and changing the
    price history changes the forecast (nothing is hard-coded)."""
    from ai_engine.price_prediction.predict import predict_price
    with app.app_context():
        from services import market_service
        hist = [(d, p, a) for d, p, a, _ in market_service.weekly_history("Onion", "Maharashtra")]
        last = hist[-1][0]
        a = predict_price("Onion", "Maharashtra", hist, today=last)
        b = predict_price("Onion", "Maharashtra", [(d, p * (1.4 if i > len(hist) - 5 else 1), ar)
                                                   for i, (d, p, ar) in enumerate(hist)], today=last)
        t = predict_price("Tomato", "Karnataka",
                          [(d, p, ar) for d, p, ar, _ in market_service.weekly_history("Tomato", "Karnataka")],
                          today=last)
    assert a["market_price"] != t["market_price"]
    assert a["horizons"][0]["change_pct"] != b["horizons"][0]["change_pct"]
    with pytest.raises(ValueError):
        predict_price("Onion", "Maharashtra", hist, today=last + __import__("datetime").timedelta(weeks=20))


def test_selling_advisor_rules():
    from ai_engine.decision_engine.selling_advisor import advise
    up = [{"weeks": 1, "change_pct": 3.0, "price": 2060, "low": 1800, "high": 2300},
          {"weeks": 2, "change_pct": 9.0, "price": 2180, "low": 1900, "high": 2500},
          {"weeks": 4, "change_pct": 16.0, "price": 2320, "low": 1900, "high": 2800}]
    onion = advise("Onion", 2000, 2000, up, weather_risk="LOW")
    assert onion["recommendation"] == "WAIT" and onion["wait_weeks"] in (2, 4)
    # tomatoes spoil: never wait more than one week
    tomato = advise("Tomato", 2000, 2000, up, weather_risk="LOW")
    assert tomato["wait_weeks"] <= 1
    down = [{"weeks": h, "change_pct": -6.0 * h, "price": 1800, "low": 1500, "high": 2000} for h in (1, 2, 4)]
    assert advise("Onion", 2000, 2000, down)["recommendation"] == "SELL NOW"
    sick = advise("Onion", 2000, 2000, up, crop_condition="Diseased")
    assert sick["recommendation"] != "WAIT"


def test_market_data_upload(client):
    login(client, "admin@agrishop.com", "admin123")
    csv = ("State,District,Market,Commodity,Variety,Grade,Arrival_Date,Min_Price,Max_Price,Modal_Price\n"
           "Karnataka,Kolar,Kolar,Tomato,Local,FAQ,01/12/2026,1200,2000,1600\n"
           "Karnataka,Kolar,Kolar,Tomato,Local,FAQ,02/12/2026,1300,2100,1700\n"
           "Karnataka,Bangalore,Binny Mill (F&V),Tomato,Hybrid,FAQ,02/12/2026,1400,2200,1800\n"
           "Karnataka,Kolar,KOLAR  APMC,Tomato,Local,FAQ,04/12/2026,1300,2100,1700\n"  # same mandi, other spelling
           "Karnataka,Kolar,Kolar,Tomato,Local,FAQ,03/12/2026,13,20,16\n"          # price per kg by mistake
           "Karnataka,Kolar,Kolar,Cotton,Local,FAQ,03/12/2026,6000,7000,6500\n")   # crop not in the app
    r = client.post("/admin/market-data", data={"action": "upload", "file": (io.BytesIO(csv.encode()), "prices.csv")},
                    content_type="multipart/form-data", follow_redirects=True)
    assert r.status_code == 200 and b"Imported" in r.data, r.data[-2000:]
    from datetime import date
    from models import MarketPrice, STATE_MARKET
    with app.app_context():
        row = MarketPrice.query.filter_by(crop="Tomato", market="Kolar", location="Karnataka",
                                          date=date(2026, 11, 30)).first()
        assert row and row.price == 1700                      # weekly median of 1600, 1700 and 1700
        from sqlalchemy import func
        spellings = {m for (m,) in db.session.query(MarketPrice.market).filter(
            MarketPrice.location == "Karnataka", func.lower(MarketPrice.market).in_(["kolar", "kolar apmc"]))}
        assert spellings == {"Kolar"}, spellings              # 'KOLAR  APMC' was saved as the same mandi
        avg = MarketPrice.query.filter_by(crop="Tomato", market=STATE_MARKET, location="Karnataka",
                                          date=date(2026, 11, 30)).first()
        assert avg and avg.n_markets >= 2
    r = client.post("/admin/market-data", data={"action": "upload", "file": (io.BytesIO(b"a,b\n1,2\n"), "x.csv")},
                    content_type="multipart/form-data", follow_redirects=True)
    assert b"Missing" in r.data


def test_admin_password_change(client):
    login(client, "admin@agrishop.com", "admin123")
    form = {"action": "password", "current_password": "wrong", "new_password": "NewPass-2026",
            "confirm_password": "NewPass-2026"}
    assert b"not correct" in client.post("/admin/settings", data=form, follow_redirects=True).data
    form["current_password"] = "admin123"
    assert b"has been changed" in client.post("/admin/settings", data=form, follow_redirects=True).data
    client.get("/logout")
    assert b"Admin" in login(client, "admin@agrishop.com", "NewPass-2026").data
    form = {"action": "password", "current_password": "NewPass-2026", "new_password": "admin123",
            "confirm_password": "admin123"}
    assert b"has been changed" in client.post("/admin/settings", data=form, follow_redirects=True).data


def test_full_demo_flow(client):
    # 1-12: farmer adds tomato with image -> AI report -> list
    login(client, "farmer1@agrishop.com", "farmer123")
    r = client.post("/farmer/produce/add", data={
        "crop": "Tomato", "name": "Demo Tomato", "quantity": "500", "unit": "kg", "quality": "A",
        "harvest_date": "", "location": "Kolar, Karnataka", "state": "Karnataka", "expected_price": "2400",
        "description": "demo", "image": (tomato_image(), "tomato.jpg")}, content_type="multipart/form-data",
        follow_redirects=True)
    assert r.status_code == 200 and b"Our advice" in r.data
    with app.app_context():
        p = Product.query.filter_by(name="Demo Tomato").first()
        pid = p.product_id
        assert p.status == "DRAFT"
    client.post(f"/farmer/produce/{pid}/status", data={"status": "ACTIVE"})
    client.get("/logout")
    # 13-16: customer buys it
    login(client, "customer@agrishop.com", "customer123")
    client.post("/customer/cart/add", data={"product_id": pid, "quantity": "10"})
    r = client.post("/customer/checkout", data={"name": "Priya Sharma", "phone": "9886543210", "address": "12 Street",
                                                "village": "Jayanagar", "district": "Bengaluru", "state": "Karnataka",
                                                "pincode": "560011", "payment_method": "UPI"})
    assert r.status_code == 302 and "/customer/pay/" in r.location
    page = client.get(r.location).get_data(as_text=True)
    import re
    sigs = dict(re.findall(r'name="(sig_\d+)" value="([0-9a-f]+)"', page))
    r = client.post(r.location, data=dict(sigs, result="success"), follow_redirects=True)
    assert b"Payment successful" in r.data
    with app.app_context():
        o = Order.query.join(Order.items).filter_by(product_id=pid).first()
        oid = o.order_id
        assert o.payment_status == "PAID"
    client.get("/logout")
    # 17-19: farmer accepts, delivery moves
    login(client, "farmer1@agrishop.com", "farmer123")
    client.post(f"/farmer/orders/{oid}/accept")
    for _ in range(5):
        client.post(f"/farmer/orders/{oid}/next")
    client.get("/logout")
    # 20: customer tracks delivery
    login(client, "customer@agrishop.com", "customer123")
    r = client.get(f"/customer/orders/{oid}")
    assert r.status_code == 200 and b"Live delivery tracking" in r.data
    with app.app_context():
        assert db.session.get(Order, oid).status == "DELIVERED"


def test_auction_bid(client):
    login(client, "retailer@agrishop.com", "customer123")
    r = client.post("/api/auctions/1/bid", json={"amount": 99999})
    assert r.status_code == 200, r.get_json()
    r = client.post("/api/auctions/1/bid", json={"amount": 10})
    assert r.status_code == 400


def test_south_indian_crops(client):
    """Arecanut, coconut etc.: listed and bought, explained where there are no mandi prices."""
    import pandas as pd
    from ai_engine.crops import keep_variety
    from utils.helpers import base_crop

    r = client.get("/marketplace?category=Plantation+Crops")
    assert b"Arecanut" in r.data and b"Coconut" in r.data
    login(client, "farmer5@agrishop.com", "farmer123")
    r = client.get("/farmer/market-prices?crop=Coconut&state=Karnataka")
    assert b"No mandi prices for Coconut" in r.data
    r = client.get("/farmer/ai/price?crop=Coconut&state=Karnataka")
    assert b"Copra" in r.data                          # the reason, not a made-up forecast
    # only main arecanut grades are kept; other crops are untouched
    crops = pd.Series(["Arecanut", "Arecanut", "Arecanut", "Tomato"])
    varieties = pd.Series(["Rashi", "Sippegotu", None, None])
    assert keep_variety(crops, varieties).tolist() == [True, False, False, True]
    assert base_crop("Toor dal") == "Tur (Red Gram)" and base_crop("Turmeric powder") == "Turmeric"
    assert base_crop("Bell Pepper") == "Capsicum" and base_crop("Sweet Potato") == "Sweet Potato"
    assert base_crop("Bhindi") == "Lady Finger" and base_crop("Green Chilli") == "Green Chilli"


def test_vegetables_flowers_places_and_delivery(client):
    from services import geo_service, logistics_service
    # flowers and leafy greens: sold, prices explained
    r = client.get("/marketplace?category=Flowers")
    assert b"Marigold" in r.data and b"Jasmine" in r.data
    login(client, "farmer6@agrishop.com", "farmer123")
    r = client.get("/farmer/market-prices?crop=Marigold&state=Karnataka")
    assert b"No mandi prices for Marigold" in r.data
    r = client.get("/farmer/market-prices?crop=Beans&state=Karnataka&sort=near")
    assert r.status_code == 200 and b"km" in r.data            # nearest mandis with distances
    # places: spelling variants and namesakes
    assert geo_service.locate("Tamil Nadu", "Thiruvellore") and geo_service.locate("Maharashtra", "Ahmednagar")
    puttur = geo_service.place("Karnataka", "Puttur", "Dakshina Kannada")
    assert abs(puttur[0] - 12.76) < 0.1 and abs(puttur[1] - 75.2) < 0.1
    # delivery: free nearby above the threshold, paid by weight x distance otherwise, direct when close
    with app.app_context():
        assert logistics_service.delivery_fee(1500, 50, 20) == 0
        assert logistics_service.delivery_fee(1500, 100, 100) == 49 + 0.02 * 100 * 100
        assert logistics_service.delivery_fee(200, 10, None) == 49
        hub, d = logistics_service.route((12.97, 77.59), (13.00, 77.65))
        assert hub is None and d < 20
        hub, d = logistics_service.route(puttur, (12.97, 77.59))
        assert d > 250
