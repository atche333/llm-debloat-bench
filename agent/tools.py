"""Shared tools for the evidence-seeking agent and the MCP server.

The agent may only argue for KEEPING a unit with evidence: a shell command that uses
kept features only and, when run, executes at least one line of the unit. Such a
command is a "witness". Every check here is deterministic:

  check_command(prog, cmd)  -> is the command allowed? (sandbox allowlist + kept features)
  run_command(prog, cmd)    -> run it on the gcov build, return exit code, output and
                               which units' lines it executed

Sandbox: each command runs in a fresh temp directory holding a copy of the program's
fixtures, with a 10 s timeout. Only a small allowlist of shell commands is accepted,
paths must stay inside the temp directory, and command substitution, background jobs,
here-docs and environment assignments are rejected.

Kept features: every argument passed to $BIN is parsed the way getopt_long would
(clustered short options, options that take a value, unique-prefix long options, "--").
A command is rejected if it uses an option that spec.json lists under "remove";
invalid or unknown options are allowed, because reporting them is a kept feature.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "harness"))
sys.path.insert(0, os.path.join(ROOT, "judge"))
import cov  # noqa: E402
from name_traps import removed_words  # noqa: E402

PROGS = ["mkdir", "uniq", "sort"]
TIMEOUT_S = 10
OUT_CHARS = 400
ALLOWED = {"$BIN", "printf", "echo", "seq", "head", "tail", "cat", "touch", "mkdir", "chmod",
           "ln", "yes", "true", "false", "tr", "rm", "cd", "ulimit", "test", "[", "wc"}
SAFE_DEV = {"/dev/null", "/dev/full", "/dev/zero", "/dev/stdin", "/dev/stdout", "/dev/stderr"}
BUILD = os.path.join(ROOT, "build", "agent")
# Every command runs in fresh Linux namespaces (no root needed): no network, the whole
# filesystem read-only except its own scratch directory and the coverage-data directory,
# and a private empty /tmp. Required: verify refuses to run without it.
SANDBOX_SH = (
    'set -e; mount --rbind / /; mount -o remount,bind,ro /; '
    'for d in "$RW1" "$RW2"; do mount --bind "$d" "$d"; mount -o remount,bind,rw "$d"; done; '
    'mount -t tmpfs -o size=256m tmpfs /tmp; cd "$RW1"; C=$CMD; unset CMD RW1 RW2; set +e; exec bash -c "$C"')
WORKDIR = os.path.join(BUILD, "cwd")  # not under /tmp, which is replaced inside the sandbox


def sandbox_ok():
    os.makedirs(WORKDIR, exist_ok=True)
    try:
        r = subprocess.run(["unshare", "-rnm", "bash", "-c", SANDBOX_SH], capture_output=True, timeout=20,
                           env={"PATH": "/usr/bin:/bin", "RW1": WORKDIR, "RW2": WORKDIR,
                                "CMD": "touch ok && ! touch /should-fail 2>/dev/null && rm ok"})
        return r.returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


# ---- program facts ------------------------------------------------------------------

_cache = {}


def facts(prog):
    """Spec, source, coverage, units and the parsed option table for one program."""
    if prog in _cache:
        return _cache[prog]
    if prog not in PROGS:
        raise ValueError(f"unknown program {prog!r}; choose from {PROGS}")
    j = lambda *p: json.load(open(os.path.join(ROOT, *p)))
    spec = j("programs", prog, "spec.json")
    src_text = open(cov.src_path(prog)).read()
    # long options: name -> (takes_arg, short letter or None)
    longs = {}
    for m in re.finditer(r'\{\s*"([a-z0-9-]+)"\s*,\s*(\d+)\s*,[^,]*,\s*(\'.\'|-?\d+)\s*\}', src_text):
        name, has_arg, val = m.group(1), int(m.group(2)), m.group(3)
        longs[name] = (has_arg, val.strip("'") if val.startswith("'") else None)
    # short options from the getopt string; sort keeps it as a char array
    if prog == "sort":
        arr = re.search(r"short_options\[\d+\]\s*=\s*\{(.*?)\};", src_text, re.S).group(1)
        optstring = "".join(re.findall(r"'(.)'", arr))
    else:
        optstring = re.search(r'getopt_long\(\s*argc[^"]*"([^"]+)"', src_text).group(1)
    takes_arg = {c for i, c in enumerate(optstring) if c != ":" and optstring[i + 1:i + 2] == ":"}
    removed_long, _ = removed_words(prog)
    remove_text = " ".join(spec["remove"])
    removed_short = set(re.findall(r"(?<![\w-])-([A-Za-z])\b", remove_text)) - {"N"}  # "-N" = obsolete digits
    if prog == "uniq":  # obsolete -N / +N syntax is removed
        removed_short |= set("0123456789")
    removed_long = set(removed_long) | {n for n, (_, s) in longs.items() if s and s in removed_short}
    _cache[prog] = {
        "spec": spec, "src": src_text.split("\n"), "longs": longs, "optstring": optstring,
        "takes_arg": takes_arg, "removed_long": removed_long, "removed_short": removed_short,
        "cov": j("results", "coverage", prog + ".json"),
        "units": j("results", "units", prog + ".json"),
    }
    return _cache[prog]


def fixtures(prog):
    d = os.path.join(ROOT, "programs", prog, "fixtures")
    if not os.path.isdir(d):
        return []
    out = []
    for base, _, files in os.walk(d):
        out += sorted(os.path.relpath(os.path.join(base, f), d) for f in files)
    return out


# ---- checks -------------------------------------------------------------------------

LOCALE_VARS = {"LC_ALL", "LANG", "LC_COLLATE", "LC_CTYPE", "LC_MESSAGES"}
FD_DUP = re.compile(r"^\d*[<>]&\d?-?$")  # 2>&1, >&2, <&0


def tokenize(cmd):
    """Quote-aware split into ("w", word) and ("op", operator) tokens.
    Handles '...', "...", $'...', empty strings, and n>, n>>, n>&m redirections."""
    toks, i, n = [], 0, len(cmd)
    while i < n:
        c = cmd[i]
        if c.isspace():
            i += 1
            continue
        if c in "|&;<>" or (c.isdigit() and re.match(r"\d+[<>]", cmd[i:]) and (i == 0 or cmd[i - 1].isspace())):
            m = re.match(r"\d*(>>|>\||>&\d?-?|<&\d?-?|&>>?|>|<)|\|\||&&|\||;|&", cmd[i:])
            toks.append(("op", m.group()))
            i += len(m.group())
            continue
        word, quoted = "", False
        while i < n and not cmd[i].isspace() and cmd[i] not in "|&;<>":
            if cmd.startswith("$'", i):
                j = i + 2
                while j < n and cmd[j] != "'":
                    j += 2 if cmd[j] == "\\" else 1
                if j >= n:
                    raise ValueError("unterminated $'...'")
                word += cmd[i + 2:j].encode("latin-1", "backslashreplace").decode("unicode_escape")
                i, quoted = j + 1, True
            elif cmd[i] in "'\"":
                q = cmd[i]
                j = cmd.find(q, i + 1)
                if j < 0:
                    raise ValueError("unterminated quote")
                word += cmd[i + 1:j]
                i, quoted = j + 1, True
            elif cmd[i] == "\\" and i + 1 < n:
                word += cmd[i + 1]
                i += 2
            else:
                word += cmd[i]
                i += 1
        if word or quoted:
            toks.append(("w", word))
    return toks


def _path_problem(word):
    """Reason a word is an unsafe path, or None. $PWD is the sandbox directory."""
    w = word.replace("$PWD", ".")
    if w.startswith("~"):
        return f"path '{word}' leaves the sandbox directory"
    if w.startswith("/"):
        top = "/" + w.split("/")[1]
        if w in SAFE_DEV or not os.path.exists(top):
            return None  # e.g. /nonexistent/x: only reaches error handling
        return f"path '{word}' leaves the sandbox directory"
    if "/" in w and os.path.normpath(w).split("/")[0] == "..":
        return f"path '{word}' leaves the sandbox directory"
    if w == "..":
        return "path '..' leaves the sandbox directory"
    return None


def check_bin_args(prog, args):
    """Return None if the arguments use kept features only, else the reason."""
    f = facts(prog)
    i = 0
    operands_only = False
    while i < len(args):
        a = args[i]
        i += 1
        if operands_only or a == "-" or not a.startswith(("-", "+")):
            continue
        if a.startswith("+"):
            if prog in ("uniq", "sort") and re.match(r"\+\d", a):
                return f"'{a}' is the obsolete +N syntax, a removed feature"
            continue
        if a == "--":
            operands_only = True
            continue
        if a.startswith("--"):
            name = a[2:].split("=", 1)[0]
            exact = name in f["longs"]
            matches = [name] if exact else [n for n in f["longs"] if n.startswith(name)]
            if len(matches) != 1:
                continue  # unknown or ambiguous: getopt reports an error (kept)
            full = matches[0]
            if full in f["removed_long"]:
                return f"'{a}' is --{full}, a removed feature"
            if f["longs"][full][0] == 1 and "=" not in a:
                i += 1  # required argument is the next word
            continue
        # cluster of short options
        for k, c in enumerate(a[1:]):
            if c in f["removed_short"]:
                return f"'-{c}' in '{a}' is a removed feature"
            if c in f["takes_arg"]:
                if k == len(a) - 2:
                    i += 1  # value is the next word
                break
    return None


def check_command(prog, cmd):
    """Return {"ok": bool, "reason": str}. Deterministic; does not run anything."""
    facts(prog)
    cmd = cmd.strip()
    for pre in ("@mem ", "@file "):
        if cmd.startswith(pre):
            cmd = cmd[len(pre):]
    if "$BIN" not in cmd:
        return {"ok": False, "reason": "the command never runs the program ($BIN)"}
    for bad, why in (("$(", "command substitution"), ("`", "command substitution"), ("<(", "process substitution"),
                     (">(", "process substitution"), ("<<", "here-documents"), ("${", "variable expansion")):
        if bad in cmd:
            return {"ok": False, "reason": f"{why} is not allowed"}
    if re.search(r"\$(?!BIN\b|PWD\b|')", cmd):
        return {"ok": False, "reason": "only the variables $BIN and $PWD may be used"}
    try:
        toks = tokenize(cmd)
    except ValueError as e:
        return {"ok": False, "reason": f"cannot parse: {e}"}
    # split into simple commands
    simple, cur = [], []
    for kind, v in toks:
        if kind == "op" and v in ("|", "||", "&&", ";"):
            simple.append(cur)
            cur = []
        elif kind == "op" and v == "&":
            return {"ok": False, "reason": "background jobs are not allowed"}
        else:
            cur.append((kind, v))
    simple.append(cur)
    for sc in simple:
        words, k = [], 0
        while k < len(sc):
            kind, v = sc[k]
            if kind == "op":
                if FD_DUP.match(v):
                    k += 1
                    continue
                if k + 1 >= len(sc) or sc[k + 1][0] != "w":
                    return {"ok": False, "reason": f"redirection '{v}' has no target"}
                why = _path_problem(sc[k + 1][1])
                if why:
                    return {"ok": False, "reason": why}
                k += 2
                continue
            words.append(v)
            k += 1
        while words and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", words[0]):
            if words[0].split("=", 1)[0] not in LOCALE_VARS:
                return {"ok": False, "reason": "only locale variables (LC_ALL, LANG, ...) may be set"}
            words.pop(0)
        if not words:
            continue
        word = words[0]
        if word == "shuf":
            if not any(w.startswith("--random-source=") for w in words):
                return {"ok": False, "reason": "shuf needs --random-source=FILE so runs repeat exactly"}
        elif word not in ALLOWED:
            return {"ok": False, "reason": f"'{word}' is not an allowed command ({', '.join(sorted(ALLOWED | {'shuf'}))})"}
        for w in words[1:]:
            why = _path_problem(w)
            if why:
                return {"ok": False, "reason": why}
        if word == "$BIN":
            why = check_bin_args(prog, words[1:])
            if why:
                return {"ok": False, "reason": why}
    return {"ok": True, "reason": "uses kept features only"}


# ---- running ------------------------------------------------------------------------

_bins = {}
_sandbox = None


def bins(prog):
    """gcov builds used only by the agent (separate from build/<prog>/ used by collect.py)."""
    if prog not in _bins:
        out = os.path.join(BUILD, prog)
        b = {v: os.path.join(out, v, prog) for v in cov.VARIANTS}
        if not all(os.path.exists(x) for x in b.values()):
            b = cov.build(prog, out_root=out)
        _bins[prog] = b
    return _bins[prog]


def _exec(prog, line, b):
    variant = "normal"
    if line.startswith("@mem "):
        variant, line = "mem", line[5:]
    elif line.startswith("@file "):
        variant, line = "file", line[6:]
    fx = os.path.join(ROOT, "programs", prog, "fixtures")
    os.makedirs(WORKDIR, exist_ok=True)
    tmp = tempfile.mkdtemp(dir=WORKDIR)
    try:
        if os.path.isdir(fx):
            shutil.copytree(fx, tmp, dirs_exist_ok=True)
        # fixed environment; TMPDIR=/tmp as when the ground truth was collected
        env = {"PATH": "/usr/bin:/bin", "HOME": tmp, "TMPDIR": "/tmp", "BIN": b[variant], "LC_ALL": "C",
               "RW1": tmp, "RW2": os.path.dirname(b[variant]), "CMD": line}
        try:
            r = subprocess.run(["unshare", "-rnm", "bash", "-c", SANDBOX_SH], cwd=tmp, env=env,
                               timeout=TIMEOUT_S, capture_output=True)
            # no machine-specific paths in what is recorded or shown to the model
            clean = lambda x: x.decode(errors="replace").replace(b[variant], prog).replace(tmp, "$PWD")
            res = (r.returncode, clean(r.stdout), clean(r.stderr))
        except subprocess.TimeoutExpired:
            res = (124, "", "timeout")
    finally:
        subprocess.run(["chmod", "-R", "u+rwx", tmp], stderr=subprocess.DEVNULL)
        shutil.rmtree(tmp, ignore_errors=True)
    return res


def run_command(prog, cmd):
    """Check, then run one command on the coverage build. Returns a dict:
    allowed, reason, exit_code, stdout, stderr (truncated), units_reached (ids)."""
    chk = check_command(prog, cmd)
    out = {"command": cmd, "allowed": chk["ok"], "reason": chk["reason"]}
    if not chk["ok"]:
        return out
    global _sandbox
    if _sandbox is None:
        _sandbox = sandbox_ok()
    if not _sandbox:
        raise SystemExit("the command sandbox needs Linux user namespaces (unshare -rnm); not available here")
    f = facts(prog)
    b = bins(prog)
    cov.reset_counters(b)
    code, so, se = _exec(prog, cmd.strip(), b)
    lines, _ = cov.read_counts(b, prog)
    hit = {n for n, c in lines.items() if c > 0}
    reached = [u["id"] for u in f["units"] if hit & set(u["lines"])]
    out.update(exit_code=code, stdout=so[:OUT_CHARS], stderr=se[:OUT_CHARS],
               units_reached=reached, lines_hit=sorted(hit))
    return out


def unit(prog, uid):
    for u in facts(prog)["units"]:
        if u["id"] == uid:
            return u
    raise KeyError(f"no unit {uid!r} in {prog}")
