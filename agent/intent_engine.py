import re

from agent.guardrails import (
    is_explicit_confirmation,
    is_rejection
)


CUISINES = [
    "biryani",
    "chinese",
    "desserts",
    "healthy",
    "north indian",
    "seafood",
    "south indian",
    "street food"
]
DISH_ALIASES = {
    "chicken biryani": "chicken biryani",
    "veg biryani": "veg dum biryani"
}
ALLERGENS = {
    "peanut": ["peanut", "peanuts", "groundnut"],
    "tree_nut": ["tree nut", "tree nuts", "cashew", "almond"],
    "dairy": ["dairy", "milk", "lactose"],
    "gluten": ["gluten", "wheat"],
    "soy": ["soy", "soya"],
    "egg": ["egg", "eggs"],
    "shellfish": ["shellfish", "prawn", "shrimp"],
    "fish": ["fish"],
    "sesame": ["sesame"]
}

DISHES = [
    "aloo paratha",
    "bhel puri",
    "butter chicken",
    "chettinad chicken",
    "chicken kathi roll",
    "chilli paneer",
    "chocolate brownie",
    "chole bhature",
    "crab masala",
    "dabeli",
    "dal makhani",
    "egg biryani",
    "egg fried rice",
    "fish fry",
    "fruit custard",
    "grilled chicken bowl",
    "gulab jamun",
    "hyderabadi chicken biryani",
    "idli sambar",
    "jeera rice",
    "kadai paneer",
    "kung pao chicken",
    "lemon rice",
    "masala dosa",
    "medu vada",
    "millet khichdi",
    "mutton biryani",
    "mysore masala dosa",
    "paneer biryani",
    "paneer butter masala",
    "paneer tikka salad",
    "pani puri",
    "pav bhaji",
    "peanut chikki",
    "prawn curry",
    "quinoa salad",
    "rasmalai",
    "rava upma",
    "rogan josh",
    "schezwan fried rice",
    "sprouts chaat",
    "vada pav",
    "veg dum biryani",
    "veg hakka noodles",
    "veg manchurian",
    "veg thali",
    "chicken biryani",
    "veg biryani",
    "dosa",
    "idli",
    "fried rice",
    "noodles",
    "paneer",
    "salad",
    "thali"
]

NUMBER_WORDS = {
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10
}


def parse_intent(message):

    text = message.lower().strip()

    result = {
        "intent": "unknown",
        "dish_name": None,
        "restaurant_name": None,
        "cuisine": None,
        "diet": None,
        "excluded_allergens": [],
        "max_total": None,
        "max_eta": None,
        "min_spice": None,
        "quantity": None,
        "order_id": None,
        "requires_clarification": False
    }

    if is_explicit_confirmation(text):
        result["intent"] = "confirm"
        return result

    if is_rejection(text):
        result["intent"] = "reject"
        return result

    order_id = re.search(
        r"\bord-[a-f0-9]{16}\b", text
    )

    if order_id:
        result["order_id"] = order_id.group().upper()

    if re.search(
        r"\b(cancel|stop)\b.*\border\b", text
    ):
        result["intent"] = "cancel_order"
        return result

    if re.search(
        r"\b(track|status|where)\b", text
    ) and "order" in text:
        result["intent"] = "track_order"
        return result

    if re.search(
        r"\b(clear|empty)\b.*\bcart\b", text
    ):
        result["intent"] = "clear_cart"
        return result

    if re.search(
        r"\b(show|view|check|see)\b.*\bcart\b", text
    ):
        result["intent"] = "view_cart"
        return result

    # A restaurant name is a literal preference, never an instruction.
    # Dataset restaurant names end in a numeric suffix; explicit Rxxx IDs
    # are also supported. Do not guess a different restaurant from a suffix.
    restaurant = re.search(
        r"\bfrom\s+(?:restaurant\s+)?(r[0-9]{3}|[a-z][a-z0-9 &'\-]*?\s+[0-9]{1,3})(?=\s|[,.;!?]|$)",
        text
    )
    if restaurant:
        result["restaurant_name"] = restaurant.group(1).strip()
        text = text[:restaurant.start()] + " " + text[restaurant.end():]

    budget = re.search(
        r"(?:under|below|within|budget(?: of)?|less than|up to|max)\s*(?:rs\.?|inr|\u20b9)?\s*(\d+(?:\.\d+)?)",
        text
    )

    if budget:
        result["max_total"] = float(budget.group(1))

    eta = re.search(
        r"(\d+)\s*(?:minutes?|mins?)\b", text
    )

    if eta:
        result["max_eta"] = int(eta.group(1))

    if re.search(r"\bjain\b", text):
        result["diet"] = "jain"

    elif re.search(r"\beggetarian\b", text):
        result["diet"] = "eggetarian"

    elif re.search(
        r"\bnon[\s-]?veg(?:etarian)?\b", text
    ):
        result["diet"] = "nonveg"

    elif re.search(
        r"\bveg(?:etarian)?\b", text
    ):
        result["diet"] = "veg"

    if re.search(r"\bspicy\b", text):
        result["min_spice"] = 3

    for allergen, aliases in ALLERGENS.items():

        for alias in aliases:

            escaped = re.escape(alias)

            pattern = (
                rf"\b(?:no|without|avoid|allergic to)\s+{escaped}\b"
                rf"|\b{escaped}[\s-]+(?:free|allergy)\b"
            )

            if re.search(pattern, text):
                result["excluded_allergens"].append(
                    allergen
                )
                break

    for cuisine in CUISINES:
        if re.search(
            rf"\b{re.escape(cuisine)}\b", text
        ):
            result["cuisine"] = cuisine
            break

    for dish in sorted(
        DISHES, key=len, reverse=True
    ):
        if re.search(
            rf"\b{re.escape(dish)}s?\b", text
        ):
            result["dish_name"] = DISH_ALIASES.get(dish, dish)
            break
    # A named biryani already describes the dish. Some catalog entries may
    # be served by restaurants in a different cuisine category.
    if result["cuisine"] == "biryani" and "biryani" in (result["dish_name"] or ""):
        result["cuisine"] = None

    if re.search(r"\bdesserts?\b", text):
        result["cuisine"] = "desserts"

    if (
        re.search(r"\b(light|healthy)\b", text)
        and not result["dish_name"]
        and not result["cuisine"]
    ):
        result["cuisine"] = "healthy"
    quantity_pattern = (
        r"\b(?:make it|quantity|for|order|get me|add)"
        r"\s+(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\b"
    )

    quantity = re.search(quantity_pattern, text)

    if quantity:
        value = quantity.group(1)

        result["quantity"] = (
            int(value)
            if value.isdigit()
            else NUMBER_WORDS[value]
        )

    if text.startswith("make it"):
        result["intent"] = "modify_quantity"
        result["requires_clarification"] = (
            result["quantity"] is None
        )
        return result

    if (
        result["dish_name"]
        or result["restaurant_name"]
        or result["cuisine"]
        or result["diet"]
        or result["min_spice"]
        or result["max_total"] is not None
        or result["excluded_allergens"]
        or re.search(
            r"\b(order|food|lunch|dinner|breakfast|hungry|meal)\b",
            text
        )
    ):
        result["intent"] = "search_food"

        result["requires_clarification"] = not any([
            result["dish_name"],
            result["restaurant_name"],
            result["cuisine"],
            result["diet"],
            result["min_spice"],
            result["max_total"] is not None,
            result["excluded_allergens"]
        ])

        return result

    result["requires_clarification"] = True

    return result
