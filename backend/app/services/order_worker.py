
import asyncio
import logging

from backend.app.database import get_db
from backend.app.api.orders import synchronize_order

logger = logging.getLogger(__name__)

PROCESS_INTERVAL = 2


def process_active_orders():
    db = get_db()

    try:
        db.execute("BEGIN IMMEDIATE")

        orders = db.execute("""
            SELECT o.*, u.city AS user_city
            FROM orders o
            JOIN users u ON o.user_id = u.id
            WHERE o.status NOT IN (
                'DELIVERED',
                'CANCELLED'
            )
            ORDER BY o.created_at ASC
        """).fetchall()

        for order in orders:
            synchronize_order(
                db,
                order,
                order["user_city"]
            )

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


async def order_worker():
    logger.info("Background order worker started")

    while True:
        try:
            await asyncio.to_thread(
                process_active_orders
            )

        except asyncio.CancelledError:
            raise

        except Exception:
            logger.exception(
                "Background order processing failed"
            )

        await asyncio.sleep(PROCESS_INTERVAL)
