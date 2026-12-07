"""Logistics: delivery creation, route (farmer -> hub -> customer) and status updates."""
import math
import random
from datetime import datetime, timedelta

from extensions import db
from models import Delivery, DeliveryTracking
from services.notification_service import notify

PLACES = {
    "kolar": (13.1367, 78.1292), "mandya": (12.5218, 76.8951), "nashik": (19.9975, 73.7898),
    "bengaluru": (12.9716, 77.5946), "bangalore": (12.9716, 77.5946), "anekal": (12.7105, 77.6970),
    "mysuru": (12.2958, 76.6394), "mysore": (12.2958, 76.6394), "hubballi": (15.3647, 75.1240),
    "pune": (18.5204, 73.8567), "chennai": (13.0827, 80.2707), "hyderabad": (17.3850, 78.4867),
    "tumakuru": (13.3379, 77.1173), "hassan": (13.0072, 76.0962), "belagavi": (15.8497, 74.4977),
    "chikkaballapur": (13.4355, 77.7315), "ramanagara": (12.7159, 77.2810), "madanapalle": (13.5503, 78.5029),
    "davanagere": (14.4644, 75.9218), "shivamogga": (13.9299, 75.5681), "mumbai": (19.0760, 72.8777),
    "karnataka": (12.9716, 77.5946), "maharashtra": (18.5204, 73.8567), "tamil nadu": (13.0827, 80.2707),
    "telangana": (17.3850, 78.4867), "andhra pradesh": (15.9129, 79.7400),
}
HUBS = [("Bengaluru Distribution Center", 12.9592, 77.6974), ("Mysuru Hub", 12.3375, 76.6194),
        ("Hubballi Hub", 15.3500, 75.1400), ("Pune Hub", 18.5300, 73.8700), ("Chennai Hub", 13.0700, 80.2000),
        ("Hyderabad Hub", 17.4000, 78.4800)]
DELIVERY_STATUSES = ["Pickup Scheduled", "Picked Up", "In Transit", "Out for Delivery", "Delivered"]


def coords(*names):
    for n in names:
        if n and n.strip().lower() in PLACES:
            return PLACES[n.strip().lower()]
    return PLACES["bengaluru"]


def km(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, [a[0], a[1], b[0], b[1]])
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def create_delivery(order):
    f = order.farmer
    pick = (f.latitude, f.longitude) if f.latitude else coords(f.district, f.state)
    drop = coords(order.ship_district, order.ship_village, order.ship_state)
    mid = ((pick[0] + drop[0]) / 2, (pick[1] + drop[1]) / 2)
    hub = min(HUBS, key=lambda h: km(mid, (h[1], h[2])))
    dist = km(pick, (hub[1], hub[2])) + km((hub[1], hub[2]), drop)
    d = Delivery(order_id=order.order_id, status="Pickup Scheduled",
                 pickup_location=f"{f.village or ''} {f.district or ''}, {f.state or ''}".strip(),
                 pickup_lat=pick[0], pickup_lng=pick[1], hub_name=hub[0], hub_lat=hub[1], hub_lng=hub[2],
                 drop_location=f"{order.ship_village or ''} {order.ship_district or ''}, {order.ship_state or ''}".strip(),
                 drop_lat=drop[0], drop_lng=drop[1],
                 vehicle=random.choice(["Tata Ace KA-01-AB-4521", "Mahindra Bolero Pickup KA-05-MN-7788",
                                        "Ashok Leyland Dost KA-53-C-1290"]),
                 driver_name=random.choice(["Manjunath K", "Ravi Kumar", "Prakash S", "Imran Pasha"]),
                 driver_phone="98450" + str(random.randint(10000, 99999)),
                 distance_km=round(dist, 1), eta=datetime.now() + timedelta(hours=6 + dist / 40))
    db.session.add(d)
    db.session.flush()
    db.session.add(DeliveryTracking(delivery_id=d.delivery_id, status="Pickup Scheduled",
                                    location=d.pickup_location, note="Pickup scheduled with transport partner"))
    return d


def next_step(order):
    """What the farmer's "next step" button does: (new order status, new delivery status, event label)."""
    d = order.delivery
    if order.status == "CONFIRMED":
        return ("PACKED", "Pickup Scheduled", "Packed")
    if order.status == "PACKED":
        return ("PICKED_UP", "Picked Up", "Picked Up")
    if order.status == "PICKED_UP":
        return ("IN_TRANSIT", "In Transit", "In Transit")
    if order.status == "IN_TRANSIT":
        if d and d.status == "Out for Delivery":
            return ("DELIVERED", "Delivered", "Delivered")
        return ("IN_TRANSIT", "Out for Delivery", "Out for Delivery")
    return None


def advance(order):
    step = next_step(order)
    if not step:
        return False
    o_status, d_status, label = step
    d = order.delivery or create_delivery(order)
    order.status = o_status
    d.status = d_status
    loc = {"Packed": d.pickup_location, "Picked Up": d.pickup_location, "In Transit": d.hub_name,
           "Out for Delivery": d.drop_location, "Delivered": d.drop_location}[label]
    notes = {"Packed": "Produce graded, packed and ready for pickup",
             "Picked Up": "Picked up from the farm by transport partner",
             "In Transit": f"Reached {d.hub_name} and moving towards destination",
             "Out for Delivery": "Out for delivery - arriving today",
             "Delivered": "Delivered to customer"}
    db.session.add(DeliveryTracking(delivery_id=d.delivery_id, status=label, location=loc, note=notes[label]))
    if o_status == "DELIVERED":
        for p in order.payments:
            if p.method == "COD" and p.status == "PENDING":
                p.status = "SUCCESS"
                order.payment_status = "PAID"
    notify(order.customer.user_id, "delivery", f"Order {order.order_number}: {label}",
           f"Delivery update: {notes[label]}.", f"/customer/orders/{order.order_id}")
    return True


def progress(delivery):
    """0..1 position of the truck along the route, for the map."""
    return {"Pickup Scheduled": 0.0, "Picked Up": 0.1, "In Transit": 0.5, "Out for Delivery": 0.85,
            "Delivered": 1.0}.get(delivery.status, 0)
