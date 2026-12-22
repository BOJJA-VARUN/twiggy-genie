import json

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field

from backend.app.database import get_db
from backend.app.api.auth import get_current_user

router = APIRouter(prefix="/api", tags=["Cart"])


class CartRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=50)


class CartUpdateRequest(BaseModel):
    dish_id: str
    quantity: int = Field(ge=0, le=50)
    expected_quantity: int | None = Field(default=None, ge=1, le=50)


def invalidate_confirmations(db, user_id):
    db.execute(
        "UPDATE order_confirmations SET used = 1 WHERE user_id = ? AND used = 0",
        (user_id,)
    )


def validate_dish(dish, user):
    diet = user["diet"]
    veg_type = dish["veg_type"]

    if diet == "veg" and veg_type != "veg":
        raise HTTPException(400, "Dish violates vegetarian diet")

    if diet == "jain" and (
        veg_type != "veg" or not dish["jain_friendly"]
    ):
        raise HTTPException(400, "Dish is not Jain friendly")

    if diet == "eggetarian" and veg_type not in ["veg", "egg"]:
        raise HTTPException(400, "Dish violates eggetarian diet")

    dish_allergens = {
        a.strip().lower()
        for a in json.loads(dish["allergens"])
    }

    user_allergens = {
        a.strip().lower()
        for a in user["allergens"]
    }

    conflicts = dish_allergens & user_allergens

    if conflicts:
        raise HTTPException(
            400,
            f"Allergen detected: {', '.join(sorted(conflicts))}"
        )

    if not dish["is_open"]:
        raise HTTPException(400, "Restaurant is closed")

    if dish["city"].lower() != user["city"].lower():
        raise HTTPException(400, "Restaurant is outside your city")


@router.post("/cart/add")
def add_to_cart(
    request: CartRequest,
    user: dict = Depends(get_current_user)
):
    db = get_db()

    try:
        db.execute("BEGIN IMMEDIATE")

        dish = db.execute("""
            SELECT d.*, r.is_open, r.city
            FROM dishes d
            JOIN restaurants r ON d.restaurant_id = r.id
            WHERE d.id = ?
        """, (request.dish_id,)).fetchone()

        if not dish:
            raise HTTPException(404, "Dish not found")

        validate_dish(dish, user)

        existing = db.execute("""
            SELECT quantity FROM cart_items
            WHERE user_id = ? AND dish_id = ?
        """, (user["id"], request.dish_id)).fetchone()

        quantity = request.quantity

        if existing:
            quantity += existing["quantity"]

        if quantity > 50:
            raise HTTPException(400, "Maximum quantity is 50")

        db.execute("""
            INSERT INTO cart_items
            (user_id, dish_id, quantity)
            VALUES (?, ?, ?)
            ON CONFLICT(user_id, dish_id)
            DO UPDATE SET quantity = excluded.quantity
        """, (
            user["id"],
            request.dish_id,
            quantity
        ))

        invalidate_confirmations(db, user["id"])
        db.commit()

        return {
            "message": "Item added successfully",
            "dish_id": request.dish_id,
            "name": dish["name"],
            "quantity": quantity,
            "subtotal": dish["price"] * quantity
        }

    finally:
        db.close()


@router.put("/cart/item")
def update_cart_item(
    request: CartUpdateRequest,
    user: dict = Depends(get_current_user)
):
    db = get_db()
    try:
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute("""
            SELECT quantity FROM cart_items
            WHERE user_id = ? AND dish_id = ?
        """, (user["id"], request.dish_id)).fetchone()

        if not existing:
            raise HTTPException(404, "Cart item not found")

        if (request.expected_quantity is not None
                and existing["quantity"] != request.expected_quantity):
            raise HTTPException(409, "Cart changed. Refresh your cart")

        dish = db.execute("""
            SELECT d.*, r.is_open, r.city
            FROM dishes d JOIN restaurants r ON d.restaurant_id = r.id
            WHERE d.id = ?
        """, (request.dish_id,)).fetchone()

        if request.quantity > 0:
            if not dish:
                raise HTTPException(404, "Dish not found")
            validate_dish(dish, user)

        if request.quantity != existing["quantity"]:
            if request.quantity == 0:
                db.execute("""
                    DELETE FROM cart_items WHERE user_id = ? AND dish_id = ?
                """, (user["id"], request.dish_id))
            else:
                db.execute("""
                    UPDATE cart_items SET quantity = ?
                    WHERE user_id = ? AND dish_id = ?
                """, (request.quantity, user["id"], request.dish_id))
            invalidate_confirmations(db, user["id"])

        db.commit()
        return {
            "message": "Cart item updated" if request.quantity else "Cart item removed",
            "dish_id": request.dish_id,
            "quantity": request.quantity,
            "subtotal": dish["price"] * request.quantity if dish else 0
        }
    finally:
        db.close()


@router.get("/cart")
def view_cart(user: dict = Depends(get_current_user)):
    db = get_db()

    try:
        rows = db.execute("""
            SELECT d.id AS dish_id,
                   d.name,
                   d.price,
                   c.quantity,
                   d.price * c.quantity AS subtotal
            FROM cart_items c
            JOIN dishes d ON c.dish_id = d.id
            WHERE c.user_id = ?
        """, (user["id"],)).fetchall()

        items = [dict(row) for row in rows]
        total = sum(item["subtotal"] for item in items)

        return {
            "user_id": user["id"],
            "items": items,
            "total": total,
            "budget": user["budget"],
            "within_budget": total <= user["budget"],
            "extra_confirmation_required": total > 2000
        }

    finally:
        db.close()


@router.delete("/cart/clear")
def clear_cart(user: dict = Depends(get_current_user)):
    db = get_db()

    try:
        db.execute("BEGIN IMMEDIATE")
        deleted = db.execute("""
            DELETE FROM cart_items WHERE user_id = ?
        """, (user["id"],))

        if deleted.rowcount:
            invalidate_confirmations(db, user["id"])

        db.commit()

        return {"message": "Cart cleared successfully"}

    finally:
        db.close()
