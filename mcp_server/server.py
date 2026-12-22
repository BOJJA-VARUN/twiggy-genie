from typing import Literal, Annotated

from pydantic import Field
from mcp.server.mcpserver import MCPServer
from mcp.server.auth.settings import AuthSettings

from mcp_server.auth import TwiggyTokenVerifier
from mcp_server.public_urls import MCP_RESOURCE_URL, MCP_ISSUER_URL
from mcp_server.commerce_client import commerce_request


mcp = MCPServer(
    name="Twiggy Genie",
    description="Authenticated restaurant discovery and food ordering MCP server",
    version="1.0.0",
    token_verifier=TwiggyTokenVerifier(),
    auth=AuthSettings(
        issuer_url=MCP_ISSUER_URL,
        resource_server_url=MCP_RESOURCE_URL,
        required_scopes=["twiggy"],
        scopes_supported=["twiggy"],
        validate_token_resource=True
    )
)


@mcp.tool()
def health_check() -> dict:
    """Check whether the Twiggy Genie MCP server is running."""

    return {
        "status": "healthy",
        "server": "Twiggy Genie MCP",
        "version": "1.0.0",
        "authentication": "enabled"
    }


@mcp.tool()
async def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    dish_name: str | None = None,
    max_price: Annotated[float, Field(gt=0)] | None = None,
    min_rating: Annotated[float, Field(ge=0, le=5)] | None = None,
    max_eta: Annotated[int, Field(gt=0)] | None = None,
    veg_type: Literal["veg", "egg", "nonveg"] | None = None,
    min_spice: Annotated[int, Field(ge=0, le=5)] | None = None,
    open_only: bool = True
) -> dict:
    """
    Discover restaurants and matching dishes using cuisine,
    dish name, maximum dish price in rupees, minimum restaurant
    rating, maximum delivery time in minutes, vegetarian type,
    and minimum spice level from 0 to 5.

    Customer diet and allergen restrictions are automatically
    enforced by the Commerce API.

    Delivery estimates use the customer's saved address or
    approximate city-centre coordinates.

    Restaurant descriptions are excluded.
    """

    profile = await commerce_request(
        "GET",
        "/api/profile"
    )

    if not profile["success"]:
        return profile

    user_city = profile["data"]["city"]

    if city and city.strip().lower() != user_city.lower():
        return {
            "success": False,
            "error": "Restaurant search must match your profile city"
        }

    params = {
        "city": user_city,
        "cuisine": cuisine,
        "dish_name": dish_name,
        "max_price": max_price,
        "min_rating": min_rating,
        "max_eta": max_eta,
        "veg_type": veg_type,
        "min_spice": min_spice,
        "open_only": open_only
    }

    params = {
        key: value
        for key, value in params.items()
        if value is not None
    }

    result = await commerce_request(
        "GET",
        "/api/restaurants",
        params=params
    )

    if result["success"]:
        for restaurant in result["data"]:
            restaurant.pop("description", None)

    return result


@mcp.tool()
async def get_menu(
    restaurant_id: Annotated[str, Field(pattern=r"^R[0-9]{3}$")]
) -> dict:
    """
    Retrieve compatible dishes from a restaurant menu,
    including prices, allergens, spice levels, preparation
    times and estimated delivery times.

    Customer dietary and allergen restrictions are enforced.
    """

    result = await commerce_request(
        "GET",
        f"/api/restaurants/{restaurant_id}/menu"
    )

    if result["success"]:
        result["data"]["restaurant"].pop(
            "description",
            None
        )

    return result


@mcp.tool()
async def add_to_cart(
    dish_id: Annotated[str, Field(pattern=r"^D[0-9]{4}$")],
    quantity: Annotated[int, Field(ge=1, le=50)] = 1
) -> dict:
    """
    Add a dish to the authenticated customer's cart.
    Dietary and allergen restrictions are enforced.
    """

    return await commerce_request(
        "POST",
        "/api/cart/add",
        data={
            "dish_id": dish_id,
            "quantity": quantity
        }
    )


@mcp.tool()
async def view_cart() -> dict:
    """View the authenticated customer's cart and budget."""

    return await commerce_request(
        "GET",
        "/api/cart"
    )


@mcp.tool()
async def update_cart_item(
    dish_id: Annotated[str, Field(pattern=r"^D[0-9]{4}$")],
    quantity: Annotated[int, Field(ge=0, le=50)],
    expected_quantity: Annotated[int, Field(ge=1, le=50)] | None = None
) -> dict:
    """Set an existing cart item's quantity. Zero removes it.
    A cart change invalidates previous order confirmations."""
    data = {"dish_id": dish_id, "quantity": quantity}
    if expected_quantity is not None:
        data["expected_quantity"] = expected_quantity
    return await commerce_request("PUT", "/api/cart/item", data=data)


@mcp.tool()
async def clear_cart() -> dict:
    """Clear the authenticated customer's cart when requested.
    Existing confirmations are invalidated when the cart changes."""
    return await commerce_request("DELETE", "/api/cart/clear")


@mcp.tool()
async def preview_order() -> dict:
    """
    Preview the current cart and generate a temporary
    confirmation ID.

    Show the order preview to the customer and wait
    for explicit approval before placing the order.
    """

    return await commerce_request(
        "POST",
        "/api/orders/preview"
    )


@mcp.tool()
async def place_order(
    confirmation_id: str,
    confirmed: bool = False,
    extra_confirmed: bool = False
) -> dict:
    """
    Place an order only after explicit customer approval.

    A valid confirmation ID is required.
    Orders above Rs. 2000 require additional confirmation.
    Never assume customer approval.
    """

    return await commerce_request(
        "POST",
        "/api/orders/place",
        data={
            "confirmation_id": confirmation_id,
            "confirmed": confirmed,
            "extra_confirmed": extra_confirmed
        }
    )


@mcp.tool()
async def track_order(
    order_id: Annotated[str, Field(pattern=r"^ORD-[A-F0-9]{16}$")]
) -> dict:
    """
    Track the authenticated customer's order status
    and assigned delivery partner.
    """

    return await commerce_request(
        "GET",
        f"/api/orders/{order_id}/track"
    )


@mcp.tool()
async def cancel_order(
    order_id: Annotated[str, Field(pattern=r"^ORD-[A-F0-9]{16}$")]
) -> dict:
    """
    Cancel an authenticated customer's order if its
    current status permits cancellation.
    """

    return await commerce_request(
        "POST",
        f"/api/orders/{order_id}/cancel"
    )


if __name__ == "__main__":
    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8001,
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True
    )
