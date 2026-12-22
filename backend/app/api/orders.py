
import json
import time
import secrets
import uuid

from fastapi import APIRouter, HTTPException, Depends, Body
from pydantic import BaseModel
from backend.app.services.live_tracking import calculate_live_tracking
from backend.app.database import get_db
from backend.app.api.auth import get_current_user
from backend.app.api.cart import validate_dish
from backend.app.services.delivery import (
    assign_delivery_partner,
    get_delivery_partner,
    update_delivery_status
)
from backend.app.services.order_location import (
    build_order_location,
    save_order_location,
    get_order_location
)
router = APIRouter(prefix="/api", tags=["Orders"])

CONFIRMATION_EXPIRY = 300


def get_cart_snapshot(db, user):
    rows = db.execute("""
        SELECT d.*, r.is_open, r.city, c.quantity
        FROM cart_items c
        JOIN dishes d ON c.dish_id = d.id
        JOIN restaurants r ON d.restaurant_id = r.id
        WHERE c.user_id = ?
        ORDER BY d.id
    """, (user["id"],)).fetchall()

    if not rows:
        raise HTTPException(400, "Cart is empty")

    items = []

    for dish in rows:
        validate_dish(dish, user)

        items.append({
            "dish_id": dish["id"],
            "name": dish["name"],
            "price": dish["price"],
            "quantity": dish["quantity"],
            "subtotal": dish["price"] * dish["quantity"]
        })

    total = sum(item["subtotal"] for item in items)

    return items, total



@router.post("/orders/preview")
def preview_order(user: dict = Depends(get_current_user)):
    db = get_db()

    try:
        db.execute("BEGIN IMMEDIATE")

        items, total = get_cart_snapshot(db, user)

        location = build_order_location(db, user, items)

        snapshot = {
            "items": items,
            "location": location
        }

        confirmation_id = secrets.token_urlsafe(24)

        created_at = time.time()
        expires_at = created_at + CONFIRMATION_EXPIRY

        db.execute("""
            UPDATE order_confirmations
            SET used = 1
            WHERE user_id = ? AND used = 0
        """, (user["id"],))

        db.execute("""
            INSERT INTO order_confirmations (
                confirmation_id,
                user_id,
                cart_snapshot,
                total,
                created_at,
                expires_at,
                used
            )
            VALUES (?, ?, ?, ?, ?, ?, 0)
        """, (
            confirmation_id,
            user["id"],
            json.dumps(snapshot),
            total,
            created_at,
            expires_at
        ))

        db.commit()

        return {
            "message": "Please confirm your order",
            "confirmation_id": confirmation_id,
            "items": items,
            "total": total,
            "budget": user["budget"],
            "within_budget": total <= user["budget"],
            "delivery": location,
            "extra_confirmation_required": total > 2000,
            "confirmation_required": True,
            "expires_in_seconds": CONFIRMATION_EXPIRY
        }

    finally:
        db.close()
class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    confirmed: bool = False
    extra_confirmed: bool = False


@router.post("/orders/place")
def place_order(
    request: PlaceOrderRequest = Body(...),
    user: dict = Depends(get_current_user)
):
    db = get_db()

    try:
        db.execute("BEGIN IMMEDIATE")

        confirmation = db.execute("""
            SELECT * FROM order_confirmations
            WHERE confirmation_id = ?
            AND user_id = ?
        """, (
            request.confirmation_id,
            user["id"]
        )).fetchone()

        if not confirmation:
            raise HTTPException(400, "Invalid confirmation ID")

        if confirmation["used"]:
            raise HTTPException(
                400,
                "Confirmation already used or invalidated"
            )

        if time.time() >= confirmation["expires_at"]:
            raise HTTPException(400, "Confirmation expired")

        if not request.confirmed:
            raise HTTPException(400, "User confirmation required")

        items, total = get_cart_snapshot(db, user)

        location = build_order_location(db, user, items)

        previous_snapshot = json.loads(
            confirmation["cart_snapshot"]
        )

        current_snapshot = {
            "items": items,
            "location": location
        }

        if (
            current_snapshot != previous_snapshot
            or total != confirmation["total"]
        ):
            raise HTTPException(
                400,
                "Cart or delivery address changed. Preview the order again"
            )

        if total > 2000 and not request.extra_confirmed:
            raise HTTPException(
                400,
                "Extra confirmation required for orders above Rs. 2000"
            )

        if total > user["budget"]:
            raise HTTPException(
                400,
                "Order exceeds your budget"
            )

        order_id = "ORD-" + uuid.uuid4().hex[:16].upper()

        now = time.time()

        db.execute("""
            INSERT INTO orders (
                order_id,
                user_id,
                confirmation_id,
                total,
                status,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, 'PLACED', ?, ?)
        """, (
            order_id,
            user["id"],
            request.confirmation_id,
            total,
            now,
            now
        ))

        for item in items:
            db.execute("""
                INSERT INTO order_items (
                    order_id,
                    dish_id,
                    name,
                    price,
                    quantity,
                    subtotal
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                order_id,
                item["dish_id"],
                item["name"],
                item["price"],
                item["quantity"],
                item["subtotal"]
            ))

        save_order_location(db, order_id, location)

        db.execute("""
            UPDATE order_confirmations
            SET used = 1
            WHERE confirmation_id = ?
        """, (request.confirmation_id,))

        db.execute("""
            DELETE FROM cart_items
            WHERE user_id = ?
        """, (user["id"],))

        db.commit()

        return {
            "message": "Order placed successfully",
            "order_id": order_id,
            "status": "PLACED",
            "items": items,
            "total": total,
            "delivery": location
        }

    finally:
        db.close()

def calculate_order_status(created_at):
    elapsed = time.time() - created_at

    if elapsed >= 60:
        return "DELIVERED"

    if elapsed >= 40:
        return "OUT_FOR_DELIVERY"

    if elapsed >= 20:
        return "PREPARING"

    if elapsed >= 10:
        return "ACCEPTED"

    return "PLACED"

def synchronize_order(db, order, city):
    status = order["status"]
    order_id = order["order_id"]

    if status not in ("CANCELLED", "DELIVERED"):
        status = calculate_order_status(order["created_at"])

        if status in (
            "ACCEPTED",
            "PREPARING",
            "OUT_FOR_DELIVERY"
        ):
            partner_id = assign_delivery_partner(
                db, order_id, city
            )

            if partner_id is None:
                status = "PREPARING"

        elif status == "DELIVERED":
            partner = get_delivery_partner(db, order_id)

            if partner is None:
                partner_id = assign_delivery_partner(
                    db, order_id, city
                )

                status = (
                    "OUT_FOR_DELIVERY"
                    if partner_id else "PREPARING"
                )

    update_delivery_status(db, order_id, status)

    if status != order["status"]:
        db.execute("""
            UPDATE orders
            SET status = ?, updated_at = ?
            WHERE order_id = ?
        """, (status, time.time(), order_id))

    return status




@router.get("/orders/{order_id}/track")
def track_order(
    order_id: str,
    user: dict = Depends(get_current_user)
):
    db = get_db()

    try:
        db.execute("BEGIN IMMEDIATE")

        order = db.execute("""
            SELECT * FROM orders
            WHERE order_id = ? AND user_id = ?
        """, (order_id, user["id"])).fetchone()

        if not order:
            raise HTTPException(404, "Order not found")

        status = synchronize_order(
            db,
            order,
            user["city"]
        )

        delivery_partner = get_delivery_partner(
            db,
            order_id
        )

        location = get_order_location(
            db,
            order_id
        )

        items = db.execute("""
            SELECT dish_id, name, price, quantity, subtotal
            FROM order_items
            WHERE order_id = ?
        """, (order_id,)).fetchall()

        elapsed = max(
            0,
            int(time.time() - order["created_at"])
        )

        estimated_remaining = (
            0 if status == "DELIVERED"
            else None if status == "CANCELLED"
            else max(1, 60 - elapsed)
        )

        live_tracking = calculate_live_tracking(
            location,
            status,
            elapsed
        )

        db.commit()

        return {
            "order_id": order_id,
            "status": status,
            "items": [dict(item) for item in items],
            "total": order["total"],
            "elapsed_seconds": elapsed,
            "estimated_remaining_seconds": estimated_remaining,
            "simulation_duration_seconds": 60,
            "delivery_partner": delivery_partner,
            "delivery": location,
            "live_tracking": live_tracking
        }

    finally:
        db.close()

@router.post("/orders/{order_id}/cancel")
def cancel_order(
    order_id: str,
    user: dict = Depends(get_current_user)
):
    db = get_db()

    try:
        db.execute("BEGIN IMMEDIATE")

        order = db.execute("""
            SELECT * FROM orders
            WHERE order_id = ? AND user_id = ?
        """, (order_id, user["id"])).fetchone()

        if not order:
            raise HTTPException(404, "Order not found")

        if order["status"] == "CANCELLED":
            raise HTTPException(
                400, "Order already cancelled"
            )

        status = synchronize_order(
            db,
            order,
            user["city"]
        )

        if status in ("OUT_FOR_DELIVERY", "DELIVERED"):
            db.commit()

            raise HTTPException(
                400,
                f"Cannot cancel order with status {status}"
            )

        db.execute("""
            UPDATE orders
            SET status = 'CANCELLED', updated_at = ?
            WHERE order_id = ? AND user_id = ?
        """, (
            time.time(),
            order_id,
            user["id"]
        ))

        update_delivery_status(
            db,
            order_id,
            "CANCELLED"
        )

        delivery_partner = get_delivery_partner(
            db,
            order_id
        )

        db.commit()

        return {
            "message": "Order cancelled successfully",
            "order_id": order_id,
            "status": "CANCELLED",
            "total": order["total"],
            "delivery_partner": delivery_partner,
            "partner_released": (
                delivery_partner is not None
                and delivery_partner["released_at"] is not None
            )
        }

    finally:
        db.close()
