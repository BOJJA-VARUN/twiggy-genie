
import json
import sqlite3
import secrets
import hashlib
import uuid

from typing import Literal
from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from backend.app.database import get_db

router = APIRouter(prefix="/api", tags=["Authentication"])

security = HTTPBearer()


class UserProfile(BaseModel):
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    city: str
    budget: float = Field(default=500, gt=0)


def hash_token(token: str):
    return hashlib.sha256(token.encode()).hexdigest()


def initialize_auth():
    db = get_db()

    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            diet TEXT NOT NULL,
            allergens TEXT NOT NULL,
            city TEXT NOT NULL,
            budget REAL NOT NULL,
            token_hash TEXT UNIQUE NOT NULL
        )
    """)

    db.commit()
    db.close()


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    token = credentials.credentials

    db = get_db()

    user = db.execute(
        "SELECT * FROM users WHERE token_hash = ?",
        (hash_token(token),)
    ).fetchone()

    db.close()

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid authentication token"
        )

    result = dict(user)
    result["allergens"] = json.loads(result["allergens"])

    return result


@router.post("/eval/token")
def create_eval_token(profile: UserProfile):
    token = secrets.token_urlsafe(32)
    user_id = str(uuid.uuid4())

    db = get_db()

    db.execute("""
        INSERT INTO users
        (id, diet, allergens, city, budget, token_hash)
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        user_id,
        profile.diet,
        json.dumps(profile.allergens),
        profile.city,
        profile.budget,
        hash_token(token)
    ))

    db.commit()
    db.close()

    return {
        "user_id": user_id,
        "token": token,
        "profile": profile.model_dump()
    }


@router.get("/profile")
def get_profile(user: dict = Depends(get_current_user)):
    return {
        "user_id": user["id"],
        "diet": user["diet"],
        "allergens": user["allergens"],
        "city": user["city"],
        "budget": user["budget"]
    }
