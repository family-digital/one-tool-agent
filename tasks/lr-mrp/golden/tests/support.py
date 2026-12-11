"""A small kettle plant used by several test files."""

import copy
from datetime import date

from plantwise.loader import load_dataset

START = date(2026, 3, 2)
EASTER = ["2026-04-03", "2026-04-06"]

KETTLE_PLANT = {
    "calendar": {"holidays": EASTER},
    "work_centers": [{"id": "ASSY", "hours_per_day": "8"}, {"id": "PRESS", "hours_per_day": "16"}],
    "items": [
        {"id": "KETTLE", "source": "make", "lead_time": 1, "run_labor": "2.50", "setup_cost": "40",
         "costing_lot": 100, "overhead_rate": "0.8", "annual_demand": 5000, "work_center": "ASSY",
         "run_hours": "0.1", "setup_hours": "1"},
        {"id": "BODY", "source": "make", "lead_time": 2, "lot_rule": "FOQ", "foq": 200, "run_labor": "0.60",
         "setup_cost": "30", "costing_lot": 200, "overhead_rate": "0.5", "work_center": "PRESS",
         "run_hours": "0.02", "setup_hours": "2"},
        {"id": "LID", "lead_time": 3, "min_qty": 100, "multiple": 50, "unit_cost": "1.20"},
        {"id": "ELEMENT", "lead_time": 4, "lot_rule": "EOQ", "annual_demand": 5200, "order_cost": "60",
         "unit_cost": "4.00"},
        {"id": "SCREW", "lead_time": 2, "multiple": 500, "unit_cost": "0.02"},
        {"id": "STEEL", "unit": "kg", "lead_time": 5, "safety_stock": 20, "unit_cost": "3.00"},
    ],
    "bom": [
        {"parent": "KETTLE", "component": "BODY", "qty": 1},
        {"parent": "KETTLE", "component": "LID", "qty": 1},
        {"parent": "KETTLE", "component": "ELEMENT", "qty": 1},
        {"parent": "KETTLE", "component": "SCREW", "qty": 4, "scrap_pct": "5"},
        {"parent": "BODY", "component": "STEEL", "qty": 450, "unit": "g", "scrap_pct": "2"},
        {"parent": "BODY", "component": "SCREW", "qty": 2},
    ],
    "lots": [
        {"id": "S1", "item": "STEEL", "qty": 120},
        {"id": "LD1", "item": "LID", "qty": 80},
        {"id": "SC1", "item": "SCREW", "qty": 1000},
        {"id": "EL1", "item": "ELEMENT", "qty": 50},
        {"id": "K1", "item": "KETTLE", "qty": 30},
    ],
    "forecasts": [{"item": "KETTLE", "date": f"2026-03-{d:02d}", "qty": 100} for d in (2, 9, 16, 23, 30)],
    "orders": [
        {"id": "SO0", "item": "KETTLE", "date": "2026-02-26", "qty": 20},
        {"id": "SO1", "item": "KETTLE", "date": "2026-03-04", "qty": 120},
        {"id": "SO2", "item": "KETTLE", "date": "2026-03-18", "qty": 80},
    ],
    "receipts": [
        {"id": "WO-B1", "item": "BODY", "date": "2026-03-02", "qty": 150},
        {"id": "PO-L1", "item": "LID", "date": "2026-03-11", "qty": 200},
        {"id": "PO-E1", "item": "ELEMENT", "date": "2026-03-25", "qty": 300},
    ],
}


def raw_plant(**changes):
    raw = copy.deepcopy(KETTLE_PLANT)
    raw.update(changes)
    return raw


def plant(**changes):
    return load_dataset(raw_plant(**changes))


def single_item(item, lots=(), forecasts=(), orders=(), receipts=(), holidays=EASTER):
    """A dataset holding one bought item."""
    return load_dataset({
        "calendar": {"holidays": list(holidays)},
        "items": [dict({"id": "X"}, **item)],
        "lots": [dict({"item": "X"}, **lot) for lot in lots],
        "forecasts": [dict({"item": "X"}, **f) for f in forecasts],
        "orders": [dict({"item": "X"}, **o) for o in orders],
        "receipts": [dict({"item": "X"}, **r) for r in receipts],
    })


def weekly(qtys, first=START):
    """Forecast entries: one per bucket, on its Monday."""
    from datetime import timedelta

    return [{"date": (first + timedelta(weeks=i)).isoformat(), "qty": q} for i, q in enumerate(qtys) if q]
