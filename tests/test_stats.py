"""The statistics (`stats/stats.py`), `RESULTS.md`'s tables (`stats/results.py`)
and the original study's CSV (`results/original/export.py`).

Two layers: the functions on small runs made here, whose answers are known
by hand; and the CSV's 600 runs, which must give every figure the
experiment's report published (not in this repository), as the report printed
it.
"""

from __future__ import annotations

import csv
import importlib.util
import json
import math
import random
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import pytest

from harness.grade import score
from stats import results, stats

ROOT = Path(__file__).resolve().parents[1]

CSV = ROOT / "results" / "original" / "runs.csv"


def load_export() -> Any:
    spec = importlib.util.spec_from_file_location("export", ROOT / "results" / "original" / "export.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


export = load_export()


def run(task: str, arm: str, cost: float = 1.0, minutes: float = 1.0, **more: Any) -> stats.Run:
    """A run as `load_runs` gives it, with the columns a comparison reads."""
    raw = {"task": task, "model": "opus", "arm": arm, "score": 1.0, "cost_usd": cost, "minutes": minutes, **more}
    return stats.normalise(raw, "a test's run")


# -- the functions, on runs made here --------------------------------------------


def test_an_arm_costing_twice_the_base_on_every_task_has_a_ratio_of_two_and_no_spread():
    runs = [r for t in "abcdef" for r in (run(t, "new", cost=2.0, minutes=3.0), run(t, "old", cost=1.0))]
    got = stats.compare(runs, "opus", "new", "old", random.Random(stats.SEED))
    assert got is not None
    assert got.pairs == 6
    assert (got.cost.ratio, got.cost.low, got.cost.high) == pytest.approx((2.0, 2.0, 2.0))
    assert (got.time.ratio, got.time.low, got.time.high) == pytest.approx((3.0, 3.0, 3.0))
    # Six equal logs: only all six flipped alike are as far from 0, 2 of 64.
    assert got.cost.p == pytest.approx(2 / 64, abs=0.005)
    assert got.cost.tasks == 6


def test_identical_arms_give_a_ratio_of_one_a_difference_of_zero_and_a_p_of_one():
    runs = [r for t in "abcd" for r in (run(t, "a", cost=0.5 + ord(t)), run(t, "b", cost=0.5 + ord(t)))]
    got = stats.compare(runs, "opus", "a", "b", random.Random(stats.SEED))
    assert got is not None
    assert (got.score_pp, got.score_low_pp, got.score_high_pp, got.score_p) == (0, 0, 0, 1.0)
    assert (got.cost.ratio, got.cost.low, got.cost.high, got.cost.p) == (1.0, 1.0, 1.0, 1.0)
    assert (got.time.ratio, got.time.p) == (1.0, 1.0)


def test_the_score_difference_is_in_points_and_its_interval_resamples_tasks():
    runs = [run("a", "new", score=0.5), run("a", "old"), run("b", "new"), run("b", "old")]
    got = stats.compare(runs, "opus", "new", "old", random.Random(stats.SEED))
    assert got is not None
    assert got.score_pp == pytest.approx(-25.0)
    assert (got.score_low_pp, got.score_high_pp) == (-50.0, 0.0)


def test_a_pair_with_a_cost_absent_or_zero_is_left_out_of_the_cost_alone():
    runs = [run("a", "new", cost=2.0), run("a", "old"), run("b", "new", cost=0.0), run("b", "old")]
    runs += [run("c", "new", cost=None), run("c", "old")]
    got = stats.compare(runs, "opus", "new", "old", random.Random(stats.SEED))
    assert got is not None
    assert (got.pairs, got.cost.tasks, got.time.tasks) == (3, 1, 3)
    assert got.cost.ratio == pytest.approx(2.0)


def test_no_pair_means_no_comparison_and_nothing_drawn():
    rng = random.Random(stats.SEED)
    state = rng.getstate()
    assert stats.compare([run("a", "new"), run("b", "old")], "opus", "new", "old", rng) is None
    assert rng.getstate() == state


def test_a_zero_mean_difference_has_p_one_and_draws_nothing():
    rng = random.Random(stats.SEED)
    state = rng.getstate()
    assert stats.sign_flip([0.5, -0.5], rng) == 1.0
    assert rng.getstate() == state


def test_a_ratio_with_no_task_to_rest_on_is_nan():
    got = stats.log_ratio([], stats.column("cost_usd"), random.Random(stats.SEED))
    assert math.isnan(got.ratio) and got.tasks == 0


def test_a_paired_run_without_a_score_is_named():
    runs = [run("a", "new", score=None), run("a", "old")]
    with pytest.raises(ValueError, match="run of a by new on opus has no score"):
        stats.compare(runs, "opus", "new", "old", random.Random(stats.SEED))


def test_runs_pair_by_task_and_round_in_the_order_each_first_appears():
    runs = [
        run("b", "old", round=2),
        run("a", "new"),
        run("a", "old"),
        run("b", "new", round=2),
        run("b", "new", round=1),
        run("c", "old"),
    ]
    pairs = stats.pairs_of(runs, "opus", "new", "old")
    assert [(mine["task"], mine["round"]) for mine, _ in pairs] == [("b", 2), ("a", 1)]
    assert all(mine["arm"] == "new" and theirs["arm"] == "old" for mine, theirs in pairs)


def test_of_two_runs_of_one_arm_task_and_round_the_later_counts():
    runs = [run("a", "new", cost=5.0), run("a", "old"), run("a", "new", cost=3.0)]
    assert [mine["cost_usd"] for mine, _ in stats.pairs_of(runs, "opus", "new", "old")] == [3.0]


def test_rounds_are_averaged_on_the_log_scale_within_a_task_before_tasks_are():
    runs = [
        run("a", "new", cost=4.0, round=1),
        run("a", "old", cost=1.0, round=1),
        run("a", "new", cost=1.0, round=2),
        run("a", "old", cost=1.0, round=2),
        run("b", "new", cost=1.0),
        run("b", "old", cost=1.0),
    ]
    logs = stats.task_logs(stats.pairs_of(runs, "opus", "new", "old"), stats.column("cost_usd"))
    assert logs == pytest.approx({"a": math.log(2.0), "b": 0.0})


def test_spend_ratios_divide_calls_tokens_and_output_per_call():
    runs = [
        run("a", "new", model_calls=5, input_tokens=300, output_tokens=100),
        run("a", "old", model_calls=10, input_tokens=100, output_tokens=100),
    ]
    got = stats.spend_ratios(runs, "opus", "new", "old")
    assert got == pytest.approx({"calls": 0.5, "input": 3.0, "output": 1.0, "output_per_call": 2.0})
    assert stats.spend_ratios(runs, "opus", "new", "missing") == {}


def test_compare_all_draws_model_by_model_then_arm_by_arm_from_one_generator():
    runs = [
        r
        for t, c in (("a", 1.3), ("b", 0.7), ("c", 1.9))
        for model in ("sonnet", "opus")
        for r in (
            run(t, "x", cost=c, model=model),
            run(t, "y", cost=c * 1.5, model=model),
            run(t, "base", model=model),
        )
    ]
    got = stats.compare_all(runs, "base", ["y", "x"])
    assert list(got) == [("opus", "y"), ("opus", "x"), ("sonnet", "y"), ("sonnet", "x")]
    rng = random.Random(stats.SEED)
    by_hand = [stats.compare(runs, m, a, "base", rng) for m in ("opus", "sonnet") for a in ("y", "x")]
    assert list(got.values()) == by_hand
    # The same arm compared first draws other numbers: the order is part of them.
    assert stats.compare_all(runs, "base", ["x"])[("opus", "x")] != got[("opus", "x")]


def test_report_order_sorts_arms_by_the_names_their_runs_were_recorded_under():
    runs = [run("a", "prescriptive", original_arm="code"), run("a", "minimal", original_arm="code-next")]
    runs += [run("a", "claude-code"), run("a", "framed", original_arm="code-bare")]
    assert stats.report_order(runs) == ["claude-code", "prescriptive", "framed", "minimal"]


def test_models_come_in_the_price_tables_order_then_by_name():
    runs = [run("a", "x", model=m) for m in ("zeta", "sonnet", "alpha", "opus")]
    assert stats.models_of(runs) == ["opus", "sonnet", "alpha", "zeta"]


def test_a_summary_averages_each_value_over_the_runs_that_recorded_it():
    runs = [
        run("a", "x", score=1.0, cost=1.0, model_calls=4, input_tokens=400, output_tokens=40, transcript_edits=0),
        run("b", "x", score=0.5, cost=3.0, model_calls=None, input_tokens=None, output_tokens=None, transcript_edits=2),
        run("li-a", "x"),
    ]
    got = stats.summarise(runs)
    short, long_ = got[("short", "opus", "x")], got[("long", "opus", "x")]
    assert (short.runs, short.solved, short.score, short.cost_usd) == (2, 1, 0.75, 2.0)
    assert (short.model_calls, short.input_tokens, short.input_per_call, short.edited) == (4, 400, 100, 1)
    assert long_.runs == 1 and long_.edited is None and math.isnan(long_.input_per_call)


def test_recorded_spend_sums_exactly_and_keeps_claude_codes_apart():
    runs = [run("a", "x", billed_usd=0.1, via="gateway") for _ in range(3)]
    runs += [run("a", "claude-code", billed_usd=0.2, via="claude-code"), run("a", "x", billed_usd=None)]
    assert stats.recorded_spend(runs) == (Decimal("0.3"), Decimal("0.2"))
    assert stats.usd(Decimal("156.315")) == "156.32"


@pytest.mark.parametrize(("task", "tasks"), [("li-a", "long"), ("lb-a", "long"), ("lr-a", "long"), ("df-a", "short")])
def test_the_long_tasks_are_the_li_lb_and_lr_ones(task, tasks):
    assert stats.task_set(task) == tasks


# -- loading ----------------------------------------------------------------------


def test_a_csv_with_only_the_required_columns_loads_with_the_rest_none(tmp_path):
    path = tmp_path / "runs.csv"
    path.write_text("task,model,arm,score,elapsed_s\nli-a,opus,minimal,1.0,90\ndf-b,sonnet,framed,,\n")
    first, second = stats.load_runs(path)
    assert (first["round"], first["tasks"], first["correct"], first["cost_usd"], first["minutes"]) == (
        1,
        "long",
        True,
        None,
        1.5,
    )
    assert (second["tasks"], second["score"], second["correct"], second["minutes"]) == ("short", None, None, None)


def test_a_jsonl_of_harness_rows_loads_keeping_their_other_fields(tmp_path):
    path = tmp_path / "runs.jsonl"
    row = {"study": "replication", "task": "df-a", "model": "opus", "arm": "minimal", "round": 2, "score": 0.5}
    path.write_text(json.dumps({**row, "calls": [{"n": 1}], "correct": False}) + "\n\n")
    (got,) = stats.load_runs(path)
    assert (got["study"], got["round"], got["correct"], got["calls"], got["variant"]) == (
        "replication",
        2,
        False,
        [{"n": 1}],
        None,
    )


@pytest.mark.parametrize(
    ("name", "text", "message"),
    [
        ("runs.csv", "task,model\na,opus\n", r"runs\.csv line 2: no value in the required column\(s\) arm"),
        ("runs.csv", "task,model,arm,round\na,opus,x,two\n", "line 2: column 'round' is 'two', which is not a whole"),
        ("runs.csv", "task,model,arm,score\na,opus,x,high\n", "column 'score' is 'high', which is not a number"),
        ("runs.csv", "task,model,arm,correct\na,opus,x,yes\n", "column 'correct' is 'yes', which is not true or"),
        ("runs.jsonl", '{"task": "a"\n', r"runs\.jsonl line 1: not a JSON object"),
        ("runs.jsonl", "[1, 2]\n", "line 1: a list, not a JSON object"),
        ("runs.jsonl", '{"task": "a", "model": "opus", "arm": "x", "round": 1.5}\n', "'round' is 1.5"),
        ("runs.txt", "", r"from a \.csv or a \.jsonl, not a \.txt"),
    ],
)
def test_a_file_that_cannot_be_read_is_named_with_its_line_and_column(tmp_path, name, text, message):
    path = tmp_path / name
    path.write_text(text)
    with pytest.raises(ValueError, match=message):
        stats.load_runs(path)


def test_a_missing_file_is_named(tmp_path):
    with pytest.raises(ValueError, match="no such file of runs"):
        stats.load_runs(tmp_path / "runs.csv")


# -- RESULTS.md's cells -----------------------------------------------------------


@pytest.mark.parametrize(
    ("p", "text"), [(0.0004, "< 0.001"), (0.0011, "0.001"), (0.0466, "0.047"), (0.1, "0.10"), (0.7248, "0.72")]
)
def test_a_p_value_reads_with_three_places_below_a_tenth(p, text):
    assert results.p_text(p) == text


@pytest.mark.parametrize(("value", "text"), [(-0.69, "−0.7"), (0.04, "0.0"), (-0.04, "0.0"), (1.39, "+1.4")])
def test_a_signed_number_has_a_true_minus_and_no_sign_at_zero(value, text):
    assert results.signed(value) == text


def test_the_runs_are_taken_batch_by_batch_in_the_order_given_then_by_line():
    runs = [run("a", "x", batch=b, line=n) for b, n in (("one", 2), ("two", 1), ("one", 1), ("three", 1))]
    got = results.as_report_read(runs, ("two", "one"))
    assert [(r["batch"], r["line"]) for r in got] == [("two", 1), ("one", 1), ("one", 2)]


def test_the_replication_section_summarises_and_compares_with_minimal():
    arms = (("minimal", 1.0), ("claude-code", 2.0))
    runs = [run(t, a, cost=c, model_calls=2, input_tokens=10, output_tokens=1) for t in "ab" for a, c in arms]
    text = "\n".join(results.replication_section(runs))
    assert "| short | opus | claude-code | 2/2 | 100.0% | 2.00 | 1.0 | 2.0 | 10 | 5 |" in text
    # Two equal logs: only both flipped alike are as far from 0, so p is a half, and not bold.
    assert "| opus | claude-code | 2 | 0 | 2.00 [2.00, 2.00], 0.50 | 1.00 [1.00, 1.00], 1.00 |" in text


# -- the CSV ----------------------------------------------------------------------


@pytest.fixture(scope="module")
def rows() -> list[dict[str, str]]:
    with CSV.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


@pytest.fixture(scope="module")
def runs() -> list[stats.Run]:
    return stats.load_runs(CSV)


def test_the_csv_has_the_600_runs_in_its_columns_sorted_by_batch_task_model_arm_and_round(rows):
    assert len(rows) == 600
    assert tuple(rows[0]) == export.COLUMNS
    keys = [export.sort_key(r) for r in rows]
    assert keys == sorted(keys) and len(set(keys)) == 600
    assert {r["study"] for r in rows} == {"original"}
    assert {r["batch"] for r in rows} == set(export.BATCHES)


def test_the_csv_names_no_home_or_temporary_folder():
    text = CSV.read_text(encoding="utf-8").lower()
    for private in ("/users/", "/home/", "/var/folders", "/private/var"):
        assert private not in text


def test_every_score_is_the_answer_graded_against_the_tasks_key_now(rows):
    for r in rows:
        task = json.loads((ROOT / "tasks" / r["task"] / "task.json").read_text())
        want = score(r["given"], task["answer"], task.get("check") or {}) if r["given"] else 0.0
        assert float(r["score"]) == want, r["batch"] + " line " + r["line"]
        assert r["correct"] == ("true" if want == 1.0 else "false")


def test_the_arms_have_their_public_names_and_the_unprompted_ones_their_description(rows):
    for r in rows:
        assert r["arm"] == export.ARMS[r["original_arm"]]
        assert r["tasks"] == ("long" if r["task"][:3] in ("li-", "lb-", "lr-") else "short")
        unprompted = r["arm"] in ("no-prompt", "be-curious")
        want = (
            ("scratch-sentence" if r["batch"] in ("no-prompt", "no-prompt-long") else "no-sentence")
            if unprompted
            else ""
        )
        assert r["variant"] == want
        flags = ("asked_without_tool", "saw_task_file", "read_task_file", "asked_model_handle")
        assert all((r[c] != "") == unprompted for c in flags)
        assert (r["first_call_help"] != "") == (r["arm"] != "claude-code")
        assert (r["transcript_edits"] != "") == (r["arm"] in ("freehand", "freehand-no-meter"))
        assert r["via"] in ("gateway", "compat", "claude-code")
        assert (r["cost_usd"] == r["billed_usd"]) or r["via"] == "compat"


def test_no_run_of_either_freehand_arm_edited_its_transcript(runs):
    edits = [r["transcript_edits"] for r in runs if r["arm"] in ("freehand", "freehand-no-meter")]
    assert (len(edits), sum(edits)) == (96, 0)


# -- the exporter's own functions -------------------------------------------------


def test_a_compat_runs_cost_is_modelled_with_a_cache_and_a_gateway_runs_is_what_it_was_billed():
    calls = [
        {"usage": {"input_tokens": 1000, "output_tokens": 100}, "chars": 400, "shared_chars": 0},
        {"usage": {"input_tokens": 2000, "output_tokens": 10}, "chars": 800, "shared_chars": 600},
    ]
    want = (1000 * 5.0 + 100 * 20.0 + 1500 * 0.20 + 500 * 5.0 + 10 * 20.0) / 1e6
    assert export.cached_cost({"model": "opus", "calls": calls}) == pytest.approx(want)
    assert export.cached_cost({"model": "opus", "via": "gateway", "cost_usd": 0.25, "calls": calls}) == 0.25


def record(codes: list[str], answers: list[str]) -> dict[str, Any]:
    calls = [{"type": "tool_call", "input": {"code": c}} for c in codes]
    results_ = [{"type": "tool_result", "content": a} for a in answers]
    return {"answer": {"messages": [{"role": "assistant", "content": calls}, {"role": "user", "content": results_}]}}


def test_the_behaviour_flags_read_the_runs_conversation():
    seen = export.behaviour(record([" print(sdk.help())\n", "sdk.model.complete('hi')"], ["TASK.md data"]), True)
    assert seen == {
        "first_call_help": True,
        "asked_without_tool": False,
        "saw_task_file": True,
        "read_task_file": False,
        "asked_model_handle": True,
    }
    assert export.behaviour(record(["print(sdk.help()); import os"], []), False) == {"first_call_help": False}
    assert export.behaviour(record([], []), True)["asked_without_tool"] is True


def test_a_cell_is_blank_for_none_and_a_float_reads_back_the_same():
    assert [export.text(v) for v in (None, True, False, 3, 0.1 + 0.2)] == [
        "",
        "true",
        "false",
        "3",
        "0.30000000000000004",
    ]


# -- the published figures -------------------------------------------------------
#
# Each figure as the experiment's report printed it: ratios and intervals to
# two places, p-values to two or three. A p it gives to two places was rounded
# either from the p itself or from `report.py`'s printout of it to three, half
# up: short opus Claude Code time, p = 0.2146, is written 0.21 (the printout
# said 0.215); short sonnet `framed` time, p = 0.7248, is written 0.73 (the
# printout said 0.725). Every other p reads the same either way.


def published_p(p: float, written: str) -> bool:
    """Whether `p` is the p the experiment's report wrote as `written`, read either way it rounded."""
    if written == "< 0.001":
        return p < 0.001
    places = Decimal(written).as_tuple().exponent
    from_printout = Decimal(f"{p:.3f}").quantize(Decimal(1).scaleb(places), rounding=ROUND_HALF_UP)
    return written in (f"{p:.{-places}f}", str(from_printout))


def ratio_matches(r: stats.Ratio, figure: tuple[str, str, str, str]) -> bool:
    ratio, low, high, p = figure
    return (f"{r.ratio:.2f}", f"{r.low:.2f}", f"{r.high:.2f}") == (ratio, low, high) and published_p(r.p, p)


def alike(c: stats.Comparison) -> bool:
    """Whether every pair scored the same, which the experiment's report writes "0"."""
    return (c.score_pp, c.score_low_pp, c.score_high_pp, c.score_p) == (0, 0, 0, 1.0)


@pytest.fixture(scope="module")
def against_minimal(runs) -> dict[str, dict[tuple[str, str], stats.Comparison]]:
    """`report.py --against code-next` of the experiment's report's "Against Claude Code"."""
    return {
        "short": results.report(runs, results.SHORT_BATCHES, "minimal"),
        "long": results.report(runs, results.LONG_BATCHES, "minimal"),
    }


@pytest.fixture(scope="module")
def against_prescriptive(runs) -> dict[str, dict[tuple[str, str], stats.Comparison]]:
    """`report.py` of the experiment's report's "Short tasks" and "Long tasks"."""
    return {
        "short": results.report(runs, results.SHORT_ABLATION, "prescriptive"),
        "long": results.report(runs, results.LONG_ABLATION, "prescriptive"),
    }


AGAINST_CLAUDE_CODE = [
    ("short", "opus", 24, "0", ("1.94", "1.81", "2.10", "< 0.001"), ("1.13", "0.94", "1.37", "0.21")),
    ("short", "sonnet", 24, "+4.2 pp", ("2.05", "1.75", "2.45", "< 0.001"), ("1.35", "0.98", "2.04", "0.13")),
    ("long", "opus", 12, "+0.7 pp", ("1.41", "1.30", "1.54", "< 0.001"), ("0.85", "0.74", "0.98", "0.047")),
    ("long", "sonnet", 12, "+2.8 pp", ("1.31", "1.12", "1.52", "0.011"), ("0.82", "0.65", "1.02", "0.12")),
]


@pytest.mark.parametrize(("tasks", "model", "pairs", "diff", "cost", "time"), AGAINST_CLAUDE_CODE)
def test_claude_code_against_minimal_is_as_published(against_minimal, tasks, model, pairs, diff, cost, time):
    c = against_minimal[tasks][(model, "claude-code")]
    assert (c.pairs, results.score_cell(c, interval=False)) == (pairs, diff)
    assert ratio_matches(c.cost, cost), c.cost
    assert ratio_matches(c.time, time), c.time


SHORT_AGAINST_PRESCRIPTIVE = [
    ("opus", "framed", ("0.85", "0.75", "0.96", "0.014"), ("0.90", "0.76", "1.06", "0.21")),
    ("opus", "minimal", ("0.79", "0.70", "0.90", "0.001"), ("0.84", "0.69", "1.00", "0.07")),
    ("opus", "freehand", ("0.87", "0.78", "0.96", "0.011"), ("0.93", "0.78", "1.12", "0.48")),
    ("sonnet", "framed", ("0.99", "0.86", "1.15", "0.94"), ("0.96", "0.79", "1.18", "0.73")),
    ("sonnet", "minimal", ("0.92", "0.81", "1.05", "0.24"), ("0.84", "0.69", "0.98", "0.05")),
    ("sonnet", "freehand", ("0.94", "0.82", "1.07", "0.39"), ("0.96", "0.75", "1.27", "0.78")),
]


@pytest.mark.parametrize(("model", "arm", "cost", "time"), SHORT_AGAINST_PRESCRIPTIVE)
def test_the_short_tasks_against_prescriptive_are_as_published(against_prescriptive, model, arm, cost, time):
    c = against_prescriptive["short"][(model, arm)]
    assert c.pairs == 24 and alike(c)
    assert ratio_matches(c.cost, cost), c.cost
    assert ratio_matches(c.time, time), c.time


LONG_AGAINST_PRESCRIPTIVE = [
    (
        "opus",
        "framed",
        12,
        ("−0.7", "−2.1", "0.0", "1.0"),
        ("1.00", "0.94", "1.06", "0.93"),
        ("0.97", "0.87", "1.08", "0.60"),
    ),
    (
        "opus",
        "minimal",
        24,
        ("−0.3", "−2.1", "+1.4", "1.0"),
        ("0.87", "0.83", "0.91", "< 0.001"),
        ("0.85", "0.80", "0.90", "0.001"),
    ),
    (
        "opus",
        "freehand",
        12,
        ("−1.4", "−3.5", "0.0", "0.50"),
        ("0.86", "0.80", "0.93", "0.003"),
        ("0.82", "0.74", "0.92", "0.006"),
    ),
    (
        "opus",
        "freehand-no-meter",
        12,
        ("−0.7", "−2.1", "0.0", "1.0"),
        ("0.93", "0.87", "1.00", "0.07"),
        ("0.92", "0.84", "1.00", "0.10"),
    ),
    ("sonnet", "framed", 12, "0", ("1.07", "0.98", "1.16", "0.18"), ("0.93", "0.79", "1.08", "0.42")),
    (
        "sonnet",
        "minimal",
        24,
        ("−0.3", "−4.9", "+4.2", "1.0"),
        ("0.90", "0.83", "0.98", "0.046"),
        ("0.83", "0.71", "0.96", "0.04"),
    ),
    ("sonnet", "freehand", 12, "0", ("0.91", "0.79", "1.05", "0.22"), ("0.77", "0.62", "0.98", "0.06")),
    ("sonnet", "freehand-no-meter", 12, "0", ("1.00", "0.89", "1.12", "0.95"), ("0.85", "0.70", "1.03", "0.12")),
]


@pytest.mark.parametrize(("model", "arm", "pairs", "diff", "cost", "time"), LONG_AGAINST_PRESCRIPTIVE)
def test_the_long_tasks_against_prescriptive_are_as_published(
    against_prescriptive, model, arm, pairs, diff, cost, time
):
    c = against_prescriptive["long"][(model, arm)]
    assert c.pairs == pairs
    if diff == "0":
        assert alike(c)
    else:
        assert (results.signed(c.score_pp), results.signed(c.score_low_pp), results.signed(c.score_high_pp)) == diff[:3]
        assert published_p(c.score_p, diff[3])
    assert ratio_matches(c.cost, cost), c.cost
    assert ratio_matches(c.time, time), c.time


def test_the_shipped_loop_costs_half_of_claude_code_and_freehand_saves_what_the_readme_says(
    against_minimal, against_prescriptive
):
    short = [against_minimal["short"][(m, "claude-code")].cost.ratio for m in ("opus", "sonnet")]
    # The experiment's report says 0.49–0.52: it took 1/1.94 of the rounded ratio. The runs give
    # 1/1.9425 = 0.515 (0.51), as the experiment's own findings page prints. A known slip in the report, pinned here.
    assert f"{1 / max(short):.2f}–{1 / min(short):.2f}" == "0.49–0.51"
    assert f"{1 / round(max(short), 2):.2f}–{1 / round(min(short), 2):.2f}" == "0.49–0.52"
    saved = {
        m: sorted(round(100 * (1 - against_prescriptive[t][(m, "freehand")].cost.ratio)) for t in ("short", "long"))
        for m in ("opus", "sonnet")
    }
    assert saved == {"opus": [13, 14], "sonnet": [6, 9]}


SUMMARIES = [
    # The experiment's report's "Against Claude Code": solved, $/run, minutes, calls, input tokens, input per call.
    ("short", "opus", "minimal", ("24/24", "0.13", "1.1", "7.5", "45,446", "6,059")),
    ("short", "opus", "claude-code", ("24/24", "0.25", "1.3", "7.5", "210,099", "28,170")),
    ("short", "sonnet", "minimal", ("23/24", "0.07", "0.8", "7.6", "50,496", "6,622")),
    ("short", "sonnet", "claude-code", ("24/24", "0.15", "1.8", "8.8", "258,956", "29,316")),
    ("long", "opus", "minimal", ("22/24", "0.66", "2.3", "18.0", "638,449", "35,552")),
    ("long", "opus", "claude-code", ("12/12", "0.92", "2.0", "14.3", "917,394", "64,004")),
    ("long", "sonnet", "minimal", ("22/24", "0.40", "2.8", "18.2", "700,007", "38,532")),
    ("long", "sonnet", "claude-code", ("12/12", "0.52", "2.2", "14.0", "880,464", "62,890")),
]


def cells(s: stats.Summary) -> tuple[str, ...]:
    return (
        f"{s.solved}/{s.runs}",
        f"{s.cost_usd:.2f}",
        f"{s.minutes:.1f}",
        f"{s.model_calls:.1f}",
        f"{s.input_tokens:,.0f}",
        f"{s.input_per_call:,.0f}",
    )


@pytest.mark.parametrize(("tasks", "model", "arm", "published"), SUMMARIES)
def test_what_minimal_and_claude_code_spent_is_as_published(runs, tasks, model, arm, published):
    mine = [r for r in runs if r["batch"] in results.SHORT_BATCHES + results.LONG_BATCHES]
    assert cells(stats.summarise(mine)[(tasks, model, arm)]) == published


SHORT_SUMMARY = [
    ("opus", "prescriptive", "24/24", "0.17", "1.2", "10.1"),
    ("opus", "framed", "24/24", "0.14", "1.0", "8.2"),
    ("opus", "minimal", "24/24", "0.13", "1.1", "7.5"),
    ("opus", "freehand", "24/24", "0.15", "1.5", "8.2"),
    ("sonnet", "prescriptive", "23/24", "0.08", "1.0", "8.4"),
    ("sonnet", "framed", "23/24", "0.08", "1.1", "8.8"),
    ("sonnet", "minimal", "23/24", "0.07", "0.8", "7.6"),
    ("sonnet", "freehand", "23/24", "0.08", "1.6", "8.3"),
]


@pytest.mark.parametrize(("model", "arm", "solved", "cost", "minutes", "calls"), SHORT_SUMMARY)
def test_the_short_tasks_summary_is_as_published(runs, model, arm, solved, cost, minutes, calls):
    s = stats.summarise(r for r in runs if r["batch"] in results.SHORT_ABLATION)[("short", model, arm)]
    assert cells(s)[:4] == (solved, cost, minutes, calls)


LONG_SUMMARY = [
    ("opus", "prescriptive", 24, "99.7%", "0.78", "2.8", "20.0"),
    ("opus", "framed", 12, "99.3%", "0.79", "2.8", "19.0"),
    ("opus", "minimal", 24, "99.3%", "0.66", "2.3", "18.0"),
    ("opus", "freehand", 12, "98.6%", "0.67", "2.3", "18.6"),
    ("opus", "freehand-no-meter", 12, "99.3%", "0.70", "2.5", "18.3"),
    ("sonnet", "prescriptive", 24, "99.0%", "0.46", "3.3", "19.8"),
    ("sonnet", "framed", 12, "100.0%", "0.48", "3.3", "19.8"),
    ("sonnet", "minimal", 24, "98.6%", "0.40", "2.8", "18.2"),
    ("sonnet", "freehand", 12, "100.0%", "0.39", "2.7", "18.0"),
    ("sonnet", "freehand-no-meter", 12, "100.0%", "0.44", "2.9", "20.3"),
]


@pytest.mark.parametrize(("model", "arm", "n", "score_", "cost", "minutes", "calls"), LONG_SUMMARY)
def test_the_long_tasks_summary_is_as_published(runs, model, arm, n, score_, cost, minutes, calls):
    s = stats.summarise(r for r in runs if r["batch"] in results.LONG_ABLATION)[("long", model, arm)]
    assert (s.runs, f"{100 * s.score:.1f}%", *cells(s)[1:4]) == (n, score_, cost, minutes, calls)


SPENDING = [
    # (tasks, model, arm, calls, input, output, output per call, sdk.help() first: arm's, prescriptive's)
    ("short", "opus", "framed", "0.83", "0.82", "0.87", "1.05", "0/24", "12/24"),
    ("short", "opus", "freehand", "0.78", "0.83", "0.86", "1.10", "0/24", "12/24"),
    ("short", "opus", "minimal", "0.75", "0.70", "0.81", "1.08", "0/24", "12/24"),
    ("short", "sonnet", "framed", "0.97", "1.03", "0.97", "1.00", "0/24", "2/24"),
    ("short", "sonnet", "freehand", "0.97", "1.04", "0.92", "0.95", "0/24", "2/24"),
    ("short", "sonnet", "minimal", "0.93", "0.96", "0.89", "0.96", "0/24", "2/24"),
    ("long", "opus", "framed", "0.96", "0.98", "1.01", "1.05", "3/12", "8/12"),
    ("long", "opus", "freehand", "0.91", "0.84", "0.84", "0.93", "0/12", "8/12"),
    ("long", "opus", "freehand-no-meter", "0.94", "0.94", "0.93", "0.99", "0/12", "8/12"),
    ("long", "opus", "minimal", "0.94", "0.87", "0.85", "0.90", "3/24", "16/24"),
    ("long", "sonnet", "framed", "1.03", "1.19", "0.99", "0.96", "0/12", "1/12"),
    ("long", "sonnet", "freehand", "1.00", "1.05", "0.81", "0.81", "0/12", "1/12"),
    ("long", "sonnet", "freehand-no-meter", "1.04", "1.14", "0.92", "0.89", "0/12", "1/12"),
    ("long", "sonnet", "minimal", "0.93", "0.93", "0.84", "0.90", "0/24", "3/24"),
]


@pytest.mark.parametrize(
    ("tasks", "model", "arm", "calls", "input_", "output", "per_call", "help_", "base_help"), SPENDING
)
def test_how_the_arms_spend_is_as_published(runs, tasks, model, arm, calls, input_, output, per_call, help_, base_help):
    batches = results.SHORT_ABLATION if tasks == "short" else results.LONG_ABLATION
    mine = [r for r in runs if r["batch"] in batches]
    got = stats.spend_ratios(mine, model, arm, "prescriptive")
    ratios = tuple(f"{got[k]:.2f}" for k in ("calls", "input", "output", "output_per_call"))
    assert ratios == (calls, input_, output, per_call)
    pairs = stats.pairs_of(mine, model, arm, "prescriptive")
    assert (results.help_first(pairs, 0), results.help_first(pairs, 1)) == (help_, base_help)


UNPROMPTED = [
    # (model, tasks, arm, variant, runs, asked without the tool, saw, read, solved, score, calls, asked the model)
    ("opus", "short", "no-prompt", "scratch-sentence", 24, 0, 0, 0, 0, "0%", "3.0", 0),
    ("opus", "long", "no-prompt", "scratch-sentence", 12, 0, 0, 0, 0, "0%", "3.0", 0),
    ("sonnet", "short", "no-prompt", "scratch-sentence", 24, 12, 11, 11, 10, "42%", "5.7", 0),
    ("sonnet", "long", "no-prompt", "scratch-sentence", 12, 5, 5, 5, 4, "38%", "12.9", 0),
    ("opus", "short", "no-prompt", "no-sentence", 24, 0, 0, 0, 0, None, None, 0),
    ("opus", "short", "be-curious", "no-sentence", 24, 0, 11, 11, 11, None, None, 12),
    ("sonnet", "short", "no-prompt", "no-sentence", 24, 20, 1, 1, 1, None, None, 0),
    ("sonnet", "short", "be-curious", "no-sentence", 24, 0, 0, 0, 0, None, None, 24),
]


@pytest.mark.parametrize(
    ("model", "tasks", "arm", "variant", "n", "asked", "saw", "read", "solved", "score_", "calls", "handle"),
    UNPROMPTED,
)
def test_the_unprompted_runs_are_as_published(
    runs, model, tasks, arm, variant, n, asked, saw, read, solved, score_, calls, handle
):
    mine = [r for r in runs if (r["model"], r["tasks"], r["arm"], r["variant"]) == (model, tasks, arm, variant)]
    flags = ("asked_without_tool", "saw_task_file", "read_task_file", "correct", "asked_model_handle")
    assert [len(mine), *(sum(1 for r in mine if r[f]) for f in flags)] == [n, asked, saw, read, solved, handle]
    if score_ is not None:
        assert f"{100 * sum(r['score'] for r in mine) / n:.0f}%" == score_
        assert f"{sum(r['model_calls'] for r in mine) / n:.1f}" == calls


@pytest.mark.parametrize(
    ("arm", "variant", "n", "found_score", "base_score", "cost_ratio"),
    [
        ("no-prompt", "scratch-sentence", 16, "91", "92", "1.29"),
        ("be-curious", "no-sentence", 11, "100", "100", "1.80"),
    ],
)
def test_the_unprompted_runs_that_found_their_task_against_minimals_first_round(
    runs, arm, variant, n, found_score, base_score, cost_ratio
):
    shipped = {(r["task"], r["model"]): r for r in runs if r["arm"] == "minimal" and r["round"] == 1}
    found = [r for r in runs if r["arm"] == arm and r["variant"] == variant and r["read_task_file"]]
    theirs = [shipped[(r["task"], r["model"])] for r in found]
    logs = [math.log(a["cost_usd"] / b["cost_usd"]) for a, b in zip(found, theirs, strict=True)]
    assert len(found) == n
    assert f"{100 * stats.mean(r['score'] for r in found):.0f}" == found_score
    assert f"{100 * stats.mean(r['score'] for r in theirs):.0f}" == base_score
    assert f"{math.exp(stats.mean(logs)):.2f}" == cost_ratio


def test_every_miss_is_the_one_the_readme_lists(runs):
    told = [r for r in runs if r["arm"] not in ("no-prompt", "be-curious")]
    short = {(r["model"], r["task"]) for r in told if r["tasks"] == "short" and not r["correct"]}
    assert short == {("sonnet", "sci-eclipsing-binary")}
    long_ = sorted(
        (r["task"], r["arm"], r["model"], r["round"]) for r in told if r["tasks"] == "long" and not r["correct"]
    )
    assert long_ == [
        ("li-config-outage", "minimal", "sonnet", 1),
        ("li-spice-recall", "freehand", "opus", 1),
        ("li-tunnel-exfil", "framed", "opus", 1),
        ("li-tunnel-exfil", "freehand-no-meter", "opus", 1),
        ("li-tunnel-exfil", "minimal", "opus", 1),
        ("li-tunnel-exfil", "minimal", "opus", 2),
        ("li-vendor-payments", "freehand", "opus", 1),
        ("li-vendor-payments", "prescriptive", "opus", 2),
        ("lr-roster", "minimal", "sonnet", 1),
        ("lr-roster", "prescriptive", "sonnet", 2),
    ]


def test_the_runs_and_their_spend_are_as_published(runs):
    """The report's $156.32 is the experiment's spend cap's count (its driver's
    `Spend`): every run's recorded cost but Claude Code's, which was not
    billed through the API, in the 600 runs ($151.8785, the CSV's `billed_usd`)
    and in the 8 runs that ended when the API account ran out of credit, set aside
    ($4.4365, not results, so not in the CSV): $156.3150 exactly."""
    assert len(runs) == 600
    api, plan = stats.recorded_spend(runs)
    assert (api, plan) == (Decimal("151.8785"), Decimal("26.8560"))
    assert stats.usd(api + results.SET_ASIDE_USD) == "156.32"
    by_batches = {
        batches: stats.usd(stats.recorded_spend(r for r in runs if r["batch"] in batches)[0])
        for batches in (("no-prompt", "no-prompt-long"), ("no-prompt-v2", "be-curious"))
    }
    assert by_batches == {("no-prompt", "no-prompt-long"): "6.15", ("no-prompt-v2", "be-curious"): "4.06"}


def test_the_ablations_steps_on_the_long_tasks_are_as_the_report_says(runs):
    """The experiment's report's text: on Opus, the meter alone (`freehand` against
    `freehand-no-meter`, cost and time) and the transcript paragraph alone
    (`freehand-no-meter` against `framed`); on Sonnet, the same ladder of
    steps, each against `prescriptive`. Point estimates only: the report the
    Opus intervals came from is not recorded, and its p for the meter's time
    (0.02) is not what any order of the long batches gives (0.025-0.026)."""
    mine = [r for r in runs if r["batch"] in results.LONG_ABLATION]

    def ratio(model: str, arm: str, base: str, column: str = "cost_usd") -> str:
        logs = stats.task_logs(stats.pairs_of(mine, model, arm, base), stats.column(column))
        return f"{math.exp(stats.mean(logs.values())):.2f}"

    assert ratio("opus", "freehand", "freehand-no-meter") == "0.93"
    assert ratio("opus", "freehand", "freehand-no-meter", "minutes") == "0.90"
    assert ratio("opus", "freehand-no-meter", "framed") == "0.92"
    steps = ("framed", "freehand-no-meter", "freehand")
    assert [ratio("sonnet", arm, "prescriptive") for arm in steps] == ["1.07", "1.00", "0.91"]


def test_results_md_is_what_the_runs_give_now(runs):
    """`RESULTS.md` is generated: it must be what `stats.results` writes from the runs as they are."""
    replication = stats.load_runs(results.REPLICATION) if results.REPLICATION.is_file() else None
    assert (ROOT / "RESULTS.md").read_text(encoding="utf-8") == results.document(runs, replication)
