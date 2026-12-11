"""Common pieces of the rules."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Violation:
    rule: str
    employee_id: str
    shift_id: str
    date: date
    detail: str

    def sort_key(self):
        return (self.date, self.employee_id, self.rule, self.shift_id)

    def short(self):
        return f"{self.rule}:{self.employee_id}:{self.shift_id}"


class Rule:
    """A hard rule.  ``check`` returns None or a sentence saying what is wrong."""

    id = "rule"

    def check(self, emp, shift, others, calendar):
        raise NotImplementedError

    def __repr__(self):
        return f"<{type(self).__name__} {self.id}>"
