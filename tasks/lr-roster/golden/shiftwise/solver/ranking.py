"""Order in which eligible employees are offered a slot."""

from ..weeks import week_key


def rank_key(state, emp, shift):
    """Fewest paid minutes already in that pay week, then most senior, then id."""
    return (state.week_minutes(emp.id, week_key(shift.date)), -emp.seniority, emp.id)


def rank(state, candidates, shift):
    return sorted(candidates, key=lambda emp: rank_key(state, emp, shift))
