"""Checks a dataset for gaps that make a plan or a cost doubtful."""


def audit(ds):
    """``[message]`` sorted: one per problem found."""
    out = []
    used = {line.component for line in ds.bom.lines}
    demanded = {f.item for f in ds.forecasts} | {o.item for o in ds.orders}
    for item_id, item in sorted(ds.items.items()):
        has_bill = ds.bom.has_lines(item_id)
        if item.is_made and not has_bill:
            out.append(f"{item_id}: made item without bill lines")
        if not item.is_made and has_bill:
            out.append(f"{item_id}: bought item has bill lines")
        if not item.is_made and item.unit_cost <= 0:
            out.append(f"{item_id}: bought item without unit cost")
        if item_id not in used and item_id not in demanded:
            out.append(f"{item_id}: no demand and used by no bill")
        if item.lot_rule == "POQ" and item.poq_periods == 1:
            out.append(f"{item_id}: POQ over one period is lot-for-lot")
        if item.min_qty and item.multiple > 1 and item.min_qty % item.multiple:
            out.append(f"{item_id}: minimum {item.min_qty} is not a multiple of {item.multiple}")
    for lot in ds.lots:
        if lot.status == "hold":
            out.append(f"{lot.item}: lot {lot.id} on hold")
    return sorted(out)


def expired_before(ds, start):
    """Lots (``ok``) that expire on or before ``start``, as ``item/lot``."""
    return sorted(f"{lot.item}/{lot.id}" for lot in ds.lots
                  if lot.status == "ok" and lot.expiry is not None and lot.expiry <= start)
