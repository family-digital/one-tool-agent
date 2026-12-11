"""Soft preferences: scored, never enforced.

An employee may list preferred sites, preferred days off (weekday names) and
whether they like nights.  A roster's score for an employee is the sum, over
their shifts, of:

* +2 when the shift's site is preferred (when they listed any sites),
* -3 when the shift's date falls on a preferred day off,
* -1 for a shift with night minutes when they do not like nights,
  +1 when they do.
"""

from dataclasses import dataclass, field

from .clock import night_overlap_minutes
from .holidays import WEEKDAY_NAMES
from .validate import shifts_by_employee


@dataclass
class Preference:
    sites: frozenset = frozenset()
    days_off: frozenset = frozenset()
    likes_nights: bool | None = None


@dataclass
class PreferenceBook:
    prefs: dict = field(default_factory=dict)

    @classmethod
    def from_dict(cls, raw):
        book = cls()
        for emp_id, p in raw.items():
            days = frozenset(WEEKDAY_NAMES.index(str(d).lower()[:3]) for d in p.get("days_off", ()))
            book.prefs[emp_id] = Preference(frozenset(p.get("sites", ())), days, p.get("likes_nights"))
        return book

    def shift_score(self, emp_id, shift):
        pref = self.prefs.get(emp_id)
        if pref is None:
            return 0
        score = 0
        if pref.sites and shift.site in pref.sites:
            score += 2
        if shift.date.weekday() in pref.days_off:
            score -= 3
        if pref.likes_nights is not None:
            start, end = shift.window()
            if night_overlap_minutes(start, end) > 0:
                score += 1 if pref.likes_nights else -1
        return score

    def scores(self, dataset, roster):
        out = {}
        for emp_id, shifts in shifts_by_employee(dataset, roster).items():
            out[emp_id] = sum(self.shift_score(emp_id, s) for s in shifts)
        return dict(sorted(out.items()))

    def unhappiest(self, dataset, roster, n=3):
        ranked = sorted(self.scores(dataset, roster).items(), key=lambda kv: (kv[1], kv[0]))
        return ranked[:n]
