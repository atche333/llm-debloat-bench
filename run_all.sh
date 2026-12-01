#!/usr/bin/env bash
# Reproduce every result. The LLM judge step runs only if a key is set:
#   GEMINI_API_KEY=... ./run_all.sh
set -euo pipefail
cd "$(dirname "$0")"
./setup.sh
python3 harness/collect.py           # 1. coverage per input set
python3 harness/units.py             # 2. never-run code -> units
python3 harness/labels.py            # 3. ground-truth labels
if [ -n "${GEMINI_API_KEY:-}" ]; then
  python3 judge/judge.py --backend gemini ${JUDGE_MODEL:+--model "$JUDGE_MODEL"}   # 4. LLM judge
  python3 judge/analyze.py
else
  echo "no GEMINI_API_KEY: skipping the LLM judge (step 4); reusing any results/judge/ already present"
fi
python3 agent/selftest.py            # 4b. witness checker vs ground truth (no LLM)
python3 agent/fuzz.py 1000           # 4c. no-LLM baseline: random kept-feature commands
for d in results/agent/*/; do        # 4d. re-run the agent's saved commands (no API key needed)
  r=1; while [ -f "$d/round$r.json" ]; do python3 agent/prove.py verify --round $r --model "$(basename "$d")"; r=$((r+1)); done
done
python3 harness/score.py             # 5. scores for every method
python3 judge/name_traps.py          # 7b. name-trap analysis (needs results/judge/)
python3 judge/stats.py               # 7c. intervals, paired tests, line-weighted metrics
[ -d results/judge/gemini-3.5-flash-lite-blind ] && python3 judge/blind_compare.py gemini-3.5-flash-lite 3   # 7d. name-blind ablation
python3 debloat.py --all             # 8. debloater: size + tests per method
python3 harness/rebuild.py "coverage-only (Chisel-style)"   # 6. real rebuild check
python3 harness/rebuild.py "doc inputs (FIND)"
for m in $(ls results/judge 2>/dev/null | grep -v -e mock -e PROVENANCE); do
  python3 harness/rebuild.py "doc + LLM [$m] (>=3/5 remove)"
done
