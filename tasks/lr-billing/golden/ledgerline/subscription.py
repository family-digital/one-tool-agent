"""Subscriptions, their items and their mid-period changes."""

from dataclasses import dataclass, field
from datetime import date

from .dates import parse_date
from .errors import SubscriptionError
from .schedule import BillingSchedule

STATUSES = ("trialing", "active", "past_due", "unpaid", "canceled")


@dataclass
class SubscriptionItem:
    id: str
    price_id: str
    quantity: int = 1


@dataclass(frozen=True)
class ItemChange:
    item_id: str
    effective: date
    new_price_id: str | None = None
    new_quantity: int | None = None


@dataclass(frozen=True)
class Redemption:
    coupon_id: str
    period_index: int


@dataclass
class Subscription:
    id: str
    customer_id: str
    anchor: date
    items: list
    trial_end: date | None = None
    status: str = "active"
    changes: list = field(default_factory=list)
    redemptions: list = field(default_factory=list)
    cancel_at: date | None = None
    invoiced_through: int = -1

    def schedule(self, catalog):
        price = catalog.price(self.items[0].price_id)
        return BillingSchedule(self.anchor, price.interval_unit, price.interval_count)

    def ordered_changes(self):
        return sorted(self.changes, key=lambda c: c.effective)

    def items_at(self, when):
        """Item state in effect on ``when``: changes effective on or before it applied."""
        state = {item.id: SubscriptionItem(item.id, item.price_id, item.quantity) for item in self.items}
        for change in self.ordered_changes():
            if change.effective > when:
                break
            current = state[change.item_id]
            state[change.item_id] = SubscriptionItem(
                current.id,
                change.new_price_id or current.price_id,
                current.quantity if change.new_quantity is None else change.new_quantity,
            )
        return [state[item.id] for item in self.items]

    def item_before(self, change):
        """State of the changed item just before ``change`` takes effect."""
        state = {item.id: SubscriptionItem(item.id, item.price_id, item.quantity) for item in self.items}
        for other in self.ordered_changes():
            if other is change:
                break
            current = state[other.item_id]
            state[other.item_id] = SubscriptionItem(
                current.id,
                other.new_price_id or current.price_id,
                current.quantity if other.new_quantity is None else other.new_quantity,
            )
        return state[change.item_id]

    def item_after(self, change):
        before = self.item_before(change)
        return SubscriptionItem(
            before.id,
            change.new_price_id or before.price_id,
            before.quantity if change.new_quantity is None else change.new_quantity,
        )

    def in_trial(self, period):
        return self.trial_end is not None and period.start < self.trial_end

    def is_billable(self, period):
        return self.cancel_at is None or period.start < self.cancel_at

    def set_status(self, status):
        if status not in STATUSES:
            raise SubscriptionError(f"unknown status {status!r}")
        self.status = status


def subscription_from_dict(raw):
    items = [SubscriptionItem(i["id"], i["price"], int(i.get("quantity", 1))) for i in raw["items"]]
    changes = [
        ItemChange(
            c["item"],
            parse_date(c["effective"]),
            c.get("price"),
            None if c.get("quantity") is None else int(c["quantity"]),
        )
        for c in raw.get("changes", ())
    ]
    redemptions = [Redemption(r["coupon"], int(r.get("period", 0))) for r in raw.get("coupons", ())]
    trial_end = raw.get("trial_end")
    cancel_at = raw.get("cancel_at")
    return Subscription(
        id=raw["id"],
        customer_id=raw["customer"],
        anchor=parse_date(raw["anchor"]),
        items=items,
        trial_end=parse_date(trial_end) if trial_end else None,
        status="trialing" if trial_end else "active",
        changes=changes,
        redemptions=redemptions,
        cancel_at=parse_date(cancel_at) if cancel_at else None,
    )
