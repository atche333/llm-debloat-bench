"""Prove-it-or-keep-it: an evidence-seeking agent on top of the LLM judge.

The judge (judge/judge.py) says keep or remove from reading code. This agent is asked
the opposite question for every unit the judge would delete: "write commands that use
only kept features and execute this code". The commands are really run on the gcov
build (agent/tools.py). A unit with a witness (an allowed command that executes one of
its lines) is kept, whatever the judge said. Without a witness, the judge's decision
stands. The agent can therefore only rescue code, never delete more.

The LLM part (propose) needs network access to the Gemini API; the checking part
(verify) needs Linux + gcc + gcov. They are separate steps so each can run where it
works, and so verify can be re-run from the saved replies with no API key:

  propose --round 1   ask the LLM for up to 3 commands per target unit
  verify  --round 1   run them, record witnesses
  propose --round 2   for units still without a witness: show the LLM what its commands
                      did (rejected and why / exit code, stderr, lines of the function
                      they reached) and ask again; if it gave no commands, a fixed
                      message (NO_COMMANDS) says untested guesses cost nothing
                      (added after round 1, where the model declined on 150 of 177 units)
  verify  --round 2

A command written for one unit protects every unit it executes: being executed by a
kept-feature command is the evidence, whatever the command was aimed at.

Target units: labeled units that "doc + LLM [<judge model>] (>=3/5 remove)" removes.
Settings: temperature 0, one reply per unit per round, fixed prompt agent/prompt_prove.txt.

Output in results/agent/<model>/:
  round<N>.json        {unit: {"commands": [...], "reason": str}}
  verify<N>.json       {unit: {"witness": cmd or null, "tries": [run_command results]}}
                       a unit is kept if ANY allowed command executes it (units_reached),
                       whichever unit that command was written for
  raw/round<N>.jsonl   every reply with full prompt, model version, tokens, key fingerprint
  calls.jsonl, runs.jsonl   as in judge/ (every API attempt; one line per run)

Usage:
  python3 agent/prove.py propose --round 1 --backend gemini --model gemini-3.5-flash-lite
  python3 agent/prove.py verify  --round 1 --model gemini-3.5-flash-lite
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import platform
import re
import sys
import threading
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "judge"))
sys.path.insert(0, os.path.join(ROOT, "harness"))
import judge  # noqa: E402
import score  # noqa: E402

PROMPT_FILE = os.path.join(HERE, "prompt_prove.txt")
PROGS = ["mkdir", "uniq", "sort"]
JUDGE_MODEL = "gemini-3.5-flash-lite"
_lock = threading.Lock()


def out_dir(model):
    return os.path.join(ROOT, "results", "agent", model)


def load(prog):
    j = lambda *p: json.load(open(os.path.join(ROOT, *p)))
    return {"cov": j("results", "coverage", prog + ".json"), "units": j("results", "units", prog + ".json"),
            "labels": j("results", "labels", prog + ".json"), "spec": j("programs", prog, "spec.json"),
            "src": open(os.path.join(ROOT, "programs", prog, "src", prog + ".c")).read().split("\n"), "prog": prog}


def targets(ctx, judge_model=JUDGE_MODEL):
    removed = score.llm_method(judge_model, True, 3)(ctx)
    if removed is None:
        raise SystemExit(f"no judge results for {judge_model}")
    return [u for u in ctx["units"] if u["id"] in removed and ctx["labels"][u["id"]]["label"] != "unknown"]


def fixture_list(prog):
    d = os.path.join(ROOT, "programs", prog, "fixtures")
    files = []
    for base, _, fs in os.walk(d):
        files += sorted(os.path.relpath(os.path.join(base, f), d) for f in fs)
    if not files:
        return "(none: the directory is empty)"
    if len(files) > 6:
        return ", ".join(files[:3]) + f", ... ({len(files)} files in total, e.g. under afl/)"
    return ", ".join(files)


def ranges(nums):
    nums, out = sorted(nums), []
    for n in nums:
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return ", ".join(f"{a}" if a == b else f"{a}-{b}" for a, b in out) or "none"


NO_COMMANDS = """
In an earlier round you returned no commands for this code. Commands are only tested, never
trusted: a command that does not reach the code costs nothing, while deleting code a kept
feature needs breaks the program. Before giving up, consider whether a kept feature could reach
this code indirectly: large or unusual inputs, many input files, empty input, invalid options or
arguments, missing or unreadable files, write errors (> /dev/full), and the @mem / @file builds.
Return up to 3 commands that might reach it. Return an empty list only if you are sure.
"""


def feedback(prog, unit, fn, tries, later_round=False):
    """Round-2 text: what each earlier command did (fixed text if there were none)."""
    if not tries:
        return NO_COMMANDS if later_round else ""
    lines = ["\nYour earlier commands did NOT execute any \">>\" line. What happened:"]
    for t in tries:
        if not t["allowed"]:
            lines.append(f"- {t['command']}\n    REJECTED (not run): {t['reason']}")
            continue
        inside = [n for n in t.get("lines_hit", []) if fn["start"] <= n <= fn["end"]]
        err = t.get("stderr", "").strip().replace("\n", " | ")[:160]
        lines.append(f"- {t['command']}\n    ran: exit code {t['exit_code']}"
                     + (f", stderr: {err}" if err else "")
                     + f"; lines of `{unit['function']}` it executed: {ranges(inside)}")
    lines.append("Try different commands, or return an empty list if no kept feature can reach this code.")
    return "\n".join(lines) + "\n"


def build_prompt(ctx, unit, callers, tries=None):
    f = ctx["cov"]["functions"].get(unit["function"]) or {"start": unit["start"], "end": unit["end"]}
    who = sorted(callers.get(unit["function"], ()))
    return open(PROMPT_FILE).read().format(
        program=ctx["prog"], version=ctx["spec"]["version"], description=ctx["spec"]["description"],
        nlines=len(unit["lines"]), start=unit["start"], end=unit["end"],
        kind="the whole function" if unit["kind"] == "function" else "a block of lines inside the function",
        function=unit["function"],
        callers=", ".join(who[:30]) + (" ..." if len(who) > 30 else "") if who else "(none found; may be called through a pointer or be main)",
        fixtures=fixture_list(ctx["prog"]), feedback=feedback(ctx["prog"], unit, f, tries or [], tries is not None),
        code=judge.function_context(unit, ctx["cov"], ctx["src"]))


def parse_reply(text):
    m = re.search(r"\{.*\}", text or "", flags=re.S)
    try:
        d = json.loads(m.group()) if m else {}
    except json.JSONDecodeError:
        d = {}
    cmds = d.get("commands") if isinstance(d.get("commands"), list) else []
    cmds = [str(c).strip() for c in cmds if str(c).strip()][:3]
    return {"commands": cmds, "reason": str(d.get("reason", ""))[:400], "valid_json": bool(d)}


def call_mock(prompt, model, temperature, key):
    """Pipeline test only: proposes the plainest command. Never report as LLM results."""
    return json.dumps({"commands": ["printf 'b\\na\\n' > t; $BIN t"], "reason": "mock"}), {"model_version": "mock"}


judge.BACKENDS["mock"] = call_mock


# ---- propose (LLM) -------------------------------------------------------------------

def propose(a):
    d = out_dir(a.model)
    os.makedirs(os.path.join(d, "raw"), exist_ok=True)
    pool = judge.KeyPool.from_env(a.backend)
    log = judge.CallLog(os.path.join(d, "calls.jsonl"))
    run = {"run_id": uuid.uuid4().hex[:12], "start": judge.now_iso(), "git_commit": judge.git_commit(),
           "argv": sys.argv, "step": "propose", "round": a.round, "backend": a.backend, "model": a.model,
           "temperature": a.temperature, "judge_model": JUDGE_MODEL,
           "prompt_template_sha1": hashlib.sha1(open(PROMPT_FILE, "rb").read()).hexdigest(),
           "code_sha1": {f: hashlib.sha1(open(os.path.join(ROOT, f), "rb").read()).hexdigest()
                         for f in ("agent/prove.py", "judge/judge.py", "harness/score.py")},
           "python": platform.python_version(), "os": platform.platform(), "keys": pool.summary()}
    out_path = os.path.join(d, f"round{a.round}.json")
    results = json.load(open(out_path)) if os.path.exists(out_path) else {}
    prev = {}
    if a.round > 1:
        for r in range(1, a.round):
            vp = os.path.join(d, f"verify{r}.json")
            if not os.path.exists(vp):
                raise SystemExit(f"round {a.round} needs {vp}: run verify --round {r} first")
            for uid, v in json.load(open(vp)).items():
                prev.setdefault(uid, {"witness": None, "tries": []})
                prev[uid]["witness"] = prev[uid]["witness"] or v["witness"]
                prev[uid]["tries"] += v["tries"]
    jobs = []
    for prog in PROGS:
        ctx = load(prog)
        callers = judge.callers_of(ctx["cov"], ctx["src"])
        for u in targets(ctx):
            key = f"{prog}/{u['id']}"
            if key in results:
                continue
            if a.round > 1 and (key not in prev or prev[key]["witness"]):
                continue  # already proved in an earlier round
            jobs.append((prog, u["id"], build_prompt(ctx, u, callers, prev[key]["tries"] if a.round > 1 else None)))
    if a.limit:
        jobs = jobs[: a.limit]
    print(f"round {a.round}: {len(jobs)} units to ask ({len(results)} already done)")
    raw_path = os.path.join(d, "raw", f"round{a.round}.jsonl")
    stop = threading.Event()

    def work(job):
        prog, uid, prompt = job
        if stop.is_set():
            return
        psha = hashlib.sha1(prompt.encode()).hexdigest()
        try:
            text, meta = judge.ask(a.backend, prompt, a.model, a.temperature, pool, log,
                                   {"run_id": run["run_id"], "prog": prog, "unit": uid, "prompt_sha1": psha})
        except judge.AllKeysExhausted:
            stop.set()
            return
        except RuntimeError:
            log.counts["gave_up"] += 1
            return
        parsed = parse_reply(text)
        with _lock:
            results[f"{prog}/{uid}"] = parsed
            log.counts["ok"] += 1
            with open(raw_path, "a") as f:
                f.write(json.dumps({"ts": judge.now_iso(), "run_id": run["run_id"], "round": a.round,
                                    "prog": prog, "unit": uid, "model": a.model, "temperature": a.temperature,
                                    **meta, "prompt_sha1": psha, "prompt": prompt, "reply": text,
                                    "parsed": parsed}) + "\n")
            tmp = out_path + ".tmp"
            json.dump(results, open(tmp, "w"), indent=0)
            os.replace(tmp, out_path)
            if log.counts["ok"] % 10 == 0:
                print(f"  {log.counts['ok']}/{len(jobs)} answers", flush=True)

    with cf.ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(work, jobs))
    run.update(end=judge.now_iso(), counts=log.counts, keys=pool.summary(),
               stopped="all keys out of daily quota" if stop.is_set() else None)
    with open(os.path.join(d, "runs.jsonl"), "a") as f:
        f.write(json.dumps(run) + "\n")
    print(f"run {run['run_id']}: {log.counts} -> {out_path}")
    if stop.is_set():
        print("STOPPED: every key is out of daily quota. Saved; rerun later to resume.")
        sys.exit(3)


# ---- verify (deterministic) ------------------------------------------------------------

def verify(a):
    import tools
    d = out_dir(a.model)
    props = json.load(open(os.path.join(d, f"round{a.round}.json")))
    out = {}
    for key in sorted(props):
        prog, uid = key.split("/", 1)
        tries = []
        witness = None
        for cmd in props[key]["commands"]:
            r = tools.run_command(prog, cmd)
            r["reached_target"] = bool(r.get("units_reached")) and uid in r["units_reached"]
            # every unit an allowed kept-feature command executes is proven needed,
            # not only the unit it was written for (same rule as agent/fuzz.py)
            r["units_reached"] = r.get("units_reached", [])
            if r["reached_target"] and witness is None:
                witness = cmd
            tries.append(r)
        out[key] = {"witness": witness, "tries": tries}
    path = os.path.join(d, f"verify{a.round}.json")
    json.dump(out, open(path, "w"), indent=0, sort_keys=True)
    n = len(out)
    w = sum(1 for v in out.values() if v["witness"])
    allowed = sum(t["allowed"] for v in out.values() for t in v["tries"])
    total = sum(len(v["tries"]) for v in out.values())
    print(f"round {a.round}: {n} units, witness found for {w}; {allowed}/{total} commands allowed -> {path}")


def witnesses(model):
    """{prog/unit: witness command} over every verified round."""
    d, out = out_dir(model), {}
    r = 1
    while os.path.exists(os.path.join(d, f"verify{r}.json")):
        for k, v in json.load(open(os.path.join(d, f"verify{r}.json"))).items():
            if v["witness"] and k not in out:
                out[k] = v["witness"]
        r += 1
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["propose", "verify"])
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--backend", choices=list(judge.BACKENDS), default="gemini")
    ap.add_argument("--model", default=JUDGE_MODEL)
    ap.add_argument("--temperature", type=float, default=0.0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    sys.path.insert(0, HERE)
    propose(a) if a.step == "propose" else verify(a)
