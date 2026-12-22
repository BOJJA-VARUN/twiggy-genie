
from backend.app.database import get_db


def initialize_orders():
    db = get_db()

    try:
        db.execute("""
            CREATE TABLE IF NOT EXISTS order_confirmations (
                confirmation_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                cart_snapshot TEXT NOT NULL,
                total REAL NOT NULL,
                created_at REAL NOT NULL,
                expires_at REAL NOT NULL,
                used INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY(user_id) REFERENCES users(id)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS orders (
                order_id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                confirmation_id TEXT NOT NULL UNIQUE,
                total REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'PLACED',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                FOREIGN KEY(user_id) REFERENCES users(id),
                FOREIGN KEY(confirmation_id)
                    REFERENCES order_confirmations(confirmation_id)
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS order_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL,
                dish_id TEXT NOT NULL,
                name TEXT NOT NULL,
                price REAL NOT NULL,
                quantity INTEGER NOT NULL CHECK(quantity > 0),
                subtotal REAL NOT NULL,
                FOREIGN KEY(order_id) REFERENCES orders(order_id),
                FOREIGN KEY(dish_id) REFERENCES dishes(id)
            )
        """)

        db.commit()

        print("Order confirmations table created")
        print("Orders table created")
        print("Order items table created")
        print("ORDER DATABASE INITIALIZED SUCCESSFULLY")

    finally:
        db.close()


if __name__ == "__main__":
    initialize_orders()
