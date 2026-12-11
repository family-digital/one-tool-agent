"""Products and prices."""

from dataclasses import dataclass, field
from decimal import Decimal

from .currency import get_currency
from .errors import CatalogError
from .money import to_decimal

SCHEMES = ("flat", "graduated", "volume", "package")
USAGE_TYPES = ("licensed", "metered")
AGGREGATES = ("sum", "max", "last")
TAX_BEHAVIORS = ("exclusive", "inclusive")


@dataclass(frozen=True)
class Tier:
    up_to: int | None
    unit_amount: Decimal
    flat_amount: Decimal = Decimal(0)


@dataclass(frozen=True)
class Product:
    id: str
    name: str
    tax_code: str = "standard"


@dataclass(frozen=True)
class Price:
    id: str
    product_id: str
    currency: str
    scheme: str = "flat"
    unit_amount: Decimal = Decimal(0)
    tiers: tuple = ()
    package_size: int = 1
    package_amount: Decimal = Decimal(0)
    interval_unit: str = "month"
    interval_count: int = 1
    usage_type: str = "licensed"
    aggregate: str = "sum"
    tax_behavior: str = "exclusive"

    @property
    def metered(self):
        return self.usage_type == "metered"


@dataclass
class Catalog:
    products: dict = field(default_factory=dict)
    prices: dict = field(default_factory=dict)

    def add_product(self, product):
        if product.id in self.products:
            raise CatalogError(f"duplicate product id {product.id!r}")
        self.products[product.id] = product
        return product

    def add_price(self, price):
        if price.id in self.prices:
            raise CatalogError(f"duplicate price id {price.id!r}")
        if price.product_id not in self.products:
            raise CatalogError(f"price {price.id!r} refers to unknown product {price.product_id!r}")
        self.prices[price.id] = price
        return price

    def price(self, price_id):
        try:
            return self.prices[price_id]
        except KeyError:
            raise CatalogError(f"unknown price {price_id!r}") from None

    def product(self, product_id):
        try:
            return self.products[product_id]
        except KeyError:
            raise CatalogError(f"unknown product {product_id!r}") from None

    def product_for_price(self, price_id):
        return self.product(self.price(price_id).product_id)


def _tier_from_dict(raw):
    up_to = raw.get("up_to")
    if up_to in ("inf", None):
        up_to = None
    else:
        up_to = int(up_to)
    return Tier(
        up_to=up_to,
        unit_amount=to_decimal(raw.get("unit_amount", 0)),
        flat_amount=to_decimal(raw.get("flat_amount", 0)),
    )


def price_from_dict(raw):
    tiers = tuple(_tier_from_dict(t) for t in raw.get("tiers", ()))
    currency = get_currency(raw["currency"]).code
    return Price(
        id=raw["id"],
        product_id=raw["product"],
        currency=currency,
        scheme=raw.get("scheme", "flat"),
        unit_amount=to_decimal(raw.get("unit_amount", 0)),
        tiers=tiers,
        package_size=int(raw.get("package_size", 1)),
        package_amount=to_decimal(raw.get("package_amount", 0)),
        interval_unit=raw.get("interval", "month"),
        interval_count=int(raw.get("interval_count", 1)),
        usage_type=raw.get("usage_type", "licensed"),
        aggregate=raw.get("aggregate", "sum"),
        tax_behavior=raw.get("tax_behavior", "exclusive"),
    )


def catalog_from_dict(data):
    from .validation import validate_price

    cat = Catalog()
    for raw in data.get("products", ()):
        cat.add_product(Product(raw["id"], raw.get("name", raw["id"]), raw.get("tax_code", "standard")))
    for raw in data.get("prices", ()):
        price = price_from_dict(raw)
        validate_price(price)
        cat.add_price(price)
    return cat
