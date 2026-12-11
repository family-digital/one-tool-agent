# Method

How the 600 runs were made and measured, what limits them, and how this repository's harness differs
from the one they ran on.

## Tasks

36 tasks, written for this experiment by authoring agents, in [`tasks/`](tasks). None was public when the
runs were made, so no model tested could have learned them; published here, later models may have. Each
has a seeded generator of its data (`make_data.py`). Each has an independent reference solution
(`solution.py`) that must agree with the answer key, and `harness/make_tasks.py` checks that it does. The
agent sees the statement and the task's `data/`, nothing else. It ends its reply with a line
`ANSWER: <value>`, which `harness/grade.py` checks: an exact value, a number within a tolerance, a set or
list, JSON, or, for the long tasks, a JSON object graded part by part.

| Set | Family | Ids | What the agent does |
|---|---|---|---|
| short | data forensics | `df-*` (6) | finds a figure in messy, deceptive data: clock skew, retries, schema drift |
| short | code repair | `cr-*` (6) | fixes, ports or speeds up a program until it gives the right output |
| short | science | `sci-*` (6) | fits, simulates or searches: periods, kinetics, ground states |
| short | search | `ss-*` (6) | solves a puzzle or optimisation over generated data |
| long | investigation | `li-*` (4) | answers 12 chained questions over a large corpus of logs and records |
| long | build | `lb-*` (4) | builds a system from a made-up spec, checked on 10–12 inputs |
| long | repair | `lr-*` (4) | repairs a codebase of about 3,000 lines with 14–15 planted bugs, checked by 11–12 probes |

The short tasks were rated medium (1 per family), hard (3) or very hard (2) by their authors. Each was
solved in 3 to 30 calls. The long ones were written to need 40 to 150 steps, and the loop's prompted arms
solved them in 6 to 54 (Claude Code in 5 to 40). The repair tasks keep their correct code in `golden/`,
beside the generator that plants the bugs; it never reaches the agent.

One key was wrong and was corrected after the runs. For `lr-roster`, all four first runs listed
2027-12-31 among the holidays, and the key did not. That date is New Year's Day 2028 observed on the
Friday before, inside the range asked for, and the spec is on the runs' side. The reference was fixed,
and its old behaviour is declared as a planted bug, so the data stays as every run saw it. Each run's
recorded answer is graded against the key as it is now.

Some identifiers were replaced for publication, after the runs. Where a task had put a real party in a
hostile role (an attacker's address, its hosting network or domain, a fraud's bank account or mailbox),
or used a real party's own identifier as its data (a payment provider's key format, a company's VAT
number), the identifier was replaced one for one with a reserved or invented one: a documentation address
or AS number, a `.example` or `.test` domain, a bank code no bank holds. The replacement was made in the
generator, the answer key and the recorded answers alike, so every score is the one recorded. The runs
saw the original identifiers, and each task's regenerated data equals what they saw with the replacement
applied, file by file. The tasks are `li-tunnel-exfil`, `df-compromised-account`, `li-vendor-payments`,
`li-config-outage` and `lr-billing`; the rest changed only in comments or in how a string is spelt in the
source, and their data is byte for byte what the runs saw. Two things read differently now. In
`li-tunnel-exfil`, the attacker's three addresses are the only documentation addresses in the VPN log,
where the employees' homes are in real ISP ranges; the intel table already set them apart as the only
hosting addresses. And the prompts still say "public address", as the runs read them.

## Arms

Every arm gave the model one tool: Python, in an interpreter that keeps its state between calls. A
long result was cut to its first and last 6,000 characters. The arms differ in what the model is told,
whether a meter line follows each step, and whether the context is a file the model may edit.

| Arm | Recorded as | System prompt | Meter | Context |
|---|---|---|---|---|
| `prescriptive` | `code` | the old guide: precise tips | no | the conversation |
| `framed` | `code-bare` | Freehand's framing, its tool paragraph and its finish | no | the conversation |
| `freehand-no-meter` | `freehand-no-meter` | Freehand's prompt, less the sentence about the meter | no | `transcript.json`, editable |
| `freehand` | `freehand` | Freehand's prompt | yes | `transcript.json`, editable |
| `minimal` | `code-next` | Freehand's framing, its tool paragraph, one sentence on context, the meter and the finish: the loop that shipped | yes | the conversation |
| `claude-code` | `claude-code` | Claude Code's own (`claude -p`, version 2.1.340) | its own | its own |
| `no-prompt` | `no-prompt` | none; the task is `TASK.md` beside `data/`, and the whole prompt is "go" | no | the conversation |
| `be-curious` | `be-curious` | none; as `no-prompt`, and the prompt is "be curious" | no | the conversation |

The original runs' guides, word for word. `prescriptive`:

> You work by writing Python. Your one tool runs it in an interpreter that keeps its variables, imports
> and functions between calls; `sdk` is already in scope, and it is the only way to reach anything outside
> the interpreter: there is no network and no file but your own scratch directory. Call a verb as
> `sdk.<handle>.<verb>(name=value)`; it returns plain data or raises `SdkError` (`.code`, `.message`).
> `sdk.help()` lists everything. Batch work into one call where you can, print summaries rather than raw
> dumps (long output is cut to its head and tail), and show an image or a chart with `display(...)` or
> matplotlib. When you have the answer, reply in plain words without calling the tool.

`minimal`:

> You run inside a minimal framework: one loop that sends this conversation to you, runs the tool you
> call, and appends its results. Nothing else is decided for you. How you approach the task, how you use
> your context, and so on are all yours to manage. We do not restrict how you complete the task; your
> goal is to complete it as efficiently and accurately as possible, giving it your best effort.
>
> Tool: python__run. It runs Python in an interpreter that keeps its variables, imports and functions
> between calls. `sdk` is already in scope and is the only way to reach anything outside it (`sdk.help()`
> lists what it can call); there is no network and no file but your working directory. You set how long
> each call may run (`timeout_s`).
>
> Everything a call prints stays in this conversation and is sent to you again on every later step, so
> print what you need and no more: good context management reduces overhead and keeps you focused.
>
> After each step the framework appends one line with the step number, the current context size, tokens
> and cost so far, and elapsed time. When the task is done, reply without calling the tool: that reply
> ends the task, so say what was produced and where.

Freehand's transcript paragraph, in `freehand` and `freehand-no-meter`, in place of the third paragraph:

> Your editable context is stored in `transcript.json` in your working directory, as {"items": [...]}:
> the messages of this conversation. The framework writes it after every step. You can edit it to remove,
> shorten or reorganize anything; if the file changes, your version is what gets sent next. Good context
> management should reduce overhead and remove irrelevant information from the context so you can stay
> more focused and do better work.

The meter line, appended to the newest message after each step:

```
[harness] step 3 | context 6,059 tokens | total in 18,200 (cached 12,000) out 1,234 | $0.05 of $8.00 | 0.4 of 45 min elapsed
```

Before the guide, the system prompt listed what `sdk` could call and gave the date; the unprompted arms
sent no system prompt at all. The unprompted arms ran in two versions of the tool's description. The first said there
was "no file but a scratch directory". That was untrue with `TASK.md` beside the data, so it was taken out
(RESULTS.md, "The unprompted runs").

## Models and runs

- **Models.** Claude Opus 5.5 and Claude Sonnet 5.5, each at its default thinking and effort (Opus
  medium, Sonnet high). Thinking was not sent back in the conversation.
- **Limits.** A short task had at most 45 minutes and $8 a run; a long one 90 minutes and $15. A single
  code run could take up to 600 seconds, as the model chose.
- **Rounds.** On the short tasks each arm ran once per task and model. On the long tasks `prescriptive`
  and `minimal` ran twice and the others once. Claude Code ran each task once per model.
- **Endpoints.** The short tasks ran at Anthropic's OpenAI-compatible endpoint, which caches nothing.
  Their cached cost is modelled: each request reads from the cache the share of its start that the
  previous request also sent, and writes the rest. On two runs through a caching gateway the model gave
  $0.254 and $0.170 against $0.253 and $0.172 billed. Everything after went through that gateway to the
  Messages API, with automatic prompt caching, billed as cached. The two kinds are reported apart.
- **Claude Code** ran headless (`claude -p`), one run at a time, with none of the machine's setup:
  no user settings, plugins, hooks, MCP servers, skills or `CLAUDE.md`. Its permission prompts were off,
  its web tools denied, and it had the same Python libraries on its `PATH`. A Seatbelt profile held each
  run, and a proxy let it reach only Anthropic's hosts. Its cost is the `total_cost_usd` it reports, at list
  prices; it was not billed through the API.
- **Spend.** $156.32 billed through the API, eight runs cut short when the API account ran out of
  credit included. Claude Code's runs come to $26.86 at list prices. RESULTS.md, "Spend", has each batch.

## Statistics

Every comparison is paired by task, and by round where both arms ran two, as in the paper's Appendix G.

- **Scores:** the difference in score, with a 95% bootstrap interval over tasks and a two-sided sign-flip
  permutation p-value.
- **Cost and time:** the geometric mean over tasks of one arm's over the other's (each task's rounds
  averaged first), with a bootstrap interval and a sign-flip p on the logarithms.
- **Settings:** seed 20261208, 20,000 bootstrap resamples, 50,000 sign flips.

`stats/results.py` replays each table's runs in the order the experiment's own report read them, so every
figure matches the report's bit for bit (`tests/test_stats.py` checks the published ones). A score counts
the parts right over the parts asked; "solved" means every part right.

## What limits these results

- **The tasks never reached the regime Freehand is built for.** The largest context was about 140,000
  tokens of a 1,000,000-token window, so self-managed context and compaction were never needed.
- **Both models are at the ceiling.** Score comparisons rest on a handful of misses, so accuracy effects
  cannot be seen here, and neither can the paper's "crutch to cage" reversal.
- **One or two rounds.** The splits of the long-task saving (paragraph, meter) are each borderline alone.
- **Defaults only.** Sonnet at high effort is not a weaker tier in the way the paper's lower models are.
- **Our tasks.** No public benchmark, so nothing calibrates them against one.
- **One judgement call leaned with the wording.** See LESSONS.md, lesson 7.

## This repository's harness, against the one the runs used

The runs used a production harness: a jailed IPython interpreter (bubblewrap on Linux, Seatbelt on
macOS) with an `sdk` object in scope, driven over chat completions. `harness/` is a small rebuild of the
same loop, for rerunning the experiment. Its differences:

| | The runs | `harness/` |
|---|---|---|
| Model API | chat completions, uncached (short tasks) or through a caching gateway (long) | the Messages API directly, automatic caching, streamed |
| Interpreter | IPython in a jail, rich display, images shown to the model | plain Python in a Docker container: printed output and the last expression's `repr`, no images |
| `sdk` | in scope, its verbs listed in the system prompt | none; the prompts drop the sentences about it, and `prescriptive` drops the one about `display(...)` |
| Tool | `python__run` | `python`, the same inputs: `code`, `intent`, `timeout_s`, `reset` |
| Loop checks | credentials masked; a note when the same call repeats, or the reply is empty | an empty reply is asked for again; nothing else (neither note fired in the 528 recorded runs of the loop) |
| Claude Code | not on an API key; Seatbelt, network only to Anthropic's hosts | on an API key, in Docker; the container's network is open, the web tools denied |

What to expect from it: lower absolute costs for the loop arms, since the system prompt is shorter, and
so larger ratios against Claude Code. Expect a smaller gap between `prescriptive` and `minimal` on the
short tasks: much of it came from the `sdk.help()` sentence, which has no counterpart here. The
unprompted arms see the second tool description, without the "scratch directory" clause.
