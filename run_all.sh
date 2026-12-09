#!/usr/bin/env bash
# Reproduce every result from the committed LLM replies; no API key needed.
# To also re-ask the judge (new replies, so numbers will move):
#   GEMINI_API_KEY=... ./run_all.sh      (or use ./run_gemini.sh, which rotates several keys)
set -euo pipefail
cd "$(dirname "$0")"
# sort's coverage depends on whether TMPDIR is set and on the processor count (it starts
# min(nproc, 8) threads), and the debloated sort is built from that coverage. Pin both to
# the machine the committed results came from: TMPDIR=/tmp, 2 CPUs.
export TMPDIR="${TMPDIR:-/tmp}"
if [ "$(nproc)" -gt 2 ] && [ -z "${RUN_ALL_PINNED:-}" ]; then
  RUN_ALL_PINNED=1 exec taskset -c 0,1 "$0" "$@"
fi
[ "$(nproc)" -eq 2 ] || echo "warning: $(nproc) CPU(s), not 2; sort coverage may differ slightly" >&2
./setup.sh
python3 harness/collect.py           # coverage per input set
python3 harness/units.py             # never-run code -> units
python3 harness/labels.py            # ground-truth labels
if [ -n "${GEMINI_API_KEY:-}" ]; then
  python3 judge/judge.py --backend gemini ${JUDGE_MODEL:+--model "$JUDGE_MODEL"}   # LLM judge
  python3 judge/analyze.py
else
  echo "no GEMINI_API_KEY: reusing the committed judge replies in results/judge/"
fi
python3 agent/selftest.py            # witness checker vs ground truth (no LLM)
python3 agent/fuzz.py 1000           # no-LLM baseline: random kept-feature commands
for d in results/agent/*/; do        # re-run the agent's saved commands (no API key needed)
  r=1; while [ -f "$d/round$r.json" ]; do python3 agent/prove.py verify --round $r --model "$(basename "$d")"; r=$((r+1)); done
done
python3 harness/score.py             # scores for every method
python3 judge/name_traps.py          # name-trap analysis
python3 judge/stats.py               # intervals, paired tests, line-weighted metrics
if [ -d results/judge/gemini-3.5-flash-lite-blind ]; then
  python3 judge/blind_compare.py gemini-3.5-flash-lite 3   # name-blind ablation
fi
python3 debloat.py --all             # debloater: size + tests per method
python3 harness/rebuild.py "coverage-only (Chisel-style)"   # rebuild check of the test estimate
python3 harness/rebuild.py "doc inputs (FIND)"
# the -blind run is an ablation, not a method of its own
for m in $(ls results/judge | grep -v -e mock -e PROVENANCE -e -blind); do
  python3 harness/rebuild.py "doc + LLM [$m] (>=3/5 remove)"
done
echo "done: compare with the committed results using  git status results/"
