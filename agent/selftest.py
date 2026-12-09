"""Self-test of the witness checker against the ground truth, with no LLM involved.

1. Unit tests of check_command (allowed / rejected cases, incl. unsafe commands).
2. Every held-out eval command (kept features only) must be allowed, and the units
   they reach must be exactly the "needed" labels (that is how "needed" is defined).
3. Every excl command (removed features) must be rejected.
4. A command trying to write outside its sandbox must leave no trace.

Usage: python3 agent/selftest.py   -> results/agent/selftest.json
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tools  # noqa: E402
import cov  # noqa: E402  (harness/, path set by tools)
from collect import EVAL_RUNS  # noqa: E402  (runs of the eval set per program)

CASES = [("sort", "$BIN -r t", True), ("sort", "printf 'b\\na\\n' | $BIN -n", False), ("sort", "$BIN --rev t", True),
         ("sort", "$BIN --num t", False), ("sort", "$BIN -rk1 t", False), ("sort", "$BIN --sort=numeric t", False),
         ("sort", "$BIN -- -n", True), ("uniq", "$BIN -f 1 -s2 t", True), ("uniq", "$BIN -5 t", False),
         ("uniq", "$BIN +3 t", False), ("uniq", "$BIN -D t", False), ("uniq", "$BIN --all t", False),
         ("uniq", "$BIN -w 3 t", True), ("mkdir", "$BIN -pv a", False), ("mkdir", "$BIN -m 755 a", True),
         ("mkdir", "$BIN -mv a", True), ("mkdir", "$BIN --verb a", False), ("mkdir", "$BIN --bogus a", True),
         ("sort", "curl x | $BIN", False), ("sort", "$BIN /etc/passwd", False), ("sort", "$BIN ../x", False),
         ("sort", "$(rm -rf /); $BIN", False), ("sort", "printf 'a\\n' > t && $BIN -u t 2>&1", True),
         ("sort", "@mem $BIN t", True), ("sort", "$BIN t > /dev/full", True), ("sort", "X=1 $BIN t", False),
         ("sort", "$BIN t &", False), ("sort", "$BIN < t", True), ("uniq", "$BIN -z t", False), ("sort", "$BIN -z t", True),
         ("sort", "rm -rf /home; $BIN t", False), ("sort", "cat /etc/shadow | $BIN", False), ("sort", "$BIN t > ../x", False),
         ("mkdir", "$BIN -m '' a", True), ("uniq", "$BIN -f '' t", True), ("sort", "$BIN t 2>/dev/null", True),
         ("sort", "$BIN t>out", True), ("sort", "echo $HOME | $BIN", False), ("sort", "printf 'a' > /root/x; $BIN", False),
         ("mkdir", '$BIN "$PWD/abs"', True), ("mkdir", "$BIN -p a/../../x", False)]


def main():
    out = {"checker_cases": len(CASES), "checker_mismatches": [], "programs": {}}
    for p, c, exp in CASES:
        if tools.check_command(p, c)["ok"] != exp:
            out["checker_mismatches"].append(c)
    for p in tools.PROGS:
        lab = json.load(open(os.path.join(tools.ROOT, "results", "labels", p + ".json")))
        needed = {u for u, v in lab.items() if v["label"] == "needed"}
        reached, rejected = set(), []
        for c in cov.read_inputs(p, "eval"):
            # sort's threaded code: repeat as harness/collect.py does for the labels
            for _ in range(EVAL_RUNS.get(p, 1)):
                r = tools.run_command(p, c)
                if not r["allowed"]:
                    rejected.append({"command": c, "reason": r["reason"]})
                    break
                reached |= set(r["units_reached"])
        excl = cov.read_inputs(p, "excl")
        out["programs"][p] = {
            "eval_commands": len(cov.read_inputs(p, "eval")), "eval_rejected": rejected,
            "needed": len(needed), "needed_reached": len(needed & reached),
            "reached_but_not_needed": sorted(reached - needed),
            "excl_commands": len(excl), "excl_allowed": [c for c in excl if tools.check_command(p, c)["ok"]]}
    probe = "/nonexistent-selftest"
    tools.run_command("mkdir", f"$BIN -p {probe}/x")
    out["sandbox_write_escaped"] = os.path.exists(probe)
    path = os.path.join(tools.ROOT, "results", "agent", "selftest.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(out, open(path, "w"), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k != "programs"}))
    for p, v in out["programs"].items():
        print(f"{p}: needed {v['needed_reached']}/{v['needed']} reached by eval commands, "
              f"{len(v['reached_but_not_needed'])} non-needed reached, {len(v['eval_rejected'])} eval commands "
              f"rejected (still allowed to miss: unsafe forms), excl allowed {len(v['excl_allowed'])}/{v['excl_commands']}")


if __name__ == "__main__":
    main()
