"""ProveIt debloater: produce a debloated program and measure what it costs.

  python3 debloat.py sort                       # default method: llm+prove (ProveIt, report Table VII)
  python3 debloat.py sort --method llm          # another method (see METHODS)
  python3 debloat.py --all                      # every method x program -> results/debloat/

Which code to remove comes from saved decisions (no API calls here):
  doc              remove code the documentation examples never run
  llm              ... unless the LLM judge says keep (doc + gemini-3.5-flash-lite, >=3/5 votes)
  llm+prove        ... unless the prove-it agent ran a kept-feature command that reaches it
  llm+prove+tests  ... or a random kept-feature command reaches it (agent/fuzz.py)

How code is removed (source-to-source, then a normal compiler build):
  whole functions  the body is deleted and replaced by __builtin_trap() (the signature
                   stays so callers still link)
  blocks           __builtin_trap() is inserted at every statement start in the block;
                   the compiler deletes the code that can no longer run
  A change that does not compile is undone (that code is kept) and reported.
Line numbers of the debloated source match the original (deleted lines become blank).

What is measured (original vs debloated, both built the same way:
gcc -O2 -ffunction-sections -fdata-sections -Wl,--gc-sections, then strip):
  size     .text bytes and stripped file size
  bench    the benchmark's own tests; removed code was never run by them, so any
           change here would be a bug in the transformation
  eval     the held-out kept-feature tests, incl. @mem/@file fault builds; a change
           means needed code was removed

Output: build/debloat/<method>/<prog>/{<prog>.c, binaries}, results/debloat/<method>.json,
results/debloat/summary.md (with --all)
"""
import argparse
import json
import os
import re
import shutil
import signal
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(ROOT, "harness"))
import cov  # noqa: E402
import score  # noqa: E402

PROGS = ["mkdir", "uniq", "sort"]
JUDGE = "gemini-3.5-flash-lite"
CFLAGS = ["-w", "-O2", "-ffunction-sections", "-fdata-sections"]
LDFLAGS = ["-Wl,--gc-sections", "-ldl", "-lpthread"]
TRAP = "__builtin_trap();"
OUT = os.path.join(ROOT, "build", "debloat")
RUN = os.path.join(OUT, "run")
# bash job reports ("bash: line 1: 20279 Illegal instruction ...") carry the process id
PID_RE = re.compile(r"(?m)(^bash: line \d+: |^ +)\d+ (?=(Done|Illegal instruction|Segmentation fault|"
                    r"Aborted|Killed|Bus error|Floating point exception|Exit \d+)\b)")


def _union(*fs):
    def w():
        sets = [f() for f in fs]
        return None if any(s is None for s in sets) else set().union(*sets)
    return w


_llm = score.llm_method(JUDGE, True, 3)
METHODS = {
    "doc": score.doc_inputs,
    "llm": _llm,
    "llm+prove": score.evidence_method(_llm, lambda: score.agent_witnesses(JUDGE)),
    "llm+prove+tests": score.evidence_method(_llm, _union(lambda: score.agent_witnesses(JUDGE), score.fuzz_witnesses)),
}


# ---- source transformation -------------------------------------------------------------

def _code(line):
    """The line without string/char literals and comments (for brace counting)."""
    line = re.sub(r'"(\\.|[^"\\])*"', '""', line)
    line = re.sub(r"'(\\.|[^'\\])*'", "''", line)
    line = re.sub(r"/\*.*?\*/", "", line)
    return line.split("//")[0]


LABEL = re.compile(r"^[A-Za-z_]\w*\s*:(?!:)")
NOT_START = ("else", "}", "{", "case ", "default", "#", ")", "&&", "||", "?", ":")


def statement_starts(lines, unit):
    """Executable lines of a block unit where a new statement may begin."""
    out = []
    for n in unit["lines"]:
        cur = lines[n - 1].strip()
        k = n - 2
        while k >= 0 and not _code(lines[k]).strip():
            k -= 1
        prev = _code(lines[k]).rstrip() if k >= 0 else ""
        if not cur or cur.startswith(NOT_START) or LABEL.match(cur):
            continue
        if prev.endswith((";", "{", "}", ":")):
            out.append(n)
    return out


def delete_body(lines, f):
    """Replace a function body by a trap, in place. Returns None or the reason it failed."""
    s, e = f["start"] - 1, f["end"] - 1
    i = next((k for k in range(s, e + 1) if "{" in _code(lines[k])), None)
    if i is None or _code(lines[e]).rstrip() != "}" or not lines[e].strip() == "}":
        return "unexpected function layout"
    depth = 0
    for k in range(i, e + 1):
        c = _code(lines[k]) if k > i else _code(lines[k])[_code(lines[k]).index("{"):]
        depth += c.count("{") - c.count("}")
        if depth == 0 and k < e:
            return "braces close before the function end"
    if depth != 0:
        return "unbalanced braces"
    head = lines[i][: lines[i].index("{")]
    if _code(lines[i])[_code(lines[i]).index("{") + 1:].strip():
        return "code after the opening brace"
    lines[i] = head + "{ " + TRAP
    for k in range(i + 1, e):
        lines[k] = ""
    return None


def transform(src, cov_data, units):
    """Apply removals; returns (lines, removed unit ids, {unit id: reason kept})."""
    lines, done, kept = list(src), [], {}
    for u in units:
        if u["kind"] == "function":
            why = delete_body(lines, cov_data["functions"][u["function"]])
        else:
            starts = statement_starts(src, u)
            why = None if starts else "no statement start to trap"
            for n in starts:
                ind = re.match(r"\s*", lines[n - 1]).group()
                lines[n - 1] = ind + TRAP + " " + lines[n - 1].lstrip()
        if why:
            kept[u["id"]] = why
        else:
            done.append(u["id"])
    return lines, done, kept


def compiles(text, workdir):
    os.makedirs(workdir, exist_ok=True)
    p = os.path.join(workdir, "check.c")
    open(p, "w").write(text)
    return subprocess.run(["gcc", "-fsyntax-only", "-w", p], capture_output=True).returncode == 0


def safe_transform(prog, src, cov_data, units, workdir):
    """transform(), undoing any unit whose change breaks compilation."""
    lines, done, kept = transform(src, cov_data, units)
    if compiles("\n".join(lines), workdir):
        return lines, done, kept
    good = []
    for u in units:  # isolate the culprits one unit at a time
        if u["id"] in kept:
            continue
        test, d, _ = transform(src, cov_data, good + [u])
        if compiles("\n".join(test), workdir):
            good.append(u)
        else:
            kept[u["id"]] = "change did not compile"
    lines, done, k2 = transform(src, cov_data, good)
    kept.update(k2)
    return lines, done, kept


# ---- build, size, tests ----------------------------------------------------------------

def build(src_text, prog, d):
    """Release-style builds: normal plus the two fault-injection variants."""
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    open(os.path.join(d, prog + ".c"), "w").write(src_text)
    bins = {}
    for variant, flag in cov.VARIANTS.items():
        objs = []
        if flag:
            subprocess.run(["gcc", "-c", "-O2", flag, os.path.join(ROOT, "harness", "faults.c"), "-o",
                            f"faults_{variant}.o"], cwd=d, check=True)
            objs = [f"faults_{variant}.o"]
        out = f"{prog}.{variant}"
        r = subprocess.run(["gcc", *CFLAGS, prog + ".c", *objs, "-o", out, *LDFLAGS], cwd=d,
                           capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(r.stderr[-1500:])
        bins[variant] = os.path.join(d, out)
    stripped = os.path.join(d, prog + ".stripped")
    subprocess.run(["strip", "-o", stripped, bins["normal"]], check=True)
    text = int(subprocess.run(["size", "-A", bins["normal"]], capture_output=True, text=True).stdout
               .split(".text")[1].split()[0])
    return bins, {"text_bytes": text, "stripped_bytes": os.path.getsize(stripped)}


def run_test(line, bins, prog):
    variant = "normal"
    for pre, v in (("@mem ", "mem"), ("@file ", "file")):
        if line.startswith(pre):
            variant, line = v, line[len(pre):]
    d = os.path.join(RUN, "cwd")
    subprocess.run(["chmod", "-R", "u+rwx", d], stderr=subprocess.DEVNULL)
    shutil.rmtree(d, ignore_errors=True)
    fx = os.path.join(ROOT, "programs", prog, "fixtures")
    shutil.copytree(fx, d) if os.path.isdir(fx) else os.makedirs(d)
    exe = os.path.join(RUN, prog)  # same path for both binaries: identical messages
    # copy then rename: a binary still running from the previous test cannot be overwritten
    shutil.copy(bins[variant], exe + ".new")
    os.replace(exe + ".new", exe)
    env = {"PATH": "/usr/bin:/bin", "HOME": d, "TMPDIR": "/tmp", "LC_ALL": "C", "BIN": exe}
    p = subprocess.Popen(["bash", "-c", line], cwd=d, env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, start_new_session=True)
    try:
        out, err = p.communicate(timeout=20)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)  # kill the whole test, not only bash
        p.communicate()
        return ["timeout", "", ""]
    clean = lambda x: x.decode(errors="replace").replace(exe, prog)  # no machine paths
    # bash's crash report on stderr: drop the process id and core-dump note, which vary
    err_s = PID_RE.sub(r"\1", clean(err)).replace(" (core dumped)", "")
    return [p.returncode, clean(out), err_s]


def compare(tests, orig, debl, prog):
    changed = []
    for t in tests:
        a, b = run_test(t, orig, prog), run_test(t, debl, prog)
        if a != b:
            changed.append({"test": t, "original": a[:1] + [a[1][:200], a[2][:200]],
                            "debloated": b[:1] + [b[1][:200], b[2][:200]]})
    return changed


# ---- main ----------------------------------------------------------------------------

def debloat(prog, method):
    c, units, labels, src = score.load(prog)
    ctx = {"prog": prog, "cov": c, "units": units, "labels": labels, "src": src}
    removed = METHODS[method](ctx)
    if removed is None:
        raise SystemExit(f"{method}: saved decisions missing (judge, agent or fuzz results)")
    chosen = [u for u in units if u["id"] in removed]
    d = os.path.join(OUT, method, prog)
    lines, done, kept = safe_transform(prog, src, c, chosen, d)
    orig_bins, orig_size = build("\n".join(src), prog, os.path.join(OUT, "original", prog))
    debl_bins, debl_size = build("\n".join(lines), prog, d)
    bench = compare(cov.read_inputs(prog, "bench"), orig_bins, debl_bins, prog)
    evalt = compare(cov.read_inputs(prog, "eval"), orig_bins, debl_bins, prog)
    lab = lambda ids, l: sum(1 for i in ids if labels[i]["label"] == l)
    rep = {
        "program": prog, "method": method,
        "units_chosen": len(chosen), "units_removed": len(done), "units_kept_by_transform": kept,
        "functions_removed": sum(1 for u in chosen if u["id"] in done and u["kind"] == "function"),
        "blocks_removed": sum(1 for u in chosen if u["id"] in done and u["kind"] != "function"),
        "needed_units_removed": lab(done, "needed"), "removable_units_removed": lab(done, "removable"),
        "lines_removed": sum(len(u["lines"]) for u in chosen if u["id"] in done),
        "lines_executable": len(c["executable"]),
        "size_original": orig_size, "size_debloated": debl_size,
        "text_reduction_pct": round(100 * (1 - debl_size["text_bytes"] / orig_size["text_bytes"]), 1),
        "bench_tests": len(cov.read_inputs(prog, "bench")), "bench_changed": bench,
        "eval_tests": len(cov.read_inputs(prog, "eval")), "eval_changed": evalt,
        "debloated_source": os.path.relpath(os.path.join(d, prog + ".c"), ROOT),
        "source_lines_changed": sum(1 for x, y in zip(src, lines) if x != y),
    }
    print(f"{method:16s} {prog:6s} removed {len(done):3d}/{len(chosen):3d} units "
          f"({rep['functions_removed']} functions, {rep['blocks_removed']} blocks; "
          f"needed {rep['needed_units_removed']}) | .text {orig_size['text_bytes']} -> "
          f"{debl_size['text_bytes']} (-{rep['text_reduction_pct']}%) | bench changed "
          f"{len(bench)}/{rep['bench_tests']} | held-out changed {len(evalt)}/{rep['eval_tests']}")
    return rep


def summary(reports):
    rows = ["| Method | Program | Units removed | Needed units removed | .text bytes (orig -> debloated) "
            "| Stripped binary | Own tests changed | Held-out tests changed |", "|---|---|---|---|---|---|---|---|"]
    for r in reports:
        o, n = r["size_original"], r["size_debloated"]
        rows.append(f"| {r['method']} | {r['program']} | {r['units_removed']}/{r['units_chosen']} "
                    f"| {r['needed_units_removed']} | {o['text_bytes']:,} -> {n['text_bytes']:,} "
                    f"(-{r['text_reduction_pct']}%) | {o['stripped_bytes']:,} -> {n['stripped_bytes']:,} "
                    f"| {len(r['bench_changed'])}/{r['bench_tests']} | {len(r['eval_changed'])}/{r['eval_tests']} |")
    return "\n".join(rows) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("program", nargs="?", choices=PROGS)
    ap.add_argument("--method", default="llm+prove", choices=list(METHODS))
    ap.add_argument("--all", action="store_true", help="every method on every program")
    a = ap.parse_args()
    if not a.all and not a.program:
        ap.error("give a program or --all")
    res_dir = os.path.join(ROOT, "results", "debloat")
    os.makedirs(res_dir, exist_ok=True)
    methods = list(METHODS) if a.all else [a.method]
    progs = PROGS if a.all else [a.program]
    reports = []
    for m in methods:
        per = [debloat(p, m) for p in progs]
        reports += per
        path = os.path.join(res_dir, m.replace("+", "_") + ".json")
        old = json.load(open(path)) if os.path.exists(path) else {}
        old.update({r["program"]: r for r in per})
        json.dump(old, open(path, "w"), indent=1)
    if a.all:
        open(os.path.join(res_dir, "summary.md"), "w").write(summary(reports))
        print("\n" + summary(reports))
