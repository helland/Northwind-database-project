from django.db import migrations

# Northwind only says how many units of a product are on order, not since when. So they get one
# purchase per supplier, on the day of its last order and with the usual two weeks to come in.
PURCHASES = """
    INSERT INTO purchases (supplier_id, origin, ordered_on, expected_on, is_cancelled)
    SELECT supplier_id, 'northwind', last_day, last_day + 14, FALSE
    FROM products
    CROSS JOIN (
        SELECT COALESCE(MAX(order_date), CURRENT_DATE) AS last_day
        FROM orders
        JOIN order_details USING (order_id)
        WHERE order_id NOT IN (SELECT order_id FROM placed_orders)
    ) AS northwind
    WHERE units_on_order > 0 AND supplier_id IS NOT NULL
    GROUP BY supplier_id, last_day
    ORDER BY supplier_id
"""
PURCHASE_LINES = """
    INSERT INTO purchase_lines (purchase_id, product_id, quantity, received)
    SELECT purchases.id, product_id, units_on_order, 0
    FROM products
    JOIN purchases USING (supplier_id)
    WHERE units_on_order > 0
    ORDER BY purchases.id, product_id
"""

# Orders that were placed on the site took their products out of stock without a row in the ledger
MOVEMENTS = """
    INSERT INTO stock_movements (product_id, moved_on, quantity, reason, order_id, moved_by_id, note)
    SELECT product_id, order_date, -quantity, 'sold', order_id, placed_by_id, ''
    FROM placed_orders
    JOIN orders USING (order_id)
    JOIN order_details USING (order_id)
    ORDER BY order_id, product_id
"""


class Migration(migrations.Migration):
    """Writes down the units that are on order and the orders placed so far."""

    dependencies = [
        ("stock", "0001_initial"),
    ]

    operations = [
        # SQL, because the history of the models doesn't have the foreign keys of Northwind's tables
        migrations.RunSQL([PURCHASES, PURCHASE_LINES, MOVEMENTS], migrations.RunSQL.noop),
    ]
