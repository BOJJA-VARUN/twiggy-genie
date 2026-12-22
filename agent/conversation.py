import asyncio
import re

from agent.mcp_client import TwiggyMCPClient
from agent.intent_engine import parse_intent
from agent.food_discovery import discover_food
from agent.guardrails import ConfirmationGuard


class GenieConversation:

    def __init__(self, token):

        self.token = token
        self.mcp = TwiggyMCPClient(token)
        self.guard = ConfirmationGuard()
        self.history = []
        self.tool_calls = []
        self.last_candidates = []
        self.last_order_id = None
        self.pending_constraints = None
        self.selected_dish = None
        self.selected_constraints = None
        self.lock = asyncio.Lock()

    async def call_tool(self, name, arguments=None):

        arguments = arguments or {}

        self.tool_calls.append({
            "tool": name,
            "arguments": {
                k: v for k, v in arguments.items()
                if k != "confirmation_id"
            }
        })

        return await self.mcp.call_tool(
            name, arguments
        )

    def reply(self, message, data=None):

        self.history.append({
            "role": "assistant",
            "content": message
        })

        return {
            "message": message,
            "data": data,
            "tool_calls": list(self.tool_calls),
            "confirmation_pending": self.guard.is_active()
        }

    async def chat(self, message):

        async with self.lock:

            self.tool_calls = []

            self.history.append({
                "role": "user",
                "content": message
            })

            intent = parse_intent(message)
            action = intent["intent"]

            if action == "confirm":
                return await self.confirm_order(message)

            if action == "reject":

                self.guard.reset()
                return self.reply(
                    "Order confirmation cancelled. No order was placed."
                )

            self.guard.reset()

            selection = re.fullmatch(
                r"(?:option\s+|select\s+|choose\s+)?([1-5])",
                message.strip().lower()
            )

            if selection:
                return await self.select_food(
                    int(selection.group(1))
                )



            normalized = re.sub(r"[.!?]+$", "", message.strip().lower())

            if normalized in {"clear cart", "clear my cart", "empty cart", "empty my cart"} or action == "clear_cart":
                return await self.clear_cart()

            if normalized in {"preview my order", "preview my order again", "preview order",
                              "preview order again", "preview again", "checkout", "check out"}:
                return await self.preview_current_cart()

            if normalized in {"change my order", "change order", "edit my order", "edit cart"}:
                return self.reply(
                    "Tell me the new quantity (for example, make it two), "
                    "or say clear my cart to choose a different dish."
                )

            if normalized in {"remove one item", "remove one", "remove one dish",
                              "remove one from my cart", "remove 1", "remove 1 item"}:
                return await self.modify_quantity(remove_one=True)

            if normalized in {"remove item", "remove the item", "remove this item",
                              "remove dish", "remove this dish"}:
                return await self.modify_quantity(quantity=0)

            if action == "modify_quantity":
                return await self.modify_quantity(quantity=intent.get("quantity"))

            if action == "search_food":
                return await self.search_food(message)

            if action == "view_cart":
                return await self.view_cart()

            if action == "track_order":
                return await self.track_order(
                    intent.get("order_id")
                )

            if action == "cancel_order":
                return await self.cancel_order(
                    intent.get("order_id")
                )

            return self.reply(
                "What would you like to eat? You can tell me your preferred dish, budget or delivery time."
            )

    async def search_food(self, message):

        self.last_candidates = []
        self.pending_constraints = None

        result = await discover_food(
            self.token, message
        )

        if not result.get("success"):

            return self.reply(
                result.get(
                    "message",
                    "Unable to search for food."
                )
            )

        self.last_candidates = result["candidates"]
        self.pending_constraints = result["constraints"]

        if not self.last_candidates:

            return self.reply(
                "I couldn't find a dish matching your dietary restrictions, budget and delivery preferences. Would you like to try another dish or adjust your budget?"
            )

        lines = [
            "Here are some dishes matching your preferences:"
        ]

        for index, dish in enumerate(
            self.last_candidates[:5], 1
        ):

            lines.append(
                f"{index}. {dish['dish_name']} "
                f"from {dish['restaurant_name']} - "
                f"Rs. {dish['total']:.2f}, "
                f"approximately {dish['eta_minutes']} minutes."
            )

        lines.append(
            "Which option would you like?"
        )

        return self.reply(
            "\n".join(lines),
            self.last_candidates[:5]
        )

    async def view_cart(self):

        result = await self.call_tool("view_cart")

        if not result.get("success"):

            return self.reply(
                "Unable to retrieve your cart."
            )

        cart = result["data"]

        if not cart["items"]:

            return self.reply(
                "Your cart is empty.", cart
            )

        lines = ["Your current cart:"]

        for item in cart["items"]:

            lines.append(
                f"{item['name']} x {item['quantity']} "
                f"- Rs. {item['subtotal']:.2f}"
            )

        lines.append(
            f"Total: Rs. {cart['total']:.2f}"
        )

        return self.reply(
            "\n".join(lines), cart
        )

    async def confirm_order(self, message):

        status = self.guard.process_message(
            message
        )

        if status == "NO_ACTIVE_PREVIEW":

            return self.reply(
                "There is no active order awaiting confirmation."
            )

        if status == "EXTRA_CONFIRMATION_REQUIRED":

            return self.reply(
                "Your order exceeds Rs. 2000. Please confirm again to proceed."
            )

        if not self.guard.can_place_order():

            return self.reply(
                "Please confirm your order first."
            )

        arguments = self.guard.get_order_arguments()

        self.guard.reset()

        result = await self.call_tool(
            "place_order", arguments
        )

        if not result.get("success"):

            return self.reply(
                "The order could not be placed. Please preview it again."
            )

        order = result["data"]

        self.last_order_id = order["order_id"]
        self.selected_dish = None
        self.selected_constraints = None
        self.last_candidates = []
        self.pending_constraints = None

        return self.reply(
            f"Order placed successfully! "
            f"Order ID: {self.last_order_id}. "
            f"Total: Rs. {order['total']:.2f}.",
            order
        )

    async def track_order(self, order_id=None):

        order_id = order_id or self.last_order_id

        if not order_id:

            return self.reply(
                "Please provide your order ID."
            )

        result = await self.call_tool(
            "track_order",
            {"order_id": order_id}
        )

        if not result.get("success"):

            return self.reply(
                "Unable to find or track that order."
            )

        order = result["data"]

        return self.reply(
            f"Order {order_id}: "
            f"{order['status']}. "
            f"Delivery tracking is simulated.",
            order
        )

    async def cancel_order(self, order_id=None):

        order_id = order_id or self.last_order_id

        if not order_id:

            return self.reply(
                "Please provide the order ID you want to cancel."
            )

        result = await self.call_tool(
            "cancel_order",
            {"order_id": order_id}
        )

        if not result.get("success"):

            return self.reply(
                "The order could not be cancelled. It may already be dispatched or delivered."
            )

        return self.reply(
            f"Order {order_id} cancelled successfully.",
            result["data"]
        )

    async def select_food(self, option):

        if not self.last_candidates:

            return self.reply(
                "Please search for food first."
            )

        if not 1 <= option <= min(
            5, len(self.last_candidates)
        ):

            return self.reply(
                "Please select a valid option."
            )

        if not self.pending_constraints:

            return self.reply(
                "Please search for food again."
            )

        dish = self.last_candidates[option - 1]
        constraints = self.pending_constraints

        cart_result = await self.call_tool(
            "view_cart"
        )

        if not cart_result.get("success"):

            return self.reply(
                "Unable to verify your cart."
            )

        cart = cart_result["data"]

        if cart["items"]:

            return self.reply(
                "Your cart already contains items. Please clear or complete your existing cart first."
            )

        budget = constraints["budget"]

        projected_total = round(
            cart["total"] + dish["total"], 2
        )

        if projected_total > budget:

            return self.reply(
                "This selection exceeds your budget."
            )

        result = await self.call_tool(
            "add_to_cart",
            {
                "dish_id": dish["dish_id"],
                "quantity": dish["quantity"]
            }
        )

        if not result.get("success"):

            return self.reply(
                "Unable to add this dish to your cart."
            )

        self.selected_dish = dict(dish)
        self.selected_constraints = dict(constraints)
        self.last_candidates = []
        self.pending_constraints = None

        return await self.preview_order(
            self.selected_dish, self.selected_constraints
        )

    async def clear_cart(self):
        self.guard.reset()
        result = await self.call_tool("clear_cart")
        if not result.get("success"):
            return self.reply("Unable to clear your cart. No order was placed.")
        self.selected_dish = None
        self.selected_constraints = None
        # Keep search results so the user can select another option.
        return self.reply("Your cart is empty. The previous confirmation is cancelled.")

    async def modify_quantity(self, quantity=None, remove_one=False):
        self.guard.reset()
        result = await self.call_tool("view_cart")
        if not result.get("success"):
            return self.reply("Unable to retrieve your cart.")
        cart = result["data"]
        items = cart["items"]
        if not items:
            return self.reply("Your cart is empty. Which dish would you like to order?")
        if len(items) != 1:
            return self.reply("Your cart contains multiple dishes. Please identify the dish or clear your cart.")
        item = items[0]
        if remove_one:
            quantity = item["quantity"] - 1
        if not isinstance(quantity, int) or not 0 <= quantity <= 50:
            return self.reply("Please specify a quantity from 0 to 50 (0 removes the item).")

        known = (
            self.selected_dish is not None
            and self.selected_constraints is not None
            and self.selected_dish["dish_id"] == item["dish_id"]
        )
        if quantity > item["quantity"] and not known:
            return self.reply("Please search and select your dish again before increasing its quantity.")

        if quantity > 0:
            budget = cart["budget"]
            if known:
                budget = min(budget, self.selected_constraints["budget"])
            if item["price"] * quantity > budget:
                return self.reply(
                    f"{quantity} portions would exceed your Rs. {budget:.2f} budget. "
                    "Your cart has not changed. You can request a smaller quantity or preview it again."
                )

        changed = await self.call_tool("update_cart_item", {
            "dish_id": item["dish_id"],
            "quantity": quantity,
            "expected_quantity": item["quantity"]
        })
        if not changed.get("success"):
            return self.reply("Unable to update your cart. Please review it and try again.")
        if quantity == 0:
            self.selected_dish = None
            self.selected_constraints = None
            return self.reply("Item removed. Your cart is empty. No order was placed.")
        if not known:
            return self.reply("Quantity updated. Please clear and select a dish again before checkout.")

        self.selected_dish["quantity"] = quantity
        self.selected_dish["total"] = item["price"] * quantity
        return await self.preview_order(self.selected_dish, self.selected_constraints)

    async def preview_current_cart(self):
        self.guard.reset()
        result = await self.call_tool("view_cart")
        if not result.get("success"):
            return self.reply("Unable to retrieve your cart.")
        items = result["data"]["items"]
        if not items:
            return self.reply("Your cart is empty. Please select a dish first.")
        if (len(items) != 1 or self.selected_dish is None
                or self.selected_constraints is None
                or items[0]["dish_id"] != self.selected_dish["dish_id"]
                or items[0]["quantity"] != self.selected_dish["quantity"]):
            return self.reply("The cart does not match this conversation's selection. Please clear it and select a dish again.")
        return await self.preview_order(self.selected_dish, self.selected_constraints)

    async def preview_order(
        self, selected_dish, constraints
    ):

        self.guard.reset()

        result = await self.call_tool(
            "preview_order"
        )

        if not result.get("success"):

            return self.reply(
                "Unable to preview your order. No order was placed."
            )

        preview = result["data"]

        items = preview["items"]

        if (
            len(items) != 1
            or items[0]["dish_id"]
            != selected_dish["dish_id"]
            or items[0]["quantity"]
            != selected_dish["quantity"]
        ):

            return self.reply(
                "Your cart has changed. Please review it again."
            )

        if preview["total"] > constraints["budget"]:

            return self.reply(
                "Your order exceeds your requested budget."
            )

        if not preview.get("within_budget"):

            return self.reply(
                "Your order exceeds your profile budget."
            )

        delivery = preview.get("delivery") or {}

        eta = delivery.get(
            "estimated_delivery_minutes"
        )

        max_eta = constraints.get("max_eta")

        if max_eta is not None:

            if eta is None or eta > max_eta:

                return self.reply(
                    "The delivery estimate exceeds your requested time."
                )

        menu_result = await self.call_tool(
            "get_menu", {"restaurant_id": selected_dish["restaurant_id"]}
        )
        if not menu_result.get("success"):
            return self.reply("Unable to recheck this dish. No order was placed.")
        menu = menu_result["data"]
        current = next((d for d in menu["dishes"] if d["id"] == selected_dish["dish_id"]), None)
        if not current or not menu["restaurant"]["is_open"]:
            return self.reply("This dish is no longer available. Please choose another dish.")
        excluded = set(constraints.get("excluded_allergens") or [])
        allergens = current.get("allergens", [])
        if excluded.intersection(allergens):
            return self.reply("This dish conflicts with your allergen restrictions. Please choose another dish.")
        for diet in (constraints.get("profile_diet"), constraints.get("requested_diet")):
            if diet in ("veg", "jain") and current["veg_type"] != "veg":
                return self.reply("This dish conflicts with your dietary restrictions.")
            if diet == "jain" and not current["jain_friendly"]:
                return self.reply("This dish is not Jain friendly.")
            if diet == "eggetarian" and current["veg_type"] not in ("veg", "egg"):
                return self.reply("This dish conflicts with your dietary restrictions.")

        self.guard.register_preview(preview)

        lines = ["Your order preview:"]

        for item in items:

            lines.append(
                f"{item['name']} x {item['quantity']} "
                f"- Rs. {item['subtotal']:.2f}"
            )

        lines.append(
            f"Total: Rs. {preview['total']:.2f}"
        )

        if eta is not None:

            lines.append(
                f"Estimated delivery: {eta} minutes"
            )

        if preview["total"] > 2000:

            lines.append(
                "This order requires two separate confirmations."
            )

        lines.append(
            "Reply yes to confirm or no to reject. No order has been placed yet."
        )

        public_preview = {
            k: v for k, v in preview.items()
            if k != "confirmation_id"
        }

        return self.reply(
            "\n".join(lines),
            public_preview
        )
