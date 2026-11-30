"""Step 7: analyze LLM judgments beyond the keep/remove scores.

  consistency  - share of units where all samples agree; mean share of the majority answer
  accuracy     - majority answer vs ground truth on labeled units (uncertain counted apart)
  calibration  - accuracy of non-uncertain majority answers, by mean stated confidence
  failures     - needed units the majority said to remove, grouped by what the code does

Usage: python3 judge/analyze.py [model ...]   (default: every model in results/judge/)
Writes results/judge/<model>/analysis.json and .md
"""
import collections
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGS = ["mkdir", "uniq", "sort"]
CATEGORIES = [
    ("out-of-memory handling", r"xalloc_die|xmalloc|xrealloc|malloc|ENOMEM"),
    ("I/O and write-error handling", r"close_stdout|close_stream|fclose|ferror|write error|EBADF|EPIPE"),
    ("error message / file-name quoting", r"quote|quotearg"),
    ("other error reporting", r"\berror\s*\(|errno|exit\s*\(|abort"),
    ("locale / collation", r"locale|coll|MB_CUR_MAX|mbrtowc"),
]


def category(text):
    for name, pat in CATEGORIES:
        if re.search(pat, text):
            return name
    return "other logic"


def majority(samples):
    votes = collections.Counter(s["decision"] for s in samples if s["decision"] != "invalid")
    if not votes:
        return None, 0.0
    dec, n = votes.most_common(1)[0]
    return dec, n / len(samples)


def analyze(model):
    out = {"model": model, "programs": {}}
    md = [f"# LLM judgment analysis: {model}\n"]
    all_rows = []
    for prog in PROGS:
        path = os.path.join(ROOT, "results", "judge", model, prog + ".json")
        if not os.path.exists(path):
            continue
        judg = json.load(open(path))
        labels = json.load(open(os.path.join(ROOT, "results", "labels", prog + ".json")))
        units = {u["id"]: u for u in json.load(open(os.path.join(ROOT, "results", "units", prog + ".json")))}
        src = open(os.path.join(ROOT, "programs", prog, "src", prog + ".c")).read().split("\n")
        for uid, j in judg.items():
            s = j["samples"]
            dec, share = majority(s)
            confs = [x["confidence"] for x in s if x["decision"] == dec]
            text = "\n".join(src[l - 1] for l in units[uid]["lines"])
            all_rows.append({"prog": prog, "id": uid, "label": labels[uid]["label"], "majority": dec,
                             "share": share, "unanimous": len({x["decision"] for x in s}) == 1,
                             "invalid": sum(x["decision"] == "invalid" for x in s), "n": len(s),
                             "conf": sum(confs) / len(confs) if confs else 0.0,
                             "kind": units[uid]["kind"], "category": category(text)})
    if not all_rows:
        return None
    rows = all_rows
    n = len(rows)
    cons = {"units": n, "unanimous": sum(r["unanimous"] for r in rows),
            "mean_majority_share": round(sum(r["share"] for r in rows) / n, 3),
            "invalid_replies": sum(r["invalid"] for r in rows), "replies": sum(r["n"] for r in rows)}
    lab = [r for r in rows if r["label"] != "unknown"]
    conf_mat = collections.Counter((r["label"], r["majority"]) for r in lab)
    correct = lambda r: (r["label"] == "needed" and r["majority"] == "keep") or \
                        (r["label"] == "removable" and r["majority"] == "remove")
    decided = [r for r in lab if r["majority"] in ("keep", "remove")]
    bins = [(0.0, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.01)]
    calib = []
    for lo, hi in bins:
        b = [r for r in decided if lo <= r["conf"] < hi]
        calib.append({"confidence": f"{lo:.1f}-{min(hi, 1.0):.1f}", "units": len(b),
                      "accuracy": round(sum(map(correct, b)) / len(b), 3) if b else None})
    fails = collections.Counter(r["category"] for r in lab if r["label"] == "needed" and r["majority"] == "remove")
    needed_by_cat = collections.Counter(r["category"] for r in lab if r["label"] == "needed")
    out.update({"consistency": cons, "confusion": {f"{a}->{b}": v for (a, b), v in conf_mat.items()},
                "accuracy_decided": round(sum(map(correct, decided)) / len(decided), 3) if decided else None,
                "uncertain_labeled": sum(r["majority"] == "uncertain" for r in lab),
                "calibration": calib,
                "wrong_removals_by_category": {c: f"{fails[c]}/{needed_by_cat[c]}" for c in needed_by_cat}})
    md += [f"Units judged: {n}; all samples agree on {cons['unanimous']} ({100 * cons['unanimous'] / n:.1f}%); "
           f"mean majority share {cons['mean_majority_share']}; invalid replies {cons['invalid_replies']}/{cons['replies']}.\n",
           "## Majority answer vs ground truth (labeled units)\n", "| truth | keep | remove | uncertain |", "|---|---|---|---|"]
    for t in ("needed", "removable"):
        md.append(f"| {t} | {conf_mat[(t, 'keep')]} | {conf_mat[(t, 'remove')]} | {conf_mat[(t, 'uncertain')]} |")
    md += ["", f"Accuracy on units with a keep/remove majority: {out['accuracy_decided']}\n",
           "## Calibration\n", "| mean confidence | units | accuracy |", "|---|---|---|"]
    md += [f"| {c['confidence']} | {c['units']} | {c['accuracy']} |" for c in calib]
    md += ["", "## Needed units the LLM said to remove, by kind of code\n", "| kind of code | wrongly removed / needed |", "|---|---|"]
    md += [f"| {c} | {v} |" for c, v in out["wrong_removals_by_category"].items()]
    d = os.path.join(ROOT, "results", "judge", model)
    json.dump(out, open(os.path.join(d, "analysis.json"), "w"), indent=1)
    open(os.path.join(d, "analysis.md"), "w").write("\n".join(md) + "\n")
    print("\n".join(md))
    return out


if __name__ == "__main__":
    jdir = os.path.join(ROOT, "results", "judge")
    models = sys.argv[1:] or [m for m in sorted(os.listdir(jdir)) if m != "mock" and not m.endswith("-blind")] if os.path.isdir(jdir) else []
    for m in models:
        analyze(m)
