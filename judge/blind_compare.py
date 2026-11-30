"""Name-blind ablation: same model, same units, same prompt, but identifier names hidden.
Compares the majority of the first N samples of the normal run with the blind run.

Usage: python3 judge/blind_compare.py [model] [N]   -> results/blind.json and results/blind.md
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze import majority  # noqa: E402
from name_traps import removed_words  # noqa: E402
from stats import mcnemar, wilson  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGS = ["mkdir", "uniq", "sort"]


def main(model="gemini-3.5-flash-lite", n=3):
    dec = {"normal": {}, "blind": {}}
    labels, mention = {}, {}
    for prog in PROGS:
        labels.update(json.load(open(os.path.join(ROOT, "results", "labels", prog + ".json"))))
        for tag, d in (("normal", model), ("blind", model + "-blind")):
            path = os.path.join(ROOT, "results", "judge", d, prog + ".json")
            if os.path.exists(path):
                for u, v in json.load(open(path)).items():
                    if len(v["samples"]) >= n:
                        dec[tag][u] = majority(v["samples"][:n])[0]
        _, words = removed_words(prog)
        pat = re.compile("|".join(map(re.escape, words)), re.I)
        src = open(os.path.join(ROOT, "programs", prog, "src", prog + ".c")).read().split("\n")
        for u in json.load(open(os.path.join(ROOT, "results", "units", prog + ".json"))):
            mention[u["id"]] = bool(pat.search(u["function"] + "\n" + "\n".join(src[l - 1] for l in u["lines"])))
    both = [u for u in dec["blind"] if u in dec["normal"] and labels[u]["label"] != "unknown"]
    groups = {
        "needed, mentions a removed feature": [u for u in both if labels[u]["label"] == "needed" and mention[u]],
        "needed, does not": [u for u in both if labels[u]["label"] == "needed" and not mention[u]],
        "needed, all": [u for u in both if labels[u]["label"] == "needed"],
        "removable, all": [u for u in both if labels[u]["label"] == "removable"],
    }
    out = {"model": model, "samples": n, "units_compared": len(both), "groups": {}}
    md = [f"# Name-blind ablation: {model}, majority of {n} samples\n",
          f"Units compared: {len(both)} labeled units judged in both runs.\n",
          "| Units | Normal: removed | Blind: removed | only normal / only blind | McNemar p |", "|---|---|---|---|---|"]
    for g, ids in groups.items():
        a = sum(dec["normal"][u] == "remove" for u in ids)
        b = sum(dec["blind"][u] == "remove" for u in ids)
        x = sum(1 for u in ids if dec["normal"][u] == "remove" and dec["blind"][u] != "remove")
        y = sum(1 for u in ids if dec["normal"][u] != "remove" and dec["blind"][u] == "remove")
        p = mcnemar(x, y)
        out["groups"][g] = {"n": len(ids), "normal_removed": a, "blind_removed": b, "only_normal": x, "only_blind": y,
                            "p": p, "normal_ci": wilson(a, len(ids)), "blind_ci": wilson(b, len(ids))}
        f = lambda k: f"{k}/{len(ids)} ({100 * k / len(ids):.0f}%)" if ids else "n/a"
        md.append(f"| {g} | {f(a)} | {f(b)} | {x} / {y} | {p:.3g} |")
    json.dump(out, open(os.path.join(ROOT, "results", "blind.json"), "w"), indent=1)
    open(os.path.join(ROOT, "results", "blind.md"), "w").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main(*(sys.argv[1:2] or ["gemini-3.5-flash-lite"]), *( [int(sys.argv[2])] if len(sys.argv) > 2 else []))
