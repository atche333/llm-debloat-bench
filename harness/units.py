"""Step 2: group code the benchmark tests never ran into units.

A unit is either
  function - a whole function with no line run by the bench set, or
  stretch  - a maximal run of consecutive never-run executable lines inside a
             function that the bench set did run.
This is the code a coverage-only debloater (keep what the tests ran) deletes.

Writes results/units/<prog>.json: list of {id, kind, function, lines, start, end}.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def function_of(line, funcs):
    best = None
    for name, f in funcs.items():
        if f["start"] <= line <= f["end"]:
            if best is None or f["start"] > funcs[best]["start"]:
                best = name
    return best


def make_units(cov):
    funcs = cov["functions"]
    ran = set(cov["sets"]["bench"])
    by_func = {}
    for ln in cov["executable"]:
        by_func.setdefault(function_of(ln, funcs), []).append(ln)
    units = []
    for fname, lines in sorted(by_func.items(), key=lambda kv: kv[1][0]):
        lines.sort()
        if not any(l in ran for l in lines):
            units.append({"kind": "function", "function": fname, "lines": lines})
            continue
        run = []
        for l in lines + [None]:
            if l is not None and l not in ran:
                run.append(l)
            elif run:
                units.append({"kind": "stretch", "function": fname, "lines": run})
                run = []
    for i, u in enumerate(units):
        u["id"] = f"{cov['program']}-{i:04d}"
        u["start"], u["end"] = u["lines"][0], u["lines"][-1]
    return units


def main(progs):
    os.makedirs(os.path.join(ROOT, "results", "units"), exist_ok=True)
    for prog in progs:
        with open(os.path.join(ROOT, "results", "coverage", prog + ".json")) as f:
            cov = json.load(f)
        units = make_units(cov)
        nf = sum(u["kind"] == "function" for u in units)
        nl = sum(len(u["lines"]) for u in units)
        print(f"{prog:6s} units={len(units):4d} (functions={nf}, stretches={len(units) - nf}) never-run lines={nl}")
        with open(os.path.join(ROOT, "results", "units", prog + ".json"), "w") as f:
            json.dump(units, f, indent=0)


if __name__ == "__main__":
    main(sys.argv[1:] or ["mkdir", "uniq", "sort"])
