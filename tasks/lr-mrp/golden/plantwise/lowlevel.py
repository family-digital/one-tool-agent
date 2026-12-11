"""Low-level codes and planning order (SPEC.md section 6)."""

from .errors import PlanError


def low_level_codes(item_ids, bom):
    """``{item: low-level code}`` for every item (SPEC.md 6)."""
    codes = {}
    visiting = []

    def code(item):
        if item in codes:
            return codes[item]
        if item in visiting:
            path = " -> ".join(visiting[visiting.index(item):] + [item])
            raise PlanError(f"bill of material cycle: {path}")
        visiting.append(item)
        parents = bom.parents(item)
        value = max(code(p) + 1 for p in parents) if parents else 0
        visiting.pop()
        codes[item] = value
        return value

    for item in sorted(item_ids):
        code(item)
    return codes


def planning_order(codes):
    """Items in the order they are planned: by code, then by id."""
    return sorted(codes, key=lambda item: (codes[item], item))


def levels(codes):
    """``{code: [items]}`` for reports."""
    out = {}
    for item in planning_order(codes):
        out.setdefault(codes[item], []).append(item)
    return out
