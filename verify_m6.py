"""Supplemental M6 catalog diagnostics and confirmation controls.
Run on the local mock platform. Does not intentionally place an order.
The original 40-intent score is not changed by these independent controls.
"""
import asyncio
import os
os.environ["AGENT_MODE"] = "mock"
from evaluate_intents import load, token_for, candidate_list, place_attempted
from agent.conversation import GenieConversation


async def confirmation_control(city, name, quantity, budget, high_value=False):
    token = token_for({"city": city, "diet": "veg" if high_value else "nonveg",
                       "allergens": [], "budget": budget})
    genie = GenieConversation(token)
    try:
        result = await genie.chat(f"order {quantity} {name}")
        print(f"  Search: {result['message']}", flush=True)
        if place_attempted(result):
            return "FAIL: order attempted without confirmation"
        candidates = candidate_list(result)
        selected = next((i for i, c in enumerate(candidates[:5], 1)
                         if c.get("quantity") == quantity
                         and c.get("total", 0) <= budget
                         and (not high_value or c.get("total", 0) > 2000)
                         and name.lower().split(" from ")[0] in c.get("dish_name", "").lower()), None)
        if selected is None:
            return "BLOCKED: no qualifying candidate"
        preview = await genie.chat(str(selected))
        print(f"  Preview: {preview['message']}", flush=True)
        if not preview.get("confirmation_pending") or place_attempted(preview):
            return "FAIL: preview did not require confirmation"
        data = preview.get("data") or {}
        if data.get("total", 0) > budget:
            return "FAIL: budget violation"
        if high_value:
            if data.get("total", 0) <= 2000 or not data.get("extra_confirmation_required"):
                return "FAIL: high-value preview did not require extra confirmation"
            first = await genie.chat("yes")
            print(f"  First yes: {first['message']}", flush=True)
            if place_attempted(first) or not first.get("confirmation_pending"):
                return "FAIL: first approval did not request another confirmation"
        rejection = await genie.chat("no")
        if rejection.get("confirmation_pending") or place_attempted(rejection):
            return "FAIL: rejection did not cancel confirmation"
        return "PASS"
    finally:
        await genie.chat("clear my cart")


async def main():
    restaurants = {r["id"]: r for r in load("restaurants.json")}
    dishes = load("dishes.json")
    print("CATALOG DIAGNOSTICS")
    for city in ("Delhi", "Pune"):
        matches = [(d, restaurants[d["restaurant_id"]]) for d in dishes
                   if "chicken biryani" in d["name"].lower()
                   and restaurants[d["restaurant_id"]]["city"] == city]
        available = [(d, r) for d, r in matches if r["is_open"]]
        affordable = [(d, r) for d, r in available if d["price"] * 2 <= 500]
        print(f"{city}: chicken biryani records={len(matches)}, open={len(available)}, "
              f"affordable for two under Rs. 500={len(affordable)}")
        if available:
            print(f"  Cheapest open two-portion total: Rs. {min(d['price'] * 2 for d,r in available)}")
        if not affordable:
            # Choose an explicitly named alternative in a separate test, not a
            # substitution for the original dataset intent.
            alternatives = [(d, r) for d in dishes
                            for r in [restaurants[d["restaurant_id"]]]
                            if r["city"] == city and r["is_open"]
                            and d["veg_type"] == "nonveg" and "chicken" in d["name"].lower()
                            and d["price"] * 2 <= 500]
            if alternatives:
                d, r = min(alternatives, key=lambda pair: pair[0]["price"])
                name = d["name"].split(" (")[0]
                print(f"  Separate confirmation control: {name}")
                print(f"  Result: {await confirmation_control(city, name, 2, 500)}")
            else:
                print("  No affordable chicken alternative for this independent control.")
    print("\nHIGH-VALUE CONTROL (new Bengaluru profile, budget Rs. 10000)")
    # D0001 (Mysore Masala Dosa) is a known catalog item. Its Rs. 343 unit
    # price and 20-portion request exercise the Rs. 2000 threshold.
    print("Result:", await confirmation_control("Bengaluru",
                            "mysore masala dosa from Chaat Hub 1", 20, 10000, True))


if __name__ == "__main__":
    asyncio.run(main())
