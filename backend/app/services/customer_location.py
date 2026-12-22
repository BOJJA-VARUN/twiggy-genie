
from backend.app.database import get_db

CITY_LOCATIONS = {
    "bengaluru": (12.9716, 77.5946),
    "hyderabad": (17.3850, 78.4867),
    "mumbai": (19.0760, 72.8777),
    "delhi": (28.6139, 77.2090),
    "chennai": (13.0827, 80.2707),
    "pune": (18.5204, 73.8567)
}


def get_customer_location(user):
    db = get_db()

    try:
        address = db.execute("""
            SELECT address_id, label, full_address,
                   city, latitude, longitude
            FROM user_addresses
            WHERE user_id = ?
            AND is_default = 1
        """, (user["id"],)).fetchone()

        if address:
            return {
                "address_id": address["address_id"],
                "label": address["label"],
                "full_address": address["full_address"],
                "city": address["city"],
                "latitude": address["latitude"],
                "longitude": address["longitude"],
                "location_source": "saved_address",
                "approximate": False
            }

        city = user["city"].strip().lower()

        if city not in CITY_LOCATIONS:
            raise ValueError("Unsupported customer city")

        latitude, longitude = CITY_LOCATIONS[city]

        return {
            "address_id": None,
            "label": "City Centre",
            "full_address": None,
            "city": user["city"],
            "latitude": latitude,
            "longitude": longitude,
            "location_source": "city_centre_fallback",
            "approximate": True
        }

    finally:
        db.close()
