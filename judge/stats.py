"""Statistics behind the report's claims (no API calls).

  - 95% Wilson intervals for needed-deleted / removable-removed of every method
  - exact McNemar tests between paired methods on the same units
  - line-weighted versions of the two main metrics (a unit counts by its line count)
  - name trap per program + Fisher exact test
  - what the LLM decides on UNKNOWN units (not scored, but shows behavior off the labeled set)

Usage: python3 judge/stats.py   -> results/stats.json and results/stats.md
"""
import json
import math
import os
import re
import sys
from math import comb

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "harness"))
from analyze import majority  # noqa: E402
from name_traps import removed_words  # noqa: E402
import score  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGS = score.PROGS
MAIN, SECOND = "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"


def wilson(k, n, z=1.96):
    if not n:
        return [None, None]
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * (c - h), 1), round(100 * (c + h), 1)]


def mcnemar(b, c):
    """Exact two-sided McNemar p-value from discordant counts b, c."""
    n = b + c
    if n == 0:
        return 1.0
    return min(1.0, 2 * sum(comb(n, k) for k in range(0, min(b, c) + 1)) / 2 ** n)


def fisher(a, b, c, d):
    """Two-sided Fisher exact test for [[a, b], [c, d]]."""
    n, r1, c1 = a + b + c + d, a + b, a + c
    pr = lambda x: comb(r1, x) * comb(n - r1, c1 - x) / comb(n, c1)
    p0 = pr(a)
    return sum(pr(x) for x in range(max(0, c1 - (n - r1)), min(r1, c1) + 1) if pr(x) <= p0 + 1e-12)


def main():
    meths = score.methods()
    ctxs, removed = {}, {}
    for prog in PROGS:
        c, units, labels, src = score.load(prog)
        ctxs[prog] = {"prog": prog, "cov": c, "units": units, "labels": labels, "src": src}
    for name, fn in meths.items():
        r = {prog: fn(ctxs[prog]) for prog in PROGS}
        if all(v is not None for v in r.values()):
            removed[name] = set().union(*r.values())
    units = {u["id"]: u for p in PROGS for u in ctxs[p]["units"]}
    labels = {k: v for p in PROGS for k, v in ctxs[p]["labels"].items()}
    need = {u for u, v in labels.items() if v["label"] == "needed"}
    rem = {u for u, v in labels.items() if v["label"] == "removable"}
    unk = {u for u, v in labels.items() if v["label"] == "unknown"}
    lines = lambda ids: sum(len(units[u]["lines"]) for u in ids)

    out = {"methods": {}, "mcnemar": {}, "name_trap": {}, "unknown_units": {},
           "removable_label_basis": {r: sum(1 for u in rem if labels[u]["reason"] == r) for r in sorted({labels[u]["reason"] for u in rem})}}
    for name, R in removed.items():
        nd, rr = len(R & need), len(R & rem)
        out["methods"][name] = {
            "needed_deleted": [nd, len(need), wilson(nd, len(need))],
            "removable_removed": [rr, len(rem), wilson(rr, len(rem))],
            "needed_deleted_lines": [lines(R & need), lines(need)],
            "removable_removed_lines": [lines(R & rem), lines(rem)],
        }

    def pair(a, b, label_set):
        A, B = removed[a], removed[b]
        x = len((A - B) & label_set)
        y = len((B - A) & label_set)
        return {"only_first": x, "only_second": y, "p": round(mcnemar(x, y), 3)}

    name = lambda m, k=3: f"doc + LLM [{m}] (>={k}/5 remove)"
    agree = next(k for k in removed if k.startswith("doc + both models agree"))
    for a, b in [(name(MAIN), name(SECOND)), (name(MAIN), agree), (name(MAIN), name(MAIN, 5)), (agree, name(MAIN, 5))]:
        out["mcnemar"][f"{a}  vs  {b}"] = {"needed_deleted": pair(a, b, need), "removable_removed": pair(a, b, rem)}

    # name trap per program, Fisher test
    mention = {}
    for prog in PROGS:
        _, words = removed_words(prog)
        pat = re.compile("|".join(map(re.escape, words)), re.I)
        src = ctxs[prog]["src"]
        for u in ctxs[prog]["units"]:
            mention[u["id"]] = bool(pat.search(u["function"] + "\n" + "\n".join(src[l - 1] for l in u["lines"])))
    for m in (MAIN, SECOND):
        dec = {}
        for prog in PROGS:
            for u, v in json.load(open(os.path.join(ROOT, "results", "judge", m, prog + ".json"))).items():
                dec[u] = majority(v["samples"])[0]
        row = {}
        for prog in PROGS + ["all"]:
            ids = [u for u in need if prog == "all" or u.startswith(prog + "-")]
            a = sum(1 for u in ids if mention[u] and dec.get(u) == "remove")
            b = sum(1 for u in ids if mention[u] and dec.get(u) != "remove")
            c = sum(1 for u in ids if not mention[u] and dec.get(u) == "remove")
            d = sum(1 for u in ids if not mention[u] and dec.get(u) != "remove")
            row[prog] = {"mentions": [a, a + b], "no_mention": [c, c + d], "fisher_p": fisher(a, b, c, d) if (a + b) and (c + d) else None}
        out["name_trap"][m] = row
        # unknown units: decisions where judged
        judged = [u for u in unk if u in dec]
        out["unknown_units"][m] = {"judged": len(judged), "of": len(unk),
                                   "remove": sum(dec[u] == "remove" for u in judged),
                                   "by_program": {p: [sum(dec[u] == "remove" for u in judged if u.startswith(p + "-")),
                                                      sum(1 for u in judged if u.startswith(p + "-"))] for p in PROGS}}

    json.dump(out, open(os.path.join(ROOT, "results", "stats.json"), "w"), indent=1)
    md = ["# Statistics\n", "## Main metrics with 95% intervals (Wilson) and line-weighted versions\n",
          "| Method | Needed deleted | 95% CI | Removable removed | 95% CI | Needed deleted (lines) | Removable removed (lines) |",
          "|---|---|---|---|---|---|---|"]
    for nm, v in out["methods"].items():
        nd, rr = v["needed_deleted"], v["removable_removed"]
        ndl, rrl = v["needed_deleted_lines"], v["removable_removed_lines"]
        md.append(f"| {nm} | {nd[0]}/{nd[1]} | {nd[2][0]}-{nd[2][1]}% | {rr[0]}/{rr[1]} | {rr[2][0]}-{rr[2][1]}% "
                  f"| {ndl[0]}/{ndl[1]} ({100 * ndl[0] / ndl[1]:.1f}%) | {rrl[0]}/{rrl[1]} ({100 * rrl[0] / rrl[1]:.1f}%) |")
    md += ["", "## Paired comparisons (exact McNemar; units only one method removes)\n", "| Comparison | Needed deleted: only A / only B, p | Removable removed: only A / only B, p |", "|---|---|---|"]
    for k, v in out["mcnemar"].items():
        a, b = v["needed_deleted"], v["removable_removed"]
        md.append(f"| {k} | {a['only_first']} / {a['only_second']}, p={a['p']} | {b['only_first']} / {b['only_second']}, p={b['p']} |")
    md += ["", "## Name trap per program (needed units deleted; Fisher exact test)\n", "| Model | Program | Mentions | Does not | p |", "|---|---|---|---|---|"]
    for m, row in out["name_trap"].items():
        for p, r in row.items():
            pv = f"{r['fisher_p']:.2g}" if r["fisher_p"] is not None else "n/a"
            md.append(f"| {m} | {p} | {r['mentions'][0]}/{r['mentions'][1]} | {r['no_mention'][0]}/{r['no_mention'][1]} | {pv} |")
    md += ["", "## LLM decisions on unknown (unscored) units\n", "| Model | Judged | Majority says remove | mkdir | uniq | sort |", "|---|---|---|---|---|---|"]
    for m, v in out["unknown_units"].items():
        bp = v["by_program"]
        md.append(f"| {m} | {v['judged']}/{v['of']} | {v['remove']} | {bp['mkdir'][0]}/{bp['mkdir'][1]} | {bp['uniq'][0]}/{bp['uniq'][1]} | {bp['sort'][0]}/{bp['sort'][1]} |")
    md += ["", "Removable labels by basis: " + ", ".join(f"{k}: {v}" for k, v in out["removable_label_basis"].items())]
    open(os.path.join(ROOT, "results", "stats.md"), "w").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
