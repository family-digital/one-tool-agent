"""Probes: fixed calls into plantwise whose values are reported.

``run_probes()`` imports plantwise afresh on every call (it drops any
``plantwise`` modules already in ``sys.modules``), runs every probe and
returns ``{probe name: value}``; every value is a string.  A probe that
raises is reported as ``"ERROR: <exception type>: <message>"``.  Running
this file prints one ``name = value`` line per probe.
"""

import copy
import importlib
import os
import sys
from datetime import date, timedelta

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

START = "2026-03-02"
HOLIDAYS = ["2026-04-03", "2026-04-06", "2026-05-01"]


def _weekly(item, qtys, first=START):
    monday = date.fromisoformat(first)
    return [{"item": item, "date": (monday + timedelta(weeks=i)).isoformat(), "qty": q} for i, q in enumerate(qtys) if q]


def _row(values):
    return ",".join(str(v) for v in values)


# ------------------------------------------------------------- the lamp works

LAMP_WORKS = {
    "calendar": {"holidays": HOLIDAYS},
    "work_centers": [{"id": "ASSY", "hours_per_day": "7.5"}, {"id": "SEW", "hours_per_day": "8"}],
    "items": [
        {"id": "DESK", "description": "desk lamp", "source": "make", "lead_time": 1, "run_labor": "3.10",
         "setup_cost": "45", "costing_lot": 60, "overhead_rate": "0.75", "annual_demand": 2600,
         "work_center": "ASSY", "run_hours": "0.15", "setup_hours": "1.5"},
        {"id": "FLOOR", "description": "floor lamp", "source": "make", "lead_time": 2, "lot_rule": "FOQ", "foq": 40,
         "run_labor": "5.40", "setup_cost": "60", "costing_lot": 40, "overhead_rate": "0.75", "annual_demand": 1500,
         "work_center": "ASSY", "run_hours": "0.25", "setup_hours": "2"},
        {"id": "SHADE", "source": "make", "lead_time": 2, "lot_rule": "POQ", "poq_periods": 2, "run_labor": "1.15",
         "setup_cost": "25", "costing_lot": 100, "overhead_rate": "0.6", "annual_demand": 4100,
         "work_center": "SEW", "run_hours": "0.05", "setup_hours": "1"},
        {"id": "BULB-A", "lead_time": 2, "unit_cost": "0.85", "annual_demand": 1200},
        {"id": "BULB-B", "lead_time": 2, "unit_cost": "0.95", "annual_demand": 3000, "multiple": 24},
        {"id": "CORD", "unit": "m", "lead_time": 4, "min_qty": 150, "multiple": 50, "unit_cost": "0.42",
         "annual_demand": 8000},
        {"id": "FABRIC", "unit": "m", "lead_time": 5, "lot_rule": "EOQ", "annual_demand": 3100, "order_cost": "48",
         "unit_cost": "2.40", "safety_stock": 30},
        {"id": "GLUE", "unit": "l", "lead_time": 3, "safety_stock": 2, "unit_cost": "6.50", "annual_demand": 90},
        {"id": "STEM", "lead_time": 3, "min_qty": 60, "multiple": 25, "unit_cost": "2.05", "annual_demand": 1500},
        {"id": "SCREW", "lead_time": 2, "multiple": 500, "unit_cost": "0.015", "annual_demand": 40000},
    ],
    "bom": [
        {"parent": "DESK", "component": "SHADE", "qty": 1},
        {"parent": "DESK", "component": "BULB-A", "qty": 1, "valid_to": "2026-03-13"},
        {"parent": "DESK", "component": "BULB-B", "qty": 1, "valid_from": "2026-03-13"},
        {"parent": "DESK", "component": "CORD", "qty": 1800, "unit": "mm", "scrap_pct": "3"},
        {"parent": "DESK", "component": "SCREW", "qty": 6},
        {"parent": "FLOOR", "component": "SHADE", "qty": 1},
        {"parent": "FLOOR", "component": "STEM", "qty": 1},
        {"parent": "FLOOR", "component": "BULB-B", "qty": 2},
        {"parent": "FLOOR", "component": "CORD", "qty": "2.5", "scrap_pct": "3"},
        {"parent": "FLOOR", "component": "SCREW", "qty": 1, "unit": "dozen"},
        {"parent": "SHADE", "component": "FABRIC", "qty": 750, "unit": "mm", "scrap_pct": "8"},
        {"parent": "SHADE", "component": "GLUE", "qty": 15, "unit": "ml", "scrap_pct": "10"},
        {"parent": "SHADE", "component": "SCREW", "qty": 4},
    ],
    "lots": [
        {"id": "D-01", "item": "DESK", "qty": 25},
        {"id": "SH-01", "item": "SHADE", "qty": 40},
        {"id": "BA-01", "item": "BULB-A", "qty": 120},
        {"id": "CO-01", "item": "CORD", "qty": 180},
        {"id": "FA-01", "item": "FABRIC", "qty": 95},
        {"id": "GL-01", "item": "GLUE", "qty": 9, "expiry": "2026-03-16"},
        {"id": "GL-02", "item": "GLUE", "qty": 4, "expiry": "2026-04-20"},
        {"id": "GL-03", "item": "GLUE", "qty": 6, "status": "hold"},
        {"id": "ST-01", "item": "STEM", "qty": 30},
        {"id": "SC-01", "item": "SCREW", "qty": 900},
    ],
    "forecasts": _weekly("DESK", [60, 60, 60, 70, 70, 70, 80, 80]) + _weekly("FLOOR", [30, 30, 35, 35, 35, 40, 40, 40]),
    "orders": [
        {"id": "C-100", "item": "DESK", "date": "2026-02-27", "qty": 15},
        {"id": "C-101", "item": "DESK", "date": "2026-03-03", "qty": 50},
        {"id": "C-102", "item": "DESK", "date": "2026-03-11", "qty": 85},
        {"id": "C-103", "item": "FLOOR", "date": "2026-03-05", "qty": 12},
        {"id": "C-104", "item": "FLOOR", "date": "2026-03-17", "qty": 48},
    ],
    "receipts": [
        {"id": "PO-881", "item": "CORD", "date": "2026-02-24", "qty": 100},
        {"id": "PO-882", "item": "BULB-B", "date": "2026-03-18", "qty": 240},
        {"id": "PO-883", "item": "STEM", "date": "2026-03-25", "qty": 100},
        {"id": "WO-17", "item": "SHADE", "date": "2026-03-10", "qty": 60},
    ],
}


def _fresh():
    for name in [m for m in sys.modules if m == "plantwise" or m.startswith("plantwise.")]:
        del sys.modules[name]
    importlib.invalidate_caches()
    return importlib.import_module("plantwise")


def _load(raw):
    from plantwise.loader import load_dataset

    return load_dataset(copy.deepcopy(raw))


def _lamp_plan():
    from plantwise.engine import run_mrp

    ds = _load(LAMP_WORKS)
    return ds, run_mrp(ds, START, 8, fence=1)


# ------------------------------------------------------------------- probes


def probe_release_dates():
    from plantwise.calendar import WorkCalendar

    cal = WorkCalendar(HOLIDAYS)
    cases = [("2026-04-07", 1), ("2026-04-08", 3), ("2026-04-13", 6), ("2026-05-04", 2), ("2026-03-16", 5)]
    return " ".join(cal.subtract_working_days(date.fromisoformat(d), n).isoformat() for d, n in cases)


def probe_order_sizes():
    from decimal import Decimal

    from plantwise.items import Item
    from plantwise.lotsizing import order_quantity

    cases = [
        (Item("P1", lot_rule="FOQ", foq=50), 130, None),
        (Item("P2", lot_rule="FOQ", foq=48, min_qty=100), 30, None),
        (Item("P3", min_qty=50, multiple=12), 10, None),
        (Item("P4", lot_rule="EOQ", annual_demand=1000, order_cost=Decimal(30), unit_cost=Decimal("2.4")), 90, None),
        (Item("P5", lot_rule="EOQ", annual_demand=5900, order_cost=Decimal(75), unit_cost=Decimal("12.5"),
              multiple=4), 40, None),
        (Item("P6", lot_rule="POQ", poq_periods=2), 15, [15, 40, 70, 90]),
    ]
    return " ".join(f"{item.id}={order_quantity(item, need, falls)}" for item, need, falls in cases)


def probe_yogurt():
    from plantwise.engine import run_mrp

    ds = _load({
        "calendar": {"holidays": HOLIDAYS},
        "items": [{"id": "YOG", "safety_stock": 10, "lot_rule": "POQ", "poq_periods": 2, "lead_time": 1}],
        "lots": [
            {"id": "Y1", "item": "YOG", "qty": 40, "expiry": "2026-03-09"},
            {"id": "Y2", "item": "YOG", "qty": 35, "expiry": "2026-03-23"},
            {"id": "Y3", "item": "YOG", "qty": 15},
        ],
        "forecasts": _weekly("YOG", [20, 25, 25, 30, 20, 25]),
    })
    rec = run_mrp(ds, START, 6).record("YOG")
    return f"expired={_row(rec.expired)} planned={_row(rec.planned)} on_hand={_row(rec.on_hand)}"


def probe_fence():
    from plantwise.engine import run_mrp

    ds = _load({
        "calendar": {"holidays": HOLIDAYS},
        "items": [{"id": "PUMP", "safety_stock": 5, "lot_rule": "EOQ", "annual_demand": 520, "order_cost": "39",
                   "unit_cost": "64", "lead_time": 2}],
        "lots": [{"id": "P1", "item": "PUMP", "qty": 30}],
        "forecasts": _weekly("PUMP", [10, 10, 10, 10, 10, 10]),
        "orders": [{"id": "S1", "item": "PUMP", "date": "2026-03-03", "qty": 12},
                   {"id": "S2", "item": "PUMP", "date": "2026-03-12", "qty": 4},
                   {"id": "S3", "item": "PUMP", "date": "2026-03-19", "qty": 6}],
    })
    rec = run_mrp(ds, START, 6, fence=2).record("PUMP")
    return f"gross={_row(rec.gross)} planned={_row(rec.planned)} on_hand={_row(rec.on_hand)}"


def probe_trolley():
    from plantwise.engine import run_mrp

    ds = _load({
        "calendar": {"holidays": HOLIDAYS},
        "items": [
            {"id": "TROLLEY", "source": "make", "lead_time": 1},
            {"id": "WHEEL", "source": "make", "lead_time": 1},
            {"id": "BOLT", "multiple": 100},
        ],
        "bom": [
            {"parent": "TROLLEY", "component": "WHEEL", "qty": 4},
            {"parent": "TROLLEY", "component": "BOLT", "qty": 6},
            {"parent": "WHEEL", "component": "BOLT", "qty": 2},
        ],
        "lots": [{"id": "B1", "item": "BOLT", "qty": 250}, {"id": "W1", "item": "WHEEL", "qty": 16}],
        "forecasts": _weekly("TROLLEY", [0, 12, 0, 20]),
    })
    result = run_mrp(ds, START, 4)
    bolt = result.record("BOLT")
    return f"codes={_row(result.codes[i] for i in ('TROLLEY', 'WHEEL', 'BOLT'))} gross={_row(bolt.gross)} planned={_row(bolt.planned)}"


def probe_bulb_switch():
    from plantwise.pegging import pegging_for

    _, result = _lamp_plan()
    parts = []
    for bulb in ("BULB-A", "BULB-B"):
        pegs = [f"{result.horizon.label(b)[-3:]}={qty}" for b, parent, qty in pegging_for(result, bulb) if parent == "DESK"]
        parts.append(f"{bulb} {' '.join(pegs)}")
    return " | ".join(parts)


def probe_lamp_orders():
    from plantwise.report import planned_summary

    _, result = _lamp_plan()
    return planned_summary(result)


def probe_lamp_exceptions():
    _, result = _lamp_plan()
    return " | ".join(result.exceptions)


def probe_glue():
    from plantwise.pegging import pegging_text

    _, result = _lamp_plan()
    rec = result.record("GLUE")
    return f"{pegging_text(result, 'GLUE')} | expired={_row(rec.expired)} planned={_row(rec.planned)}"


def probe_costs():
    from plantwise.costing import rolled_costs

    ds = _load(LAMP_WORKS)
    costs = rolled_costs(ds.items, ds.bom, date(2026, 3, 16))
    return " ".join(f"{k}={costs[k]}" for k in ("SHADE", "DESK", "FLOOR"))


def probe_abc():
    from plantwise.abc import classify, usage_values
    from plantwise.costing import rolled_costs

    ds = _load(LAMP_WORKS)
    costs = rolled_costs(ds.items, ds.bom, date(2026, 3, 16))
    classes = classify(usage_values(ds.items, costs))
    return " ".join(f"{c}:{','.join(sorted(i for i in classes if classes[i] == c))}" for c in "ABC")


def probe_capacity():
    from plantwise.capacity import utilisation

    ds, result = _lamp_plan()
    util = utilisation(result, ds.items, ds.work_centers)
    return " ".join(f"{wc}={_row(row)}" for wc, row in util.items())


PROBES = {
    "release_dates": probe_release_dates,
    "order_sizes": probe_order_sizes,
    "yogurt": probe_yogurt,
    "fence": probe_fence,
    "trolley": probe_trolley,
    "bulb_switch": probe_bulb_switch,
    "lamp_orders": probe_lamp_orders,
    "lamp_exceptions": probe_lamp_exceptions,
    "glue": probe_glue,
    "costs": probe_costs,
    "abc": probe_abc,
    "capacity": probe_capacity,
}


def run_probes():
    _fresh()
    results = {}
    for name, fn in PROBES.items():
        try:
            results[name] = fn()
        except Exception as exc:  # reported, not raised: one probe must not hide the others
            results[name] = f"ERROR: {type(exc).__name__}: {exc}"
    return results


if __name__ == "__main__":
    for key, value in run_probes().items():
        print(f"{key} = {value}")
