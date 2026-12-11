"""Rosters to and from simple CSV text (``shift_id,employee_id`` rows)."""

import csv
import io

from .errors import DataError
from .models import Roster

HEADER = ["shift_id", "employee_id"]


def roster_to_csv(roster):
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(HEADER)
    for shift_id in sorted(roster.assignments):
        for emp_id in roster.assignments[shift_id]:
            writer.writerow([shift_id, emp_id])
    return buf.getvalue()


def roster_from_csv(text, dataset=None):
    reader = csv.reader(io.StringIO(text))
    rows = list(reader)
    if not rows or [c.strip() for c in rows[0]] != HEADER:
        raise DataError(f"roster CSV must start with the header {','.join(HEADER)}")
    roster = Roster()
    for n, row in enumerate(rows[1:], start=2):
        if not row or not any(cell.strip() for cell in row):
            continue
        if len(row) != 2:
            raise DataError(f"roster CSV line {n}: expected 2 fields, got {len(row)}")
        shift_id, emp_id = (cell.strip() for cell in row)
        if dataset is not None:
            if shift_id not in dataset.shifts:
                raise DataError(f"roster CSV line {n}: unknown shift {shift_id!r}")
            if emp_id not in dataset.employees:
                raise DataError(f"roster CSV line {n}: unknown employee {emp_id!r}")
        roster.add(shift_id, emp_id)
    return roster
