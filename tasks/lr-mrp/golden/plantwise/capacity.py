"""Rough-cut capacity from planned orders (SPEC.md section 17)."""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal


@dataclass
class WorkCenter:
    id: str
    hours_per_day: Decimal


def load_by_bucket(result, items):
    """``{work center: [hours per bucket]}``: each planned order loads setup plus run hours in its release bucket."""
    weeks = result.horizon.weeks
    load = {}
    for order in result.planned_orders():
        item = items[order.item]
        if not item.work_center:
            continue
        hours = load.setdefault(item.work_center, [Decimal(0)] * weeks)
        hours[order.release_bucket] += item.setup_hours + item.run_hours * order.qty
    return load


def available_hours(work_center, horizon):
    return [work_center.hours_per_day * horizon.working_days(t) for t in range(horizon.weeks)]


def utilisation(result, items, work_centers):
    """``{work center: [percent per bucket]}``, percents rounded to one decimal."""
    load = load_by_bucket(result, items)
    out = {}
    for wc_id in sorted(load):
        wc = work_centers[wc_id]
        avail = available_hours(wc, result.horizon)
        row = []
        for used, have in zip(load[wc_id], avail):
            pct = Decimal(0) if have == 0 else used * 100 / have
            row.append(pct.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))
        out[wc_id] = row
    return out


def overloads(result, items, work_centers):
    """``[(work center, bucket label, percent)]`` for buckets loaded above 100%."""
    horizon = result.horizon
    out = []
    for wc_id, row in utilisation(result, items, work_centers).items():
        for t, pct in enumerate(row):
            if pct > 100:
                out.append((wc_id, horizon.label(t), pct))
    return out
