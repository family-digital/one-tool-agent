"""Proration of mid-period item changes (SPEC.md section 6)."""

from decimal import Decimal

from .invoice import InvoiceLine
from .money import round_money
from .pricing import price_amount


def proration_factor(period, effective):
    """Share of the period from ``effective`` (inclusive) to the period end."""
    remaining = (period.end - effective).days
    return Decimal(remaining) / Decimal(period.days)


def changes_in(sub, period):
    return [c for c in sub.ordered_changes() if period.start < c.effective < period.end]


def proration_lines(sub, period, catalog):
    """Credit and charge lines for the changes made strictly inside ``period``."""
    if sub.in_trial(period):
        return []
    lines = []
    for change in changes_in(sub, period):
        before = sub.item_before(change)
        after = sub.item_after(change)
        factor = proration_factor(period, change.effective)
        old_price = catalog.price(before.price_id)
        new_price = catalog.price(after.price_id)
        when = change.effective.isoformat()
        if not old_price.metered:
            product = catalog.product(old_price.product_id)
            full = price_amount(old_price, before.quantity)
            lines.append(
                InvoiceLine(
                    kind="proration",
                    description=f"Unused time on {product.name} × {before.quantity} after {when}",
                    product_id=product.id,
                    item_id=before.id,
                    price_id=old_price.id,
                    quantity=Decimal(before.quantity),
                    amount=-round_money(full * factor, old_price.currency),
                    period_start=change.effective,
                    period_end=period.end,
                    tax_behavior=old_price.tax_behavior,
                    effective=change.effective,
                )
            )
        if not new_price.metered:
            product = catalog.product(new_price.product_id)
            full = price_amount(new_price, after.quantity)
            lines.append(
                InvoiceLine(
                    kind="proration",
                    description=f"Remaining time on {product.name} × {after.quantity} from {when}",
                    product_id=product.id,
                    item_id=after.id,
                    price_id=new_price.id,
                    quantity=Decimal(after.quantity),
                    amount=round_money(full * factor, new_price.currency),
                    period_start=change.effective,
                    period_end=period.end,
                    tax_behavior=new_price.tax_behavior,
                    effective=change.effective,
                )
            )
    return lines
