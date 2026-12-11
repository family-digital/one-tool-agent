"""Grading an agent's final reply against a task's answer. Pure.

The reply must end with a line `ANSWER: <value>`; the last such line is
read. A task's `check` says how the value is compared:

- `exact`: the strings, whitespace trimmed (`case_sensitive`, default true);
- `number`: a float within `abs_tol` or `rel_tol` of the answer (commas and a
  trailing `%` are dropped);
- `set`: comma-separated items, order ignored;
- `list`: comma-separated items, order kept;
- `json`: the parsed values equal;
- `parts`: the value is a JSON object, and each of the answer's parts (an
  object too) is compared under its own check (`parts`: name -> check). The
  run is correct when every part is; its `score` is the share of parts right.
"""

from __future__ import annotations

import json
import math
import re
from collections.abc import Mapping
from typing import Any

ANSWER_LINE = re.compile(r"^\s*[*_]*\s*ANSWER\s*[*_]*\s*:\s*[*_]*\s*(.*?)\s*$", re.MULTILINE)
CHECKS = frozenset({"exact", "number", "set", "list", "json", "parts"})


def answer_of(reply: str) -> str | None:
    """The value on the reply's last `ANSWER:` line, or None when it has none.
    Markdown the model may wrap it in (bold, backticks) is taken off."""
    found = ANSWER_LINE.findall(reply or "")
    if not found:
        return None
    return found[-1].strip().strip("`").strip("*").strip()


def _items(value: str, case_sensitive: bool) -> list[str]:
    items = [part.strip() for part in value.strip().strip("[]{}()").split(",")]
    items = [item.strip("'\"") for item in items if item]
    return items if case_sensitive else [item.lower() for item in items]


def _number(value: str) -> float | None:
    cleaned = value.replace(",", "").replace("_", "").strip().rstrip("%").strip()
    try:
        number = float(cleaned)
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _text(value: Any) -> str:
    """A part's value as the checks read it: a list as comma-separated items."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return ",".join(_text(v) for v in value)
    return json.dumps(value)


def score(given: str | None, expected: Any, check: Mapping[str, Any]) -> float:
    """The share of the answer `given` gets right: for `parts`, the parts
    right over the parts asked; otherwise 1.0 or 0.0. Raises `ValueError` for
    a check this module does not know, or a `parts` check that names no
    part or a part the answer lacks."""
    if check.get("type") != "parts":
        return 1.0 if correct(given, expected, check) else 0.0
    parts = check.get("parts")
    want = expected if isinstance(expected, Mapping) else json.loads(str(expected))
    if not isinstance(parts, Mapping) or not parts or set(parts) - set(want):
        raise ValueError("check.parts: a check for each named part of the answer, and only for those")
    try:
        got = json.loads(given) if given is not None else None
    except ValueError:
        got = None
    if not isinstance(got, Mapping):
        return 0.0
    right = sum(1 for name, sub in parts.items() if name in got and correct(_text(got[name]), _text(want[name]), sub))
    return right / len(parts)


def correct(given: str | None, expected: Any, check: Mapping[str, Any]) -> bool:
    """Whether `given` matches `expected` under `check`. Raises `ValueError`
    for a check this module does not know, naming it."""
    kind = check.get("type", "exact")
    if kind not in CHECKS:
        raise ValueError(f"check.type {kind!r} is not one of {', '.join(sorted(CHECKS))}")
    if given is None:
        return False
    if kind == "parts":
        return score(given, expected, check) == 1.0
    expected = expected if isinstance(expected, str) else json.dumps(expected)
    case_sensitive = bool(check.get("case_sensitive", True))
    if kind == "exact":
        a, b = given.strip(), str(expected).strip()
        return a == b if case_sensitive else a.lower() == b.lower()
    if kind == "number":
        got, want = _number(given), _number(str(expected))
        if got is None or want is None:
            return False
        abs_tol = float(check.get("abs_tol") or 0)
        rel_tol = float(check.get("rel_tol") or 0)
        return math.isclose(got, want, abs_tol=abs_tol, rel_tol=rel_tol) or got == want
    if kind == "set":
        return sorted(_items(given, case_sensitive)) == sorted(_items(str(expected), case_sensitive))
    if kind == "list":
        return _items(given, case_sensitive) == _items(str(expected), case_sensitive)
    try:
        return json.loads(given) == json.loads(str(expected))
    except ValueError:
        return False


def grade(reply: str, task: Mapping[str, Any]) -> dict[str, Any]:
    """`{"given", "correct", "score"}` for a reply to `task` (its `answer`
    and `check`)."""
    given = answer_of(reply)
    check = task.get("check") or {}
    share = score(given, task["answer"], check)
    return {"given": given, "correct": share == 1.0, "score": share}
