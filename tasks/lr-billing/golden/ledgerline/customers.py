"""Customers and the customer book."""

from dataclasses import dataclass
from decimal import Decimal

from .currency import get_currency
from .errors import LedgerlineError


@dataclass
class Customer:
    id: str
    name: str
    currency: str
    country: str
    region: str | None = None
    vat_id: str | None = None
    tax_exempt: bool = False
    net_terms: int = 30
    invoice_prefix: str = "INV"

    def __post_init__(self):
        self.currency = get_currency(self.currency).code
        self.country = self.country.upper()
        if self.net_terms < 0:
            raise LedgerlineError(f"customer {self.id!r}: net_terms must not be negative")

    @property
    def is_business(self):
        return bool(self.vat_id)


class CustomerBook:
    def __init__(self):
        self._customers = {}

    def add(self, customer):
        if customer.id in self._customers:
            raise LedgerlineError(f"duplicate customer id {customer.id!r}")
        self._customers[customer.id] = customer
        return customer

    def get(self, customer_id):
        try:
            return self._customers[customer_id]
        except KeyError:
            raise LedgerlineError(f"unknown customer {customer_id!r}") from None

    def __iter__(self):
        return iter(sorted(self._customers.values(), key=lambda c: c.id))


def customer_from_dict(raw):
    return Customer(
        id=raw["id"],
        name=raw.get("name", raw["id"]),
        currency=raw["currency"],
        country=raw["country"],
        region=raw.get("region"),
        vat_id=raw.get("vat_id"),
        tax_exempt=bool(raw.get("tax_exempt", False)),
        net_terms=int(raw.get("net_terms", 30)),
        invoice_prefix=raw.get("invoice_prefix", "INV"),
    )


def opening_credit(raw):
    return Decimal(str(raw.get("credit", "0")))
