"""Bills of material (SPEC.md section 5)."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass
class BomLine:
    parent: str
    component: str
    qty: Decimal
    unit: str | None = None
    scrap_pct: Decimal = Decimal(0)
    valid_from: object = None
    valid_to: object = None

    def effective(self, on):
        """True when the line applies on date ``on`` (SPEC.md 5)."""
        if self.valid_from is not None and on < self.valid_from:
            return False
        if self.valid_to is not None and on >= self.valid_to:
            return False
        return True


class Bom:
    def __init__(self, lines=()):
        self.lines = list(lines)
        self._by_parent = {}
        self._by_component = {}
        for line in self.lines:
            self._by_parent.setdefault(line.parent, []).append(line)
            self._by_component.setdefault(line.component, []).append(line)

    def lines_for(self, parent, on):
        """The parent's lines effective on date ``on``, in file order."""
        return [line for line in self._by_parent.get(parent, []) if line.effective(on)]

    def all_lines_for(self, parent):
        return list(self._by_parent.get(parent, []))

    def has_lines(self, parent):
        return parent in self._by_parent

    def parents(self, component):
        """Every item with a line (at any date) that uses ``component``, sorted."""
        return sorted({line.parent for line in self._by_component.get(component, [])})

    def components(self, parent):
        return sorted({line.component for line in self._by_parent.get(parent, [])})

    def where_used(self, component, on):
        """``[(parent, qty, unit)]`` of lines using ``component`` that are effective on ``on``."""
        return [
            (line.parent, line.qty, line.unit)
            for line in self._by_component.get(component, [])
            if line.effective(on)
        ]
