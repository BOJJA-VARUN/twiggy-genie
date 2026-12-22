"""Idempotent seed: never drop or overwrite the existing catalog/orders."""
import json
import os
import sqlite3
from pathlib import Path

DATA = Path(__file__).resolve().parent / "dataset"
DB = Path(os.getenv("TWIGGY_DB_PATH", "twiggy.db"))

def load_json(name):
    records = json.loads((DATA / name).read_text(encoding="utf-8-sig"))
    if isinstance(records, dict):
        records = next((v for v in records.values() if isinstance(v, list)), [])
    if not isinstance(records, list) or not records:
        raise ValueError(f"Missing or empty dataset: {name}")
    return records

def seed():
    restaurants = load_json("restaurants.json")
    dishes = load_json("dishes.json")
    intents = load_json("intents.json")
    expected = {"restaurants": len(restaurants), "dishes": len(dishes), "intents": len(intents)}
    if expected != {"restaurants":120,"dishes":3000,"intents":40}:
        raise RuntimeError(f"Unexpected v1 dataset counts: {expected}")
    DB.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB, timeout=30) as conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("BEGIN IMMEDIATE")
        ddl = [
            """CREATE TABLE IF NOT EXISTS restaurants (
                id TEXT PRIMARY KEY,name TEXT,city TEXT,cuisine TEXT,description TEXT,
                lat REAL,lng REAL,rating REAL,open_hours TEXT,is_open INTEGER,price_band TEXT)""",
            """CREATE TABLE IF NOT EXISTS dishes (
                id TEXT PRIMARY KEY,restaurant_id TEXT NOT NULL,name TEXT,veg_type TEXT,
                jain_friendly INTEGER,spice_level INTEGER,allergens TEXT,price REAL,
                prep_minutes INTEGER,rating REAL,FOREIGN KEY (restaurant_id) REFERENCES restaurants(id))""",
            """CREATE TABLE IF NOT EXISTS intents (
                id INTEGER PRIMARY KEY,profile TEXT,request_text TEXT,expected TEXT)"""
        ]
        for statement in ddl:
            conn.execute(statement)
        counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in expected}
        if counts == expected:
            print("Existing catalog retained:", counts, flush=True)
            return
        if any(counts.values()):
            raise RuntimeError(f"Existing catalog incomplete or different: {counts}. "
                               "Refusing to overwrite data; use a fresh deployment database or inspect it.")
        conn.executemany("""INSERT INTO restaurants VALUES (
            :id,:name,:city,:cuisine,:description,:lat,:lng,:rating,:open_hours,:is_open,:price_band)""",
            [{**r, "is_open":int(bool(r["is_open"]))} for r in restaurants])
        conn.executemany("""INSERT INTO dishes VALUES (
            :id,:restaurant_id,:name,:veg_type,:jain_friendly,:spice_level,:allergens,:price,:prep_minutes,:rating)""",
            [{**d, "jain_friendly":int(bool(d["jain_friendly"])), "allergens":json.dumps(d["allergens"])}
             for d in dishes])
        conn.executemany("INSERT INTO intents VALUES (?,?,?,?)",
            [(i["id"],json.dumps(i["profile"]),i["text"],json.dumps(i["expect"])) for i in intents])
        print("DATABASE IMPORT SUCCESSFUL:", expected, flush=True)

if __name__ == "__main__":
    seed()
