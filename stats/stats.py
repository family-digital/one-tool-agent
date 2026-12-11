"""The statistics of the runs: each arm's summary, and paired comparisons of
one arm against another.

The comparisons are the experiment's `report.py`, as the Freehand paper
tests (its Appendix G): runs paired by task and round; the score difference
with a 95% bootstrap interval over tasks and a sign-flip permutation p; cost
and time as the geometric mean over tasks of one arm's over the other's (each
task's rounds' log ratios averaged first), with an interval and p on the
logarithms.

**The same numbers as `report.py`.** One generator, seeded with `SEED`,
serves every comparison of a report in turn (`compare_all`), and each draws
in the order `report.py` drew: the score's interval and p, then the cost's,
then the time's. So a comparison's interval depends on the comparisons drawn
before it from the same generator, and on the order of the runs: a model's
pairs are taken in the order their task and round first appear among its
runs, and the bootstrap resamples tasks in that order. Given the runs in the
order `report.py` read them and the arms in the order it took them (sorted
by their recorded names), these functions give its numbers bit for bit, but
for the time ratios, which may differ in a float's last bit: they divide
minutes, where `report.py` divided the seconds they were made from.

Stdlib only. Every function is pure but `load_runs`, which reads a file.
"""

from __future__ import annotations

import csv
import json
import math
import random
import statistics
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

SEED = 20261208
BOOTSTRAP = 20_000
FLIPS = 50_000
MODEL_ORDER = ("opus", "sonnet", "haiku")
"""The order `report.py` took models in (its price table's); a model not
named here comes after these, by name."""
LONG_PREFIXES = ("li-", "lb-", "lr-")
"""The long tasks' ids begin with one of these; every other task is short."""

Run = dict[str, Any]

TEXT_COLUMNS = (
    "study",
    "batch",
    "tasks",
    "task",
    "category",
    "difficulty",
    "arm",
    "original_arm",
    "variant",
    "model",
    "via",
    "state",
    "given",
)
INT_COLUMNS = (
    "line",
    "round",
    "model_calls",
    "input_tokens",
    "cached_input_tokens",
    "cache_write_tokens",
    "output_tokens",
    "transcript_edits",
)
FLOAT_COLUMNS = ("score", "cost_usd", "billed_usd", "minutes")
BOOL_COLUMNS = (
    "correct",
    "first_call_help",
    "asked_without_tool",
    "saw_task_file",
    "read_task_file",
    "asked_model_handle",
)
REQUIRED = ("task", "model", "arm")
"""The columns a run cannot be read without. Every other column may be
absent or blank, and is then None (`round` is then 1, `tasks` follows from
the task's id, `correct` from the score, `minutes` from `elapsed_s`)."""


# -- loading ------------------------------------------------------------------------


def task_set(task: str) -> str:
    """`long` for a long task's id (`li-`, `lb-`, `lr-`), `short` for any other."""
    return "long" if task.startswith(LONG_PREFIXES) else "short"


def _value(raw: Any, column: str, where: str) -> Any:
    """`raw` as its column's type: None for an absent or blank value."""
    if raw is None or raw == "":
        return None
    try:
        if column in INT_COLUMNS:
            if isinstance(raw, bool) or (isinstance(raw, float) and not raw.is_integer()):
                raise ValueError
            return int(raw)
        if column in FLOAT_COLUMNS:
            if isinstance(raw, bool):
                raise ValueError
            return float(raw)
        if column in BOOL_COLUMNS:
            if isinstance(raw, bool):
                return raw
            if str(raw).lower() in ("true", "false"):
                return str(raw).lower() == "true"
            raise ValueError
    except ValueError:
        kind = "a whole number" if column in INT_COLUMNS else "a number" if column in FLOAT_COLUMNS else "true or false"
        raise ValueError(f"{where}: column {column!r} is {raw!r}, which is not {kind}") from None
    return str(raw)


def normalise(raw: Mapping[str, Any], where: str) -> Run:
    """A run from one row as read (a CSV row's strings, or a JSON object),
    every known column as its type and every absent one None, with any other
    field kept as it was. `where` names the row in an error. Raises
    `ValueError` for a row missing a required column, or a value not of its
    column's type, naming the row and the column."""
    missing = [c for c in REQUIRED if raw.get(c) in (None, "")]
    if missing:
        raise ValueError(f"{where}: no value in the required column(s) {', '.join(missing)}")
    run: Run = dict(raw)
    for column in (*TEXT_COLUMNS, *INT_COLUMNS, *FLOAT_COLUMNS, *BOOL_COLUMNS):
        run[column] = _value(raw.get(column), column, where)
    if run["round"] is None:
        run["round"] = 1
    if run["tasks"] is None:
        run["tasks"] = task_set(run["task"])
    if run["minutes"] is None and raw.get("elapsed_s") not in (None, ""):
        run["minutes"] = _value(raw["elapsed_s"], "minutes", where) / 60
    if run["correct"] is None and run["score"] is not None:
        run["correct"] = run["score"] == 1.0
    return run


def load_runs(path: Path) -> list[Run]:
    """The runs in `path`, in the file's order: a `.csv` with a header row
    (as `results/original/export.py` writes), or a `.jsonl` of one JSON
    object per line (as the harness writes `runs.jsonl`). Raises
    `ValueError` naming the file and the line for a row that cannot be read,
    and for a file of any other kind."""
    if not path.is_file():
        raise ValueError(f"{path}: no such file of runs")
    if path.suffix == ".csv":
        with path.open(newline="", encoding="utf-8") as f:
            return [normalise(row, f"{path} line {n}") for n, row in enumerate(csv.DictReader(f), start=2)]
    if path.suffix == ".jsonl":
        runs = []
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except ValueError as e:
                raise ValueError(f"{path} line {n}: not a JSON object ({e})") from None
            if not isinstance(row, dict):
                raise ValueError(f"{path} line {n}: a {type(row).__name__}, not a JSON object")
            runs.append(normalise(row, f"{path} line {n}"))
        return runs
    raise ValueError(f"{path}: runs are read from a .csv or a .jsonl, not a {path.suffix or 'file without a suffix'}")


# -- summaries ----------------------------------------------------------------------


def mean(values: Iterable[float]) -> float:
    """The mean of `values`, NaN when there are none."""
    got = list(values)
    return statistics.fmean(got) if got else math.nan


def _present(runs: Iterable[Run], column: str) -> list[float]:
    return [r[column] for r in runs if r.get(column) is not None]


@dataclass(frozen=True)
class Summary:
    """One arm's runs on one task set and model: means are per run, over the
    runs that recorded the value."""

    tasks: str
    model: str
    arm: str
    runs: int
    solved: int
    score: float
    cost_usd: float
    minutes: float
    model_calls: float
    input_tokens: float
    output_tokens: float
    edited: int | None
    """How many runs edited their transcript; None when no run recorded its edits (an arm without one)."""

    @property
    def input_per_call(self) -> float:
        """The mean input tokens over the mean calls, as the experiment's
        tables give it; NaN when no call was counted."""
        return self.input_tokens / self.model_calls if self.model_calls else math.nan


def summarise(runs: Iterable[Run]) -> dict[tuple[str, str, str], Summary]:
    """Each (task set, model, arm)'s `Summary`, keyed so, in the order each
    key first appears in `runs`."""
    groups: dict[tuple[str, str, str], list[Run]] = defaultdict(list)
    for r in runs:
        groups[(r["tasks"], r["model"], r["arm"])].append(r)
    return {
        key: Summary(
            tasks=key[0],
            model=key[1],
            arm=key[2],
            runs=len(mine),
            solved=sum(1 for r in mine if r.get("correct")),
            score=mean(_present(mine, "score")),
            cost_usd=mean(_present(mine, "cost_usd")),
            minutes=mean(_present(mine, "minutes")),
            model_calls=mean(_present(mine, "model_calls")),
            input_tokens=mean(_present(mine, "input_tokens")),
            output_tokens=mean(_present(mine, "output_tokens")),
            edited=sum(1 for e in edits if e > 0) if (edits := _present(mine, "transcript_edits")) else None,
        )
        for key, mine in groups.items()
    }


# -- paired comparisons -------------------------------------------------------------


def pairs_of(runs: Iterable[Run], model: str, arm: str, base: str) -> list[tuple[Run, Run]]:
    """`model`'s runs of `arm` and of `base` paired by task and round, as
    (arm's, base's), in the order each task and round first appears among the
    model's runs of any arm. Where a task and round has two runs of one arm,
    the later one counts, as in `report.py`."""
    by_key: dict[tuple[str, int], dict[str, Run]] = defaultdict(dict)
    for r in runs:
        if r["model"] == model:
            by_key[(r["task"], r["round"])][r["arm"]] = r
    return [(v[arm], v[base]) for v in by_key.values() if arm in v and base in v]


def bootstrap(diffs_by_task: Mapping[str, Sequence[float]], rng: random.Random) -> tuple[float, float]:
    """The 95% interval of the mean difference, as (low, high): `BOOTSTRAP`
    times, the tasks resampled with replacement and one of each picked task's
    rounds drawn. Draws from `rng` exactly as `report.py` does."""
    tasks = list(diffs_by_task)
    means = []
    for _ in range(BOOTSTRAP):
        picked = [diffs_by_task[rng.choice(tasks)] for _ in tasks]
        means.append(mean([rng.choice(d) for d in picked]))
    means.sort()
    return means[int(0.025 * BOOTSTRAP)], means[int(0.975 * BOOTSTRAP)]


def sign_flip(diffs: Sequence[float], rng: random.Random) -> float:
    """The two-sided p of the mean of paired differences: the share of
    `FLIPS` random sign flips of the pairs whose mean is as far from 0, with
    one added above and below. 1.0, drawing nothing, when the mean is 0."""
    observed = abs(mean(diffs))
    if observed == 0:
        return 1.0
    hits = 0
    for _ in range(FLIPS):
        if abs(mean([d if rng.random() < 0.5 else -d for d in diffs])) >= observed - 1e-12:
            hits += 1
    return (hits + 1) / (FLIPS + 1)


@dataclass(frozen=True)
class Ratio:
    """A geometric-mean ratio over tasks, its 95% interval and sign-flip p,
    and how many tasks it rests on. NaN throughout when there were none."""

    ratio: float
    low: float
    high: float
    p: float
    tasks: int


def task_logs(pairs: Sequence[tuple[Run, Run]], value: Callable[[Run], float | None]) -> dict[str, float]:
    """Each task's log of the arm's `value` over the base's across `pairs`
    (arm's, base's), its rounds' logs averaged, in the order the tasks first
    appear. A pair where either value is absent or not above 0 is left out."""
    by_task: dict[str, list[float]] = defaultdict(list)
    for mine, theirs in pairs:
        a, b = value(mine) or 0, value(theirs) or 0
        if a > 0 and b > 0:
            by_task[theirs["task"]].append(math.log(a / b))
    return {task: mean(logs) for task, logs in by_task.items()}


def log_ratio(pairs: Sequence[tuple[Run, Run]], value: Callable[[Run], float | None], rng: random.Random) -> Ratio:
    """The arm's `value` over the base's across `pairs` (arm's, base's): the
    geometric mean over tasks of `task_logs`, with a bootstrap interval and a
    sign-flip p on the logarithms, drawn from `rng` as `report.py` draws."""
    by_task = task_logs(pairs, value)
    if not by_task:
        return Ratio(math.nan, math.nan, math.nan, math.nan, 0)
    logs = list(by_task.values())
    low, high = bootstrap({t: [v] for t, v in by_task.items()}, rng)
    return Ratio(math.exp(mean(logs)), math.exp(low), math.exp(high), sign_flip(logs, rng), len(logs))


def column(name: str) -> Callable[[Run], float | None]:
    """A run's value in column `name`, for `log_ratio`."""
    return lambda run: run.get(name)


def output_per_call(run: Run) -> float | None:
    """The run's output tokens per model call; None where either is absent or no call was made."""
    calls, out = run.get("model_calls"), run.get("output_tokens")
    return out / calls if calls and out is not None else None


@dataclass(frozen=True)
class Comparison:
    """`arm` against `base` on one model: the pairs, the mean score
    difference in percentage points with its 95% interval and p, and the
    cost and time ratios."""

    model: str
    arm: str
    base: str
    pairs: int
    score_pp: float
    score_low_pp: float
    score_high_pp: float
    score_p: float
    cost: Ratio
    time: Ratio


def compare(runs: Iterable[Run], model: str, arm: str, base: str, rng: random.Random) -> Comparison | None:
    """`arm` against `base` on `model`, paired by task and round, drawing
    from `rng` as `report.py` does: the score's interval and p, the cost's
    (`cost_usd`), the time's (`minutes`). None, drawing nothing, when no pair
    exists. Raises `ValueError` naming a paired run that has no score."""
    pairs = pairs_of(runs, model, arm, base)
    if not pairs:
        return None
    diffs_by_task: dict[str, list[float]] = defaultdict(list)
    for mine, theirs in pairs:
        for r in (mine, theirs):
            if r.get("score") is None:
                raise ValueError(f"stats: the run of {r['task']} by {r['arm']} on {r['model']} has no score")
        diffs_by_task[theirs["task"]].append(mine["score"] - theirs["score"])
    diffs = [d for ds in diffs_by_task.values() for d in ds]
    low, high = bootstrap(diffs_by_task, rng)
    p = sign_flip(diffs, rng)
    cost = log_ratio(pairs, column("cost_usd"), rng)
    time = log_ratio(pairs, column("minutes"), rng)
    return Comparison(model, arm, base, len(pairs), 100 * mean(diffs), 100 * low, 100 * high, p, cost, time)


def models_of(runs: Iterable[Run]) -> list[str]:
    """The models in `runs`, in `MODEL_ORDER` and then by name."""
    present = {r["model"] for r in runs}
    return [m for m in MODEL_ORDER if m in present] + sorted(present - set(MODEL_ORDER))


def compare_all(runs: Sequence[Run], base: str, arms: Sequence[str] | None = None) -> dict[tuple[str, str], Comparison]:
    """Every arm in `arms` (by default every arm in `runs`, by name) against
    `base`, on each model (`models_of`), keyed by (model, arm): one generator
    seeded with `SEED` drawn in turn, model by model and arm by arm, as one
    `report.py` run draws. A pair of arms with no pair of runs is left out."""
    order = list(arms) if arms is not None else sorted({r["arm"] for r in runs})
    rng = random.Random(SEED)  # noqa: S311 — resampling for statistics, not a secret
    out: dict[tuple[str, str], Comparison] = {}
    for model in models_of(runs):
        for arm in order:
            if arm == base:
                continue
            got = compare(runs, model, arm, base, rng)
            if got is not None:
                out[(model, arm)] = got
    return out


def report_order(runs: Iterable[Run]) -> list[str]:
    """The arms in `runs` in the order `report.py` compared them: sorted by
    the name the run recorded (`original_arm`, where a run has one), which is
    not the order of the public names."""
    recorded = {r["arm"]: r.get("original_arm") or r["arm"] for r in runs}
    return sorted(recorded, key=lambda arm: recorded[arm])


def spend_ratios(runs: Iterable[Run], model: str, arm: str, base: str) -> dict[str, float]:
    """How `arm` spends against `base` on `model`, paired by task and round:
    the geometric mean over tasks (each task's rounds' log ratios averaged
    first) of its model calls, input tokens, output tokens and output per
    call over the base's, keyed `calls`, `input`, `output`, `output_per_call`.
    Point estimates only: nothing is drawn. Empty when no pair exists."""
    pairs = pairs_of(runs, model, arm, base)
    if not pairs:
        return {}
    values = {
        "calls": column("model_calls"),
        "input": column("input_tokens"),
        "output": column("output_tokens"),
        "output_per_call": output_per_call,
    }
    return {name: math.exp(mean(task_logs(pairs, value).values())) for name, value in values.items()}


# -- spend --------------------------------------------------------------------------


def recorded_spend(runs: Iterable[Run]) -> tuple[Decimal, Decimal]:
    """What `runs` recorded (`billed_usd`), summed exactly: (billed through
    Anthropic's API, Claude Code's at list prices as it reported them, not
    billed through the API). Each cost is taken as the decimal it was recorded as, so the sum
    does not depend on the runs' order."""
    api = plan = Decimal(0)
    for r in runs:
        if r.get("billed_usd") is None:
            continue
        cost = Decimal(repr(float(r["billed_usd"])))
        if r.get("via") == "claude-code":
            plan += cost
        else:
            api += cost
    return api, plan


def usd(amount: Decimal) -> str:
    """`amount` to the cent, a half cent rounded up."""
    return str(amount.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
