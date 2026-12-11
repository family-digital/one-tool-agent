"""Retries after a failed payment (SPEC.md section 10)."""

from dataclasses import dataclass
from datetime import date, timedelta

RETRY_OFFSETS = (3, 7, 14)


@dataclass
class RetryAttempt:
    invoice_number: str
    subscription_id: str
    attempt: int
    due: date
    final: bool
    outcome: str | None = None


class Dunning:
    def __init__(self, offsets=RETRY_OFFSETS):
        self.offsets = tuple(offsets)
        self.attempts = []

    def payment_failed(self, invoice, sub, on):
        """Schedule the retries for ``invoice`` and mark the subscription past due."""
        if any(a.invoice_number == invoice.number and a.outcome is None for a in self.attempts):
            return []
        sub.set_status("past_due")
        scheduled = []
        for n, offset in enumerate(self.offsets, start=1):
            attempt = RetryAttempt(
                invoice_number=invoice.number,
                subscription_id=sub.id,
                attempt=n,
                due=on + timedelta(days=offset),
                final=n == len(self.offsets),
            )
            scheduled.append(attempt)
        self.attempts.extend(scheduled)
        return scheduled

    def due(self, on):
        pending = [a for a in self.attempts if a.outcome is None and a.due <= on]
        return sorted(pending, key=lambda a: (a.due, a.invoice_number, a.attempt))

    def resolve(self, attempt, success, sub):
        attempt.outcome = "succeeded" if success else "failed"
        if success:
            for other in self.attempts:
                if other.invoice_number == attempt.invoice_number and other.outcome is None:
                    other.outcome = "skipped"
            sub.set_status("active")
        elif attempt.final:
            sub.set_status("unpaid")

    def schedule_for(self, invoice_number):
        return [a for a in self.attempts if a.invoice_number == invoice_number]
