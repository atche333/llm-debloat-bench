"""Name-trap analysis: does the LLM delete needed code more often when that code
mentions the name of a removed feature?

The removed-feature words are taken mechanically, not chosen by hand:
  1. read the program's own long-option table ({"name", has_arg, flag, val});
  2. an option is removed if spec.json's "remove" list names it (--name or -c);
  3. split each removed option's name on "-" and keep words of 4+ letters, minus the
     program's own name and a fixed list of generic words (STOP).
A unit "mentions" a removed feature if one of those words appears (case-insensitive,
as part of an identifier or string) in its own lines or its function's name.

Usage: python3 judge/name_traps.py [model ...]   -> results/name_traps.json and .md
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze import majority  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGS = ["mkdir", "uniq", "sort"]
STOP = {"size", "from", "order", "case", "source", "program", "output", "directory", "separator",
        "field", "blanks", "leading", "ignore", "general", "human", "dictionary"}
OPT = re.compile(r'\{\s*"([a-z0-9-]+)"\s*,\s*\d+\s*,[^,]*,\s*(\'.\'|-?\d+)\s*\}')


def removed_words(prog):
    spec = json.load(open(os.path.join(ROOT, "programs", prog, "spec.json")))
    remove = " ".join(spec["remove"])
    src = open(os.path.join(ROOT, "programs", prog, "src", prog + ".c")).read()
    opts = set()
    for name, val in OPT.findall(src):
        short = val.strip("'") if val.startswith("'") else None
        if re.search(r"--" + re.escape(name) + r"\b", remove) or \
           (short and re.search(r"(?<![\w-])-" + re.escape(short) + r"\b", remove)):
            opts.add(name)
    for name in ("help", "version"):  # GNU standard options, removed in every spec
        if f"--{name}" in remove:
            opts.add(name)
    words = {w for o in opts for w in o.split("-") if len(w) >= 4 and w != prog and w not in STOP}
    return sorted(opts), sorted(words)


def main(models):
    out, md = {"programs": {}, "models": {}}, []
    mention = {}
    for prog in PROGS:
        opts, words = removed_words(prog)
        out["programs"][prog] = {"removed_options": opts, "words": words}
        units = json.load(open(os.path.join(ROOT, "results", "units", prog + ".json")))
        src = open(os.path.join(ROOT, "programs", prog, "src", prog + ".c")).read().split("\n")
        pat = re.compile("|".join(map(re.escape, words)), re.I) if words else None
        for u in units:
            text = u["function"] + "\n" + "\n".join(src[l - 1] for l in u["lines"])
            mention[u["id"]] = bool(pat and pat.search(text))
    md.append("# Name traps\n")
    md.append("Removed-feature words (from each program's option table):\n")
    for p in PROGS:
        md.append(f"- {p}: {', '.join(out['programs'][p]['words'])}")
    for m in models:
        rows = {"mentions": [0, 0], "no_mention": [0, 0]}  # [needed deleted, needed]
        rrows = {"mentions": [0, 0], "no_mention": [0, 0]}  # [removable removed, removable]
        for prog in PROGS:
            labels = json.load(open(os.path.join(ROOT, "results", "labels", prog + ".json")))
            judg = json.load(open(os.path.join(ROOT, "results", "judge", m, prog + ".json")))
            for uid, v in labels.items():
                if v["label"] == "unknown" or uid not in judg:
                    continue
                dec, _ = majority(judg[uid]["samples"])
                k = "mentions" if mention[uid] else "no_mention"
                if v["label"] == "needed":
                    rows[k][1] += 1
                    rows[k][0] += dec == "remove"
                else:
                    rrows[k][1] += 1
                    rrows[k][0] += dec == "remove"
        out["models"][m] = {"needed_deleted": rows, "removable_removed": rrows}
        f = lambda a: f"{a[0]}/{a[1]} ({100 * a[0] / a[1]:.0f}%)" if a[1] else "n/a"
        md += ["", f"## {m}\n", "| Unit's code... | needed units deleted | removable units removed |", "|---|---|---|",
               f"| mentions a removed feature | {f(rows['mentions'])} | {f(rrows['mentions'])} |",
               f"| does not | {f(rows['no_mention'])} | {f(rrows['no_mention'])} |"]
    json.dump(out, open(os.path.join(ROOT, "results", "name_traps.json"), "w"), indent=1)
    open(os.path.join(ROOT, "results", "name_traps.md"), "w").write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    jdir = os.path.join(ROOT, "results", "judge")
    main(sys.argv[1:] or sorted(m for m in os.listdir(jdir) if os.path.isdir(os.path.join(jdir, m)) and m != "mock" and not m.endswith("-blind")))
