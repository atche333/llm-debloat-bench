# Provenance of the prove-it agent results

| | Round 1 | Round 2 |
|---|---|---|
| Run id | `3b5194122295` | `b219007580af` |
| When (UTC) | 2026-11-30 23:18-23:21 | 2026-11-30 23:39-23:49 |
| Model (as reported by the API) | `gemini-3.5-flash-lite`, 177/177 replies | `gemini-3.5-flash-lite`, 174/174 replies |
| Temperature / replies per unit | 0.0 / 1 | 0.0 / 1 |
| Prompt template | `agent/prompt_prove.txt`, sha1 `a0e8e55f…` | same |
| `agent/prove.py` that ran | sha1 `47239640…` | sha1 `81a38820…`: adds round-2 feedback and the fixed `NO_COMMANDS` text |
| Units asked | 177 (labeled units removed by doc + LLM, >=3/5) | 174 (those without a round-1 witness) |
| API attempts | 177 ok, 39 HTTP 429 retried | 174 ok, 22 HTTP 429 retried |
| Keys | free-tier keys in rotation, fingerprints in `runs.jsonl` (labels renamed, see `results/judge/PROVENANCE.md`) | same |

The LLM step ran on Sravya's laptop (network access to the Gemini API), from files copied
into a working copy without committing; the SHA-1 of the code that ran is recorded in
`runs.jsonl` (`code_sha1`). The committed `agent/prove.py` is the round-2 version plus the
witness-rule fix in `verify` described below; `propose` (the only step that calls the LLM)
is unchanged. `judge/judge.py` (`56b3ed35…`) differs from the committed one only as described
in `results/judge/PROVENANCE.md`. `harness/score.py` on the laptop (`fe66a599…`) was an
earlier version; its `llm_method` (the only part used, to pick target units) is identical
to the committed one.

## Re-running

`python3 agent/prove.py verify --round N` re-runs the saved commands in the sandbox and
was checked to reproduce `verify1.json` and `verify2.json` byte for byte. No API key is
needed.

## Design change between rounds (reported, not hidden)

Round 2 was added after round 1 was seen: in round 1 the model returned no commands for
150 of 177 units. Round 2 shows the model what each of its commands did and, where it
had returned none, a fixed text (`NO_COMMANDS` in `agent/prove.py`) saying that untested
guesses cost nothing. The text is identical for every unit, needed or removable, and
names no unit-specific hint. Results are reported per round.

## Outcome

| | Round 1 | Round 2 | Total |
|---|---|---|---|
| Units with a witness (needed / removable) | 3 / 0 | 2 / 0 | 5 / 0 |
| Commands proposed / allowed by the rules | 33 / 9 | 19 / 6 | 52 / 15 |
| Units with no commands | 150 | 157 | |

All 5 target witnesses are invalid-option or extra-operand commands that reach the usage
/ "Try --help" code.

**Which units a command protects.** A unit is kept if any allowed command executes it,
whichever unit the command was written for (the same rule `agent/fuzz.py` uses). The
first version of `verify` credited a command only for its target unit; that was a bug
(found because `sort -q t` still crashed after its target units were kept: the path to
`usage()` crosses other removed blocks). After the fix, the 15 allowed commands protect
27 labeled units, all labeled needed, and no removable unit.

**Against random testing (`agent/fuzz.py`, no LLM).** Every unit the agent protects is
also reached by the 3,000 random commands, and both bring "doc + LLM" from 22 to 11
needed units deleted. At equal budgets the agent is more efficient: random testing
needs about 60 executed commands (20 per program) to reach 11, and with 15 it still
deletes 18 (`results/agent/fuzz_budget.json`); the agent executed 15 (52 proposed,
351 LLM calls). Random commands cost milliseconds, so in absolute cost random testing
is cheaper on these small programs.

**Still deleted by ProveIt (11 needed units).** The doc + LLM judge at >=3/5 deletes all 11 as
well, with or without random commands; Gemini 3.1 Flash-Lite deletes 7 of them. Reached only by plain sorting in a
UTF-8 locale (`strcoll_loop`, `struct_month_cmp`, `inittables`), by sorting 200,000 lines
(merge queue: `compare_nodes`, `queue_pop`, `queue_check_insert*`, `sortlines_thread`),
by `sort -- t`, and by `uniq -f 1x`. The agent declined them as belonging to -M, -m or
--parallel (the removed-feature trap); the random generator never uses large inputs or
a locale. The generator was not changed after seeing this, to keep the baseline unbiased.
