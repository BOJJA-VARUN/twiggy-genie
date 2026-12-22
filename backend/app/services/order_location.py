
import time

from fastapi import HTTPException

from backend.app.services.customer_location import get_customer_location
from backend.app.services.location import calculate_delivery_eta


def build_order_location(db, user, items):
    if not items:
        raise HTTPException(400, "Cart is empty")

    restaurants = {}
    preparation_minutes = 0

    for item in items:
        dish = db.execute("""
            SELECT
                d.restaurant_id,
                d.prep_minutes,
                r.lat,
                r.lng,
                r.name
            FROM dishes d
            JOIN restaurants r
                ON d.restaurant_id = r.id
            WHERE d.id = ?
        """, (item["dish_id"],)).fetchone()

        if not dish:
            raise HTTPException(404, "Dish not found")

        restaurants[dish["restaurant_id"]] = dict(dish)

        preparation_minutes = max(
            preparation_minutes,
            dish["prep_minutes"]
        )

    if len(restaurants) != 1:
        raise HTTPException(
            400,
            "Please select dishes from one restaurant per order"
        )

    restaurant = next(iter(restaurants.values()))

    try:
        location = get_customer_location(user)
    except ValueError as error:
        raise HTTPException(400, str(error))

    eta = calculate_delivery_eta(
        restaurant["lat"],
        restaurant["lng"],
        location["latitude"],
        location["longitude"],
        preparation_minutes
    )

    return {
        "address_id": location["address_id"],
        "delivery_address": location["full_address"],
        "city": location["city"],
        "customer_latitude": location["latitude"],
        "customer_longitude": location["longitude"],
        "restaurant_id": restaurant["restaurant_id"],
        "restaurant_name": restaurant["name"],
        "restaurant_latitude": restaurant["lat"],
        "restaurant_longitude": restaurant["lng"],
        "distance_km": eta["straight_line_distance_km"],
        "estimated_road_distance_km": eta["estimated_road_distance_km"],
        "preparation_minutes": eta["preparation_minutes"],
        "travel_minutes": eta["travel_minutes"],
        "estimated_delivery_minutes": eta["estimated_delivery_minutes"],
        "location_source": location["location_source"],
        "eta_approximate": True
    }


def save_order_location(db, order_id, location):
    db.execute("""
        INSERT INTO order_locations (
            order_id,
            address_id,
            delivery_address,
            city,
            customer_latitude,
            customer_longitude,
            restaurant_id,
            restaurant_latitude,
            restaurant_longitude,
            distance_km,
            estimated_road_distance_km,
            preparation_minutes,
            travel_minutes,
            estimated_delivery_minutes,
            location_source,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        order_id,
        location["address_id"],
        location["delivery_address"],
        location["city"],
        location["customer_latitude"],
        location["customer_longitude"],
        location["restaurant_id"],
        location["restaurant_latitude"],
        location["restaurant_longitude"],
        location["distance_km"],
        location["estimated_road_distance_km"],
        location["preparation_minutes"],
        location["travel_minutes"],
        location["estimated_delivery_minutes"],
        location["location_source"],
        time.time()
    ))


def get_order_location(db, order_id):
    location = db.execute("""
        SELECT * FROM order_locations
        WHERE order_id = ?
    """, (order_id,)).fetchone()

    return dict(location) if location else None
