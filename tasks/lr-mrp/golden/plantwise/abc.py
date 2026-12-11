"""ABC classification by annual usage value (SPEC.md section 15)."""

from decimal import Decimal

A_SHARE = Decimal("0.80")
B_SHARE = Decimal("0.95")


def usage_values(items, costs):
    """``{item: annual demand x cost}``."""
    return {item_id: Decimal(items[item_id].annual_demand) * costs[item_id] for item_id in items}


def classify(values, a_share=A_SHARE, b_share=B_SHARE):
    """``{item: "A" | "B" | "C"}``, items ranked by value, highest first, ties by id (SPEC.md 15)."""
    total = sum(values.values(), Decimal(0))
    ranked = sorted(values.items(), key=lambda kv: (-kv[1], kv[0]))
    out = {}
    before = Decimal(0)
    for item_id, value in ranked:
        share = before / total if total else Decimal(0)
        if share < a_share:
            out[item_id] = "A"
        elif share < b_share:
            out[item_id] = "B"
        else:
            out[item_id] = "C"
        before += value
    return out


def class_counts(classes):
    counts = {"A": 0, "B": 0, "C": 0}
    for c in classes.values():
        counts[c] += 1
    return counts
