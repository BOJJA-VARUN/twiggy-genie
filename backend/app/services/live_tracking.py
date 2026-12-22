
from backend.app.services.location import interpolate_location


def calculate_live_tracking(location, status, elapsed_seconds):
    if not location:
        return None

    if status == "CANCELLED":
        return {
            "tracking_available": False,
            "status": "CANCELLED",
            "simulated": True
        }

    if status == "DELIVERED":
        progress = 1.0

    elif status == "OUT_FOR_DELIVERY":
        progress = max(
            0.0,
            min(0.99, (elapsed_seconds - 40) / 20)
        )

    else:
        progress = 0.0

    coordinates = interpolate_location(
        location["restaurant_latitude"],
        location["restaurant_longitude"],
        location["customer_latitude"],
        location["customer_longitude"],
        progress
    )

    remaining_distance = round(
        location["estimated_road_distance_km"] * (1 - progress),
        2
    )

    return {
        "tracking_available": True,
        "simulated": True,
        "status": status,
        "restaurant_location": {
            "latitude": location["restaurant_latitude"],
            "longitude": location["restaurant_longitude"]
        },
        "customer_location": {
            "latitude": location["customer_latitude"],
            "longitude": location["customer_longitude"]
        },
        "delivery_partner_location": {
            "latitude": coordinates["lat"],
            "longitude": coordinates["lng"]
        } if status in ("OUT_FOR_DELIVERY", "DELIVERED") else None,
        "delivery_progress_percentage": round(progress * 100, 2),
        "remaining_distance_km": remaining_distance,
        "total_distance_km": location["estimated_road_distance_km"],
        "estimated_delivery_minutes": location["estimated_delivery_minutes"]
    }
