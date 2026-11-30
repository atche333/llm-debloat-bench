#!/usr/bin/env bash
# Run the LLM judge with Gemini. Keys live OUTSIDE the repo, never printed or logged:
#   ../gemini_keys.txt (or ../gemini_key.txt)  one key per line, optionally "name key"
#
#   ./run_gemini.sh quota  [N]  find each model's free limits (stops at first 429)
#   ./run_gemini.sh blind       name-blind ablation (identifier names hidden), labeled units, 3 samples
#   ./run_gemini.sh prove [N]   evidence-seeking agent, round N (default 1): LLM writes commands
#   ./run_gemini.sh test        2 real calls with the chosen model, show parsed answers
#   ./run_gemini.sh             full run: labeled units, then all units; then analyze + score
#
# Settings (environment variables):
#   MODEL=gemini-3.5-flash-lite   GEMINI_THINKING= (empty = model default) or low
#   SAMPLES=5   WORKERS=4   UNITS=labeled (skip unlabeled units) or all
set -euo pipefail
cd "$(dirname "$0")"
# Either file may hold one bare key or several "name key" lines.
KEYS=../gemini_keys.txt; [ -f "$KEYS" ] || KEYS=../gemini_key.txt
export GEMINI_KEYS_FILE="$(cd "$(dirname "$KEYS")" && pwd)/$(basename "$KEYS")"
GEMINI_API_KEY="$(grep -v '^#' "$KEYS" | awk 'NF{print $NF; exit}')"   # first key, for quota
export GEMINI_API_KEY
echo "== using $(grep -v '^#' "$KEYS" | awk 'NF' | wc -l | tr -d ' ') key(s) from $(basename "$KEYS")"
MODEL="${MODEL:-gemini-3.5-flash-lite}"
export GEMINI_THINKING="${GEMINI_THINKING-}"
SAMPLES="${SAMPLES:-5}"; WORKERS="${WORKERS:-4}"

case "${1:-}" in
  quota) python3 judge/quota_gemini.py "${2:-15}"; exit 0 ;;
  blind)  # name-blind ablation: labeled units, 3 samples, identifiers renamed
    set +e
    python3 judge/judge.py --backend gemini --model "$MODEL" --units labeled --samples 3 --workers "$WORKERS" --blind
    code=$?; set -e
    [ $code -eq 3 ] && { echo "== paused: all keys used up for today. Rerun './run_gemini.sh blind' later; it resumes."; exit 0; }
    [ $code -eq 0 ] || exit $code
    python3 judge/blind_compare.py "$MODEL" 3
    echo "== done. Results: results/judge/$MODEL-blind and results/blind.md"; exit 0 ;;
  prove)  # prove-it agent (agent/prove.py): the LLM step only; verify needs no key
    R="${2:-1}"; set +e
    python3 agent/prove.py propose --round "$R" --backend gemini --model "$MODEL" --workers "$WORKERS"
    code=$?; set -e
    [ $code -eq 3 ] && { echo "== paused: all keys used up for today. Rerun './run_gemini.sh prove $R' later; it resumes."; exit 0; }
    [ $code -eq 0 ] || exit $code
    echo "== round $R done: results/agent/$MODEL/round$R.json"; exit 0 ;;
  test)
    if [ -e "results/judge/$MODEL" ]; then
      echo "results/judge/$MODEL already exists; 'test' would delete it. Use another MODEL or move it first."; exit 1
    fi
    python3 judge/judge.py --backend gemini --model "$MODEL" --progs mkdir --limit 2 --samples 1 --workers 1
    echo "== parsed answers (should say keep/remove/uncertain, not invalid):"
    cat "results/judge/$MODEL/mkdir.json"; echo
    rm -rf "results/judge/$MODEL"
    echo "== test OK. Now run:  ./run_gemini.sh"
    exit 0 ;;
esac

run() {  # exit code 3 = every key is out of daily quota: stop cleanly, rerun later
  set +e
  python3 judge/judge.py --backend gemini --model "$MODEL" --samples "$SAMPLES" --workers "$WORKERS" "$@"
  code=$?; set -e
  if [ $code -eq 3 ]; then echo "== paused: all keys used up for today. Rerun this command later; it resumes."; exit 0; fi
  [ $code -eq 0 ] || exit $code
}
run --units labeled
[ "${UNITS:-all}" = all ] && run --units all
python3 judge/analyze.py "$MODEL"
python3 harness/score.py
echo "== done. Results: results/judge/$MODEL (logs: calls.jsonl, runs.jsonl, raw/) and results/scores.md"
