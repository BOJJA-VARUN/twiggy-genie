
import time
import uuid

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field

from backend.app.database import get_db
from backend.app.api.auth import get_current_user

router = APIRouter(
    prefix="/api",
    tags=["Customer Addresses"]
)


class AddressRequest(BaseModel):
    label: str = Field(default="Home", min_length=1, max_length=50)
    full_address: str = Field(min_length=5, max_length=500)
    city: str
    pincode: str | None = Field(
        default=None,
        pattern=r"^[1-9][0-9]{5}$"
    )
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    is_default: bool = False


@router.post("/addresses")
def add_address(
    request: AddressRequest,
    user: dict = Depends(get_current_user)
):
    if request.city.strip().lower() != user["city"].lower():
        raise HTTPException(
            400,
            "Address city must match your profile city"
        )

    db = get_db()

    try:
        db.execute("BEGIN IMMEDIATE")

        address_id = "ADDR-" + uuid.uuid4().hex[:16].upper()

        existing = db.execute("""
            SELECT COUNT(*) FROM user_addresses
            WHERE user_id = ?
        """, (user["id"],)).fetchone()[0]

        make_default = request.is_default or existing == 0

        if make_default:
            db.execute("""
                UPDATE user_addresses
                SET is_default = 0
                WHERE user_id = ?
            """, (user["id"],))

        db.execute("""
            INSERT INTO user_addresses (
                address_id,
                user_id,
                label,
                full_address,
                city,
                pincode,
                latitude,
                longitude,
                is_default,
                created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            address_id,
            user["id"],
            request.label,
            request.full_address,
            user["city"],
            request.pincode,
            request.latitude,
            request.longitude,
            int(make_default),
            time.time()
        ))

        db.commit()

        return {
            "message": "Address added successfully",
            "address_id": address_id,
            "is_default": make_default
        }

    finally:
        db.close()


@router.get("/addresses")
def list_addresses(
    user: dict = Depends(get_current_user)
):
    db = get_db()

    try:
        rows = db.execute("""
            SELECT * FROM user_addresses
            WHERE user_id = ?
            ORDER BY is_default DESC, created_at DESC
        """, (user["id"],)).fetchall()

        return [dict(row) for row in rows]

    finally:
        db.close()


@router.get("/addresses/default")
def get_default_address(
    user: dict = Depends(get_current_user)
):
    db = get_db()

    try:
        address = db.execute("""
            SELECT * FROM user_addresses
            WHERE user_id = ?
            AND is_default = 1
        """, (user["id"],)).fetchone()

        if not address:
            raise HTTPException(
                404,
                "No default delivery address found"
            )

        return dict(address)

    finally:
        db.close()


@router.put("/addresses/{address_id}/default")
def set_default_address(
    address_id: str,
    user: dict = Depends(get_current_user)
):
    db = get_db()

    try:
        db.execute("BEGIN IMMEDIATE")

        address = db.execute("""
            SELECT address_id FROM user_addresses
            WHERE address_id = ? AND user_id = ?
        """, (address_id, user["id"])).fetchone()

        if not address:
            raise HTTPException(404, "Address not found")

        db.execute("""
            UPDATE user_addresses
            SET is_default = 0
            WHERE user_id = ?
        """, (user["id"],))

        db.execute("""
            UPDATE user_addresses
            SET is_default = 1
            WHERE address_id = ? AND user_id = ?
        """, (address_id, user["id"]))

        db.commit()

        return {
            "message": "Default address updated successfully",
            "address_id": address_id
        }

    finally:
        db.close()


@router.delete("/addresses/{address_id}")
def delete_address(
    address_id: str,
    user: dict = Depends(get_current_user)
):
    db = get_db()

    try:
        db.execute("BEGIN IMMEDIATE")

        address = db.execute("""
            SELECT * FROM user_addresses
            WHERE address_id = ? AND user_id = ?
        """, (address_id, user["id"])).fetchone()

        if not address:
            raise HTTPException(404, "Address not found")

        db.execute("""
            DELETE FROM user_addresses
            WHERE address_id = ? AND user_id = ?
        """, (address_id, user["id"]))

        if address["is_default"]:
            next_address = db.execute("""
                SELECT address_id FROM user_addresses
                WHERE user_id = ?
                ORDER BY created_at DESC
                LIMIT 1
            """, (user["id"],)).fetchone()

            if next_address:
                db.execute("""
                    UPDATE user_addresses
                    SET is_default = 1
                    WHERE address_id = ?
                    AND user_id = ?
                """, (
                    next_address["address_id"],
                    user["id"]
                ))

        db.commit()

        return {
            "message": "Address deleted successfully"
        }

    finally:
        db.close()
