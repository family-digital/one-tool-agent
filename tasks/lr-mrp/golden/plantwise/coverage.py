"""How long the stock on hand lasts."""


def weeks_of_cover(record):
    """Whole buckets whose gross requirements the start on hand covers, without receipts or planned orders."""
    left = record.start_on_hand
    weeks = 0
    for need in record.gross:
        if need > left:
            break
        left -= need
        weeks += 1
    return weeks


def cover_report(result):
    """``{item: weeks of cover}`` in planning order."""
    from .lowlevel import planning_order

    return {item_id: weeks_of_cover(result.records[item_id]) for item_id in planning_order(result.codes)}


def short_items(result, weeks):
    """Items whose stock covers fewer than ``weeks`` buckets, sorted."""
    return sorted(item_id for item_id, cover in cover_report(result).items() if cover < weeks)
