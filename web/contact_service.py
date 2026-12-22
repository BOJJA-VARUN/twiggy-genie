"""Contact records for the simulated catalog; never uses real phone numbers."""
import json
from functools import lru_cache
from pathlib import Path

DATASET = Path(__file__).resolve().parents[1] / "dataset" / "restaurants.json"
TERMINAL = {"DELIVERED", "CANCELLED"}


@lru_cache(maxsize=1)
def restaurant_names():
    try:
        rows = json.loads(DATASET.read_text(encoding="utf-8-sig"))
        return {row["id"]: row["name"] for row in rows}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def order_contacts(order):
    if not order:
        return []
    location = order.get("delivery") or {}
    partner = order.get("delivery_partner") or {}
    rid = location.get("restaurant_id")
    terminal = order.get("status") in TERMINAL
    contacts = []
    if rid:
        contacts.append({
            "role": "restaurant",
            "id": rid,
            "name": location.get("restaurant_name") or restaurant_names().get(rid, rid),
            "city": location.get("city"),
            "demo_email": f"restaurant-{rid.lower()}@twiggy.invalid",
            "phone": None,
            "simulated": True,
            "available": True
        })
    pid = partner.get("partner_id")
    if pid:
        contacts.append({
            "role": "delivery_partner",
            "id": pid,
            "name": partner.get("name") or pid,
            "city": partner.get("city"),
            "vehicle_type": partner.get("vehicle_type"),
            "rating": partner.get("rating"),
            "demo_email": f"partner-{pid.lower()}@twiggy.invalid",
            "phone": None,
            "simulated": True,
            "available": not terminal and partner.get("delivery_status") not in TERMINAL
        })
    return contacts


def contact_status_reply(order, role):
    status = str(order.get("status", "UNKNOWN")).replace("_", " ").lower()
    if role == "restaurant":
        if order.get("status") == "PREPARING":
            return "The restaurant is preparing your order."
        return f"The latest order status is {status}."
    tracking = order.get("live_tracking") or {}
    elapsed = order.get("estimated_remaining_seconds")
    text = f"The latest order status is {status}."
    if tracking.get("tracking_available") and tracking.get("remaining_distance_km") is not None:
        text += f" Simulated remaining route: {tracking['remaining_distance_km']} km."
    if elapsed is not None:
        text += f" Demo time remaining: {elapsed} seconds."
    return text
