"""pricing.py -- server-side price calculation only.

The server never trusts a price from the browser/JS: it always reloads
the ticket row from PostgreSQL and recomputes unit_price/subtotal from
base_price + discount_percent. Money is handled as Decimal to avoid
floating-point drift, rounded to 2 places (matches NUMERIC(10,2)).
"""
from decimal import Decimal, ROUND_HALF_UP

TWO_PLACES = Decimal("0.01")


def _money(value):
    return Decimal(value).quantize(TWO_PLACES, rounding=ROUND_HALF_UP)


def calculate_line(ticket, quantity):
    """One booking line from a `tickets` row + quantity. Returns a dict
    with unit_price, discount_percent, subtotal -- all Decimal, ready
    to store as a booking_items snapshot."""
    if quantity <= 0:
        raise ValueError("Quantity must be greater than zero.")
    base_price = Decimal(ticket["base_price"])
    discount_percent = Decimal(ticket["discount_percent"])
    unit_price = _money(base_price * (Decimal(1) - discount_percent / Decimal(100)))
    return {
        "unit_price": unit_price,
        "discount_percent": discount_percent,
        "subtotal": _money(unit_price * quantity),
    }
