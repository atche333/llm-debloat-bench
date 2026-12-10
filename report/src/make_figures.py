"""Draw the report's two figures from the committed results.

  pip install matplotlib            # only needed for this script
  python3 report/src/make_figures.py

fig1.png  the ProveIt pipeline (a diagram; no data)
fig2.png  the debloated programs: needed units deleted, held-out tests broken and .text
          reduction, summed over mkdir, uniq and sort from results/debloat/{doc,llm,llm_prove}.json
          (the same numbers as Table VII and results/debloat/summary.md)
fig3.png  (a) needed units deleted vs removable units removed for every method in
          results/scores.json; (b) needed units deleted when random commands supply the evidence,
          by commands executed (results/agent/fuzz_budget.json), with the LLM agent's commands
          from results/agent/<model>/verify*.json
"""
import json
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
ORANGE, TEAL, INK, GREY = "#d9480f", "#0f7584", "#212529", "#495057"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 11})


def totals(method_file):
    runs = json.load(open(os.path.join(ROOT, "results", "debloat", method_file)))
    needed = sum(r["needed_units_removed"] for r in runs.values())
    broken = sum(len(r["eval_changed"]) for r in runs.values())
    tests = sum(r["eval_tests"] for r in runs.values())
    orig = sum(r["size_original"]["text_bytes"] for r in runs.values())
    new = sum(r["size_debloated"]["text_bytes"] for r in runs.values())
    return needed, broken, tests, 100.0 * (orig - new) / orig


def fig2():
    rows = [("Doc examples only", "doc.json"), ("+ LLM judge", "llm.json"),
            ("+ LLM judge + prove it", "llm_prove.json")]
    data = [totals(f) for _, f in rows]
    n_needed = sum(sum(1 for v in json.load(open(os.path.join(ROOT, "results", "labels", p + ".json"))).values()
                       if v["label"] == "needed") for p in ("mkdir", "uniq", "sort"))
    n_tests = data[0][2]
    panels = [
        (f"Needed code deleted\n(units, of {n_needed}; lower is safer)", [d[0] for d in data], ORANGE, "{:d}"),
        (f"Held-out tests broken\n(real rebuild, of {n_tests})", [d[1] for d in data], ORANGE, "{:d}"),
        ("Code size removed\n(.text bytes, higher is leaner)", [d[3] for d in data], TEAL, "{:.1f}%"),
    ]
    fig, axes = plt.subplots(1, 3, figsize=(9.8, 2.6), sharey=True)
    ypos = list(range(len(rows)))[::-1]
    for ax, (title, vals, color, fmt) in zip(axes, panels):
        ax.barh(ypos, vals, height=0.55, color=color)
        top = max(vals)
        for y, v in zip(ypos, vals):
            ax.text(v + top * 0.025, y, fmt.format(v), va="center", color=INK)
        ax.set_title(title, fontsize=11, color=INK)
        ax.set_xlim(0, top * 1.25)
        ax.set_xticks([])
        for side in ("top", "right", "bottom"):
            ax.spines[side].set_visible(False)
    axes[0].set_yticks(ypos)
    axes[0].set_yticklabels([r for r, _ in rows], fontsize=12)
    fig.tight_layout(w_pad=1.5)
    fig.savefig(os.path.join(HERE, "fig2.png"), dpi=200)
    plt.close(fig)
    return data


def method_totals():
    """{method: (needed deleted %, removable removed %, needed deleted count)} over all three programs."""
    out = {}
    for name, progs in json.load(open(os.path.join(ROOT, "results", "scores.json"))).items():
        nd = sum(p["needed_deleted"] for p in progs.values())
        n = sum(p["needed"] for p in progs.values())
        rf = sum(p["removable_found"] for p in progs.values())
        r = sum(p["removable"] for p in progs.values())
        out[name] = (100.0 * nd / n, 100.0 * rf / r, nd)
    return out


def fig3():
    tot = method_totals()
    judge = "doc + LLM [gemini-3.5-flash-lite] (>=3/5 remove)"
    prove = "doc + LLM [gemini-3.5-flash-lite] + prove-it agent [gemini-3.5-flash-lite]"
    fig, (a, b) = plt.subplots(1, 2, figsize=(9.8, 2.75), gridspec_kw={"width_ratios": [1.15, 1]})

    # (a) every method: needed units deleted vs removable units removed
    xs, ys = zip(*[(v[0], v[1]) for v in tot.values()])
    a.scatter(xs, ys, s=14, color="#adb5bd", zorder=2)
    marked = [  # (method, label, color, text position, ha)
        ("keep-all (no debloating)", "Keep-all", GREY, (5, 4), "left"),
        ("coverage-only (Chisel-style)", "Coverage-only", GREY, (102, 86), "right"),
        ("doc inputs (FIND)", "Doc inputs (FIND)", GREY, (88, 107), "center"),
        ("random 50% (seed 691)", "Random 50%", GREY, (57, 46), "left"),
        ("error-handling heuristic (RAZOR-style)", "Keyword heuristic", GREY, (80, 69), "center"),
        ("doc inputs + random kept-feature tests (no LLM)", "Doc + random\ncommands (no LLM)", GREY, (40, 94), "left"),
        (judge, "Doc + LLM judge", TEAL, (24, 63), "left"),
        (prove, "ProveIt", ORANGE, (3, 93), "left"),
    ]
    for key, label, color, (tx, ty), ha in marked:
        x, y, _ = tot[key]
        a.scatter([x], [y], s=34 if color != GREY else 18, color=color, zorder=3)
        arrow = {"arrowstyle": "-", "color": color, "lw": 0.8} if abs(tx - x) + abs(ty - y) > 9 else None
        a.annotate(label, (x, y), xytext=(tx, ty), ha=ha, va="center", fontsize=9.5, color=INK if color == GREY else color,
                   fontweight="bold" if color != GREY else "normal", arrowprops=arrow)
    a.set_xlim(-3, 105)
    a.set_ylim(-3, 112)
    a.set_xlabel("Needed units deleted (%; lower is safer)", fontsize=10)
    a.set_ylabel("Removable units removed (%)", fontsize=10)
    a.set_title("(a) Safety vs. debloating, every method", fontsize=11, color=INK)

    # (b) evidence budget: random commands vs the LLM agent
    budget = json.load(open(os.path.join(ROOT, "results", "agent", "fuzz_budget.json")))
    pts = budget["per_program_budget_vs_needed_deleted"]
    runs = [x * 3 for x, _ in pts]  # commands per program x 3 programs
    b.plot(runs, [y for _, y in pts], marker="o", ms=4, color=GREY, lw=1.5, label="random kept-feature commands")
    agent_dir = os.path.join(ROOT, "results", "agent", "gemini-3.5-flash-lite")
    executed = sum(1 for r in (1, 2) for v in json.load(open(os.path.join(agent_dir, f"verify{r}.json"))).values()
                   for t in v["tries"] if t["allowed"])
    b.scatter([executed], [tot[prove][2]], marker="*", s=160, color=ORANGE, zorder=3,
              label=f"LLM agent ({executed} commands run)")
    b.axhline(tot[judge][2], color=TEAL, ls="--", lw=1)
    b.text(3000, tot[judge][2] + 0.6, "doc + LLM judge, no evidence", color=TEAL, ha="right", va="bottom", fontsize=9.5)
    b.set_xscale("log")
    b.set_ylim(0, 26)
    b.set_xlabel("Commands executed (all three programs, log scale)", fontsize=10)
    b.set_ylabel("Needed units deleted (of 152)", fontsize=10)
    b.set_title("(b) Evidence budget", fontsize=11, color=INK)
    b.legend(loc="lower left", fontsize=9.5, frameon=False)
    for ax in (a, b):
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    fig.tight_layout(w_pad=2.5)
    fig.savefig(os.path.join(HERE, "fig3.png"), dpi=200)
    plt.close(fig)
    return executed


def fig1():
    steps = [
        ("1 MEASURE", "build with gcov;\nrun the program's\nown tests", "#f3f2ef", GREY, INK),
        ("2 FIND", "6 examples from\nthe manual; code\nthey run is kept", "#f3f2ef", GREY, INK),
        ("3 JUDGE", "LLM: keep or\nremove each\nunit (5 votes)", TEAL, "white", "white"),
        ("4 PROVE IT", "LLM must give a\ncommand (kept\nfeatures only) that\nruns it; we run it", ORANGE, "white", "white"),
        ("5 REMOVE", "delete code, build\n-O2, measure size,\nrerun tests", "#f3f2ef", GREY, INK),
    ]
    fig = plt.figure(figsize=(8.45, 3.0))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 845)
    ax.set_ylim(0, 300)
    ax.axis("off")
    w, gap, x0, y0, h = 148, 13, 22, 148, 123
    for i, (title, body, face, body_color, title_color) in enumerate(steps):
        x = x0 + i * (w + gap)
        ax.add_patch(FancyBboxPatch((x, y0), w, h, boxstyle="round,pad=0,rounding_size=6",
                                    facecolor=face, edgecolor="none"))
        ax.text(x + 12, y0 + h - 22, title, fontsize=13.5, fontweight="bold", color=title_color, va="center")
        ax.text(x + 12, y0 + h - 75, body, fontsize=10.5, color=body_color, va="center", linespacing=1.35)
        if i < len(steps) - 1:
            ax.text(x + w + gap / 2, y0 + h / 2 + 2, ">", fontsize=13, fontweight="bold", color=GREY,
                    ha="center", va="center")
    ax.add_patch(FancyBboxPatch((x0, 26), 5 * w + 4 * gap, 98, boxstyle="round,pad=0,rounding_size=6",
                                facecolor="#e6ebee", edgecolor="none"))
    ax.text(x0 + 14, 75, "How we grade it (hidden from every step): a held-out test set that uses only kept features\n"
            "(incl. bad input, out-of-memory, write errors) marks code NEEDED; tests that use only removed\n"
            "features mark code REMOVABLE; code neither reaches is UNKNOWN and not scored.",
            fontsize=11, color=INK, va="center", linespacing=1.5)
    fig.savefig(os.path.join(HERE, "fig1.png"), dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    fig1()
    for name, (needed, broken, tests, pct) in zip(("doc", "llm", "llm+prove"), fig2()):
        print(f"{name:10s} needed deleted {needed:3d}  held-out broken {broken:3d}/{tests}  .text removed {pct:.1f}%")
    print(f"fig3: LLM agent executed {fig3()} allowed commands")
    print("wrote report/src/fig1.png, fig2.png and fig3.png")
