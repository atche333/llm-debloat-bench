"""Step 1: build each program and record per-input-set line coverage.

Writes results/coverage/<prog>.json with:
  executable: all executable line numbers
  functions:  {name: {start, end}}
  sets:       {bench|doc|eval|excl: [covered line numbers]}
  eval_tests: per eval command, the lines it covers

sort is multi-threaded: some of its merge-queue code runs only when its two worker
threads interleave a certain way (sort-0105 in about 2 of 5 runs of the eval set,
sort-0242 in 9 of 10), so one run of the eval set can miss it. For sort the eval set and
the per-test pass are therefore each run EVAL_RUNS times, and a line counts as covered by
the eval suite if any of these runs executes it (2 x 15 runs miss sort-0105 with
probability about 0.6^30). The other programs are single-threaded and deterministic, so
one run is enough.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cov  # noqa: E402

SETS = ["bench", "doc", "eval", "excl"]
EVAL_RUNS = {"sort": 15}  # program -> runs of the eval set and of the per-test pass (default 1)


def covered_lines(lines):
    return {n for n, c in lines.items() if c > 0}


def main(progs):
    out_dir = os.path.join(cov.ROOT, "results", "coverage")
    os.makedirs(out_dir, exist_ok=True)
    for prog in progs:
        bins = cov.build(prog)
        executable, functions = cov.all_executable_lines(bins, prog)
        result = {"program": prog, "executable": executable, "functions": functions, "sets": {}, "exit_codes": {}}
        runs = EVAL_RUNS.get(prog, 1)
        for s in SETS:
            covered, codes = set(), None
            for _ in range(runs if s == "eval" else 1):
                lines, c = cov.run_set(prog, s, bins)
                covered |= covered_lines(lines)
                codes = c if codes is None else codes  # exit codes of the first run
            result["sets"][s] = sorted(covered)
            result["exit_codes"][s] = codes
            print(f"{prog:6s} {s:6s} inputs={len(codes):4d} covered={len(covered):5d}/{len(executable)}")
        # per-test coverage of the eval suite: used to check which tests a removal breaks
        per_test = []
        for line in cov.read_inputs(prog, "eval"):
            covered, code = set(), None
            for _ in range(runs):
                cov.reset_counters(bins)
                c = cov.run_line(line, bins, prog)
                lines, _ = cov.read_counts(bins, prog)
                covered |= covered_lines(lines)
                code = c if code is None else code
            per_test.append({"cmd": line, "exit": code, "covered": sorted(covered)})
        result["eval_tests"] = per_test
        # the per-test pass runs the same eval commands, so its coverage counts for the eval set too
        result["sets"]["eval"] = sorted(set(result["sets"]["eval"]).union(*(t["covered"] for t in per_test)))
        print(f"{prog:6s} eval   all runs incl. per-test: covered={len(result['sets']['eval']):5d}")
        with open(os.path.join(out_dir, prog + ".json"), "w") as f:
            json.dump(result, f)


if __name__ == "__main__":
    main(sys.argv[1:] or ["mkdir", "uniq", "sort"])
