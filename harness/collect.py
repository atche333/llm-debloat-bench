"""Step 1: build each program and record per-input-set line coverage.

Writes results/coverage/<prog>.json with:
  executable: all executable line numbers
  functions:  {name: {start, end}}
  sets:       {bench|doc|eval|excl: [covered line numbers]}
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cov  # noqa: E402

SETS = ["bench", "doc", "eval", "excl"]


def main(progs):
    out_dir = os.path.join(cov.ROOT, "results", "coverage")
    os.makedirs(out_dir, exist_ok=True)
    for prog in progs:
        bins = cov.build(prog)
        executable, functions = cov.all_executable_lines(bins, prog)
        result = {"program": prog, "executable": executable, "functions": functions, "sets": {}, "exit_codes": {}}
        for s in SETS:
            lines, codes = cov.run_set(prog, s, bins)
            covered = sorted(n for n, c in lines.items() if c > 0)
            result["sets"][s] = covered
            result["exit_codes"][s] = codes
            print(f"{prog:6s} {s:6s} inputs={len(codes):4d} covered={len(covered):5d}/{len(executable)}")
        # per-test coverage of the eval suite: used to check which tests a removal breaks
        per_test = []
        for line in cov.read_inputs(prog, "eval"):
            cov.reset_counters(bins)
            code = cov.run_line(line, bins, prog)
            lines, _ = cov.read_counts(bins, prog)
            per_test.append({"cmd": line, "exit": code, "covered": sorted(n for n, c in lines.items() if c > 0)})
        result["eval_tests"] = per_test
        with open(os.path.join(out_dir, prog + ".json"), "w") as f:
            json.dump(result, f)


if __name__ == "__main__":
    main(sys.argv[1:] or ["mkdir", "uniq", "sort"])
