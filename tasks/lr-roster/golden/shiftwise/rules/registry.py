from .available import Availability
from .consecutive import MaxConsecutiveDays
from .daily import OneShiftPerDay
from .hours import WeeklyHours
from .minors import MinorLimits
from .rest import MinRest
from .role import RoleMatch

DEFAULT_RULES = (
    RoleMatch(),
    Availability(),
    OneShiftPerDay(),
    MinRest(),
    MaxConsecutiveDays(),
    WeeklyHours(),
    MinorLimits(),
)

RULE_IDS = tuple(rule.id for rule in DEFAULT_RULES)


def rule_by_id(rule_id):
    for rule in DEFAULT_RULES:
        if rule.id == rule_id:
            return rule
    raise KeyError(rule_id)


def check_all(emp, shift, others, calendar, rules=DEFAULT_RULES):
    """[(rule id, detail)] of every rule ``shift`` would break, in rule order."""
    broken = []
    for rule in rules:
        detail = rule.check(emp, shift, others, calendar)
        if detail:
            broken.append((rule.id, detail))
    return broken
