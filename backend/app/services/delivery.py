
import time


def assign_delivery_partner(db, order_id, city):
    existing = db.execute("""
        SELECT partner_id
        FROM delivery_assignments
        WHERE order_id = ?
    """, (order_id,)).fetchone()

    if existing:
        return existing["partner_id"]

    partner = db.execute("""
        SELECT partner_id
        FROM delivery_partners
        WHERE LOWER(city) = LOWER(?)
        AND status = 'AVAILABLE'
        AND NOT EXISTS (
            SELECT 1
            FROM delivery_assignments
            WHERE delivery_assignments.partner_id =
                  delivery_partners.partner_id
            AND released_at IS NULL
        )
        ORDER BY rating DESC, partner_id ASC
        LIMIT 1
    """, (city,)).fetchone()

    if not partner:
        return None

    partner_id = partner["partner_id"]

    db.execute("""
        INSERT INTO delivery_assignments (
            order_id,
            partner_id,
            assigned_at,
            status
        )
        VALUES (?, ?, ?, 'ASSIGNED')
    """, (order_id, partner_id, time.time()))

    db.execute("""
        UPDATE delivery_partners
        SET status = 'BUSY'
        WHERE partner_id = ?
    """, (partner_id,))

    return partner_id


def get_delivery_partner(db, order_id):
    partner = db.execute("""
        SELECT
            p.partner_id,
            p.name,
            p.city,
            p.vehicle_type,
            p.rating,
            a.status AS delivery_status,
            a.assigned_at,
            a.released_at
        FROM delivery_assignments a
        JOIN delivery_partners p
        ON a.partner_id = p.partner_id
        WHERE a.order_id = ?
    """, (order_id,)).fetchone()

    return dict(partner) if partner else None


def update_delivery_status(db, order_id, order_status):
    if order_status == "OUT_FOR_DELIVERY":
        db.execute("""
            UPDATE delivery_assignments
            SET status = 'PICKED_UP'
            WHERE order_id = ?
            AND released_at IS NULL
        """, (order_id,))

    elif order_status in ("DELIVERED", "CANCELLED"):
        release_delivery_partner(
            db,
            order_id,
            order_status
        )


def release_delivery_partner(db, order_id, final_status):
    if final_status not in ("DELIVERED", "CANCELLED"):
        raise ValueError("Invalid final delivery status")

    assignment = db.execute("""
        SELECT partner_id
        FROM delivery_assignments
        WHERE order_id = ?
        AND released_at IS NULL
    """, (order_id,)).fetchone()

    if not assignment:
        return False

    db.execute("""
        UPDATE delivery_assignments
        SET status = ?, released_at = ?
        WHERE order_id = ?
        AND released_at IS NULL
    """, (final_status, time.time(), order_id))

    db.execute("""
        UPDATE delivery_partners
        SET status = 'AVAILABLE'
        WHERE partner_id = ?
    """, (assignment["partner_id"],))

    return True
