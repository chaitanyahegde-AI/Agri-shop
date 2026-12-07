"""
AI Selling Recommendation = ML (price + demand) + DL (crop condition) + business rules.

Output:  SELL NOW  |  WAIT  |  CONSIDER AUCTION
"""

PERISHABLE = {"Tomato", "Onion", "Potato", "Mango", "Banana"}


def advise(crop, current_price, predicted_7, predicted_15, predicted_30, demand_level,
           weather_risk, crop_condition="Healthy", quantity_kg=0, days_since_harvest=0,
           price_confidence=0.8, demand_confidence=0.7):
    reasons = []
    best_price, best_days = max([(predicted_7, 7), (predicted_15, 15), (predicted_30, 30)])
    gain_pct = (best_price - current_price) / current_price * 100
    gain_7 = (predicted_7 - current_price) / current_price * 100
    perishable = crop in PERISHABLE
    healthy = (crop_condition or "Healthy").lower() == "healthy"
    score = 0.0  # positive => wait, negative => sell now

    # price trend
    if gain_pct >= 3:
        score += min(gain_pct / 3, 3)
        reasons.append(f"Price expected to rise {gain_pct:.1f}% in about {best_days} days.")
    elif gain_pct <= -2:
        score -= 2
        reasons.append(f"Price expected to fall {abs(gain_pct):.1f}% - selling early avoids the drop.")
    else:
        reasons.append("Price expected to stay mostly stable.")

    # demand
    if demand_level == "HIGH":
        score += 1
        reasons.append("Market demand is HIGH.")
    elif demand_level == "LOW":
        score -= 1
        reasons.append("Market demand is LOW.")

    # weather risk (affects perishables more)
    if weather_risk == "HIGH":
        score -= 2 if perishable else 1
        reasons.append("High weather risk (heavy rain likely) - storage and transport may suffer.")
    elif weather_risk == "MEDIUM" and perishable:
        score -= 0.5
        reasons.append("Moderate weather risk for perishable produce.")

    # crop condition from deep learning model
    if not healthy:
        score -= 3
        reasons.append(f"Crop analysis shows '{crop_condition}' - sell soon after sorting.")

    # shelf life
    if perishable and days_since_harvest > 4:
        score -= 1.5
        reasons.append(f"Harvested {days_since_harvest} days ago - perishable produce loses value.")

    large_lot = quantity_kg >= 1000
    # perishables should not be held for a month
    options = [(predicted_7, 7), (predicted_15, 15)] + ([] if perishable else [(predicted_30, 30)])
    wait_price, wait_days = max(options)
    window = {7: "5-7 DAYS", 15: "10-15 DAYS", 30: "3-4 WEEKS"}[wait_days]
    if score >= 1.5 and wait_price > current_price:
        action, label, color = "WAIT", f"WAIT {window}", "green"
    elif score <= -1:
        action, label, color = "SELL NOW", "SELL NOW", "red"
    else:
        action, label, color = "CONSIDER AUCTION", "CONSIDER AUCTION", "amber"
        reasons.append("Mixed signals - an auction lets buyers compete for the best price.")
    if large_lot and action == "SELL NOW" and healthy:
        reasons.append("Large quantity: an auction can help sell it all quickly at a fair price.")

    confidence = round(0.55 * price_confidence + 0.45 * demand_confidence, 2)
    expected = wait_price if action == "WAIT" else current_price
    return {
        "recommendation": action,
        "label": label,
        "color": color,
        "expected_price": expected,
        "expected_increase_pct": round((expected - current_price) / current_price * 100, 1),
        "confidence": confidence,
        "reasons": reasons,
    }
