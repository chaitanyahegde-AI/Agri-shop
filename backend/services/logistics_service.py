"""Logistics: delivery fee, route (farm -> hub -> buyer, or direct) and status updates.

Distances use real place locations (services/geo_service.py): the farm and the buyer are located from their saved
coordinates, or else their village / district. Road distance = straight line x 1.3.
"""
import random
from datetime import datetime, timedelta

from extensions import db
from models import Delivery, DeliveryTracking, Setting
from services.notification_service import notify
from services import geo_service
from services.geo_service import km, road_km

# Agri Shop distribution hubs (state, town); their coordinates come from the places table
HUB_TOWNS = [("Karnataka", "Bengaluru"), ("Karnataka", "Mysuru"), ("Karnataka", "Hubballi"),
             ("Karnataka", "Mangaluru"), ("Karnataka", "Davanagere"), ("Maharashtra", "Pune"),
             ("Maharashtra", "Nashik"), ("Maharashtra", "Nagpur"), ("Tamil Nadu", "Chennai"),
             ("Tamil Nadu", "Coimbatore"), ("Tamil Nadu", "Madurai"), ("Telangana", "Hyderabad"),
             ("Telangana", "Warangal"), ("Andhra Pradesh", "Vijayawada"), ("Andhra Pradesh", "Tirupati"),
             ("Andhra Pradesh", "Kurnool")]
HUBS = [(f"{town} Hub", *geo_service.point_or_capital(state, town)) for state, town in HUB_TOWNS]
DIRECT_KM = 60            # shorter trips go straight from the farm to the buyer
MAX_DETOUR = 1.25         # a hub is used only if it adds at most 25% to the trip
DELIVERY_STATUSES = ["Pickup Scheduled", "Picked Up", "In Transit", "Out for Delivery", "Delivered"]

FEE_DEFAULTS = {"delivery_charge": 49.0,            # base charge per shipment (Rs)
                "delivery_rate_per_kg_km": 0.02,    # Rs per kg per km (= Rs 2 per 100 kg per km)
                "free_delivery_above": 1000.0,      # free delivery for shipments above this amount...
                "free_delivery_km": 30.0}           # ...when the farm is at most this far away (road km)


def _setting(key):
    s = db.session.get(Setting, key)
    try:
        return float(s.setting_value) if s else FEE_DEFAULTS[key]
    except (TypeError, ValueError):
        return FEE_DEFAULTS[key]


def delivery_fee(subtotal, weight_kg, distance_km):
    """Fee for one farmer's shipment: base + rate x weight x distance; free for nearby orders above the threshold.
    distance_km None (place unknown) -> the base charge only."""
    base, rate = _setting("delivery_charge"), _setting("delivery_rate_per_kg_km")
    if distance_km is None:
        return 0.0 if subtotal >= _setting("free_delivery_above") else round(base)
    if subtotal >= _setting("free_delivery_above") and distance_km <= _setting("free_delivery_km"):
        return 0.0
    return float(round(base + rate * max(weight_kg, 0) * distance_km))


def fee_rules():
    """Plain-language fee rules for the cart page."""
    return {k: _setting(k) for k in FEE_DEFAULTS}


def route(pick, drop):
    """-> (hub or None, road km). Direct when close, or when no hub lies on the way."""
    direct = km(pick, drop)
    if direct * geo_service.ROAD_FACTOR <= DIRECT_KM:
        return None, round(direct * geo_service.ROAD_FACTOR, 1)
    hub = min(HUBS, key=lambda h: km(pick, h[1:]) + km(h[1:], drop))
    via = km(pick, hub[1:]) + km(hub[1:], drop)
    if via > direct * MAX_DETOUR:
        return None, round(direct * geo_service.ROAD_FACTOR, 1)
    return hub, round(via * geo_service.ROAD_FACTOR, 1)


def shipment_points(farmer, ship_state, ship_village, ship_district, customer=None):
    """(farm point, drop point) - the drop point is the shipping address, else the buyer's saved location."""
    pick = geo_service.person_point(farmer) or geo_service.point_or_capital(farmer.state, farmer.district)
    drop = geo_service.place(ship_state or "", ship_village or "", ship_district or "")
    if drop is None and customer is not None:
        drop = geo_service.person_point(customer)
    return pick, drop


def create_delivery(order):
    f = order.farmer
    pick, drop = shipment_points(f, order.ship_state, order.ship_village, order.ship_district, order.customer)
    drop = drop or geo_service.point_or_capital(order.ship_state, order.ship_district)
    hub, dist = route(pick, drop)
    d = Delivery(order_id=order.order_id, status="Pickup Scheduled",
                 pickup_location=f"{f.village or ''} {f.district or ''}, {f.state or ''}".strip(),
                 pickup_lat=pick[0], pickup_lng=pick[1],
                 hub_name=hub[0] if hub else None, hub_lat=hub[1] if hub else None, hub_lng=hub[2] if hub else None,
                 drop_location=f"{order.ship_village or ''} {order.ship_district or ''}, {order.ship_state or ''}".strip(),
                 drop_lat=drop[0], drop_lng=drop[1],
                 vehicle=random.choice(["Tata Ace KA-01-AB-4521", "Mahindra Bolero Pickup KA-05-MN-7788",
                                        "Ashok Leyland Dost KA-53-C-1290"]),
                 driver_name=random.choice(["Manjunath K", "Ravi Kumar", "Prakash S", "Imran Pasha"]),
                 driver_phone="98450" + str(random.randint(10000, 99999)),
                 distance_km=dist, eta=datetime.now() + timedelta(hours=4 + dist / 40))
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
    loc = {"Packed": d.pickup_location, "Picked Up": d.pickup_location, "In Transit": d.hub_name or "On the way",
           "Out for Delivery": d.drop_location, "Delivered": d.drop_location}[label]
    notes = {"Packed": "Produce graded, packed and ready for pickup",
             "Picked Up": "Picked up from the farm by transport partner",
             "In Transit": (f"Reached {d.hub_name} and moving towards destination" if d.hub_name
                            else "On the way from the farm to you"),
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
