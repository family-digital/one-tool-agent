"""Invoice numbers: ``PREFIX-YYYY-NNNNN`` (SPEC.md section 9)."""

import re

NUMBER_RE = re.compile(r"^(?P<prefix>[A-Z][A-Z0-9]*)-(?P<year>\d{4})-(?P<seq>\d{5})$")


class InvoiceNumberer:
    def __init__(self):
        self._counters = {}

    def next(self, prefix, on):
        key = (prefix, on.year)
        seq = self._counters.get(key, 0) + 1
        self._counters[key] = seq
        return f"{prefix}-{on.year}-{seq:05d}"

    def peek(self, prefix, year):
        return self._counters.get((prefix, year), 0)


def parse_number(number):
    m = NUMBER_RE.match(number)
    if not m:
        raise ValueError(f"not an invoice number: {number!r}")
    return m.group("prefix"), int(m.group("year")), int(m.group("seq"))
