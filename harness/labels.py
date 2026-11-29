"""Step 3: ground-truth labels for every unit, from evidence no method sees.

  needed    - the held-out eval suite (kept features only, incl. error cases) runs
              at least one line of the unit.
  removable - not needed, and either
                (a) only the excluded-feature suite runs it, or
                (b) the unit is a whole function that is statically unreachable:
                    no path of name references leads to it from main() or from
                    any global initializer (references count calls AND taken
                    addresses, so function pointers are covered).
  unknown   - none of the above; left out of accuracy scores and reported separately.

Writes results/labels/<prog>.json: {unit_id: {"label": ..., "reason": ...}}.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
IDENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


def strip_comments_strings(src):
    src = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group().count("\n"), src, flags=re.S)
    src = re.sub(r'"(\\.|[^"\\\n])*"', '""', src)
    src = re.sub(r"'(\\.|[^'\\\n])*'", "''", src)
    return src


def reference_graph(src_lines, funcs):
    """refs[f] = functions whose names appear in f's body; roots = main + global uses."""
    names = set(funcs)
    owner = {}  # line -> function whose body contains it
    for name, f in funcs.items():
        for ln in range(f["start"], f["end"] + 1):
            if ln not in owner or funcs[owner[ln]]["start"] < f["start"]:
                owner[ln] = name
    refs = {n: set() for n in names}
    roots = {"main"}
    for i, text in enumerate(src_lines, start=1):
        for m in IDENT.finditer(text):
            tok = m.group()
            if tok not in names:
                continue
            o = owner.get(i)
            if o is None:
                # Outside any function body. "name(" is a declaration; any other use
                # (e.g. a function-pointer table or initializer) makes it a root.
                if not re.match(r"\s*\(", text[m.end():]):
                    roots.add(tok)
            elif tok != o:
                refs[o].add(tok)
    return refs, roots


def reachable_functions(src_lines, funcs):
    """Functions reachable from main/global initializers via name references."""
    names = set(funcs)
    refs, roots = reference_graph(src_lines, funcs)
    seen, todo = set(), [r for r in roots if r in names]
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        seen.add(n)
        todo.extend(refs[n] - seen)
    return seen


def main(progs):
    os.makedirs(os.path.join(ROOT, "results", "labels"), exist_ok=True)
    for prog in progs:
        cov = json.load(open(os.path.join(ROOT, "results", "coverage", prog + ".json")))
        units = json.load(open(os.path.join(ROOT, "results", "units", prog + ".json")))
        src = open(os.path.join(ROOT, "programs", prog, "src", prog + ".c")).read()
        reach = reachable_functions(strip_comments_strings(src).split("\n"), cov["functions"])
        ev, ex = set(cov["sets"]["eval"]), set(cov["sets"]["excl"])
        labels, counts = {}, {}
        for u in units:
            lines = set(u["lines"])
            if lines & ev:
                lab, why = "needed", "eval suite runs it"
            elif lines & ex:
                lab, why = "removable", "only excluded features run it"
            elif u["kind"] == "function" and u["function"] not in reach:
                lab, why = "removable", "statically unreachable function"
            else:
                lab, why = "unknown", "no evidence either way"
            labels[u["id"]] = {"label": lab, "reason": why}
            counts[(lab, why)] = counts.get((lab, why), 0) + 1
        print(prog, "reachable functions:", len(reach), "/", len(cov["functions"]))
        for k, v in sorted(counts.items()):
            print(f"   {k[0]:9s} {v:4d}  ({k[1]})")
        json.dump(labels, open(os.path.join(ROOT, "results", "labels", prog + ".json"), "w"), indent=0)


if __name__ == "__main__":
    main(sys.argv[1:] or ["mkdir", "uniq", "sort"])
