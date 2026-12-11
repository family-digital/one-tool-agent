"""Currency table: ISO code -> minor unit exponent and display symbol."""

from dataclasses import dataclass
from decimal import Decimal

from .errors import UnknownCurrency


@dataclass(frozen=True)
class Currency:
    code: str
    exponent: int
    symbol: str | None = None


_CURRENCIES = {
    "USD": Currency("USD", 2, "$"),
    "EUR": Currency("EUR", 2, "€"),
    "GBP": Currency("GBP", 2, "£"),
    "JPY": Currency("JPY", 0, "¥"),
    "CHF": Currency("CHF", 2),
    "SEK": Currency("SEK", 2),
    "CAD": Currency("CAD", 2),
    "KWD": Currency("KWD", 3),
}


def get_currency(code):
    """Return the :class:`Currency` for an ISO code (case-insensitive)."""
    try:
        return _CURRENCIES[code.upper()]
    except (KeyError, AttributeError):
        raise UnknownCurrency(f"unknown currency code {code!r}") from None


def exponent(code):
    return get_currency(code).exponent


def quantum(code):
    """The smallest representable amount in a currency, e.g. 0.01 for USD."""
    return Decimal(1).scaleb(-exponent(code))


def known_codes():
    return sorted(_CURRENCIES)
