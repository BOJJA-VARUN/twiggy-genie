import httpx

from agent.config import COMMERCE_API_URL
from agent.mcp_client import TwiggyMCPClient
from agent.intent_engine import parse_intent


SUPPORTED_ALLERGENS = {
    "dairy",
    "egg",
    "gluten",
    "peanut",
    "shellfish",
    "soy",
    "tree_nut"
}


async def get_customer_profile(token):

    async with httpx.AsyncClient(timeout=15) as client:

        response = await client.get(
            f"{COMMERCE_API_URL}/api/profile",
            headers={
                "Authorization": f"Bearer {token}"
            }
        )

        response.raise_for_status()

        return response.json()


def normalize_allergens(allergens):

    return {
        str(a).strip().lower().replace(" ", "_")
        for a in allergens
    }


def diet_allowed(dish, diet):

    veg_type = dish.get("veg_type")

    if diet == "veg":
        return veg_type == "veg"

    if diet == "jain":
        return (
            veg_type == "veg"
            and dish.get("jain_friendly") in (1, True)
        )

    if diet == "eggetarian":
        return veg_type in ("veg", "egg")

    if diet == "nonveg":
        return veg_type in ("veg", "egg", "nonveg")

    return False


def validate_candidate(
    dish,
    restaurant,
    profile,
    intent,
    budget,
    quantity,
    excluded_allergens
):

    if restaurant.get("is_open") not in (1, True):
        return False

    if restaurant.get("city", "").lower() != profile["city"].lower():
        return False

    if not diet_allowed(dish, profile["diet"]):
        return False

    if intent.get("diet"):
        if not diet_allowed(dish, intent["diet"]):
            return False

    if not isinstance(dish.get("allergens"), list):
        return False

    allergens = normalize_allergens(
        dish["allergens"]
    )

    if allergens & excluded_allergens:
        return False

    if "price" not in dish:
        return False

    total = round(
        float(dish["price"]) * quantity, 2
    )

    if total > budget:
        return False

    max_eta = intent.get("max_eta")

    if max_eta is not None:

        eta = dish.get("estimated_delivery_minutes")

        if eta is None or eta > max_eta:
            return False

    min_spice = intent.get("min_spice")

    if min_spice is not None:

        if dish.get("spice_level", -1) < min_spice:
            return False

    return True


async def discover_food(token, message):

    intent = parse_intent(message)

    if (
        intent["intent"] != "search_food"
        or intent["requires_clarification"]
    ):
        return {
            "success": False,
            "requires_clarification": True,
            "message": "What kind of food would you like?"
        }

    profile = await get_customer_profile(token)

    excluded_allergens = normalize_allergens(
        profile.get("allergens", [])
    )

    excluded_allergens.update(
        normalize_allergens(
            intent.get("excluded_allergens", [])
        )
    )

    unsupported = (
        excluded_allergens - SUPPORTED_ALLERGENS
    )

    if unsupported:

        return {
            "success": False,
            "message": (
                "The dataset cannot verify these allergens: "
                + ", ".join(sorted(unsupported))
            ),
            "candidates": []
        }

    quantity = intent.get("quantity")

    if quantity is None:
        quantity = 1

    if not 1 <= quantity <= 50:

        return {
            "success": False,
            "message": "Please choose a quantity from 1 to 50."
        }

    budget = float(profile["budget"])

    if intent.get("max_total") is not None:

        budget = min(
            budget,
            float(intent["max_total"])
        )

    if budget <= 0:

        return {
            "success": False,
            "message": "Please provide a positive budget."
        }

    params = {
        "city": profile["city"],
        "max_price": budget / quantity,
        "open_only": True
    }

    if intent.get("dish_name"):
        params["dish_name"] = intent["dish_name"]

    if intent.get("cuisine"):
        params["cuisine"] = intent["cuisine"]

    if intent.get("max_eta") is not None:
        params["max_eta"] = intent["max_eta"]

    if intent.get("min_spice") is not None:
        params["min_spice"] = intent["min_spice"]

    if (
        profile["diet"] in ("veg", "jain")
        or intent.get("diet") in ("veg", "jain")
    ):
        params["veg_type"] = "veg"

    mcp = TwiggyMCPClient(token)

    response = await mcp.call_tool(
        "search_restaurants",
        params
    )

    if not response.get("success"):

        return {
            "success": False,
            "message": "Food search failed.",
            "candidates": []
        }

    candidates = []
    requested_restaurant = intent.get("restaurant_name")

    for restaurant in response["data"]:

        if requested_restaurant:
            reference = " ".join(requested_restaurant.casefold().split())
            name = " ".join(restaurant.get("name", "").casefold().split())
            restaurant_id = restaurant.get("id", "").casefold()
            if reference not in (name, restaurant_id):
                continue

        for dish in restaurant.get(
            "matching_dishes", []
        ):

            if not validate_candidate(
                dish,
                restaurant,
                profile,
                intent,
                budget,
                quantity,
                excluded_allergens
            ):
                continue

            total = round(
                float(dish["price"]) * quantity,
                2
            )

            candidates.append({
                "dish_id": dish["id"],
                "dish_name": dish["name"],
                "restaurant_id": restaurant["id"],
                "restaurant_name": restaurant["name"],
                "cuisine": restaurant["cuisine"],
                "veg_type": dish["veg_type"],
                "jain_friendly": dish["jain_friendly"],
                "allergens": dish["allergens"],
                "spice_level": dish["spice_level"],
                "unit_price": dish["price"],
                "quantity": quantity,
                "total": total,
                "rating": dish["rating"],
                "eta_minutes": dish[
                    "estimated_delivery_minutes"
                ],
                "eta_approximate": True,
                "extra_confirmation_required": total > 2000
            })

    if not candidates and requested_restaurant:
        restrictions = ", ".join(sorted(excluded_allergens))
        allergy_note = (
            f" I will continue to exclude {restrictions} from any recommendations."
            if restrictions else ""
        )
        return {
            "success": False,
            "candidates": [],
            "message": (
                f"I couldn't find an available dish from {requested_restaurant.title()} "
                f"in {profile['city']} matching your preferences."
                + allergy_note
                + " Would you like to check the restaurant name or choose another restaurant?"
            )
        }

    candidates.sort(
        key=lambda item: (
            item["eta_minutes"],
            item["total"],
            -item["rating"]
        )
    )

    return {
        "success": True,
        "intent": intent,
        "constraints": {
            "city": profile["city"],
            "profile_diet": profile["diet"],
            "requested_diet": intent.get("diet"),
            "excluded_allergens": sorted(
                excluded_allergens
            ),
            "budget": budget,
            "quantity": quantity,
            "max_eta": intent.get("max_eta")
        },
        "matching_count": len(candidates),
        "candidates": candidates[:10],
        "message": (
            "Matching dishes found."
            if candidates
            else "No matching dishes found in the returned results."
        )
    }
