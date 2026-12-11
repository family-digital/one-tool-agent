"""Text renderings of plans."""

ROW_ORDER = ("gross", "receipts", "expired", "on hand", "planned", "releases")


def record_table(result, item_id, width=6):
    """The item's MRP record as aligned text lines."""
    rec = result.record(item_id)
    horizon = result.horizon
    head = " " * 10 + "".join(label[-3:].rjust(width) for label in horizon.labels())
    lines = [f"{item_id} (on hand {rec.start_on_hand})", head]
    for name, row in rec.rows().items():
        lines.append(name.ljust(10) + "".join(str(v).rjust(width) for v in row))
    return lines


def row_text(values):
    return ",".join(str(v) for v in values)


def planned_summary(result):
    """``item:bucket=qty`` for every planned order receipt, in planning order."""
    parts = []
    for order in result.planned_orders():
        parts.append(f"{order.item}:{result.horizon.label(order.bucket)[-3:]}={order.qty}")
    return " ".join(parts)


def release_summary(result):
    """``item@release date=qty`` for every planned order, in planning order."""
    return " ".join(f"{o.item}@{o.release.isoformat()}={o.qty}" for o in result.planned_orders())
