"""First-in first-out stock valuation (SPEC.md section 16)."""

from collections import deque
from decimal import Decimal

from .errors import PlanError


def fifo_value(transactions):
    """Value a sequence of stock movements.

    ``transactions`` is a list of ``("in", qty, unit_cost)`` and
    ``("out", qty)`` tuples in time order.  Issues use the oldest receipts
    first.  Returns ``(cost of issues, quantity left, value left)``.
    """
    layers = deque()
    issued = Decimal(0)
    for n, tx in enumerate(transactions, 1):
        kind = tx[0]
        if kind == "in":
            _, qty, unit_cost = tx
            if qty <= 0:
                raise PlanError(f"transaction {n}: a receipt needs a positive quantity")
            layers.append([qty, Decimal(unit_cost)])
        elif kind == "out":
            qty = tx[1]
            left = qty
            while left > 0:
                if not layers:
                    raise PlanError(f"transaction {n}: issue of {qty} exceeds the stock")
                layer = layers[0]
                used = min(layer[0], left)
                issued += used * layer[1]
                layer[0] -= used
                left -= used
                if layer[0] == 0:
                    layers.popleft()
        else:
            raise PlanError(f"transaction {n}: unknown kind {kind!r}")
    qty_left = sum(layer[0] for layer in layers)
    value_left = sum((layer[0] * layer[1] for layer in layers), Decimal(0))
    return issued, qty_left, value_left
