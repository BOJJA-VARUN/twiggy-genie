
from backend.app.database import get_db


def initialize_addresses():
    db = get_db()

    try:
        db.execute("""
            CREATE TABLE IF NOT EXISTS user_addresses (
                address_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                label TEXT NOT NULL DEFAULT 'Home',
                full_address TEXT NOT NULL,
                city TEXT NOT NULL,
                pincode TEXT,
                latitude REAL NOT NULL
                    CHECK(latitude BETWEEN -90 AND 90),
                longitude REAL NOT NULL
                    CHECK(longitude BETWEEN -180 AND 180),
                is_default INTEGER NOT NULL DEFAULT 0
                    CHECK(is_default IN (0, 1)),
                created_at REAL NOT NULL,
                FOREIGN KEY(user_id)
                    REFERENCES users(id)
                    ON DELETE CASCADE
            )
        """)

        db.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS
            unique_default_user_address
            ON user_addresses(user_id)
            WHERE is_default = 1
        """)

        db.execute("""
            CREATE INDEX IF NOT EXISTS
            index_user_addresses
            ON user_addresses(user_id)
        """)

        db.commit()

        print("Customer address database initialized successfully")

    finally:
        db.close()


if __name__ == "__main__":
    initialize_addresses()
