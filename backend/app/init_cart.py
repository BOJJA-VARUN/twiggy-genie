
from backend.app.database import get_db


def initialize_cart():
    db = get_db()

    db.execute("""
        CREATE TABLE IF NOT EXISTS cart_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id TEXT NOT NULL,
            dish_id TEXT NOT NULL,
            quantity INTEGER NOT NULL CHECK(quantity > 0),
            UNIQUE(user_id, dish_id),
            FOREIGN KEY(user_id) REFERENCES users(id),
            FOREIGN KEY(dish_id) REFERENCES dishes(id)
        )
    """)

    db.commit()
    db.close()

    print("Cart table created successfully")


if __name__ == "__main__":
    initialize_cart()
