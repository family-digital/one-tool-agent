"""Plans as rows for spreadsheets."""

import csv
import io

HEADER = ("item", "row")


def record_rows(result):
    """Header plus one row per item and record row, in planning order."""
    from .lowlevel import planning_order

    labels = result.horizon.labels()
    rows = [list(HEADER) + labels]
    for item_id in planning_order(result.codes):
        for name, values in result.records[item_id].rows().items():
            rows.append([item_id, name] + list(values))
    return rows


def to_csv(rows):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    for row in rows:
        writer.writerow(row)
    return buf.getvalue()


def orders_rows(result):
    rows = [["item", "qty", "due", "release", "release week"]]
    for order in result.planned_orders():
        rows.append([order.item, order.qty, order.due.isoformat(), order.release.isoformat(),
                     result.horizon.label(order.release_bucket)])
    return rows
