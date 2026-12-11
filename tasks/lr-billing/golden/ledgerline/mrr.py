"""Monthly recurring revenue (SPEC.md section 12)."""

from decimal import Decimal

from .dates import months_in_interval
from .money import round_money
from .pricing import price_amount

ZERO = Decimal(0)


def counts_toward_mrr(sub, as_of):
    if sub.anchor > as_of:
        return False
    if sub.status in ("canceled", "unpaid"):
        return False
    if sub.trial_end is not None and as_of < sub.trial_end:
        return False
    if sub.cancel_at is not None and as_of >= sub.cancel_at:
        return False
    return True


def subscription_mrr(sub, catalog, coupons, as_of):
    """MRR of one subscription in its own currency, rounded."""
    if not counts_toward_mrr(sub, as_of):
        return ZERO
    schedule = sub.schedule(catalog)
    period = schedule.period_containing(as_of)
    currency = catalog.price(sub.items[0].price_id).currency
    forever = [
        coupons.get(r.coupon_id)
        for r in sub.redemptions
        if coupons.get(r.coupon_id).duration == "forever"
        and coupons.get(r.coupon_id).kind == "percent"
        and r.period_index <= period.index
    ]
    total = ZERO
    for item in sub.items_at(as_of):
        price = catalog.price(item.price_id)
        if price.metered:
            continue
        monthly = price_amount(price, item.quantity) / months_in_interval(price.interval_unit, price.interval_count)
        product_id = price.product_id
        for coupon in forever:
            if not coupon.applies_to or product_id in coupon.applies_to:
                monthly = monthly * (100 - coupon.percent_off) / 100
        total += monthly
    return round_money(total, currency)


def mrr_report(subscriptions, catalog, coupons, rates, as_of, report_currency="USD"):
    """Total MRR in ``report_currency``: each subscription converted and rounded on its own."""
    total = ZERO
    for sub in subscriptions:
        currency = catalog.price(sub.items[0].price_id).currency
        amount = subscription_mrr(sub, catalog, coupons, as_of)
        if amount:
            total += rates.convert(amount, currency, report_currency)
    return round_money(total, report_currency)
