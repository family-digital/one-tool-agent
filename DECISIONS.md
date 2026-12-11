# Decisions

Each decision, when it was made, and why.

## The repository (2026-12-10)

- **The production harness the runs used is described only as far as the method needs** (METHOD.md, its
  last section, and the prompts it quotes). Its code and its records are not published.
- **Commits under a GitHub no-reply address,** so no personal address enters the history.
- **Public arm names, with the recorded names kept beside them.** `code` → `prescriptive`, `code-bare`
  → `framed`, `code-next` → `minimal`. The recorded names describe a codebase a reader cannot see; the
  CSV keeps both (`arm`, `original_arm`).

## The numbers (2026-12-10)

- **The 600 runs are published as one CSV of rows, not as transcripts.** The rows carry every figure the
  documents quote, including the behaviour read from the transcripts (first call `sdk.help()`, saw or
  read `TASK.md`, asked the model handle, transcript edits). The transcripts are not published: they show
  the production harness's internals.
- **`RESULTS.md` is generated, and a test fails when it is stale.** Its tables are replayed in the order
  the experiment's report read the runs, so every figure matches the report bit for bit. The CSV keeps
  each run's line number and full-precision floats so that the replay is exact.
- **Two of the experiment's in-text figures do not reproduce, and this repository uses the
  reproduced ones.** 0.49–0.51 replaces 0.49–0.52 (1/1.9425 is 0.5148). The meter's time p is 0.025, not
  0.02.
- **The ladder of parts (framing, paragraph, meter) is a table of its own.** The lessons quote it, so
  each of its figures has to come from the data. The experiment had them only in prose.
- **`$156.32` is the API spend, eight set-aside runs included.** It is `cost_usd` over every run and
  set-aside run that was not Claude Code's: $151.88 in the CSV plus $4.44 in the set-aside runs. Money is
  summed with `Decimal`, which gives the published cent.
- **`export.py` takes its source folder as a required argument.** A default would write a path of the
  machine it ran on into a public file.

## The harness (2026-12-10)

- **One loop file, a Docker sandbox, and Claude Code in a container.** It is meant to be read in one
  sitting and rerun with one key.
- **The interpreter runs in its own container.** It has no network, a read-only root, and memory, CPU
  and process caps. It runs as the host user, with one folder mounted, and the API key never enters it.
  The original kept every key out of the jail too.
- **The Messages API directly, with top-level `cache_control`.** That is what the original's gateway
  sent. Thinking is not sent back and no effort is set, as in the original runs.
- **No `sdk`, no images, no credential masking, no loop detector.** The tasks need none of them. Neither
  loop note fired in the 528 recorded runs (checked in the records), and a sandbox without keys has no
  credential to mask. METHOD.md lists each difference and what to expect from it.
- **Prompts kept word for word except where they name what this harness lacks.** The sentences about
  `sdk` and `display(...)` are dropped. The tool is `python` rather than `python__run`.
- **Claude Code in Docker on an API key.** The original's sign-in and Seatbelt profile are macOS-only
  and tied to one machine. The key is in Claude Code's own process, as always. The container's network
  is open, and the web tools are denied by its settings.
- **Claude Code pinned at 2.1.340 and the interpreter's libraries at the original versions,** with base
  images pinned by digest. Node comes from `node:22-slim`, because Claude Code 2.1.340 needs Node 22 or
  later and Debian's is older.
- **Task data is regenerated, then checked against the keys.** The `tasks` group pins numpy, pandas,
  openpyxl and pyyaml at the original versions. `make_tasks` stops on any task whose reference solution
  disagrees with its key. All 36 passed (about 14 minutes on an M-series Mac).
- **Checked end to end on one task.** The minimal, no-prompt, prescriptive, freehand and claude-code arms
  ran on `df-app-sessions` with Sonnet, at $0.22 in all. Every arm that was given the task solved it.
  `no-prompt` asked what the task was, as Sonnet did in the original runs. Caching read back as expected,
  and Claude Code reported 2.1.340 on the key.
- **No full replication yet.** When one runs, its rows go in `results/replication/`, and `RESULTS.md`
  gains a section for them.

## Publication (2026-12-10)

- **Published by Family Digital Foundation, in the `family-digital` organisation, source-available.** The MIT
  License with the Commons Clause covers everything here: the code, the tasks, the data and the documents.
  One licence, so no part of it may be sold; CC BY 4.0, which would have let anyone sell the data, is
  gone. `LICENSE` is the Foundation's other source-available repositories' text word for word, and the
  README says in plain words what it allows. Freehand's text keeps its own MIT terms: the Commons Clause
  covers the Foundation's work only (`THIRD_PARTY_NOTICES.md`).
- **The history starts at publication.** The repository's first commit is the published one. The package's
  earlier commits carried other licences, and publishing them would have published that version under them.
- **Real identifiers appear only in benign roles.** Every invented person, company, address, network,
  domain and bank account in the tasks uses reserved space: `.example` and `.test` domains, the
  documentation address ranges and AS numbers, bank codes no bank holds with test BICs. A real name is kept
  only where its role is benign: public websites the scenarios' staff browse, the ISP address ranges their
  homes are drawn from, the company's own bank, the textbook example IBAN, Illumina's adapter sequence.
  Before publication some tasks broke this rule, putting real parties in hostile roles, and those
  identifiers were replaced one for one, in the generators, the answer keys and the recorded answers
  (`results/original/runs.csv`, `given`), so every score stands as recorded (`tests/test_stats.py`
  regrades every answer against the keys). Each task's regenerated data was checked, file by file, to equal
  the data the runs saw with the same replacement applied. METHOD.md lists the tasks.
- **A replacement keeps the task the same puzzle.** A name inside an email keeps its length, since the mail
  gateway logs each message's size. An address the generator draws at random is still drawn as four
  numbers, then given the next address of a fixed shuffle of the documentation ranges, so every later draw
  is unchanged. In `df-compromised-account` every drawn address moved, not only the attackers', so theirs
  do not stand out by range. Filler rows of `li-tunnel-exfil`'s intel table take private-use AS numbers,
  since the documentation ones are too few. Names close to a real company's ("Hetzlon Online", "Telia
  Carrier", an Esri update host) were renamed. No invented name in a hostile role turned up as a real
  company in a web search.
- **What the replacement changed in reading is disclosed, not reworked** (METHOD.md, "Tasks"). In
  `li-tunnel-exfil` the attacker's addresses are now the only documentation addresses in the VPN log,
  where the employees' homes stay in real ISP ranges; moving the homes too would change the draws the data
  hangs on, and the intel table already set those addresses apart. The prompts keep "public address", as
  the runs read them. The rationale's trap about the commercial VPN's addresses describes addresses the VPN
  log never held, in the original as now; it is left as the runs saw it.
- **The Freehand arms' transcript follows no link, pipe or folder.** The working directory is the model's,
  so the model's code can leave a symbolic link to a host file, a named pipe or a folder where
  `transcript.json` was. The loop reads only a regular file, opened without following links or waiting on
  a pipe, and writes by removing what is there and creating a new file. Before, a link would have had the
  loop overwrite the host file it pointed at.
- **Both containers drop every capability and cannot gain privileges** (`--cap-drop ALL`,
  `--security-opt no-new-privileges`). Neither needs one; Claude Code 2.1.340 starts with both.
- **The README says that Claude Code's container is not a sandbox,** and `.gitignore` keeps full run
  records (`results/*/runs/`) and the README's own rerun folder (`results/mine/`) out of the repository.
- **Claude Code's cost is described as what it reported at list prices, not billed through the API,** and
  the eight set-aside runs as ended when the API account ran out of credit, which is what happened.
- **The public documents describe the production harness the runs used only as far as the method needs,**
  and the tasks' claim to novelty is dated: they were not public when the runs were made.
- **`SECURITY.md` and `CONTRIBUTING.md` follow the Foundation's other repositories.** Reports go to GitHub's
  private vulnerability reporting or the Foundation's security mailbox; contributions take the
  repository's licence. The Claude Code container is out of scope as a sandbox, by design.
- **GitHub's secret scanning and push protection guard the repository,** rather than a leak check of its
  own, which would add a tool to a repository meant to be read in one sitting. Before publication the
  tree was checked with gitleaks and with the Foundation's leak check.
