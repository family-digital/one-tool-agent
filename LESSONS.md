# Lessons

What 600 runs of an agent loop taught us about building one. Each lesson says what we saw, how sure we
are, and what we would do with it. The numbers are in [RESULTS.md](RESULTS.md) and how they were made in
[METHOD.md](METHOD.md). "Opus" and "Sonnet" are Claude Opus 5.5 and Claude Sonnet 5.5 at their default
thinking and effort. The tasks are our own, so treat every number as true of tasks like these. Arms are
compared in pairs on the same tasks. A ratio below 1 means cheaper or faster, with its 95% interval in
brackets.

## 1. Most of an agent's cost is what every call carries

Claude Code and our one-tool loop made the same number of model calls on the short tasks (7.5 each on
Opus) and got the same answers (24 of 24). Claude Code cost **1.94×** as much on Opus [1.81, 2.10] and
**2.05×** on Sonnet [1.75, 2.45]. The whole difference was what each call carried: about 28,000 input
tokens a call against 6,000. Claude Code's system prompt and the definitions of its many tools go out
with every request. On the long tasks the conversation itself outgrows that fixed part, and the gap
narrows to 1.41× on Opus and 1.31× on Sonnet.

**What to do.** Measure input tokens per call before anything else. Whatever is fixed in a harness (the
system prompt, the tool definitions, the reference text) is paid on every call of every task. Caching
makes the repeats cheap, but not free, and the first call of every run pays full price. Every tool and
paragraph you add has to earn that cost.

## 2. One stateful interpreter is enough tool for data and code work

The loop gives the model one tool: Python, in an interpreter that keeps its variables between calls. With
it, both models solved 23 or 24 of the 24 short tasks and scored 98.6–100% on the long ones:
investigations written to need 40 to 150 steps, systems built from a spec, and 3,000-line codebases with
14 or 15 planted bugs. Claude Code, with its shell, file editor, search and sub-agents, did no better. The
model writes whatever tool it needs, as code, on the spot.

**What to do.** Start with one execution tool. Add a tool when a task shows it needs one, not because a
harness usually has it.

## 3. Say what matters, not how to do it

Our loop used to give the model precise tips: batch the work, print summaries, "`sdk.help()` lists
everything". On the short tasks, swapping them for Freehand's framing cost Opus **15% less** (0.85
[0.75, 0.96]): the task is the model's own to manage, as efficiently and accurately as it can. Mostly
the model took fewer steps. One cause shows in the transcripts. Under the tips, Opus spent its first call
on `print(sdk.help())` alone in 12 of the 24 tasks, because a sentence named it. Under the framing, it
did so in none.

**What to do.** Every sentence in a system prompt can become a step. A sentence meant as reference ("X
lists everything") reads as a suggestion. Prefer stating the goal and the constraint over prescribing the
workflow. Then look at what the first few calls of a run actually do.

## 4. Say what things cost, and show the bill

On the long tasks the framing alone saved nothing. Two other things did, each about 7–8% on Opus:

- **Telling the model its context has a cost.** Freehand's paragraph about its editable transcript says
  that "good context management should reduce overhead". It saved money by what it says: almost no run
  touched the file.
- **A meter line** after each step: the step, the context size, the tokens and spend so far, the minutes
  used.

Neither is significant alone (p = 0.09 and 0.10). The loop that shipped (`minimal` here) carries both,
with the framing. The paragraph's message became one sentence: whatever a call prints is sent again on
every later step, so print what you need and no more. It cost **13% less** than the old loop on Opus's long tasks (0.87 [0.83, 0.91])
and 10% less on Sonnet's (0.90 [0.83, 0.98]). It took 15–17% less time, at the same scores. The way it
works shows in the counts: the models wrote less per call.

**What to do.** Both are a few lines of code and cost nothing. Append the meter line to the newest
message and leave it there, so every request still starts the way the last one did and the cache holds.

## 5. Given control of its own context, no model used it

Freehand's central idea is that the model manages its own context: the conversation is a file,
`transcript.json`, that the model may edit, and its edited version is what gets sent next. In 96 runs
of the two Freehand arms, **no model edited it once**, and only one call in 24 runs even read it. What
Freehand saved came from its prompt and its meter. One caveat matters: no task came near the context
window. The largest context of any run was about 140,000 tokens of a million, so this mechanism never
met the conditions it is built for.

**What to do.** Before crediting a mechanism with a gain, check that it was used. Below the window, a
self-managed context is a capability that goes unused.

## 6. A minimal prompt has a floor: say there is a task

With no system prompt and the single word "go", the task sitting in the working directory as `TASK.md`:

- **Opus never found its task** (0 of 60 runs, with the clause below and without it). It looked at what
  its tool offered, found no task, and asked what to do.
- **Sonnet's behaviour hung on one clause of the tool's description.** With a clause that mentioned "a
  scratch directory", it listed the folder and found the task in 11 of 24 short runs. With the clause
  removed, it did so in 1 (p = 0.002).
- **"Be curious" sent Opus looking.** It found the task in 11 of 24 runs and solved it every time, at
  1.8× the loop's cost. It sent Sonnet to explore the model handle in its interpreter instead, putting
  questions of its own to the model (0 of 24 found the task).

**What to do.** A tool's description is part of the prompt, and the model reads every word of it.
Minimal does not mean empty: tell the model there is a task and where it is.

## 7. Wording moves judgement calls, not only cost

One question was genuinely ambiguous: how many files an attacker read, 86 or 92, depending on how two
logons are read. Under the new framing, Opus chose the narrower reading in 4 of 4 runs. Under the old
guide and the full Freehand prompt, it chose the broader one in 3 of 3. Sonnet chose the broader one in
all 7 of its runs. It is one question among about 140, so it may be chance.

**What to do.** When you change a prompt, read the answers that changed, not only the score.

## 8. At the ceiling, the harness moves cost, not accuracy

Both models solved nearly every task under every arm, so no arm changed scores. The paper's claim that a
prescriptive harness helps weaker models ("crutch to cage") could not be tested here: there was no gap
to reverse.

**What to do.** Judge harness changes on cost and time, paired by task. To see accuracy move, use harder
tasks or weaker models.

## 9. Measure in pairs, on tasks no model has seen

Cost varies about tenfold from one task to the next, so an unpaired average would hide a 10–20% effect.
Each comparison here pairs two arms on the same task: a geometric mean of the ratios, an interval
resampled over tasks, and a sign-flip test. The tasks were written for this experiment, each with an
independent reference solution, and were not public when the runs were made, so no model tested could
have memorized them. A wrong answer key turned up this way and was corrected: all four first runs of one
task disagreed with the key, and the runs were right.

**What to do.** Build a few dozen tasks of your own with checked keys. Run every arm on all of them, and
report ratios with intervals. When every run disagrees with a key, check the key.
