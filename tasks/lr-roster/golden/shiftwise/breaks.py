"""Unpaid breaks (SPEC.md section 5)."""

# (shift longer than this many minutes, unpaid break in minutes), longest first
BREAK_RULES = ((600, 45), (360, 30))


def unpaid_break(scheduled_minutes):
    for threshold, minutes in BREAK_RULES:
        if scheduled_minutes > threshold:
            return minutes
    return 0


def paid_minutes(shift):
    scheduled = shift.scheduled_minutes
    return scheduled - unpaid_break(scheduled)


def paid_hours(shift):
    return paid_minutes(shift) / 60
