"""
AI Selling Recommendation = price forecast (XGBoost) + market arrivals (Random Forest)
                           + weather risk + crop health (MobileNetV2) + clear business rules.

Output:  SELL NOW  |  WAIT (1 / 2 / 4 weeks)  |  CONSIDER AUCTION   - with reasons in simple language.
"""
from ai_engine.crops import PERISHABLE, FLOWERS, LEAFY_GREENS

# approximate value lost per week of storage on a farm (weight loss, spoilage, quality drop)
STORAGE_LOSS_PER_WEEK = {"Tomato": 0.06, "Banana": 0.05, "Mango": 0.05, "Onion": 0.015, "Potato": 0.01,
                         "Rice": 0.003, "Wheat": 0.003, "Maize": 0.004, "Chilli": 0.004, "Turmeric": 0.003,
                         "Arecanut": 0.003, "Copra": 0.006, "Coconut": 0.01, "Black Pepper": 0.002,
                         "Cardamom": 0.003, "Coffee": 0.002, "Ginger": 0.02, "Groundnut": 0.004, "Ragi": 0.002,
                         "Jowar": 0.003, "Tur (Red Gram)": 0.002, "Cotton": 0.002, "Jaggery": 0.006,
                         # fresh vegetables: most lose quality within days, hardy ones keep for weeks
                         "Beans": 0.08, "Brinjal": 0.07, "Cauliflower": 0.07, "Lady Finger": 0.08, "Capsicum": 0.07,
                         "Cucumber": 0.07, "Green Chilli": 0.07, "Drumstick": 0.07, "Bitter Gourd": 0.07,
                         "Ridge Gourd": 0.07, "Green Peas": 0.08, "Cabbage": 0.04, "Carrot": 0.04,
                         "Beetroot": 0.03, "Radish": 0.05, "Bottle Gourd": 0.04, "Sweet Potato": 0.02,
                         "Pumpkin": 0.01, "Garlic": 0.005}
# fresh vegetables cannot wait for a 2- or 4-week forecast; pumpkin and garlic store well
# flowers and leafy greens wilt within a day or two: they must be sold now
STORAGE_LOSS_PER_WEEK.update({c: 0.6 for c in FLOWERS + LEAFY_GREENS})
MAX_WAIT_WEEKS = {"Tomato": 1, "Banana": 1, "Mango": 1, "Onion": 4, "Potato": 4,
                  **{c: 1 for c in PERISHABLE if c not in ("Onion", "Potato", "Sweet Potato")}, "Sweet Potato": 2,
                  **{c: 0 for c in FLOWERS + LEAFY_GREENS}}


def advise(crop, farmer_price, market_price, forecast, supply_level=None, weather_risk="LOW",
           crop_condition="Healthy", quantity_kg=0, days_since_harvest=0, price_confidence=0.6):
    """
    farmer_price : the farmer's asking price (Rs / quintal)
    market_price : latest mandi price (Rs / quintal)
    forecast     : list of {"weeks", "change_pct", "price", "low", "high"} from the price model
    supply_level : next week's mandi arrivals LOW / MEDIUM / HIGH (None if not available for this crop)
    """
    reasons = []
    loss = STORAGE_LOSS_PER_WEEK.get(crop, 0.01)
    max_wait = MAX_WAIT_WEEKS.get(crop, 4)
    healthy = (crop_condition or "Healthy").lower() == "healthy"
    score = 0.0          # > 0 means waiting is better, < 0 means selling now is better

    options = [f for f in forecast if f["weeks"] <= max_wait]
    net = [(f["change_pct"] / 100 - loss * f["weeks"], f) for f in options]
    best_net, best = max(net, key=lambda x: x[0]) if net else (0.0, None)
    first = forecast[0] if forecast else None

    if best and best_net >= 0.04:
        score += min(best_net / 0.04, 3)
        reasons.append(f"Mandi price is expected to rise about {best['change_pct']:.0f}% in {best['weeks']} "
                       f"week{'s' if best['weeks'] > 1 else ''} (to about ₹{best['price']:,}/quintal), "
                       f"which is more than the storage loss.")
    elif first and first["change_pct"] <= -3:
        score -= 2
        reasons.append(f"Mandi price is expected to fall about {abs(first['change_pct']):.0f}% next week - "
                       f"selling now avoids the drop.")
    elif first:
        reasons.append("Mandi price is expected to stay about the same in the coming weeks.")
    if best and best['low'] < market_price * 0.9 and best_net >= 0.04:
        reasons.append(f"Prices can move a lot: the likely range is ₹{best['low']:,} to ₹{best['high']:,}.")

    if supply_level == "HIGH":
        score -= 1
        reasons.append("More produce than usual is expected to reach the mandis next week - "
                       "this usually pushes prices down.")
    elif supply_level == "LOW":
        score += 1
        reasons.append("Less produce than usual is expected at the mandis next week - "
                       "buyers may need to pay more.")

    if weather_risk == "HIGH":
        score -= 2 if crop in PERISHABLE else 1
        reasons.append("Heavy rain is likely in the next 3 days - storage and transport may be affected.")
    elif weather_risk == "MEDIUM" and crop in PERISHABLE:
        score -= 0.5
        reasons.append("Some rain is possible - keep the produce covered and dry.")
    elif weather_risk == "UNKNOWN":
        reasons.append("The live weather forecast could not be reached, so rain risk was not checked - "
                       "look at the local forecast before deciding.")

    if not healthy:
        score -= 3
        reasons.append(f"Crop condition: {crop_condition}. Sort the produce and sell the good lots soon - damaged produce loses value quickly.")

    if crop in PERISHABLE and days_since_harvest > 4:
        score -= 1.5
        reasons.append(f"Harvested {days_since_harvest} days ago - fresh produce loses value every day.")

    if market_price:
        gap = (farmer_price - market_price) / market_price * 100
        if gap > 25:
            reasons.append(f"Your price is {gap:.0f}% above today's mandi price (₹{market_price:,}/quintal). "
                           f"Some buyers may find it high.")
        elif gap < -10:
            reasons.append(f"Your price is {abs(gap):.0f}% below today's mandi price (₹{market_price:,}/quintal). "
                           f"You could ask for more.")

    if score >= 1.5 and best and best_net > 0:
        weeks = best["weeks"]
        action, label, color = "WAIT", f"WAIT {weeks} WEEK{'S' if weeks > 1 else ''}", "green"
        change = best["change_pct"]
    elif score <= -1:
        action, label, color, weeks, change = "SELL NOW", "SELL NOW", "red", 0, 0.0
    else:
        action, label, color, weeks, change = "CONSIDER AUCTION", "CONSIDER AUCTION", "amber", 0, 0.0
        reasons.append("Signals are mixed - an auction lets buyers compete, so you can get a fair price quickly.")
    if quantity_kg >= 1000 and action == "SELL NOW" and healthy:
        reasons.append("You have a large quantity: an auction can help sell it all quickly at a fair price.")

    expected = int(round(farmer_price * (1 + change / 100) / 10.0) * 10)
    return {
        "recommendation": action,
        "label": label,
        "color": color,
        "wait_weeks": weeks,
        "expected_price": expected,
        "expected_increase_pct": round(change, 1),
        "confidence": round(float(price_confidence), 2),
        "reasons": reasons,
    }
