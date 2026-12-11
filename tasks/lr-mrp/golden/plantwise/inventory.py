"""Stock on hand during planning (SPEC.md section 7)."""

from dataclasses import dataclass


@dataclass
class Lot:
    id: str
    item: str
    qty: int
    expiry: object = None
    status: str = "ok"


class StockPool:
    """The projected stock of one item.

    Lots with an expiry date are kept separately and used earliest expiry
    first (then by lot id); everything else (lots without expiry, receipts)
    is one quantity used after them.  The pool may go negative, which is a
    shortage.
    """

    def __init__(self, lots=()):
        self.dated = sorted(
            [lot.expiry, lot.id, lot.qty]
            for lot in lots
            if lot.status == "ok" and lot.expiry is not None and lot.qty > 0
        )
        self.undated = sum(lot.qty for lot in lots if lot.status == "ok" and lot.expiry is None)

    def copy(self):
        twin = StockPool()
        twin.dated = [list(entry) for entry in self.dated]
        twin.undated = self.undated
        return twin

    def total(self):
        return sum(entry[2] for entry in self.dated) + self.undated

    def expire(self, first_day):
        """Write off what is left of every lot that cannot be used from ``first_day`` on; return the quantity."""
        gone = sum(entry[2] for entry in self.dated if entry[0] <= first_day)
        self.dated = [entry for entry in self.dated if entry[0] > first_day]
        return gone

    def add(self, qty):
        self.undated += qty

    def take(self, qty):
        """Use ``qty``: dated lots first, earliest expiry first, then the rest."""
        for entry in self.dated:
            if qty == 0:
                break
            used = min(entry[2], qty)
            entry[2] -= used
            qty -= used
        self.dated = [entry for entry in self.dated if entry[2] > 0]
        self.undated -= qty


def lots_of(lots, item_id):
    return [lot for lot in lots if lot.item == item_id]


def on_hand(lots, item_id):
    """Quantity on hand in usable lots (any expiry), for reports."""
    return sum(lot.qty for lot in lots if lot.item == item_id and lot.status == "ok")
