# Benchmarking LLM feature-membership judgment for safe software debloating

AMS 691 (Recent Advancements in AI/ML), Stony Brook University, Group 3:
Mahesh Kandula, Sravya Atche, Sisnu Sivakumar.

Debloating tools delete every line a test suite never runs. Some of that untested
code is still needed (error handling, rare inputs). This repository measures, on three
GNU coreutils programs from ChiselBench (mkdir, uniq, sort), whether an LLM given a
plain-English list of features to keep can tell which never-tested code is still
needed, and compares it with non-LLM baselines on the same ground truth.

## 1. Repository and frozen version

| Item | Value |
|---|---|
| This repository | branch `main` (the only branch); its latest commit is the version the report describes |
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
   doc.txt    6 man-page commands, kept features  -> our FIND step
   eval.txt   held-out kept-feature suite         -> ground truth "needed" (no method sees it)
   excl.txt   excluded features only              -> ground truth "removable"

setup.sh            fetch ChiselBench at the pinned commit, copy sources + fixtures, patch sort
harness/cov.py      build with gcov (3 builds: normal, malloc-fails, stdio-fails), run inputs
harness/faults.c    fault injection that switches off before gcov writes its data
harness/gcov_crash.c  flush coverage on crash, SIGPIPE and _exit()
harness/collect.py  step 1  per-set coverage + per-test coverage of eval -> results/coverage/
harness/units.py    step 2  never-run code -> units (whole functions / line stretches) -> results/units/
harness/labels.py   step 3  needed / removable / unknown per unit -> results/labels/
judge/judge.py      step 4  LLM keep/remove/uncertain, 5 samples per unit -> results/judge/<model>/
judge/prompt.txt            the exact prompt template
judge/analyze.py    step 7  consistency, calibration, failure categories
judge/name_traps.py         name-trap analysis (removed-feature words from each option table)
judge/stats.py              95% intervals, McNemar/Fisher tests, line-weighted metrics
judge/blind_compare.py      name-blind ablation: same units, identifier names hidden (judge.py --blind)
harness/score.py    step 5  score every method -> results/scores.md
harness/rebuild.py  step 6  real rebuild with removed functions trapped, rerun eval tests
run_all.sh          runs steps 1-7 in order
```

Execution path for one program:

1. `collect.py` compiles the source three times with `--coverage` and runs each input
   set in a fresh temporary directory, summing gcov line counts across the builds.
2. `units.py` takes the lines the bench set never ran and groups them: a whole function
   if none of its lines ran, otherwise each maximal stretch of consecutive never-run lines.
3. `labels.py` labels a unit **needed** if any eval-suite run executes it, **removable**
   if only excluded-feature runs execute it (or the function is unreachable by any name
   reference from `main`), and **unknown** otherwise. Unknown units are not scored.
4. `judge.py` shows the model the feature spec, the enclosing function with the unit's
   lines marked `>>` and benchmark-run lines marked `ran`, and the function's callers;
   it asks for `keep` / `remove` / `uncertain` with a confidence, 5 times per unit.
5. `score.py` turns each method's decisions into: needed code deleted, removable code
   found, precision, held-out tests broken, and lines removed.
6. `rebuild.py` checks the "tests broken" estimate for real: removed functions get
   `__builtin_trap()`, the program is rebuilt, and every eval test is rerun.

Methods compared (all decide keep/remove for the same units):
keep-all, coverage-only (Chisel-style), random 50%, error-handling heuristic
(RAZOR-style), doc inputs (FIND), doc inputs + heuristic, LLM only, and doc + LLM at
remove-vote thresholds 3, 4 and 5 of 5. "uncertain" and failed replies count as keep.

## 3. Environment and dependencies

Tested on Ubuntu 24.04.5 LTS, x86_64, 2 vCPUs, 7 GB RAM.

| Dependency | Version used |
|---|---|
| gcc / gcov | 13.3.0 |
| Python | 3.13 (standard library only, no pip packages) |
| bash, coreutils (`seq`, `shuf`, `head`) | bash 5.2 |
| git | any |
| LLM API (step 4 only) | Gemini API (used for all reported results; free tier) |

Steps 1-3 and 5-6 need no network after `setup.sh`. Sort's thread use makes its eval
coverage vary by about one line between runs; no table changes because of it.

## 4. Reproduction procedure

```bash
git clone <this repo> && cd llm-debloat-bench
./run_all.sh                         # steps 1-3, 5, 6 (no key needed); about 1 minute
```

LLM step (writes `results/judge/<model>/`, resumes if interrupted). The reported
results used two Gemini models, 5 samples per unit, temperature 1.0, model-default thinking:

```bash
# keys go OUTSIDE the repo, one per line, optionally "name key":  ../gemini_keys.txt
./run_gemini.sh test                                   # 2 real calls, shows parsed answers
./run_gemini.sh                                        # gemini-3.5-flash-lite (main model)
MODEL=gemini-3.1-flash-lite ./run_gemini.sh            # comparison model
./run_gemini.sh quota                                  # print each model's free-tier limits
```

Free-tier keys allow about 430-450 calls per model per day; several keys are rotated, a
key out of daily quota is retired, and when all are out the run saves and stops (rerun to
resume). Every API attempt, answer, prompt and run is logged; keys are recorded only as
`sha256(key)[:10]` fingerprints. `results/judge/PROVENANCE.md` records exactly which code
and settings produced the committed judgments.

Which command produces which table or figure in the report:

| Report item | Command | Output file |
|---|---|---|
| Coverage, units and labels per program (Table 4) | `python3 harness/collect.py; python3 harness/units.py; python3 harness/labels.py` | `results/coverage/`, `results/units/`, `results/labels/` |
| Label examples (Table 2) | read from the files above | `results/labels/<prog>.json`, `results/units/<prog>.json` |
| Main results (Table 5, Figure 2) | `python3 harness/score.py` | `results/scores.md` |
| 95% intervals, paired tests, line-weighted metrics, unlabeled-unit behavior | `python3 judge/stats.py` | `results/stats.md` |
| Rebuild check (Table 6) | `python3 harness/rebuild.py "<method>"` | `results/rebuild/<method>.json` |
| Name trap (Table 7) | `python3 judge/name_traps.py` | `results/name_traps.md` |
| Name-blind ablation | `./run_gemini.sh blind` then `python3 judge/blind_compare.py` | `results/judge/<model>-blind/`, `results/blind.md` |
| LLM consistency, calibration, failures | `python3 judge/analyze.py` | `results/judge/<model>/analysis.md` |
| Rebuild check of LLM removals | `python3 harness/rebuild.py "doc + LLM [<model>] (>=3/5 remove)"` | `results/rebuild/` |

Randomness: the random baseline uses seed 691. LLM sampling uses temperature 1.0 on
purpose (to measure consistency), so a rerun gives different raw replies; the committed
`results/judge/` holds the exact replies (and prompts, in `raw/*.jsonl`) behind the report.

## 5. Verification and ownership

How to check the results without trusting us:

- Rebuild check: for coverage-only, doc-inputs and three LLM removal sets, the real
  rebuild changes the same eval tests that the coverage-based estimate predicts, on 180
  of 181 tests in every check (the one difference is a sort pipeline where sort's own
  SIGPIPE handler runs).
- Every LLM reply is in `results/judge/<model>/raw/*.jsonl` next to the prompt that produced it.
- `judge.py --backend mock` runs the whole pipeline with a keyword rule and no key; mock
  output is ignored by `score.py` and never reported as an LLM result.

Ownership:

| Member | Responsibility |
|---|---|
| Mahesh Kandula | _to be filled in by the team_ |
| Sravya Atche | _to be filled in by the team_ |
| Sisnu Sivakumar | _to be filled in by the team_ |
