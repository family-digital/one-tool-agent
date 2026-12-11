"""The MRP record of one item."""

from dataclasses import dataclass, field


@dataclass
class PlannedOrder:
    item: str
    qty: int
    bucket: int
    due: object
    release: object
    release_bucket: int


@dataclass
class MrpRecord:
    item: str
    weeks: int
    start_on_hand: int = 0
    gross: list = field(default_factory=list)
    receipts: list = field(default_factory=list)
    expired: list = field(default_factory=list)
    on_hand: list = field(default_factory=list)
    planned: list = field(default_factory=list)
    releases: list = field(default_factory=list)
    orders: list = field(default_factory=list)

    def __post_init__(self):
        for name in ("gross", "receipts", "expired", "on_hand", "planned", "releases"):
            if not getattr(self, name):
                setattr(self, name, [0] * self.weeks)

    def first_planned_bucket(self):
        for t, qty in enumerate(self.planned):
            if qty > 0:
                return t
        return None

    def total_planned(self):
        return sum(self.planned)

    def rows(self):
        return {
            "gross": self.gross,
            "receipts": self.receipts,
            "expired": self.expired,
            "on hand": self.on_hand,
            "planned": self.planned,
            "releases": self.releases,
        }
