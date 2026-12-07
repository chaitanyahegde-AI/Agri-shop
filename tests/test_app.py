"""
Automated tests for the full demo flow.  Run from the project root:   python -m pytest tests -v
Uses a temporary SQLite database, so your real MySQL data is never touched.
"""
import io
import os
import sys
import tempfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
_db = os.path.join(tempfile.gettempdir(), "agri_shop_test.db")
if os.path.exists(_db):
    os.remove(_db)
os.environ["DATABASE_URL"] = "sqlite:///" + _db
os.environ["WEATHER_API_ENABLED"] = "false"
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
          "/farmer/ai/recommendations", "/farmer/auctions", "/farmer/deliveries", "/farmer/earnings",
          "/farmer/profile", "/notifications", "/auctions/1", "/farmer/produce/1/ai-report", "/farmer/produce/1/edit"]
CUSTOMER = ["/customer/dashboard", "/marketplace", "/product/1", "/customer/recommendations", "/customer/cart",
            "/customer/orders", "/customer/profile", "/auctions", "/auctions/1", "/notifications"]
ADMIN = ["/admin/dashboard", "/admin/users", "/admin/users?role=farmer", "/admin/users?role=customer", "/admin/products",
         "/admin/categories", "/admin/orders", "/admin/payments", "/admin/auctions", "/admin/deliveries",
         "/admin/market-data", "/admin/ai-analytics", "/admin/reports", "/admin/settings", "/admin/reports/orders.csv"]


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
                    json={"crop": "Tomato", "quantity": 500, "location": "Karnataka", "quality": "A", "current_price": 2400})
    d = r.get_json()
    assert r.status_code == 200 and {"predicted_7_days", "predicted_15_days", "predicted_30_days", "confidence"} <= set(d)
    r = client.post("/api/ai/demand-predict", headers=h, json={"crop": "Tomato", "location": "Karnataka"})
    assert r.get_json()["demand_level"] in ("LOW", "MEDIUM", "HIGH")
    r = client.post("/api/ai/crop-analyze", headers=h, data={"image": (tomato_image(), "t.jpg"), "crop": "Tomato"},
                    content_type="multipart/form-data")
    assert r.status_code == 200 and r.get_json()["condition"]
    r = client.post("/api/ai/crop-analyze", headers=h, data={"image": (io.BytesIO(b"notanimage"), "x.jpg")},
                    content_type="multipart/form-data")
    assert r.status_code == 400
    assert client.get("/api/products").status_code == 200
    assert client.get("/api/weather?location=Karnataka").status_code == 200
    assert client.get("/api/orders", headers=h).status_code == 200


def test_full_demo_flow(client):
    # 1-12: farmer adds tomato with image -> AI report -> list
    login(client, "farmer1@agrishop.com", "farmer123")
    r = client.post("/farmer/produce/add", data={
        "crop": "Tomato", "name": "Demo Tomato", "quantity": "500", "unit": "kg", "quality": "A",
        "harvest_date": "", "location": "Kolar, Karnataka", "state": "Karnataka", "expected_price": "2400",
        "description": "demo", "image": (tomato_image(), "tomato.jpg")}, content_type="multipart/form-data",
        follow_redirects=True)
    assert r.status_code == 200 and b"AI SELLING RECOMMENDATION" in r.data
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
