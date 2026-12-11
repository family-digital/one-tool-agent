"""Human-readable amounts."""

from .currency import exponent, get_currency
from .money import round_money


def format_amount(amount, currency):
    """Format an amount for display.

    Currencies with a symbol get it as a prefix (``$1,234.50``); the others
    get the ISO code as a suffix (``1,234.500 KWD``).  The minus sign comes
    first (``-$12.00``) and every minor-unit digit is always shown.
    """
    exp = exponent(currency)
    rounded = round_money(amount, currency)
    negative = rounded < 0
    digits = f"{abs(rounded):,.{exp}f}"
    cur = get_currency(currency)
    text = f"{cur.symbol}{digits}" if cur.symbol else f"{digits} {cur.code}"
    return f"-{text}" if negative else text


def format_plain(amount, currency):
    """Rounded amount with exactly the currency's decimals, no grouping."""
    exp = exponent(currency)
    return f"{round_money(amount, currency):.{exp}f}"


def format_percent(fraction):
    """0.0725 -> '7.25%' (trailing zeros dropped, at least one digit)."""
    text = f"{fraction * 100:f}".rstrip("0").rstrip(".")
    return f"{text}%"
