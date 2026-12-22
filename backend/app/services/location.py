
import math

EARTH_RADIUS_KM = 6371
AVERAGE_SPEED_KMH = 25
ROAD_DISTANCE_FACTOR = 1.3
DELIVERY_BUFFER_MINUTES = 5


def calculate_distance(lat1, lng1, lat2, lng2):
    lat1 = math.radians(lat1)
    lng1 = math.radians(lng1)
    lat2 = math.radians(lat2)
    lng2 = math.radians(lng2)

    delta_lat = lat2 - lat1
    delta_lng = lng2 - lng1

    a = (
        math.sin(delta_lat / 2) ** 2
        + math.cos(lat1)
        * math.cos(lat2)
        * math.sin(delta_lng / 2) ** 2
    )

    a = min(1.0, max(0.0, a))

    c = 2 * math.atan2(
        math.sqrt(a),
        math.sqrt(1 - a)
    )

    return round(EARTH_RADIUS_KM * c, 2)


def calculate_delivery_eta(
    restaurant_lat,
    restaurant_lng,
    customer_lat,
    customer_lng,
    prep_minutes
):
    distance = calculate_distance(
        restaurant_lat,
        restaurant_lng,
        customer_lat,
        customer_lng
    )

    road_distance = distance * ROAD_DISTANCE_FACTOR

    travel_minutes = math.ceil(
        (road_distance / AVERAGE_SPEED_KMH) * 60
    )

    total_eta = (
        prep_minutes
        + travel_minutes
        + DELIVERY_BUFFER_MINUTES
    )

    return {
        "straight_line_distance_km": distance,
        "estimated_road_distance_km": round(
            road_distance, 2
        ),
        "preparation_minutes": prep_minutes,
        "travel_minutes": travel_minutes,
        "buffer_minutes": DELIVERY_BUFFER_MINUTES,
        "estimated_delivery_minutes": total_eta
    }


def interpolate_location(
    start_lat,
    start_lng,
    end_lat,
    end_lng,
    progress
):
    progress = max(0.0, min(1.0, progress))

    return {
        "lat": round(
            start_lat
            + (end_lat - start_lat) * progress,
            6
        ),
        "lng": round(
            start_lng
            + (end_lng - start_lng) * progress,
            6
        ),
        "progress_percentage": round(
            progress * 100, 2
        )
    }
