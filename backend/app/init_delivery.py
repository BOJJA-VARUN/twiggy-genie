
from backend.app.database import get_db


def initialize_delivery():
    db = get_db()

    try:
        db.execute("""
            CREATE TABLE IF NOT EXISTS delivery_partners (
                partner_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                city TEXT NOT NULL,
                vehicle_type TEXT NOT NULL,
                rating REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'AVAILABLE'
                    CHECK(status IN ('AVAILABLE', 'BUSY', 'OFFLINE'))
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS delivery_assignments (
                order_id TEXT PRIMARY KEY,
                partner_id TEXT NOT NULL,
                assigned_at REAL NOT NULL,
                released_at REAL,
                status TEXT NOT NULL DEFAULT 'ASSIGNED'
                    CHECK(status IN (
                        'ASSIGNED',
                        'PICKED_UP',
                        'DELIVERED',
                        'CANCELLED'
                    )),
                FOREIGN KEY(order_id) REFERENCES orders(order_id),
                FOREIGN KEY(partner_id)
                    REFERENCES delivery_partners(partner_id)
            )
        """)

        db.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            unique_active_partner_assignment
            ON delivery_assignments(partner_id)
            WHERE released_at IS NULL
        """)

        cities = [
            "Bengaluru",
            "Hyderabad",
            "Mumbai",
            "Delhi",
            "Chennai",
            "Pune"
        ]

        names = [
            "Rahul",
            "Arjun",
            "Kiran",
            "Ravi",
            "Vikram",
            "Suresh",
            "Manoj",
            "Akash",
            "Naveen",
            "Rohit"
        ]

        partner_number = 1

        for city in cities:
            for index, name in enumerate(names):
                partner_id = f"DP{partner_number:03d}"
                rating = round(4.2 + (index % 7) * 0.1, 1)

                db.execute("""
                    INSERT OR IGNORE INTO delivery_partners
                    (
                        partner_id,
                        name,
                        city,
                        vehicle_type,
                        rating,
                        status
                    )
                    VALUES (?, ?, ?, ?, ?, 'AVAILABLE')
                """, (
                    partner_id,
                    name,
                    city,
                    "Bike",
                    rating
                ))

                partner_number += 1

        db.commit()

        count = db.execute("""
            SELECT COUNT(*) FROM delivery_partners
        """).fetchone()[0]

        print("Delivery partner database initialized successfully")
        print(f"Total delivery partners: {count}")

    finally:
        db.close()


if __name__ == "__main__":
    initialize_delivery()
