"""Consistency checks run when a catalog or subscription is loaded."""

from .catalog import AGGREGATES, SCHEMES, TAX_BEHAVIORS, USAGE_TYPES
from .dates import UNITS
from .errors import CatalogError, SubscriptionError


def validate_tiers(price):
    tiers = price.tiers
    if not tiers:
        raise CatalogError(f"price {price.id!r}: scheme {price.scheme!r} needs tiers")
    previous = 0
    for i, tier in enumerate(tiers):
        last = i == len(tiers) - 1
        if tier.up_to is None and not last:
            raise CatalogError(f"price {price.id!r}: only the last tier may be unbounded")
        if tier.up_to is not None:
            if last:
                raise CatalogError(f"price {price.id!r}: the last tier must be unbounded")
            if tier.up_to <= previous:
                raise CatalogError(f"price {price.id!r}: tier bounds must increase (tier {i + 1})")
            previous = tier.up_to
        if tier.unit_amount < 0 or tier.flat_amount < 0:
            raise CatalogError(f"price {price.id!r}: tier {i + 1} has a negative amount")


def validate_price(price):
    if price.scheme not in SCHEMES:
        raise CatalogError(f"price {price.id!r}: unknown scheme {price.scheme!r}")
    if price.usage_type not in USAGE_TYPES:
        raise CatalogError(f"price {price.id!r}: unknown usage type {price.usage_type!r}")
    if price.aggregate not in AGGREGATES:
        raise CatalogError(f"price {price.id!r}: unknown aggregate {price.aggregate!r}")
    if price.tax_behavior not in TAX_BEHAVIORS:
        raise CatalogError(f"price {price.id!r}: unknown tax behavior {price.tax_behavior!r}")
    if price.interval_unit not in UNITS:
        raise CatalogError(f"price {price.id!r}: unknown interval {price.interval_unit!r}")
    if price.interval_count < 1:
        raise CatalogError(f"price {price.id!r}: interval_count must be at least 1")
    if price.scheme in ("graduated", "volume"):
        validate_tiers(price)
    if price.scheme == "package" and price.package_size < 1:
        raise CatalogError(f"price {price.id!r}: package_size must be at least 1")
    if price.scheme == "flat" and price.unit_amount < 0:
        raise CatalogError(f"price {price.id!r}: unit_amount must not be negative")


def validate_subscription(sub, catalog):
    if not sub.items:
        raise SubscriptionError(f"subscription {sub.id!r} has no items")
    seen = set()
    intervals = set()
    currencies = set()
    for item in sub.items:
        if item.id in seen:
            raise SubscriptionError(f"subscription {sub.id!r}: duplicate item id {item.id!r}")
        seen.add(item.id)
        price = catalog.price(item.price_id)
        intervals.add((price.interval_unit, price.interval_count))
        currencies.add(price.currency)
        if item.quantity < 0:
            raise SubscriptionError(f"subscription {sub.id!r}: item {item.id!r} has a negative quantity")
    if len(intervals) != 1:
        raise SubscriptionError(f"subscription {sub.id!r}: items must share one billing interval")
    if len(currencies) != 1:
        raise SubscriptionError(f"subscription {sub.id!r}: items must share one currency")
    for change in sub.changes:
        if change.item_id not in seen:
            raise SubscriptionError(f"subscription {sub.id!r}: change for unknown item {change.item_id!r}")
        if change.new_price_id is not None:
            new_price = catalog.price(change.new_price_id)
            if (new_price.interval_unit, new_price.interval_count) not in intervals:
                raise SubscriptionError(f"subscription {sub.id!r}: a change may not alter the interval")
            if new_price.currency not in currencies:
                raise SubscriptionError(f"subscription {sub.id!r}: a change may not alter the currency")
