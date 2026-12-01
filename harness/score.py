"""Step 5: score every method's keep/remove decisions against the ground truth.

Every method sees the same units (code the benchmark tests never ran) and decides
keep or remove for each. Metrics, computed on labeled units only:
  needed_deleted   - % of needed units the method removes   (lower is safer;
                     the quantity Bilal et al. report as up to 94% for coverage tools)
  removable_found  - % of removable units the method removes (higher = more debloating)
  precision        - % of removed labeled units that were truly removable
  tests_broken     - held-out eval tests that would execute a removed line
  lines_removed    - executable lines removed, all units incl. unknown (size reduction)

Writes results/scores.json and results/scores.md, and the random-command budget curve
results/agent/fuzz_budget.json (see fuzz_budget).
"""
import json
import os
import random
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROGS = ["mkdir", "uniq", "sort"]
ERROR_MARKERS = re.compile(r"\b(error|xalloc_die|abort|errno|exit|perror|quote|die|fail\w*)\b")


def load(prog):
    j = lambda *p: json.load(open(os.path.join(ROOT, "results", *p)))
    cov = j("coverage", prog + ".json")
    units = j("units", prog + ".json")
    labels = j("labels", prog + ".json")
    src = open(os.path.join(ROOT, "programs", prog, "src", prog + ".c")).read().split("\n")
    return cov, units, labels, src


# ---- methods: each returns the set of unit ids it removes -------------------------

def keep_all(ctx):
    return set()


def coverage_only(ctx):
    return {u["id"] for u in ctx["units"]}


def doc_inputs(ctx):
    doc = set(ctx["cov"]["sets"]["doc"])
    return {u["id"] for u in ctx["units"] if not set(u["lines"]) & doc}


def heuristic(ctx):
    """RAZOR-style structural rule: keep anything that looks like error handling."""
    out = set()
    for u in ctx["units"]:
        text = "\n".join(ctx["src"][l - 1] for l in u["lines"])
        if not ERROR_MARKERS.search(text):
            out.add(u["id"])
    return out


def doc_heuristic(ctx):
    return doc_inputs(ctx) & heuristic(ctx)


def random_half(ctx):
    rng = random.Random(691)
    return {u["id"] for u in ctx["units"] if rng.random() < 0.5}


def llm_method(model, use_doc, min_remove_votes):
    """Remove a unit if at least min_remove_votes of the samples said remove.
    Missing judgments and 'uncertain' never count as remove (safe default)."""
    def method(ctx):
        path = os.path.join(ROOT, "results", "judge", model, ctx["prog"] + ".json")
        if not os.path.exists(path):
            return None
        judg = json.load(open(path))
        keep_by_doc = set() if not use_doc else {u["id"] for u in ctx["units"]} - doc_inputs(ctx)
        out = set()
        for u in ctx["units"]:
            if u["id"] in keep_by_doc:
                continue
            votes = [s.get("decision") for s in judg.get(u["id"], {}).get("samples", [])]
            if votes.count("remove") >= min_remove_votes:
                out.add(u["id"])
        return out
    return method


def agree_method(models, use_doc, min_remove_votes):
    """Remove only if EVERY listed model would remove the unit (cross-model agreement)."""
    singles = [llm_method(m, use_doc, min_remove_votes) for m in models]
    def method(ctx):
        sets = [f(ctx) for f in singles]
        if any(x is None for x in sets):
            return None
        return set.intersection(*sets)
    return method


def agent_witnesses(model):
    """Units executed by any allowed command the evidence agent (agent/prove.py) wrote,
    as 'prog/unit' keys, over every verified round; None if the agent has not run.
    A command protects every unit it executes, not only the one it was written for."""
    d = os.path.join(ROOT, "results", "agent", model)
    found, r = set(), 1
    while os.path.exists(os.path.join(d, f"verify{r}.json")):
        for k, v in json.load(open(os.path.join(d, f"verify{r}.json"))).items():
            prog = k.split("/", 1)[0]
            for t in v["tries"]:
                if t.get("allowed"):
                    found |= {f"{prog}/{u}" for u in t.get("units_reached", [])}
        r += 1
    return found if r > 1 else None


def fuzz_witnesses():
    path = os.path.join(ROOT, "results", "agent", "fuzz.json")
    if not os.path.exists(path):
        return None
    return {f"{p}/{u}" for p, v in json.load(open(path))["programs"].items() for u in v["witness"]}


def evidence_method(base, witnesses):
    """Remove what `base` removes, except units with an executed kept-feature witness."""
    def method(ctx):
        removed = base(ctx)
        w = witnesses()
        if removed is None or w is None:
            return None
        return {u for u in removed if f"{ctx['prog']}/{u}" not in w}
    return method


def methods():
    m = {
        "keep-all (no debloating)": keep_all,
        "coverage-only (Chisel-style)": coverage_only,
        "random 50% (seed 691)": random_half,
        "error-handling heuristic (RAZOR-style)": heuristic,
        "doc inputs (FIND)": doc_inputs,
        "doc inputs + heuristic": doc_heuristic,
    }
    if fuzz_witnesses() is not None:
        m["doc inputs + random kept-feature tests (no LLM)"] = evidence_method(doc_inputs, fuzz_witnesses)
    jdir = os.path.join(ROOT, "results", "judge")
    for model in sorted(os.listdir(jdir)) if os.path.isdir(jdir) else []:
        if model == "mock" or model.endswith("-blind") or not os.path.isdir(os.path.join(jdir, model)):
            # mock = pipeline test only; -blind = ablation, compared separately (judge/blind_compare.py)
            continue
        m[f"LLM only [{model}] (>=3/5 remove)"] = llm_method(model, False, 3)
        for k in (3, 4, 5):
            m[f"doc + LLM [{model}] (>={k}/5 remove)"] = llm_method(model, True, k)
    judged = [x for x in sorted(os.listdir(jdir)) if x != "mock" and not x.endswith("-blind") and os.path.isdir(os.path.join(jdir, x))] if os.path.isdir(jdir) else []
    main_model = "gemini-3.5-flash-lite"
    if main_model in judged:
        base = llm_method(main_model, True, 3)
        m[f"doc + LLM [{main_model}] + random kept-feature tests (no LLM)"] = evidence_method(base, fuzz_witnesses)
        for agent in sorted(os.listdir(os.path.join(ROOT, "results", "agent"))) if os.path.isdir(os.path.join(ROOT, "results", "agent")) else []:
            if agent == "mock" or not os.path.isdir(os.path.join(ROOT, "results", "agent", agent)):
                continue
            m[f"doc + LLM [{main_model}] + prove-it agent [{agent}]"] = evidence_method(base, lambda a=agent: agent_witnesses(a))
            m[f"doc + LLM [{main_model}] + prove-it agent [{agent}] + random tests"] = evidence_method(
                base, lambda a=agent: (lambda w, f: None if w is None or f is None else w | f)(agent_witnesses(a), fuzz_witnesses()))
    if len(judged) >= 2:
        m[f"doc + both models agree [{' & '.join(judged)}] (>=3/5 each)"] = agree_method(judged, True, 3)
    return m


# ---- metrics ----------------------------------------------------------------------

def score(ctx, removed):
    lab = ctx["labels"]
    needed = {i for i, v in lab.items() if v["label"] == "needed"}
    removable = {i for i, v in lab.items() if v["label"] == "removable"}
    rl = removed & (needed | removable)
    removed_lines = set()
    for u in ctx["units"]:
        if u["id"] in removed:
            removed_lines.update(u["lines"])
    broken = sum(1 for t in ctx["cov"]["eval_tests"] if removed_lines & set(t["covered"]))
    return {
        "needed": len(needed), "removable": len(removable),
        "needed_deleted": len(removed & needed),
        "removable_found": len(removed & removable),
        "removed_labeled": len(rl),
        "tests_broken": broken, "tests": len(ctx["cov"]["eval_tests"]),
        "lines_removed": len(removed_lines), "lines_exec": len(ctx["cov"]["executable"]),
    }


def pct(a, b):
    return f"{100 * a / b:.1f}%" if b else "n/a"


def main():
    results = {}
    for prog in PROGS:
        cov, units, labels, src = load(prog)
        ctx = {"prog": prog, "cov": cov, "units": units, "labels": labels, "src": src}
        for name, fn in methods().items():
            removed = fn(ctx)
            if removed is None:
                continue
            results.setdefault(name, {})[prog] = score(ctx, removed)

    rows = ["| Method | Needed code deleted | Removable code found | Precision | Eval tests broken | Lines removed |",
            "|---|---|---|---|---|---|"]
    for name, per in results.items():
        if len(per) < len(PROGS):
            continue
        t = {k: sum(p[k] for p in per.values()) for k in next(iter(per.values()))}
        rows.append(f"| {name} | {t['needed_deleted']}/{t['needed']} ({pct(t['needed_deleted'], t['needed'])}) "
                    f"| {t['removable_found']}/{t['removable']} ({pct(t['removable_found'], t['removable'])}) "
                    f"| {pct(t['removable_found'], t['removed_labeled'])} "
                    f"| {t['tests_broken']}/{t['tests']} "
                    f"| {t['lines_removed']}/{t['lines_exec']} ({pct(t['lines_removed'], t['lines_exec'])}) |")
    per_prog = []
    for prog in PROGS:
        per_prog += [f"\n### {prog}\n", rows[0], rows[1]]
        for name, per in results.items():
            if prog not in per:
                continue
            t = per[prog]
            per_prog.append(f"| {name} | {t['needed_deleted']}/{t['needed']} ({pct(t['needed_deleted'], t['needed'])}) "
                            f"| {t['removable_found']}/{t['removable']} ({pct(t['removable_found'], t['removable'])}) "
                            f"| {pct(t['removable_found'], t['removed_labeled'])} "
                            f"| {t['tests_broken']}/{t['tests']} "
                            f"| {t['lines_removed']}/{t['lines_exec']} ({pct(t['lines_removed'], t['lines_exec'])}) |")
    md = "## All three programs\n\n" + "\n".join(rows) + "\n\n## Per program\n" + "\n".join(per_prog) + "\n"
    json.dump(results, open(os.path.join(ROOT, "results", "scores.json"), "w"), indent=1)
    open(os.path.join(ROOT, "results", "scores.md"), "w").write(md)
    print(md)
    fuzz_budget()


def fuzz_budget(budgets=(1, 2, 3, 5, 10, 20, 30, 50, 100, 300, 1000)):
    """Random commands at a smaller budget: needed units the doc + LLM judge (main model,
    >=3/5) still deletes when only the first b random commands per program are run
    (results/agent/fuzz.json, first_command_index). Writes results/agent/fuzz_budget.json."""
    path = os.path.join(ROOT, "results", "agent", "fuzz.json")
    if not os.path.exists(path) or not os.path.isdir(os.path.join(ROOT, "results", "judge", "gemini-3.5-flash-lite")):
        return
    first = {p: v["first_command_index"] for p, v in json.load(open(path))["programs"].items()}
    base = llm_method("gemini-3.5-flash-lite", True, 3)
    still = {}  # prog -> {needed unit the judge removes: first random command index reaching it, or None}
    for prog in PROGS:
        cov, units, labels, src = load(prog)
        removed = base({"prog": prog, "cov": cov, "units": units, "labels": labels, "src": src}) or set()
        still[prog] = {u: first[prog].get(u) for u in removed if labels.get(u, {}).get("label") == "needed"}
    curve = [[b, sum(1 for s in still.values() for i in s.values() if i is None or i > b)] for b in budgets]
    open(os.path.join(ROOT, "results", "agent", "fuzz_budget.json"), "w").write(
        json.dumps({"per_program_budget_vs_needed_deleted": curve}))
    print("budget (random commands per program) vs needed units deleted:", curve)


if __name__ == "__main__":
    main()
