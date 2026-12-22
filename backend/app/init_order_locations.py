
from backend.app.database import get_db


def initialize_order_locations():
    db = get_db()

    try:
        db.execute("""
            CREATE TABLE IF NOT EXISTS order_locations (
                order_id TEXT PRIMARY KEY,
                address_id TEXT,
                delivery_address TEXT,
                city TEXT NOT NULL,
                customer_latitude REAL NOT NULL,
                customer_longitude REAL NOT NULL,
                restaurant_id TEXT NOT NULL,
                restaurant_latitude REAL NOT NULL,
                restaurant_longitude REAL NOT NULL,
                distance_km REAL NOT NULL,
                estimated_road_distance_km REAL NOT NULL,
                preparation_minutes INTEGER NOT NULL,
                travel_minutes INTEGER NOT NULL,
                estimated_delivery_minutes INTEGER NOT NULL,
                location_source TEXT NOT NULL,
                created_at REAL NOT NULL,
                FOREIGN KEY(order_id)
                    REFERENCES orders(order_id),
                FOREIGN KEY(restaurant_id)
                    REFERENCES restaurants(id)
            )
        """)

        db.commit()

        print("Order location table created successfully")
        print("ORDER LOCATION DATABASE INITIALIZED SUCCESSFULLY")

    finally:
        db.close()


if __name__ == "__main__":
    initialize_order_locations()
