# ProveIt: an LLM debloater that must prove before it deletes

Benchmarking LLM feature-membership judgment for safe software debloating.

AMS 691.01 Topics in Applied Mathematics, Fall 2026, Stony Brook University, Group 3:
Mahesh Kandula, Sravya Atche, Sisnu Sivakumar.

Debloating tools delete every line a test suite never runs. Some of that untested
code is still needed (error handling, rare inputs). This repository measures, on three
GNU coreutils programs from ChiselBench (mkdir, uniq, sort), whether an LLM given a
plain-English list of features to keep can tell which never-tested code is still
needed, and compares it with non-LLM baselines on the same ground truth.

It also contains a debloater built from these pieces (`debloat.py`): it takes a program,
its keep/remove spec and a few documentation commands, decides what to remove
(documentation coverage + LLM judge + "prove it or keep it" execution evidence), writes
a debloated C source, builds it, and reports binary size and held-out test results.

## Results

The debloated programs, rebuilt and tested (`results/debloat/summary.md`; report Table VII, Fig. 2). Same
345 labeled units of never-tested code (mkdir, uniq, sort); held-out tests no method sees.

| Method | Needed units deleted (of 152) | Held-out tests broken (of 194) | Machine code (.text) removed |
|---|---|---|---|
| Documentation coverage only | 133 | 106 | 83.5% |
| + LLM judge (Gemini 3.5 Flash-Lite, ≥3/5 votes) | 22 | 16 | 62.5% |
| + prove it or keep it (ProveIt) | 11 | 11 | 60.8% |

- Documentation coverage selects 134 needed units for removal (`results/scores.md`, report Table VI); one sort unit could not be edited and was kept, so the rebuilt programs lose 133.
- The evidence, not the LLM that writes it, does the work: random kept-feature commands with no LLM also reach 11, but need about 60 executions versus the agent's 15 (`results/agent/fuzz_budget.json`).
- The 11 left are a *removed-feature trap*: code a kept feature shares with a removed one. Hiding all names does not help (15/21 needed units deleted with names, 15/21 without), and the model's confidence gives no warning (≥0.9 on 337 of 345 units).
- Sources: `results/debloat/summary.md`, `results/scores.md`, `results/stats.md`, `results/blind.md`, `results/judge/<model>/analysis.md`.

## 1. Repository and frozen version

| Item | Value |
|---|---|
| This repository | branch `main` (the only branch); its latest commit is the version the report describes |
| Report | [`report/Final_Report.pdf`](report/Final_Report.pdf); LaTeX source and figure script in `report/src/` |
| Benchmark | [ChiselBench](https://github.com/aspire-project/chiselbench), pinned to commit `490ae19d7f9cd49185e6fd70541785ad78a82dc5` (fetched by `setup.sh`) |
| Programs | mkdir 5.2.1, uniq 8.16, sort 8.16 (ChiselBench "merged" single-file sources) |
| Results | everything under `results/` is committed, so every table can be checked without rerunning |

The only change to ChiselBench sources is a one-line missing `fopen` prototype added to
sort (see `setup.sh`); without it every sort run segfaults on 64-bit machines.

## 2. Architecture and execution path

```
programs/<prog>/spec.json        features to keep / remove (plain English, given to the LLM)
programs/<prog>/inputs/*.txt     four input sets, one shell command per line ($BIN = program)
   bench.txt  ChiselBench's own tests             -> what a coverage-only tool keeps
   doc.txt    6 man-page commands, kept features  -> the FIND step
   eval.txt   held-out kept-feature suite         -> ground truth "needed" (no method sees it)
   excl.txt   excluded features only              -> ground truth "removable"

setup.sh                fetch ChiselBench at the pinned commit, copy sources + fixtures, patch sort
harness/cov.py          build with gcov (normal, malloc-fails, stdio-fails), run inputs
harness/faults.c        fault injection that switches off before gcov writes its data
harness/gcov_crash.c    flush coverage on crash, SIGPIPE and _exit()
harness/collect.py      per-set coverage + per-test coverage of eval      -> results/coverage/
harness/units.py        never-run code -> units (whole functions / line stretches) -> results/units/
harness/labels.py       needed / removable / unknown per unit             -> results/labels/
judge/judge.py          LLM keep/remove/uncertain, 5 samples per unit      -> results/judge/<model>/
judge/prompt.txt        the exact judge prompt
judge/analyze.py        consistency, calibration, failure categories
judge/name_traps.py     removed-feature-trap analysis (words from each option table)
judge/stats.py          95% intervals, McNemar/Fisher tests, line-weighted metrics
judge/blind_compare.py  name-blind ablation: same units, identifier names hidden (judge.py --blind)
judge/quota_gemini.py   print each Gemini model's free-tier limits (for rerunning the LLM steps)
harness/score.py        score every method                                -> results/scores.md
harness/rebuild.py      check the per-test breakage estimate with a real rebuild -> results/rebuild/
agent/tools.py          witness checker: kept-features check, sandbox, per-command coverage
agent/prove.py          prove-it agent: LLM proposes kept-feature commands (propose), harness runs them (verify)
agent/prompt_prove.txt  the exact prove-it prompt
agent/fuzz.py           no-LLM baseline: seeded random kept-feature commands
agent/selftest.py       witness checker vs ground truth, no LLM
agent/mcp_server.py     the same tools as an MCP server (interactive use only; see agent/README.md)
debloat.py              the debloater: remove code, build -O2, measure size, rerun tests -> results/debloat/
run_all.sh              reproduces every result from the committed LLM replies
run_gemini.sh           runs the LLM steps (judge, name-blind run, prove-it rounds) with Gemini
report/src/             report.tex, fig1.png to fig3.png and make_figures.py (draws the figures from results/)
```

Execution path for one program:

1. `collect.py` compiles the source three times with `--coverage` (normal, every malloc
   failing, every stdio call failing) and runs each input set in a fresh temporary
   directory, summing gcov line counts across the builds.
2. `units.py` takes the lines the bench set never ran and groups them: a whole function
   if none of its lines ran, otherwise each maximal stretch of consecutive never-run lines.
3. `labels.py` labels a unit **needed** if any eval-suite run executes it, **removable**
   if only excluded-feature runs execute it (or the function is unreachable by any name
   reference from `main`), and **unknown** otherwise. Unknown units are not scored.
4. `judge.py` shows the model the feature spec, the enclosing function with the unit's
   lines marked `>>` and benchmark-run lines marked `ran`, and the function's callers;
   it asks for `keep` / `remove` / `uncertain` with a confidence, 5 times per unit.
   "uncertain" and failed replies count as keep.
5. `agent/prove.py` (prove it or keep it): for each unit the judge would remove, the LLM
   is asked for up to 3 shell commands that use only kept features and execute the unit.
   `agent/tools.py` checks each command (options parsed getopt-style against spec.json,
   helper-command allowlist) and runs it in a sandbox on the coverage build. A unit that
   any allowed command executes has a witness and is kept. `agent/fuzz.py` produces
   witnesses the same way from random kept-feature commands, with no LLM.
6. `score.py` turns each method's decisions into: needed code deleted, removable code
   found, precision, held-out tests broken (estimated from per-test coverage), and lines
   removed. `rebuild.py` checks the breakage estimate with a real rebuild.
7. `debloat.py` applies a method's decisions to the source: removed functions keep their
   signature with the body replaced by `__builtin_trap()`; inside partly used functions a
   trap is inserted at every statement start of a removed block, so the compiler deletes
   the dead code; edits that do not compile are undone. Original and debloated sources are
   built with `gcc -O2 -ffunction-sections -fdata-sections -Wl,--gc-sections` (plus the
   two fault-injection variants), and both are run on the benchmark's own tests (must not
   change) and on the held-out tests.

Methods compared (all decide keep/remove for the same units): keep-all, coverage-only
(Chisel-style), random 50%, error-handling heuristic (RAZOR-style), doc inputs (FIND),
doc inputs + heuristic, doc inputs + random kept-feature commands, LLM only, doc + LLM at
remove-vote thresholds 3, 4 and 5 of 5 for two models, both models agreeing, doc + LLM +
random commands, and doc + LLM + prove-it agent (ProveIt). Chisel, RAZOR and LEADER
themselves were not run; the rule-based methods are simple stand-ins.

## 3. Environment and dependencies

The committed results were produced on Ubuntu 24.04.5 LTS, x86_64, 2 vCPUs, gcc/gcov
13.3.0, Python 3.13. The LLM-calling steps (`judge.py`, `prove.py propose`) ran on macOS 26.3
(arm64) with Python 3.9.6, as recorded in each `runs.jsonl`. The Docker image below
(Ubuntu 24.04, gcc/gcov 13.3.0, Python 3.12.3) reproduces the results (section 5).

| Dependency | Notes |
|---|---|
| gcc / gcov 13.3 | other versions number never-run lines differently |
| Python 3.12 or 3.13 | standard library only; optional extras: `mcp>=2.3` for the MCP server, `matplotlib` to redraw the figures (install them in a virtual environment, `python3 -m venv .venv && .venv/bin/pip install ...`; on Ubuntu 24.04 a plain `pip install` is refused) |
| util-linux (`unshare`, `taskset`) | the agent sandbox needs unprivileged user namespaces; verify refuses to run without them |
| bash, coreutils, git | |
| Gemini API key | only to re-ask the LLM; reproduction uses the committed replies |

## 4. Reproduction procedure

### Docker (any OS)

```bash
git clone https://github.com/atche333/llm-debloat-bench.git && cd llm-debloat-bench
docker build -t proveit .
docker run --rm --security-opt seccomp=unconfined --security-opt apparmor=unconfined \
  proveit bash -c './run_all.sh && git status --short results/'
```

The two `--security-opt` flags let the agent sandbox create user namespaces inside the
container (`--privileged` also works). `git status` at the end lists any result file that
differs from the committed one; section 5 says what to expect. To keep the outputs, run
with `--name proveit-run` instead of `--rm`, then
`docker cp proveit-run:/work/llm-debloat-bench/results ./results-rerun`.

### Native Linux

Install the dependencies (Ubuntu 24.04; package names as in the `Dockerfile`):

```bash
sudo apt-get install -y gcc libc6-dev python3 git util-linux bash coreutils
```

Then:

```bash
git clone https://github.com/atche333/llm-debloat-bench.git && cd llm-debloat-bench
./run_all.sh                 # about 3 minutes; no API key needed
git status --short results/
```

`run_all.sh` fetches ChiselBench, recomputes coverage, units and labels, re-runs the
witness checker self-test, the random-command baseline and the agent's saved commands,
scores every method, recomputes the statistics and the name-trap and name-blind analyses,
and rebuilds every debloated program. It sets `TMPDIR=/tmp` and restricts itself to 2 CPUs
with `taskset`, because sort's coverage depends on both (it takes a different branch when
`TMPDIR` is unset and starts min(nproc, 8) threads); these match the machine the committed
results came from. Every script that runs a program (through `harness/cov.py`) applies the
same two settings itself, so a step run on its own gives the same output as in `run_all.sh`.

### Re-asking the LLM (needs Gemini API keys)

```bash
# keys go OUTSIDE the repo, one per line, optionally "name key":  ../gemini_keys.txt
./run_gemini.sh test                          # 2 real calls, shows parsed answers
./run_gemini.sh                               # judge, gemini-3.5-flash-lite (main model)
MODEL=gemini-3.1-flash-lite ./run_gemini.sh   # judge, comparison model
./run_gemini.sh blind                         # name-blind ablation, 3 samples
./run_gemini.sh prove 1                       # prove-it round 1 (then prove 2)
./run_gemini.sh quota                         # each model's free-tier limits
```

Several keys are rotated; a key out of daily quota is retired, and when all are out the
run saves and stops (rerun to resume). Every API attempt, answer, prompt and run is
logged; a key is recorded only as its label (the name given in the key file, otherwise `key1`,
`key2`, ...; the committed logs use `key1` to `key4`) and `sha256(key)[:10]`. The judge samples at
temperature 1.0 on purpose (to measure consistency), so new replies give somewhat
different numbers; the committed `results/judge/` and `results/agent/` hold the exact
replies and prompts behind the report. The reported runs made 7,956 API attempts, 6,352
successful, with about 13.9M input and 0.34M output tokens (`calls.jsonl`, `raw/*.jsonl`).
`results/judge/PROVENANCE.md` and `results/agent/PROVENANCE.md` record which code and
settings produced them.

### Which command produces which table in the report

The report gives the same map in Table V.

| Report item | Command | Output |
|---|---|---|
| Programs, coverage, units, labels (Table IV) | `python3 harness/collect.py; python3 harness/units.py; python3 harness/labels.py` | `results/coverage/`, `results/units/`, `results/labels/` |
| Label examples (Table II) | read from the files above | `results/labels/<prog>.json`, `results/units/<prog>.json` |
| Main methods (Table VI; all 19 in the output) | `python3 harness/score.py` | `results/scores.md` |
| Debloater: real rebuilds, size, tests (Table VII) | `python3 debloat.py --all` | `results/debloat/summary.md`, `results/debloat/<method>.json` |
| Figures 1 to 3 (Fig. 2 plots Table VII, Fig. 3 plots `results/scores.json` and `results/agent/fuzz_budget.json`) | `python3 report/src/make_figures.py` (needs `matplotlib`, see section 3; not run by `run_all.sh`) | `report/src/fig1.png`, `fig2.png`, `fig3.png` |
| Report PDF | in `report/src/`: `pdflatex report.tex` twice | `report/src/report.pdf` (committed as `report/Final_Report.pdf`) |
| Name trap (Table VIII) | `python3 judge/name_traps.py` | `results/name_traps.md` |
| 95% intervals, paired tests | `python3 judge/stats.py` | `results/stats.md` |
| Name-blind ablation | `./run_gemini.sh blind`, then `python3 judge/blind_compare.py gemini-3.5-flash-lite 3` | `results/judge/<model>-blind/`, `results/blind.md` |
| Consistency, calibration | `python3 judge/analyze.py` | `results/judge/<model>/analysis.md` |
| Prove-it agent | `./run_gemini.sh prove N` (LLM), then `python3 agent/prove.py verify --round N` | `results/agent/<model>/`, `results/agent/PROVENANCE.md` |
| Random-command baseline | `python3 agent/fuzz.py 1000`; the budget curve is written by `python3 harness/score.py` | `results/agent/fuzz.json`, `results/agent/fuzz_budget.json` |
| Checker self-test | `python3 agent/selftest.py` | `results/agent/selftest.json` |
| Breakage estimate vs real rebuild | `python3 harness/rebuild.py "<method>"` | `results/rebuild/` |

## 5. Verification and ownership

### Checks (no API key needed)

Run these after `./run_all.sh` (or at least `./setup.sh`, which fetches the benchmark
sources they need). In Docker, start a shell with the same flags as in section 4:
`docker run -it --security-opt seccomp=unconfined --security-opt apparmor=unconfined proveit bash`.

- `./run_all.sh` followed by `git status --short results/` compares a full rerun with the
  committed results (section 4).
- `python3 agent/selftest.py`: the witness checker accepts 192 of 194 eval commands with no
  LLM (the other two use a shell loop variable and `su`, which the rules forbid), reaches
  exactly the needed units, rejects all 66 excluded-feature commands, and the sandbox
  cannot write outside its directory.
- `python3 agent/prove.py verify --round N` re-runs the agent's saved commands in the
  sandbox and reproduces `verify1.json` and `verify2.json` byte for byte.
- `python3 judge/judge.py --backend mock` runs the judge pipeline with a keyword rule and
  no key; mock output is ignored by `score.py`.
- `python3 agent/test_mcp.py` starts the MCP server over stdio and calls every tool
  (needs the `mcp` package).
- `harness/rebuild.py`: for coverage-only, doc inputs and the LLM removal sets, the real
  rebuild changes the same eval tests the coverage estimate predicts on 180 of 181 tests
  (the exception is a sort pipeline where sort's own SIGPIPE handler runs).

### What a rerun reproduces

Every label, score, statistic, test result, size, the agent's witnesses, the self-test and
the random-command baseline reproduce exactly. In our last Docker reruns `git status
--short results/` listed one file, `results/coverage/sort.json`, for this reason:

- sort is the only multi-threaded program, and part of its merge-queue code runs only when
  its two worker threads interleave a certain way. One run of the eval set reaches
  `sort-0105` (`heapify_down`) about 2 times in 5 and `sort-0242` (`queue_check_insert`)
  9 times in 10, so a single run often labeled one of them unknown (labels then matched in
  only 9 of 23 reruns). `harness/collect.py` therefore runs sort's eval set and its
  per-command pass 15 times each and counts a line as covered if any run executes it (a
  miss of `sort-0105` then has probability about 0.6^30); `agent/selftest.py` repeats the
  eval commands the same way. In 3 full Docker reruns with these settings (and 4 earlier
  ones with 5 runs each), every label and count matched the committed files.
- Which single lines those runs reach still varies a little: two lines inside `sort-0105`
  (so sort's eval set covers 1,272 or 1,274 lines; Table IV of the report shows the
  committed 1,272) and the per-command coverage of four large-input sort tests. No label
  or count depends on these lines. The committed `results/coverage/sort.json` is the
  original single-run collection that the LLM runs used, so a rerun differs from it there.
- To inspect a rerun, run the container with `--name proveit-run` instead of `--rm`, then
  `docker cp proveit-run:/work/llm-debloat-bench/results ./results-rerun` and compare.

### Label quality

Two label errors in mkdir were found by random commands; labels are kept
frozen and the errors are reported. The team hand-checked a sample of the labels against
the source and executions and found them correct (informal; no Cohen's κ).

### Ownership

| Member | Area | Responsibilities | Repository |
|---|---|---|---|
| Mahesh Kandula | Benchmark, coverage and ground truth | ChiselBench preparation (mkdir, uniq, sort); keep/remove feature specifications; benchmark, documentation, held-out and excluded-feature test sets; gcc/gcov instrumentation; malloc and I/O fault injection; splitting never-run code into units; needed/removable/unknown labels; coverage-only, random and error-handling heuristic baselines | `setup.sh`, `programs/`, `harness/cov.py`, `harness/faults.c`, `harness/gcov_crash.c`, `harness/collect.py`, `harness/units.py`, `harness/labels.py`, baselines in `harness/score.py` |
| Sisnu Sivakumar | LLM classification and statistics | feature-membership prompt; Gemini API integration and two-model comparison; keep/remove/uncertain decisions, five samples per unit; 3/5, 4/5 and 5/5 voting thresholds; precision, needed units deleted, code reduction; Wilson intervals, McNemar and Fisher tests; name-blind and name-trap ablations; consistency and calibration analysis; result tables and figures | `judge/` (`judge.py`, `prompt.txt`, `analyze.py`, `stats.py`, `name_traps.py`, `blind_compare.py`, `quota_gemini.py`), LLM methods in `harness/score.py`, `report/src/make_figures.py` |
| Sravya Atche | Agentic verification, debloating and integration | ProveIt agent (LLM-proposed execution witnesses); sandboxed witness checker and its self-test; random-command baseline; source transformation, rebuild, held-out tests and machine-code size; MCP server; integration of all components into one pipeline | `agent/`, `debloat.py`, `harness/rebuild.py`, `run_all.sh`, `run_gemini.sh` |

The development history was committed under a shared group identity; the table above is
the division of work. The report (Table IX) gives the same breakdown.

Use of AI: an AI coding assistant (Claude) wrote most of the harness, agent, debloater and
analysis scripts under the team's direction; the team ran the LLM experiments, reviewed the
code and results, and checked each number against the committed result files. The Gemini
models are the object of study, not authors.
