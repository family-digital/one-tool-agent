"""Datasets from plain dictionaries (SPEC.md section 18)."""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from .bom import Bom, BomLine
from .calendar import WorkCalendar
from .capacity import WorkCenter
from .dates import optional_date, parse_date
from .demand import CustomerOrder, Forecast
from .errors import PlanError
from .inventory import Lot
from .items import LOT_RULES, SOURCES, Item
from .receipts import ScheduledReceipt
from .units import check_unit, dimension


@dataclass
class Dataset:
    items: dict
    bom: Bom
    calendar: WorkCalendar
    lots: list = field(default_factory=list)
    forecasts: list = field(default_factory=list)
    orders: list = field(default_factory=list)
    receipts: list = field(default_factory=list)
    work_centers: dict = field(default_factory=dict)


def _decimal(value, what):
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise PlanError(f"{what}: not a number: {value!r}") from None


def _whole(value, what, minimum=0):
    if isinstance(value, bool) or not isinstance(value, int):
        raise PlanError(f"{what}: expected a whole number, got {value!r}")
    if value < minimum:
        raise PlanError(f"{what}: must be at least {minimum}, got {value}")
    return value


INT_FIELDS = {"lead_time": 0, "safety_stock": 0, "allocated": 0, "foq": 0, "poq_periods": 1, "min_qty": 0,
              "multiple": 1, "annual_demand": 0, "costing_lot": 1}
DECIMAL_FIELDS = ("order_cost", "holding_rate", "unit_cost", "run_labor", "setup_cost", "overhead_rate",
                  "run_hours", "setup_hours")


def load_item(raw):
    if "id" not in raw:
        raise PlanError(f"item {raw!r}: missing id")
    item_id = str(raw["id"])
    where = f"item {item_id}"
    known = {"id", "description", "unit", "source", "lot_rule", "work_center", *INT_FIELDS, *DECIMAL_FIELDS}
    unknown = sorted(set(raw) - known)
    if unknown:
        raise PlanError(f"{where}: unknown field {unknown[0]!r}")
    kw = {"id": item_id, "description": str(raw.get("description", ""))}
    kw["unit"] = check_unit(raw.get("unit", "ea"), f"{where}.unit")
    kw["source"] = raw.get("source", "buy")
    if kw["source"] not in SOURCES:
        raise PlanError(f"{where}.source: must be one of {', '.join(SOURCES)}, got {kw['source']!r}")
    kw["lot_rule"] = str(raw.get("lot_rule", "L4L")).upper()
    if kw["lot_rule"] not in LOT_RULES:
        raise PlanError(f"{where}.lot_rule: unknown rule {raw.get('lot_rule')!r}")
    for name, minimum in INT_FIELDS.items():
        if name in raw:
            kw[name] = _whole(raw[name], f"{where}.{name}", minimum)
    for name in DECIMAL_FIELDS:
        if name in raw:
            kw[name] = _decimal(raw[name], f"{where}.{name}")
    if kw["lot_rule"] == "FOQ" and kw.get("foq", 0) < 1:
        raise PlanError(f"{where}.foq: an FOQ item needs foq of at least 1")
    kw["work_center"] = raw.get("work_center")
    return Item(**kw)


def load_bom_line(raw, n, items):
    where = f"bom line {n}"
    for key in ("parent", "component", "qty"):
        if key not in raw:
            raise PlanError(f"{where}: missing {key}")
    parent, component = str(raw["parent"]), str(raw["component"])
    for role, item_id in (("parent", parent), ("component", component)):
        if item_id not in items:
            raise PlanError(f"{where}.{role}: unknown item {item_id!r}")
    if parent == component:
        raise PlanError(f"{where}: {parent} cannot use itself")
    qty = _decimal(raw["qty"], f"{where}.qty")
    if qty <= 0:
        raise PlanError(f"{where}.qty: must be positive")
    unit = raw.get("unit")
    if unit is not None:
        check_unit(unit, f"{where}.unit")
        if dimension(unit) != dimension(items[component].unit):
            raise PlanError(f"{where}.unit: {unit} cannot measure {component} (stocked in {items[component].unit})")
    scrap = _decimal(raw.get("scrap_pct", 0), f"{where}.scrap_pct")
    if not 0 <= scrap < 100:
        raise PlanError(f"{where}.scrap_pct: must be from 0 to below 100")
    valid_from = optional_date(raw.get("valid_from"), f"{where}.valid_from")
    valid_to = optional_date(raw.get("valid_to"), f"{where}.valid_to")
    if valid_from and valid_to and valid_to <= valid_from:
        raise PlanError(f"{where}: valid_to must be after valid_from")
    return BomLine(parent, component, qty, unit, scrap, valid_from, valid_to)


def _dated(raw, what, items, cls, with_id):
    where = f"{what} {raw.get('id', '?')}" if with_id else what
    item_id = str(raw.get("item", ""))
    if item_id not in items:
        raise PlanError(f"{where}.item: unknown item {item_id!r}")
    when = parse_date(raw.get("date"), f"{where}.date")
    qty = _whole(raw.get("qty"), f"{where}.qty", 0)
    if with_id:
        return cls(str(raw.get("id", "?")), item_id, when, qty)
    return cls(item_id, when, qty)


def load_dataset(raw):
    """A ``Dataset`` from a dictionary (see SPEC.md section 18)."""
    items = {}
    for entry in raw.get("items", []):
        item = load_item(entry)
        if item.id in items:
            raise PlanError(f"item {item.id}: duplicate id")
        items[item.id] = item
    lines = [load_bom_line(entry, n, items) for n, entry in enumerate(raw.get("bom", []), 1)]
    cal_raw = raw.get("calendar", {})
    calendar = WorkCalendar(cal_raw.get("holidays", ()), cal_raw.get("workdays", ("mon", "tue", "wed", "thu", "fri")))
    lots = []
    for entry in raw.get("lots", []):
        where = f"lot {entry.get('id', '?')}"
        item_id = str(entry.get("item", ""))
        if item_id not in items:
            raise PlanError(f"{where}.item: unknown item {item_id!r}")
        status = entry.get("status", "ok")
        if status not in ("ok", "hold"):
            raise PlanError(f"{where}.status: must be ok or hold")
        lots.append(Lot(str(entry.get("id", "?")), item_id, _whole(entry.get("qty"), f"{where}.qty"),
                        optional_date(entry.get("expiry"), f"{where}.expiry"), status))
    forecasts = [_dated(e, "forecast", items, Forecast, False) for e in raw.get("forecasts", [])]
    orders = [_dated(e, "order", items, CustomerOrder, True) for e in raw.get("orders", [])]
    receipts = [_dated(e, "receipt", items, ScheduledReceipt, True) for e in raw.get("receipts", [])]
    work_centers = {}
    for entry in raw.get("work_centers", []):
        wc = WorkCenter(str(entry["id"]), _decimal(entry.get("hours_per_day", 8), f"work center {entry['id']}.hours_per_day"))
        work_centers[wc.id] = wc
    for item in items.values():
        if item.work_center and item.work_center not in work_centers:
            raise PlanError(f"item {item.id}.work_center: unknown work center {item.work_center!r}")
    return Dataset(items, Bom(lines), calendar, lots, forecasts, orders, receipts, work_centers)
