"""Coverage harness: build a program with gcov, run an input set, return line counts.

Each program is built three times:
  normal - plain build
  mem    - every malloc fails (as ChiselBench libmemwrap)   -> lines prefixed "@mem"
  file   - every stdio call fails (as ChiselBench libfilewrap) -> lines prefixed "@file"
Line counts from all three builds are summed, so error-handling paths count as executed.
"""
import glob
import gzip
import json
import os
import shutil
import subprocess
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# sort's coverage depends on the processor count (it starts min(nproc, 8) threads) and on
# whether TMPDIR is set. Pin both as run_all.sh does (2 CPUs, TMPDIR=/tmp), so a script run
# on its own (selftest.py, prove.py verify, debloat.py, ...) sees the same machine as the
# committed results. Child processes inherit both.
os.environ.setdefault("TMPDIR", "/tmp")
if hasattr(os, "sched_setaffinity") and len(os.sched_getaffinity(0)) > 2:
    os.sched_setaffinity(0, sorted(os.sched_getaffinity(0))[:2])
# variant -> extra object built from harness/faults.c (see that file for why)
VARIANTS = {"normal": None, "mem": "-DMEMFAIL", "file": "-DFILEFAIL"}
TIMEOUT_S = 10


def src_path(prog):
    return os.path.join(ROOT, "programs", prog, "src", prog + ".c")


def build_dir(prog, variant):
    return os.path.join(ROOT, "build", prog, variant)


def build(prog, extra_cflags=(), src=None, out_root=None):
    """Compile all variants with --coverage. Returns {variant: binary_path}."""
    src = src or src_path(prog)
    bins = {}
    for variant, flag in VARIANTS.items():
        d = os.path.join(out_root, variant) if out_root else build_dir(prog, variant)
        shutil.rmtree(d, ignore_errors=True)
        os.makedirs(d)
        shutil.copy(src, os.path.join(d, prog + ".c"))
        crash = os.path.join(ROOT, "harness", "gcov_crash.c")
        subprocess.run(["gcc", "-c", "-O0", crash, "-o", "gcov_crash.o"], cwd=d, check=True)
        objs = ["gcov_crash.o"]
        if flag:
            faults = os.path.join(ROOT, "harness", "faults.c")
            subprocess.run(["gcc", "-c", "-O0", flag, faults, "-o", "faults.o"], cwd=d, check=True)
            objs.append("faults.o")
        cmd = ["gcc", "-w", "-O0", "--coverage", *extra_cflags, prog + ".c", *objs,
               "-o", prog, "-Wl,--wrap=_exit", "-ldl", "-lpthread"]
        subprocess.run(cmd, cwd=d, check=True)
        bins[variant] = os.path.join(d, prog)
    return bins


def read_inputs(prog, set_name):
    path = os.path.join(ROOT, "programs", prog, "inputs", set_name + ".txt")
    with open(path) as f:
        return [l.rstrip("\n") for l in f if l.strip() and not l.lstrip().startswith("#")]


def run_line(line, bins, prog):
    """Run one input line in a fresh temp dir with the program's fixtures. Returns exit code."""
    variant = "normal"
    if line.startswith("@mem "):
        variant, line = "mem", line[5:]
    elif line.startswith("@file "):
        variant, line = "file", line[6:]
    fixtures = os.path.join(ROOT, "programs", prog, "fixtures")
    with tempfile.TemporaryDirectory() as tmp:
        if os.path.isdir(fixtures):
            shutil.copytree(fixtures, tmp, dirs_exist_ok=True)
        env = dict(os.environ, BIN=bins[variant], LC_ALL=os.environ.get("LC_ALL", "C"))
        try:
            r = subprocess.run(["bash", "-c", line], cwd=tmp, env=env, timeout=TIMEOUT_S,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            code = r.returncode
        except subprocess.TimeoutExpired:
            code = 124
        subprocess.run(["chmod", "-R", "u+rwx", tmp], stderr=subprocess.DEVNULL)
    return code


def reset_counters(bins):
    for b in bins.values():
        for g in glob.glob(os.path.join(os.path.dirname(b), "*.gcda")):
            os.remove(g)


def read_counts(bins, prog):
    """Sum gcov line counts over the variant builds. Returns (lines, functions)."""
    lines, functions = {}, {}
    for b in bins.values():
        d = os.path.dirname(b)
        for gcda in glob.glob(os.path.join(d, "*.gcda")):
            subprocess.run(["gcov", "--json-format", os.path.basename(gcda)], cwd=d,
                           check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for gz in glob.glob(os.path.join(d, "*.gcov.json.gz")):
            with gzip.open(gz) as f:
                data = json.load(f)
            os.remove(gz)
            for fdata in data["files"]:
                if not fdata["file"].endswith(prog + ".c"):
                    continue
                for ln in fdata["lines"]:
                    n = ln["line_number"]
                    lines[n] = lines.get(n, 0) + ln["count"]
                for fn in fdata["functions"]:
                    functions[fn["name"]] = {"start": fn["start_line"], "end": fn["end_line"]}
    return lines, functions


def all_executable_lines(bins, prog):
    """Executable lines and function table from a zero-run build (gcno only)."""
    reset_counters(bins)
    b = bins["normal"]
    d = os.path.dirname(b)
    # gcov with no gcda still reports executable lines (count 0) from the .gcno
    gcno = glob.glob(os.path.join(d, "*.gcno"))[0]
    subprocess.run(["gcov", "--json-format", os.path.basename(gcno)], cwd=d,
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    lines, functions = {}, {}
    for gz in glob.glob(os.path.join(d, "*.gcov.json.gz")):
        with gzip.open(gz) as f:
            data = json.load(f)
        os.remove(gz)
        for fdata in data["files"]:
            if not fdata["file"].endswith(prog + ".c"):
                continue
            for ln in fdata["lines"]:
                lines[ln["line_number"]] = 0
            for fn in fdata["functions"]:
                functions[fn["name"]] = {"start": fn["start_line"], "end": fn["end_line"]}
    return sorted(lines), functions


def run_set(prog, set_name, bins):
    """Run every line of an input set; return {line_number: count} and exit codes."""
    reset_counters(bins)
    codes = [run_line(l, bins, prog) for l in read_inputs(prog, set_name)]
    lines, _ = read_counts(bins, prog)
    return lines, codes
