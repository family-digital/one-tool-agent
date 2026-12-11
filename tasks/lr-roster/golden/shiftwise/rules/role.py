from .base import Rule


class RoleMatch(Rule):
    id = "role"

    def check(self, emp, shift, others, calendar):
        if shift.role not in emp.roles:
            return f"{emp.id} does not hold role {shift.role}"
        return None
