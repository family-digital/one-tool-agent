"""A log of manual roster edits, replayable on a copy of the roster."""

from dataclasses import dataclass, field

from .errors import RosterError


@dataclass(frozen=True)
class Edit:
    action: str
    shift_id: str
    employee_id: str
    note: str = ""


@dataclass
class AuditLog:
    edits: list = field(default_factory=list)

    def record(self, action, shift_id, employee_id, note=""):
        if action not in ("add", "remove"):
            raise RosterError(f"unknown edit action {action!r}")
        edit = Edit(action, shift_id, employee_id, note)
        self.edits.append(edit)
        return edit

    def replay(self, roster):
        out = roster.copy()
        for edit in self.edits:
            if edit.action == "add":
                out.add(edit.shift_id, edit.employee_id)
            elif edit.employee_id in out.employees_on(edit.shift_id):
                out.remove(edit.shift_id, edit.employee_id)
            else:
                raise RosterError(f"cannot remove {edit.employee_id} from {edit.shift_id}: not on it")
        return out

    def lines(self):
        return [f"{e.action} {e.employee_id} {e.shift_id}" + (f" ({e.note})" if e.note else "") for e in self.edits]
