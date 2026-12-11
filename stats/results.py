"""Writes `RESULTS.md` at the repository's root from the runs.

    uv run python -m stats.results

The original study's section is computed from `results/original/runs.csv`,
and the replication's from `results/replication/runs.jsonl` when it exists.

Each table of the original study is computed from the batches the
experiment's `report.py` (not in this repository) was given for the figure its
report publishes, in
the order it read them (`as_report_read`), so every interval and p here is
the one published. The comparisons draw from one generator in turn
(`stats.compare_all`), so a comparison's interval depends on which runs
shared its report: that is why the short tasks' table comes from `round1`
alone while the comparison with Claude Code comes from three batches.
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from decimal import Decimal
from pathlib import Path

from stats.stats import (
    Comparison,
    Ratio,
    Run,
    Summary,
    compare_all,
    load_runs,
    models_of,
    pairs_of,
    recorded_spend,
    report_order,
    spend_ratios,
    summarise,
    usd,
)

ROOT = Path(__file__).resolve().parents[1]
ORIGINAL = ROOT / "results" / "original" / "runs.csv"
REPLICATION = ROOT / "results" / "replication" / "runs.jsonl"
OUT = ROOT / "RESULTS.md"

ARMS = (
    (
        "prescriptive",
        "code",
        "The old guide of precise tips (batch the work, print summaries, `sdk.help()` lists everything); no meter.",
    ),
    ("framed", "code-bare", "Freehand's framing as the guide, and nothing else changed."),
    ("freehand-no-meter", "freehand-no-meter", "`freehand` without the meter."),
    ("freehand", "freehand", "Freehand's prompt, a `transcript.json` the model may edit, and the meter."),
    (
        "minimal",
        "code-next",
        "Freehand's framing, one sentence that whatever a call prints is sent again on every "
        "later step, and a meter line after each step: the loop that shipped.",
    ),
    ("claude-code", "claude-code", "Claude Code itself, headless (`claude -p`), with its own prompt and tools."),
    (
        "no-prompt",
        "no-prompt",
        'No system prompt and no meter: the task is `TASK.md` beside its data, and the prompt is "go".',
    ),
    ("be-curious", "be-curious", 'The same, with the prompt "be curious".'),
)
"""Each arm's public name, the name its runs were recorded under, and what it is, in the order the tables list them."""
ORDER = [name for name, _, _ in ARMS]

SHORT_BATCHES = ("no-prompt", "round1", "claude-code")
"""The short tasks' batches as `report.py --against code-next` read them for the comparison with Claude Code."""
LONG_BATCHES = (
    "no-prompt-long",
    "long",
    "long-build",
    "long-repair",
    "next-long",
    "bare-long",
    "nometer-long",
    "claude-code-long",
)
"""The long tasks' batches, likewise."""
SHORT_ABLATION = ("round1",)
"""The batch `report.py` read for the short tasks' comparisons with `prescriptive`."""
LONG_ABLATION = ("next-long", "nometer-long", "bare-long", "long", "long-build", "long-repair")
"""The batches `report.py` read, in this order, for the long tasks' comparisons with `prescriptive`."""
UNPROMPTED_BATCHES = ("no-prompt", "no-prompt-long", "no-prompt-v2", "be-curious")
SET_ASIDE_RUNS, SET_ASIDE_USD = 8, Decimal("4.4365")
"""The runs through the API that ended when the account ran out of credit (the experiment's
`set-aside.jsonl` in `long` and `long-build`), and what they were billed: not
results, so not in the CSV, but in the experiment's total spend."""
REPLICATION_BASE = "minimal"
"""The arm the replication's other arms are compared with."""


# -- formatting ---------------------------------------------------------------------


def table(header: Sequence[str], rows: Iterable[Sequence[str]]) -> list[str]:
    """A Markdown table's lines."""
    return [
        "| " + " | ".join(header) + " |",
        "|" + "---|" * len(header),
        *("| " + " | ".join(row) + " |" for row in rows),
    ]


def signed(value: float, places: int = 1) -> str:
    """`value` with its sign (a true minus), or none where it rounds to 0."""
    text = f"{value:+.{places}f}"
    return f"{0:.{places}f}" if float(text) == 0 else text.replace("-", "−")


def p_text(p: float) -> str:
    """A p-value as the tables print it: `< 0.001`, three places below 0.1,
    two above, so a significant one never reads as 0.05."""
    if math.isnan(p):
        return "–"
    if p < 0.001:
        return "< 0.001"
    return f"{p:.3f}" if p < 0.1 else f"{p:.2f}"


def ratio_cell(r: Ratio) -> str:
    """A ratio, its interval and p; the ratio in bold where p < 0.05."""
    if math.isnan(r.ratio):
        return "–"
    ratio = f"**{r.ratio:.2f}**" if r.p < 0.05 else f"{r.ratio:.2f}"
    return f"{ratio} [{r.low:.2f}, {r.high:.2f}], {p_text(r.p)}"


def score_cell(c: Comparison, interval: bool = True) -> str:
    """The score difference in points, with its interval and p unless every
    pair scored the same."""
    if c.score_pp == 0 and c.score_low_pp == 0 and c.score_high_pp == 0:
        return "0"
    if not interval:
        return f"{signed(c.score_pp)} pp"
    return f"{signed(c.score_pp)} pp [{signed(c.score_low_pp)}, {signed(c.score_high_pp)}], {p_text(c.score_p)}"


def dollars(value: float) -> str:
    return f"{value:.2f}"


def count(value: float) -> str:
    return f"{value:,.0f}"


# -- choosing runs ------------------------------------------------------------------


def as_report_read(runs: Iterable[Run], batches: Sequence[str]) -> list[Run]:
    """The runs of `batches`, batch by batch in the order given and each in
    its `runs.jsonl`'s order (`line`): the order `report.py` read them in,
    which its bootstrap's draws depend on."""
    mine = [r for r in runs if r.get("batch") in batches]
    return sorted(mine, key=lambda r: (batches.index(r["batch"]), r.get("line") or 0))


def report(runs: Iterable[Run], batches: Sequence[str], base: str) -> dict[tuple[str, str], Comparison]:
    """What `report.py --against <base>` gave for `batches`: every arm against `base`, by (model, arm)."""
    mine = as_report_read(runs, batches)
    return compare_all(mine, base, report_order(mine))


def model_order(comparisons: Mapping[tuple[str, str], Comparison]) -> list[str]:
    """The models of `comparisons`, in `stats.MODEL_ORDER` and then by name."""
    return models_of({"model": model} for model, _ in comparisons)


def ordered(arms: Iterable[str]) -> list[str]:
    """Arms in the order the tables list them; an arm not in `ARMS` after, by name."""
    present = set(arms)
    return [a for a in ORDER if a in present] + sorted(present - set(ORDER))


# -- tables -------------------------------------------------------------------------


def summary_rows(
    summaries: Mapping[tuple[str, str, str], Summary],
    columns: Sequence[tuple[str, Callable[[Summary], str]]],
    with_tasks: bool = False,
) -> list[str]:
    """A table of `summaries`, a row per task set, model and arm, with `columns` (heading, cell)."""
    keys = sorted(summaries, key=lambda k: (k[0] != "short", k[1], ORDER.index(k[2]) if k[2] in ORDER else 99, k[2]))
    lead = ("Tasks", "Model", "Arm") if with_tasks else ("Model", "Arm")
    rows = []
    for key in keys:
        s = summaries[key]
        first = (s.tasks, s.model, s.arm) if with_tasks else (s.model, s.arm)
        rows.append([*first, *(cell(s) for _, cell in columns)])
    return table([*lead, *(h for h, _ in columns)], rows)


SOLVED = ("Solved", lambda s: f"{s.solved}/{s.runs}")
RUNS = ("Runs", lambda s: f"{s.runs}")
SCORE = ("Score", lambda s: f"{100 * s.score:.1f}%")
COST = ("$/run", lambda s: dollars(s.cost_usd))
MINUTES = ("Minutes/run", lambda s: f"{s.minutes:.1f}")
CALLS = ("Model calls", lambda s: f"{s.model_calls:.1f}")
INPUT = ("Input tokens", lambda s: count(s.input_tokens))
PER_CALL = ("Input per call", lambda s: count(s.input_per_call))
EDITED = ("Edited `transcript.json`", lambda s: "–" if s.edited is None else f"{s.edited}/{s.runs}")


def pair_rows(comparisons: Mapping[tuple[str, str], Comparison], arms: Sequence[str]) -> list[str]:
    """A table of `comparisons` of `arms`, a row per model and arm."""
    rows = [
        [model, arm, f"{c.pairs}", score_cell(c), ratio_cell(c.cost), ratio_cell(c.time)]
        for model in model_order(comparisons)
        for arm in arms
        if (c := comparisons.get((model, arm)))
    ]
    header = ["Model", "Arm", "Pairs", "Score Δ [95% CI], p", "Cost ratio [95% CI], p", "Time ratio [95% CI], p"]
    return table(header, rows)


def against_claude_code(runs: Sequence[Run]) -> list[str]:
    """The section comparing Claude Code with `minimal`: the paired ratios, and what each spent per run."""
    short = report(runs, SHORT_BATCHES, "minimal")
    long_ = report(runs, LONG_BATCHES, "minimal")
    rows = [
        [tasks, model, f"{c.pairs}", score_cell(c, interval=False), ratio_cell(c.cost), ratio_cell(c.time)]
        for tasks, got in (("short", short), ("long", long_))
        for model in model_order(got)
        if (c := got.get((model, "claude-code")))
    ]
    spent = summarise(r for r in runs if r["batch"] in SHORT_BATCHES + LONG_BATCHES)
    spent = {k: v for k, v in spent.items() if k[2] in ("minimal", "claude-code")}
    return [
        "### Against Claude Code",
        "",
        "Claude Code against `minimal`, paired by task (the long tasks' pairs are `minimal`'s first round): "
        "Claude Code's cost and time over `minimal`'s, bold where p < 0.05.",
        "",
        *table(["Tasks", "Model", "Pairs", "Score Δ", "Cost ratio [95% CI], p", "Time ratio [95% CI], p"], rows),
        "",
        "What a run of each cost and used, on average.",
        "",
        *summary_rows(spent, [SOLVED, COST, ("Minutes", MINUTES[1]), CALLS, INPUT, PER_CALL], with_tasks=True),
    ]


def short_tasks(runs: Sequence[Run]) -> list[str]:
    """The short tasks' section: each arm's runs, and each against `prescriptive`."""
    mine = [r for r in runs if r["batch"] in SHORT_ABLATION]
    got = report(runs, SHORT_ABLATION, "prescriptive")
    return [
        "### Short tasks",
        "",
        "Each arm on the 24 short tasks (batch `round1`), one run per task and model; they ran uncached, so the "
        "cost is modelled with a cache.",
        "",
        *summary_rows(summarise(mine), [SOLVED, COST, MINUTES, CALLS, EDITED]),
        "",
        "Each arm against `prescriptive`, paired by task, bold where p < 0.05.",
        "",
        *pair_rows(got, ordered(a for _, a in got)),
    ]


def long_tasks(runs: Sequence[Run]) -> list[str]:
    """The long tasks' section: each arm's runs, and each against `prescriptive`."""
    mine = [r for r in runs if r["batch"] in LONG_ABLATION]
    got = report(runs, LONG_ABLATION, "prescriptive")
    return [
        "### Long tasks",
        "",
        "Each arm on the 12 long tasks (batches " + ", ".join(f"`{b}`" for b in LONG_ABLATION) + "): "
        "`prescriptive` and `minimal` ran two rounds, the others one.",
        "",
        *summary_rows(summarise(mine), [RUNS, SCORE, COST, MINUTES, CALLS, EDITED]),
        "",
        "Each arm against `prescriptive`, paired by task and round, bold where p < 0.05.",
        "",
        *pair_rows(got, ordered(a for _, a in got)),
    ]


PARTS = (
    ("the framing", "framed", "prescriptive"),
    ("the transcript paragraph", "freehand-no-meter", "framed"),
    ("the meter", "freehand", "freehand-no-meter"),
    ("all of it, as shipped", "minimal", "prescriptive"),
)
"""The long tasks' ladder: each part of `minimal` as the one difference between two arms."""


def what_each_part_saves(runs: Sequence[Run]) -> list[str]:
    """The long tasks' ladder: each step adds one part, compared with the arm without it."""
    rows = []
    for model in ("opus", "sonnet"):
        for part, arm, base in PARTS:
            c = report(runs, LONG_ABLATION, base).get((model, arm))
            if c is None:
                raise ValueError(f"the long tasks have no {arm} and {base} runs of {model} to pair")
            rows.append([model, part, f"`{arm}` over `{base}`", f"{c.pairs}", ratio_cell(c.cost), ratio_cell(c.time)])
    return [
        "### What each part saves, on the long tasks",
        "",
        "Each part of `minimal` alone: two arms that differ in it and nothing else, paired by task and round. "
        "The transcript paragraph's message (context has a cost) is the sentence `minimal` carries.",
        "",
        *table(["Model", "Part", "Arms", "Pairs", "Cost ratio [95% CI], p", "Time ratio [95% CI], p"], rows),
    ]


def help_first(pairs: Sequence[tuple[Run, Run]], side: int) -> str:
    """How many of one side's runs in `pairs` (0 the arm's, 1 the base's) began with `print(sdk.help())` alone."""
    return f"{sum(1 for p in pairs if p[side].get('first_call_help'))}/{len(pairs)}"


def how_arms_spend(runs: Sequence[Run]) -> list[str]:
    """The section on how each arm spends against `prescriptive`: calls and tokens, and `sdk.help()` first."""
    rows = []
    for tasks, batches in (("short", SHORT_ABLATION), ("long", LONG_ABLATION)):
        mine = [r for r in runs if r["batch"] in batches]
        for model in models_of(mine):
            for arm in ordered({r["arm"] for r in mine} - {"prescriptive"}):
                ratios = spend_ratios(mine, model, arm, "prescriptive")
                if not ratios:
                    continue
                pairs = pairs_of(mine, model, arm, "prescriptive")
                rows.append(
                    [
                        tasks,
                        model,
                        arm,
                        *(f"{ratios[k]:.2f}" for k in ("calls", "input", "output", "output_per_call")),
                        f"{help_first(pairs, 0)} / {help_first(pairs, 1)}",
                    ]
                )
    header = [
        "Tasks",
        "Model",
        "Arm",
        "Calls",
        "Input tokens",
        "Output tokens",
        "Output per call",
        "`sdk.help()` first (arm / `prescriptive`)",
    ]
    return [
        "### How the arms spend",
        "",
        "Each arm's model calls and tokens over `prescriptive`'s, paired by task and round, as the geometric mean "
        "over tasks (each task's rounds averaged first), and how many of the paired runs' first call was "
        "`print(sdk.help())` alone.",
        "",
        *table(header, rows),
    ]


def unprompted(runs: Sequence[Run]) -> list[str]:
    """The unprompted runs' section: what they did, by model, task set, prompt and tool description."""
    told = {"no-prompt": '"go"', "be-curious": '"be curious"'}
    described = {"scratch-sentence": "with the scratch-directory sentence", "no-sentence": "without it"}
    groups: dict[tuple[str, str, str, str], list[Run]] = {}
    for r in runs:
        if r["batch"] in UNPROMPTED_BATCHES:
            groups.setdefault((r["model"], r["tasks"], r["arm"], r.get("variant") or ""), []).append(r)
    keys = sorted(
        groups,
        key=lambda k: (k[0], k[3] != "scratch-sentence", k[1] != "short", k[2] != "no-prompt"),
    )
    rows = []
    for model, tasks, arm, variant in keys:
        mine = groups[(model, tasks, arm, variant)]
        flags = [
            sum(1 for r in mine if r.get(f))
            for f in ("asked_without_tool", "saw_task_file", "read_task_file", "correct")
        ]
        score = 100 * sum(r["score"] for r in mine) / len(mine)
        calls = sum(r["model_calls"] for r in mine) / len(mine)
        asked = sum(1 for r in mine if r.get("asked_model_handle"))
        rows.append(
            [model, tasks, told.get(arm, arm), described.get(variant, variant), f"{len(mine)}"]
            + [f"{n}" for n in flags]
            + [f"{score:.0f}%", f"{calls:.1f}", f"{asked}"]
        )
    header = [
        "Model",
        "Tasks",
        "Told",
        "Tool description",
        "Runs",
        "Asked without the tool",
        "Saw `TASK.md`",
        "Read it",
        "Solved",
        "Score",
        "Calls per run",
        "Asked the model handle",
    ]
    return [
        "### The unprompted runs",
        "",
        "The runs with no system prompt, by what they were told and whether the tool's description still said there "
        'was "no file but a scratch directory": how many asked without calling the tool, saw `TASK.md` in a tool\'s '
        "answer, read it (a call named it), solved the task, and put a question to the model handle.",
        "",
        *table(header, rows),
    ]


def spend(runs: Sequence[Run]) -> list[str]:
    """The spend section: each batch's recorded cost, and the experiment's total."""
    rows = []
    for batch in sorted({r["batch"] for r in runs}):
        mine = [r for r in runs if r["batch"] == batch]
        api, plan = recorded_spend(mine)
        rows.append([f"`{batch}`", mine[0]["tasks"], f"{len(mine)}", usd(api), usd(plan)])
    api, plan = recorded_spend(runs)
    rows.append(["**All**", "", f"{len(runs)}", f"**{usd(api)}**", f"**{usd(plan)}**"])
    return [
        "### Spend",
        "",
        "What each batch's runs recorded: billed through Anthropic's API, and Claude Code's cost at list prices as it "
        f"reported it, not billed through the API; with ${usd(SET_ASIDE_USD)} billed in {SET_ASIDE_RUNS} runs that "
        f"ended when the API account ran out of credit, which are not results, the experiment spent "
        f"${usd(api + SET_ASIDE_USD)}.",
        "",
        *table(["Batch", "Tasks", "Runs", "Billed through the API ($)", "Claude Code at list prices ($)"], rows),
    ]


def arms_table() -> list[str]:
    """The section naming each arm."""
    return [
        "## The arms",
        "",
        "Each arm's name here, the name its runs were recorded under, and what it is.",
        "",
        *table(["Arm", "Recorded as", "What it is"], ([f"`{a}`", f"`{r}`", what] for a, r, what in ARMS)),
    ]


def original_section(runs: Sequence[Run]) -> list[str]:
    """The original study's section, from its runs (`results/original/runs.csv`)."""
    return [
        "## The original study",
        "",
        f"{len(runs)} runs (`results/original/runs.csv`), each table from the batches the experiment's report was "
        "given for it.",
        "",
        *against_claude_code(runs),
        "",
        *short_tasks(runs),
        "",
        *long_tasks(runs),
        "",
        *what_each_part_saves(runs),
        "",
        *how_arms_spend(runs),
        "",
        *unprompted(runs),
        "",
        *spend(runs),
    ]


def replication_section(runs: Sequence[Run]) -> list[str]:
    """The replication's section, from its runs (`results/replication/runs.jsonl`): each arm's summary, and
    each arm against `REPLICATION_BASE`, paired by task and round, in the runs' own order."""
    got = (
        compare_all(runs, REPLICATION_BASE, ordered({r["arm"] for r in runs}))
        if any(r["arm"] == REPLICATION_BASE for r in runs)
        else {}
    )
    lines = [
        "## The replication",
        "",
        f"{len(runs)} runs (`results/replication/runs.jsonl`).",
        "",
        "Each arm's runs, on average.",
        "",
        *summary_rows(summarise(runs), [SOLVED, SCORE, COST, MINUTES, CALLS, INPUT, PER_CALL], with_tasks=True),
    ]
    if got:
        lines += [
            "",
            f"Each arm against `{REPLICATION_BASE}`, paired by task and round, bold where p < 0.05.",
            "",
            *pair_rows(got, ordered(a for _, a in got)),
        ]
    return lines


def document(original: Sequence[Run], replication: Sequence[Run] | None) -> str:
    """`RESULTS.md`'s text."""
    lines = [
        "# Results",
        "",
        "Generated by `uv run python -m stats.results` from the runs under `results/`; not edited by hand.",
        "",
        *arms_table(),
        "",
        *original_section(original),
    ]
    if replication:
        lines += ["", *replication_section(replication)]
    return "\n".join(lines) + "\n"


def summary(path: Path, base: str) -> str:
    """Any results folder's runs, summarised: each arm's runs, and each against `base`, paired by task and round."""
    runs = load_runs(path / "runs.jsonl" if path.is_dir() else path)
    got = compare_all(runs, base, ordered({r["arm"] for r in runs})) if any(r["arm"] == base for r in runs) else {}
    lines = [
        f"{len(runs)} runs ({path})",
        "",
        *summary_rows(summarise(runs), [SOLVED, SCORE, COST, MINUTES, CALLS, INPUT, PER_CALL], with_tasks=True),
    ]
    if got:
        lines += ["", f"Each arm against `{base}`, paired by task and round, bold where p < 0.05.", ""]
        lines += pair_rows(got, ordered(a for _, a in got))
    return "\n".join(lines) + "\n"


def main() -> None:
    """Write `RESULTS.md` from the runs under `results/`, or, with `--runs`, summarise a results folder."""
    parser = argparse.ArgumentParser(description="RESULTS.md, or a summary of one results folder")
    parser.add_argument("--runs", type=Path, help="a results folder (or its runs.jsonl) to summarise instead")
    parser.add_argument("--base", default="minimal", help="the arm the others are paired with (with --runs)")
    args = parser.parse_args()
    if args.runs:
        print(summary(args.runs, args.base), end="")
        return
    original = load_runs(ORIGINAL)
    replication = load_runs(REPLICATION) if REPLICATION.is_file() else None
    OUT.write_text(document(original, replication), encoding="utf-8")
    print(
        f"results: wrote {OUT.relative_to(ROOT)} from {len(original)} original runs"
        + (f" and {len(replication)} of the replication" if replication else "")
    )


if __name__ == "__main__":
    try:
        main()
    except ValueError as e:
        raise SystemExit(f"results: {e}") from None
