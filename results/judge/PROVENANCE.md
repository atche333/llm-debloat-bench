# Provenance of the LLM judgments

| | gemini-3.5-flash-lite (main) | gemini-3.1-flash-lite (comparison) |
|---|---|---|
| API | Gemini API `generateContent`, free tier | same |
| Model version reported by API | `gemini-3.5-flash-lite` | `gemini-3.1-flash-lite` |
| Temperature / thinking | 1.0 / model default | 1.0 / model default |
| Samples per unit | 5 | 5 |
| Prompt template | `judge/prompt.txt`, sha1 `889fb1383f…` (all runs) | same |
| First / last call (UTC) | 2026-11-29 04:04 / 17:34 | 2026-11-29 05:35 / 18:21 |
| Labeled units (scored) | 345 / 345 complete | 345 / 345 complete |
| Unlabeled units | mkdir, uniq complete; sort 22 of 113 | mkdir 113 of 119; uniq, sort none |
| Keys | 3 free-tier keys in rotation (fingerprints in `runs.jsonl`) | same keys |

## Which code produced these files

The judge ran on Sravya's laptop from a copy of this repository. Scripts there were
updated by copying files, without committing, so the `git_commit` field in
`runs.jsonl` (`788780c`) names the early development snapshot the copy was unpacked
from, **not** the code that ran; that snapshot is not part of the published history.
The code that ran was identified by the SHA-1 of each file (`sha1sum`) after the run:

- `judge/judge.py` that ran: SHA-1 `9b5ad5a2a38c40cbe20dbd165728bbd2e4b462fa`.
  The first 97 mkdir answers (04:04-04:08 UTC) came from the previous version
  (`641e8100e0…`), which differs only in saving results every 25 answers instead of
  after every answer (no change to prompts, parsing, sampling or decisions).
- The committed `judge/judge.py` is that file plus the `--blind` option (the version
  used for the name-blind run and by the prove-it agent, SHA-1 `56b3ed35e782…`), with
  an unused second API backend removed and the default `--model` set to
  `gemini-3.5-flash-lite` (every reported run passed `--model` explicitly). Prompt
  construction, reply parsing, sampling and decisions are unchanged.
- `judge/prompt.txt`, `harness/labels.py`, `programs/*/spec.json` and
  `results/{coverage,units,labels}/*.json` on the laptop were identical to this repo.

## Known irregularities

- `raw/mkdir.jsonl` for gemini-3.5-flash-lite has 936 answers but `mkdir.json` uses 920:
  the run was stopped with Ctrl+C once (to add a key) under the save-every-25 code, so
  16 logged answers were not yet saved and were asked again on resume. The extra 16
  answers are kept in the raw log for completeness and are not used in any score.
- A handful of unlabeled units have fewer than 5 samples because the daily quota ran
  out mid-unit; they affect only "lines removed" and are completed by rerunning.
- `calls.jsonl` lists every failed attempt (HTTP 429 quota refusals and 503 "server
  busy"); all were retried and none was used as an answer.
- Key labels: the logs originally named each key after the person who provided it. For
  privacy, every label in `calls.jsonl`, `runs.jsonl` and `raw/*.jsonl` (judge and agent runs) was later
  replaced by a neutral name (`key1` to `key4`); the fingerprints (`sha256(key)[:10]`), which
  identify the keys, and every other field are unchanged.
- Earlier setup tests with gemini-2.5-flash, gemini-3.5-flash and gemini-3.8-flash
  (20 requests/day free limit, or too slow) are not included and not reported.

## Name-blind ablation (gemini-3.5-flash-lite-blind)

| | |
|---|---|
| Run | `./run_gemini.sh blind` on 2026-11-30, run id `c8dcaf0cd4ca`, 1,035 answers (345 labeled units x 3 samples) |
| Code | `judge/judge.py` SHA-1 `56b3ed35e7827a39db0aa4435769bb03bebe1168` (see above); `--blind` renames program-defined functions and identifiers containing removed-feature words, drops comments |
| Check | no removed-feature word remains in any identifier of the 1,035 prompts; 93 prompts still contain one inside a string literal (e.g. usage text) |
| Comparison | `judge/blind_compare.py` (majority of the first 3 samples of the normal run vs. the blind run) -> `results/blind.md`; recomputed here and identical to the laptop's output |
