"""Where a component's dependent demand comes from (SPEC.md section 13)."""


def pegging_for(result, component):
    """``[(bucket, parent, qty)]`` sorted by bucket then parent, quantities of equal pairs summed."""
    totals = {}
    for peg in result.pegs:
        if peg.component == component:
            key = (peg.bucket, peg.parent)
            totals[key] = totals.get(key, 0) + peg.qty
    return [(bucket, parent, qty) for (bucket, parent), qty in sorted(totals.items())]


def pegging_text(result, component):
    horizon = result.horizon
    return " ".join(f"{horizon.label(b)}:{parent}={qty}" for b, parent, qty in pegging_for(result, component))


def top_level_sources(result, component):
    """Items with code 0 whose orders lead, through any number of levels, to ``component``."""
    parents = {}
    for peg in result.pegs:
        parents.setdefault(peg.component, set()).add(peg.parent)
    seen = set()
    stack = [component]
    tops = set()
    while stack:
        item = stack.pop()
        for parent in parents.get(item, ()):
            if parent in seen:
                continue
            seen.add(parent)
            if result.codes.get(parent) == 0:
                tops.add(parent)
            stack.append(parent)
    return sorted(tops)
