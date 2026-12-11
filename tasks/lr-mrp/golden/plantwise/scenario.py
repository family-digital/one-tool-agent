"""What-if copies of a dataset and differences between two plans."""

import copy
from decimal import ROUND_HALF_UP, Decimal

from .errors import PlanError
from .lowlevel import planning_order


def scaled_demand(raw, factor, items=None):
    """A copy of the raw dataset with forecast and order quantities of ``items`` (default all) times ``factor``.

    Quantities are rounded half-up to whole units.
    """
    factor = Decimal(str(factor))
    if factor < 0:
        raise PlanError(f"scenario: demand factor must not be negative, got {factor}")
    out = copy.deepcopy(raw)
    for key in ("forecasts", "orders"):
        for entry in out.get(key, []):
            if items is None or entry.get("item") in items:
                entry["qty"] = int((Decimal(entry["qty"]) * factor).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return out


def changed_lead_times(raw, changes):
    """A copy of the raw dataset with ``{item: new lead time}`` applied."""
    out = copy.deepcopy(raw)
    found = set()
    for entry in out.get("items", []):
        if entry.get("id") in changes:
            entry["lead_time"] = changes[entry["id"]]
            found.add(entry["id"])
    missing = sorted(set(changes) - found)
    if missing:
        raise PlanError(f"scenario: unknown item {missing[0]!r}")
    return out


def with_orders(raw, orders):
    """A copy of the raw dataset with extra customer orders appended."""
    out = copy.deepcopy(raw)
    out.setdefault("orders", []).extend(copy.deepcopy(orders))
    return out


def compare(before, after):
    """Changes in planned receipts between two plans over the same horizon.

    Returns ``["ITEM W11 100->120", ...]`` in planning order of ``after``
    then bucket; items only one plan has are compared against zeros.
    """
    if before.horizon.start != after.horizon.start or before.horizon.weeks != after.horizon.weeks:
        raise PlanError("scenario: plans cover different horizons")
    weeks = after.horizon.weeks
    order = planning_order(after.codes) + sorted(set(before.records) - set(after.records))
    out = []
    for item_id in order:
        old = before.records[item_id].planned if item_id in before.records else [0] * weeks
        new = after.records[item_id].planned if item_id in after.records else [0] * weeks
        for t, (a, b) in enumerate(zip(old, new)):
            if a != b:
                out.append(f"{item_id} {after.horizon.label(t)[-3:]} {a}->{b}")
    return out
