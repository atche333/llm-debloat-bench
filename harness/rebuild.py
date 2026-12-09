"""Step 6: real rebuild-and-retest check of a method's removals.

The scores in score.py count a held-out test as broken if it would execute a removed
line (computed from per-test coverage). This script checks that estimate for real on
whole-function removals: it inserts __builtin_trap() at the top of every removed
function, rebuilds, runs every eval test on the original and the debloated binary in
the same directory, and counts tests whose exit code or output changed.

Usage: python3 harness/rebuild.py "<method name from score.py>" [progs...]
Writes results/rebuild/<method-slug>.json
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cov  # noqa: E402
import score  # noqa: E402

WORK = os.path.join(cov.ROOT, "build", "rebuild")


def trap_source(src_lines, functions):
    out = list(src_lines)
    for f in functions:
        for i in range(f["start"] - 1, f["end"]):
            if "{" in out[i]:
                out[i] = out[i].replace("{", "{ __builtin_trap();", 1)
                break
    return out


def compile_plain(src_text, prog, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, prog + ".c"), "w") as f:
        f.write(src_text)
    r = subprocess.run(["gcc", "-w", "-O0", prog + ".c", "-o", prog, "-lpthread"], cwd=out_dir,
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(r.stderr[-2000:])
    return os.path.join(out_dir, prog)


def run_test(line, binary, prog):
    if line.startswith("@"):  # fault-injection tests need the special builds; skipped here
        return None
    d = os.path.join(WORK, "cwd")
    subprocess.run(["chmod", "-R", "u+rwx", d], stderr=subprocess.DEVNULL)
    shutil.rmtree(d, ignore_errors=True)
    fixtures = os.path.join(cov.ROOT, "programs", prog, "fixtures")
    shutil.copytree(fixtures, d) if os.path.isdir(fixtures) else os.makedirs(d)
    exe = os.path.join(WORK, "prog")  # same path for both binaries
    # copy then rename: a binary still running from the previous test cannot be overwritten
    shutil.copy(binary, exe + ".new")
    os.replace(exe + ".new", exe)
    env = dict(os.environ, BIN=exe, LC_ALL="C")
    p = subprocess.Popen(["bash", "-c", line], cwd=d, env=env, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, start_new_session=True)
    try:
        out, err = p.communicate(timeout=10)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid, signal.SIGKILL)  # kill the whole test, not only bash
        p.communicate()
        return ("timeout", b"", b"")
    return (p.returncode, out, err)


def main(method_name, progs):
    meths = score.methods()
    if method_name not in meths:
        sys.exit("unknown method; choose from:\n  " + "\n  ".join(meths))
    report = {"method": method_name, "programs": {}}
    for prog in progs:
        c, units, labels, src = score.load(prog)
        ctx = {"prog": prog, "cov": c, "units": units, "labels": labels, "src": src}
        removed = meths[method_name](ctx) or set()
        funcs = [c["functions"][u["function"]] for u in units if u["id"] in removed and u["kind"] == "function"]
        func_lines = set()
        for u in units:
            if u["id"] in removed and u["kind"] == "function":
                func_lines.update(u["lines"])
        orig = compile_plain("\n".join(src), prog, os.path.join(WORK, prog, "orig"))
        debl = compile_plain("\n".join(trap_source(src, funcs)), prog, os.path.join(WORK, prog, "trap"))
        changed, simulated, ran = [], 0, 0
        for t in c["eval_tests"]:
            a = run_test(t["cmd"], orig, prog)
            if a is None:
                continue
            ran += 1
            b = run_test(t["cmd"], debl, prog)
            if a != b:
                changed.append(t["cmd"])
            if func_lines & set(t["covered"]):
                simulated += 1
        report["programs"][prog] = {"functions_trapped": len(funcs), "tests_run": ran,
                                    "tests_changed_real": len(changed), "tests_broken_simulated": simulated,
                                    "changed": changed}
        print(f"{prog:6s} trapped={len(funcs):3d} tests={ran:3d} changed(real)={len(changed):3d} "
              f"broken(simulated, incl. fault tests)={simulated:3d}")
    slug = re.sub(r"[^a-z0-9]+", "-", method_name.lower()).strip("-")
    os.makedirs(os.path.join(cov.ROOT, "results", "rebuild"), exist_ok=True)
    json.dump(report, open(os.path.join(cov.ROOT, "results", "rebuild", slug + ".json"), "w"), indent=1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:] or score.PROGS)
