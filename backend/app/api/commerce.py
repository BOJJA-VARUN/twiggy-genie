
import json
from typing import Literal

from fastapi import APIRouter, HTTPException, Depends, Query

from backend.app.database import get_db
from backend.app.api.auth import get_current_user
from backend.app.services.customer_location import get_customer_location
from backend.app.services.location import calculate_delivery_eta

router = APIRouter(prefix="/api", tags=["Commerce"])


def is_dish_safe(dish, user):
    diet = user["diet"]
    veg_type = dish["veg_type"]

    if diet == "veg" and veg_type != "veg":
        return False

    if diet == "jain":
        if veg_type != "veg" or not dish["jain_friendly"]:
            return False

    if diet == "eggetarian":
        if veg_type not in ("veg", "egg"):
            return False

    dish_allergens = {
        a.strip().lower()
        for a in json.loads(dish["allergens"])
    }

    user_allergens = {
        a.strip().lower()
        for a in user["allergens"]
    }

    return not bool(dish_allergens & user_allergens)


def prepare_dish(dish, restaurant, location):
    item = dict(dish)

    item["allergens"] = json.loads(item["allergens"])

    eta = calculate_delivery_eta(
        restaurant["lat"],
        restaurant["lng"],
        location["latitude"],
        location["longitude"],
        item["prep_minutes"]
    )

    item.update(eta)

    item["location_source"] = location["location_source"]
    item["eta_approximate"] = True

    return item


@router.get("/restaurants")
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    dish_name: str | None = None,
    max_price: float | None = Query(default=None, gt=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_eta: int | None = Query(default=None, gt=0),
    veg_type: Literal["veg", "egg", "nonveg"] | None = None,
    min_spice: int | None = Query(default=None, ge=0, le=5),
    open_only: bool = True,
    user: dict = Depends(get_current_user)
):
    user_city = user["city"]

    if city and city.strip().lower() != user_city.lower():
        raise HTTPException(
            400,
            "Restaurant search must match your profile city"
        )

    try:
        location = get_customer_location(user)
    except ValueError as error:
        raise HTTPException(400, str(error))

    db = get_db()

    try:
        query = """
            SELECT * FROM restaurants
            WHERE LOWER(city) = LOWER(?)
        """

        params = [user_city]

        if cuisine:
            query += " AND LOWER(cuisine) LIKE LOWER(?)"
            params.append(f"%{cuisine}%")

        if min_rating is not None:
            query += " AND rating >= ?"
            params.append(min_rating)

        if open_only:
            query += " AND is_open = 1"

        restaurants = db.execute(query, params).fetchall()

        results = []

        for restaurant in restaurants:
            dishes = db.execute("""
                SELECT * FROM dishes
                WHERE restaurant_id = ?
            """, (restaurant["id"],)).fetchall()

            matching_dishes = []

            for dish in dishes:

                if not is_dish_safe(dish, user):
                    continue

                if dish_name:
                    if dish_name.lower() not in dish["name"].lower():
                        continue

                if max_price is not None:
                    if dish["price"] > max_price:
                        continue

                if veg_type:
                    if dish["veg_type"] != veg_type:
                        continue

                if min_spice is not None:
                    if dish["spice_level"] < min_spice:
                        continue

                item = prepare_dish(
                    dish,
                    restaurant,
                    location
                )

                if max_eta is not None:
                    if item["estimated_delivery_minutes"] > max_eta:
                        continue

                matching_dishes.append(item)

            if not matching_dishes:
                continue

            matching_dishes.sort(
                key=lambda item: (
                    item["estimated_delivery_minutes"],
                    item["price"],
                    -item["rating"]
                )
            )

            result = dict(restaurant)

            result.pop("description", None)

            result["matching_dish_count"] = len(matching_dishes)

            result["matching_dishes"] = matching_dishes[:5]

            result["minimum_price"] = min(
                item["price"]
                for item in matching_dishes
            )

            result["estimated_delivery_minutes"] = min(
                item["estimated_delivery_minutes"]
                for item in matching_dishes
            )

            result["distance_km"] = matching_dishes[0][
                "straight_line_distance_km"
            ]

            result["location_source"] = location["location_source"]

            result["eta_approximate"] = True

            results.append(result)

        results.sort(
            key=lambda restaurant: (
                restaurant["estimated_delivery_minutes"],
                -restaurant["rating"]
            )
        )

        return results

    finally:
        db.close()


@router.get("/restaurants/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    user: dict = Depends(get_current_user)
):
    try:
        location = get_customer_location(user)
    except ValueError as error:
        raise HTTPException(400, str(error))

    db = get_db()

    try:
        restaurant = db.execute("""
            SELECT * FROM restaurants
            WHERE id = ?
            AND LOWER(city) = LOWER(?)
        """, (
            restaurant_id,
            user["city"]
        )).fetchone()

        if not restaurant:
            raise HTTPException(404, "Restaurant not found")

        dishes = db.execute("""
            SELECT * FROM dishes
            WHERE restaurant_id = ?
        """, (restaurant_id,)).fetchall()

        result = []

        for dish in dishes:

            if not is_dish_safe(dish, user):
                continue

            item = prepare_dish(
                dish,
                restaurant,
                location
            )

            result.append(item)

        restaurant_data = dict(restaurant)

        restaurant_data.pop("description", None)

        return {
            "restaurant": restaurant_data,
            "dishes": result,
            "matching_dish_count": len(result),
            "location_source": location["location_source"],
            "eta_approximate": True
        }

    finally:
        db.close()
