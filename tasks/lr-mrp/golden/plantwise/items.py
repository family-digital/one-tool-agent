"""Item master records (SPEC.md section 4)."""

from dataclasses import dataclass
from decimal import Decimal

LOT_RULES = ("L4L", "FOQ", "EOQ", "POQ")
SOURCES = ("make", "buy")


@dataclass
class Item:
    id: str
    description: str = ""
    unit: str = "ea"
    source: str = "buy"
    lead_time: int = 0
    safety_stock: int = 0
    allocated: int = 0
    lot_rule: str = "L4L"
    foq: int = 0
    poq_periods: int = 1
    min_qty: int = 0
    multiple: int = 1
    annual_demand: int = 0
    order_cost: Decimal = Decimal(0)
    holding_rate: Decimal = Decimal("0.25")
    unit_cost: Decimal = Decimal(0)
    run_labor: Decimal = Decimal(0)
    setup_cost: Decimal = Decimal(0)
    costing_lot: int = 1
    overhead_rate: Decimal = Decimal(0)
    work_center: str | None = None
    run_hours: Decimal = Decimal(0)
    setup_hours: Decimal = Decimal(0)

    @property
    def is_made(self):
        return self.source == "make"

    def describe_rule(self):
        if self.lot_rule == "FOQ":
            return f"FOQ {self.foq}"
        if self.lot_rule == "POQ":
            return f"POQ {self.poq_periods}"
        return self.lot_rule
