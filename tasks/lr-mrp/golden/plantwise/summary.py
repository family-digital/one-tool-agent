"""A one-page text summary of a plan."""

from .lowlevel import levels


def plan_summary(result, items):
    lines = [f"plan {result.horizon.label(0)} .. {result.horizon.label(result.horizon.weeks - 1)}"]
    for code, ids in levels(result.codes).items():
        lines.append(f"level {code}: {', '.join(ids)}")
    for code, ids in levels(result.codes).items():
        for item_id in ids:
            rec = result.records[item_id]
            item = items[item_id]
            orders = len(rec.orders)
            lines.append(
                f"{item_id:<8} {item.describe_rule():<8} orders={orders:<2} qty={rec.total_planned():<5} "
                f"end={rec.on_hand[-1]}"
            )
    lines.append(f"exceptions: {len(result.exceptions)}")
    return lines
