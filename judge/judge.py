"""Step 4: ask an LLM, for each unit, whether the code is needed by the kept features.

For every unit the model sees: the plain-English feature spec, and the enclosing
function's source with the unit's lines marked ">>" and lines the benchmark tests
ran marked "ran". It answers keep / remove / uncertain with a confidence and a short
reason. Each unit is asked N times (default 5) to measure consistency.

Backends (pick with --backend):
  gemini     needs GEMINI_KEYS_FILE (one key per line, optional "name key") or GEMINI_API_KEY
             (default model gemini-3.5-flash-lite; thinking level from GEMINI_THINKING)
  mock       no key; deterministic keyword rule, only for testing the pipeline

Several Gemini keys are used in rotation. A key that hits a per-minute limit cools down
for the delay Google asks for; a key that hits a per-day limit is retired for the rest of
the run. When every key is out of daily quota the run saves and stops; rerun to resume.

Output (results/judge/<model>/):
  <prog>.json         {unit_id: {"samples": [{decision, confidence, reason}, ...]}}
  raw/<prog>.jsonl    one line per answer: time, unit, model + version, settings, key
                      fingerprint, latency, attempts, token usage, finish reason,
                      prompt hash, full prompt, full reply, parsed answer
  calls.jsonl         one line per API attempt, failed ones included (status, quota hit)
  runs.jsonl          one line per run: start/end, git commit, command line, settings,
                      prompt-template hash, Python/OS, key fingerprints, call counts
Keys are never written to any file; only sha256(key)[:10] fingerprints are.
Runs resume: units that already have N samples are skipped.

Example (./run_gemini.sh wraps these):
  python3 judge/judge.py --backend gemini --progs mkdir --units labeled --dry-run
  python3 judge/judge.py --backend mock --units labeled
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import platform
import re
import subprocess
import threading
import uuid
import time
import urllib.error
import urllib.request
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "harness"))
from labels import reference_graph, strip_comments_strings  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROMPT_FILE = os.path.join(ROOT, "judge", "prompt.txt")
MAX_CONTEXT_LINES = 220
DEFAULT_MODELS = {"gemini": "gemini-3.5-flash-lite", "mock": "mock"}
_lock = threading.Lock()


# ---- prompt -------------------------------------------------------------------------

def function_context(unit, cov, src):
    """Source of the enclosing function, unit lines marked '>>', bench-run lines 'ran'."""
    f = cov["functions"].get(unit["function"]) or {"start": unit["start"], "end": unit["end"]}
    start, end = f["start"], f["end"]
    if end - start + 1 > MAX_CONTEXT_LINES:  # window around the unit for very long functions
        half = MAX_CONTEXT_LINES // 2
        mid = (unit["start"] + unit["end"]) // 2
        start, end = max(start, mid - half), min(end, mid + half)
    ran, mine = set(cov["sets"]["bench"]), set(unit["lines"])
    out = []
    for n in range(start, end + 1):
        tag = ">>  " if n in mine else ("ran " if n in ran else "    ")
        out.append(f"{tag}{n:6d}  {src[n - 1]}")
    return "\n".join(out)


def callers_of(cov, src):
    refs, _ = reference_graph(strip_comments_strings("\n".join(src)).split("\n"), cov["functions"])
    callers = {}
    for f, called in refs.items():
        for c in called:
            callers.setdefault(c, set()).add(f)
    return callers


C_KEYWORDS = set("""auto break case char const continue default do double else enum extern float for goto if
inline int long register restrict return short signed sizeof static struct switch typedef union unsigned void
volatile while _Bool bool NULL main""".split())
TOKEN = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|/\*.*?\*/|//[^\n]*|[A-Za-z_][A-Za-z0-9_]*', re.S)


class Blinder:
    """Name-blind ablation: rename the program's own functions, and every identifier that
    contains a removed feature's name, to neutral names (f_1, v_1, ...); drop comments.
    String literals, the feature spec, line numbers and markers are left unchanged."""

    def __init__(self, prog, cov, src):
        from name_traps import removed_words
        _, words = removed_words(prog)
        word_re = re.compile("|".join(map(re.escape, words)), re.I) if words else None
        funcs = set(cov["functions"]) - {"main"}
        self.map = {}
        nf = nv = 0
        def sub(m):
            nonlocal nf, nv
            t = m.group()
            if t.startswith(("/*", "//")):
                return "\n" * t.count("\n")          # drop comments, keep line numbers
            if t[0] in "\"'" or t in C_KEYWORDS:
                return t
            if t in self.map:
                return self.map[t]
            if t in funcs:
                nf += 1
                self.map[t] = f"f_{nf}"
            elif word_re and word_re.search(t):
                nv += 1
                self.map[t] = f"v_{nv}"
            else:
                return t
            return self.map[t]
        self.src = TOKEN.sub(sub, "\n".join(src)).split("\n")
        assert len(self.src) == len(src), "line count changed"

    def name(self, ident):
        return self.map.get(ident, ident)


def build_prompt(prog, spec, unit, cov, src, callers, blind=None):
    template = open(PROMPT_FILE).read()
    nm = blind.name if blind else (lambda x: x)
    who = sorted(nm(c) for c in callers.get(unit["function"], ()))
    return template.format(
        callers=", ".join(who[:30]) + (" ..." if len(who) > 30 else "") if who else "(none found; may be called through a pointer or be main)",
        program=prog, version=spec["version"], description=spec["description"],
        kind="the whole function" if unit["kind"] == "function" else "a block of lines inside the function",
        function=nm(unit["function"]), start=unit["start"], end=unit["end"], nlines=len(unit["lines"]),
        code=function_context(unit, cov, blind.src if blind else src))


def parse_reply(text):
    m = re.search(r"\{.*\}", text, flags=re.S)
    try:
        d = json.loads(m.group()) if m else {}
    except json.JSONDecodeError:
        d = {}
    dec = str(d.get("decision", "")).strip().lower()
    if dec not in ("keep", "remove", "uncertain"):
        dec = "invalid"
    try:
        conf = float(d.get("confidence", 0))
    except (TypeError, ValueError):
        conf = 0.0
    return {"decision": dec, "confidence": conf, "reason": str(d.get("reason", ""))[:400]}


# ---- keys -------------------------------------------------------------------------

def fingerprint(key):
    return hashlib.sha256(key.encode()).hexdigest()[:10]


class AllKeysExhausted(Exception):
    pass


class KeyPool:
    """Round-robin over API keys with per-key cooldowns and daily retirement."""

    def __init__(self, keys):
        self.keys = keys  # list of (label, key)
        self.cool_until = [0.0] * len(keys)
        self.retired = [False] * len(keys)
        self.next = 0
        self.lock = threading.Lock()

    @classmethod
    def from_env(cls, backend):
        keys = []
        path = os.environ.get("GEMINI_KEYS_FILE") if backend == "gemini" else None
        if path:
            for i, line in enumerate(open(os.path.expanduser(path))):
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                parts = line.split()
                keys.append((parts[0] if len(parts) > 1 else f"key{i + 1}", parts[-1]))
        env = {"gemini": "GEMINI_API_KEY"}.get(backend)
        if not keys and env and os.environ.get(env):
            keys.append(("key1", os.environ[env].strip()))
        if not keys and backend != "mock":
            raise SystemExit(f"no API key: set GEMINI_KEYS_FILE or {env}")
        return cls(keys or [("none", "")])

    def acquire(self):
        """Return (index, label, key) of a usable key, sleeping through cooldowns."""
        while True:
            with self.lock:
                live = [i for i in range(len(self.keys)) if not self.retired[i]]
                if not live:
                    raise AllKeysExhausted()
                now = time.time()
                for _ in range(len(self.keys)):
                    i = self.next % len(self.keys)
                    self.next += 1
                    if not self.retired[i] and self.cool_until[i] <= now:
                        return i, self.keys[i][0], self.keys[i][1]
                wait = max(0.5, min(self.cool_until[i] for i in live) - now)
            time.sleep(min(wait, 30))

    def cool(self, i, seconds):
        with self.lock:
            self.cool_until[i] = max(self.cool_until[i], time.time() + seconds)

    def retire(self, i):
        with self.lock:
            self.retired[i] = True

    def summary(self):
        return [{"label": l, "fingerprint": fingerprint(k), "retired_daily_quota": r}
                for (l, k), r in zip(self.keys, self.retired)]


# ---- backends -----------------------------------------------------------------------

def post_json(url, headers, body, timeout=120):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def call_gemini(prompt, model, temperature, key):
    gen = {"temperature": temperature, "maxOutputTokens": 4096}
    if os.environ.get("GEMINI_THINKING"):  # e.g. "low"; empty = model default
        gen["thinkingConfig"] = {"thinkingLevel": os.environ["GEMINI_THINKING"]}
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
    d = post_json(url, {"content-type": "application/json"},
                  {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": gen})
    # newer Gemini models spend output tokens on hidden "thinking"; a reply cut off
    # before any text is returned as "" and recorded as an invalid sample
    cands = d.get("candidates") or [{}]
    parts = (cands[0].get("content") or {}).get("parts") or []
    text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
    u = d.get("usageMetadata", {})
    return text, {"model_version": d.get("modelVersion"), "finish_reason": cands[0].get("finishReason"),
                  "response_id": d.get("responseId"),
                  "usage": {"input": u.get("promptTokenCount"), "output": u.get("candidatesTokenCount"),
                            "thinking": u.get("thoughtsTokenCount")}}


def call_mock(prompt, model, temperature, key):
    """Keyword rule for pipeline testing only. Never report these as LLM results."""
    marked = "\n".join(l for l in prompt.split("\n") if l.startswith(">>"))
    dec = "keep" if re.search(r"\b(error|xalloc_die|errno|quote|mode|make_path)\b", marked) else "remove"
    return json.dumps({"decision": dec, "confidence": 0.5, "reason": "mock keyword rule"}), {"model_version": "mock"}


BACKENDS = {"gemini": call_gemini, "mock": call_mock}


def quota_info(body):
    """From a 429 body: (is_daily, retry_seconds, quota ids)."""
    try:
        err = json.loads(body).get("error", {})
    except (json.JSONDecodeError, AttributeError):
        return False, None, []
    ids, retry = [], None
    for d in err.get("details", []):
        for v in d.get("violations", []):
            ids.append(str(v.get("quotaId") or v.get("quotaMetric")))
        if d.get("retryDelay"):
            try:
                retry = float(str(d["retryDelay"]).rstrip("s"))
            except ValueError:
                pass
    return any("PerDay" in q for q in ids), retry, ids


class CallLog:
    def __init__(self, path):
        self.path, self.lock = path, threading.Lock()
        self.counts = {"ok": 0, "failed_attempts": 0, "gave_up": 0}

    def write(self, rec):
        with self.lock:
            with open(self.path, "a") as f:
                f.write(json.dumps(rec) + "\n")


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def ask(backend, prompt, model, temperature, pool, log, ctx, retries=12):
    """One answer, rotating keys. Returns (text, meta). Logs every attempt."""
    for attempt in range(1, retries + 1):
        i, label, key = pool.acquire()
        fp = fingerprint(key) if key else None
        t0 = time.time()
        rec = {"ts": now_iso(), **ctx, "attempt": attempt, "key": label, "key_fp": fp}
        try:
            text, meta = BACKENDS[backend](prompt, model, temperature, key)
            meta.update(latency_s=round(time.time() - t0, 2), attempts=attempt, key=label, key_fp=fp)
            log.write({**rec, "status": 200, "latency_s": meta["latency_s"]})
            return text, meta
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace") if hasattr(e, "read") else ""
            daily, retry, ids = quota_info(body) if e.code == 429 else (False, None, [])
            log.write({**rec, "status": e.code, "latency_s": round(time.time() - t0, 2),
                       "quota": ids, "error": body[:300]})
            log.counts["failed_attempts"] += 1
            if e.code in (400, 401, 403, 404):
                raise SystemExit(f"API error {e.code} on key {label} ({fp}): {body[:300]}")
            if e.code == 429 and daily:
                pool.retire(i)
                print(f"  key {label} ({fp}) is out of daily quota: {', '.join(ids)}", file=sys.stderr, flush=True)
            else:
                pool.cool(i, retry if retry else min(90, 2 ** attempt))
        except (urllib.error.URLError, TimeoutError, OSError, KeyError, IndexError, ValueError) as e:
            log.write({**rec, "status": None, "latency_s": round(time.time() - t0, 2), "error": repr(e)[:300]})
            log.counts["failed_attempts"] += 1
            pool.cool(i, min(60, 2 ** attempt))
    raise RuntimeError("too many retries")


def git_commit():
    try:
        return subprocess.run(["git", "-C", ROOT, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip() or None
    except OSError:
        return None


# ---- driver -------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backend", choices=BACKENDS, required=True)
    ap.add_argument("--model")
    ap.add_argument("--progs", nargs="+", default=["mkdir", "uniq", "sort"])
    ap.add_argument("--units", choices=["labeled", "all"], default="all")
    ap.add_argument("--samples", type=int, default=5)
    ap.add_argument("--temperature", type=float, default=1.0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, help="judge at most this many units per program")
    ap.add_argument("--dry-run", action="store_true", help="print one prompt and a size estimate, call nothing")
    ap.add_argument("--blind", action="store_true",
                    help="name-blind ablation: neutral identifier names; results go to results/judge/<model>-blind/")
    a = ap.parse_args()
    model = a.model or DEFAULT_MODELS[a.backend]
    out_dir = os.path.join(ROOT, "results", "judge", model + ("-blind" if a.blind else ""))
    os.makedirs(os.path.join(out_dir, "raw"), exist_ok=True)
    pool = None if a.dry_run else KeyPool.from_env(a.backend)
    log = CallLog(os.path.join(out_dir, "calls.jsonl"))
    run = {"run_id": uuid.uuid4().hex[:12], "start": now_iso(), "git_commit": git_commit(),
           "argv": sys.argv, "backend": a.backend, "model": model, "temperature": a.temperature,
           "thinking": os.environ.get("GEMINI_THINKING") if a.backend == "gemini" else None,
           "samples": a.samples, "units": a.units, "progs": a.progs, "blind": a.blind,
           "prompt_template_sha1": hashlib.sha1(open(PROMPT_FILE, "rb").read()).hexdigest(),
           "python": platform.python_version(), "os": platform.platform(),
           "keys": pool.summary() if pool else []}
    stopped = None

    for prog in a.progs:
        cov = json.load(open(os.path.join(ROOT, "results", "coverage", prog + ".json")))
        units = json.load(open(os.path.join(ROOT, "results", "units", prog + ".json")))
        labels = json.load(open(os.path.join(ROOT, "results", "labels", prog + ".json")))
        spec = json.load(open(os.path.join(ROOT, "programs", prog, "spec.json")))
        src = open(os.path.join(ROOT, "programs", prog, "src", prog + ".c")).read().split("\n")
        callers = callers_of(cov, src)
        blind = Blinder(prog, cov, src) if a.blind else None
        if a.units == "labeled":
            units = [u for u in units if labels[u["id"]]["label"] != "unknown"]
        if a.limit:
            units = units[: a.limit]

        if a.dry_run:
            prompts = [build_prompt(prog, spec, u, cov, src, callers, blind) for u in units]
            chars = sum(map(len, prompts))
            print(prompts[0])
            print(f"\n[{prog}] units={len(units)} calls={len(units) * a.samples} "
                  f"~input tokens={chars * a.samples // 4:,} (chars/4 estimate)")
            continue

        out_path = os.path.join(out_dir, prog + ".json")
        results = json.load(open(out_path)) if os.path.exists(out_path) else {}
        raw_path = os.path.join(out_dir, "raw", prog + ".jsonl")
        jobs = []
        for u in units:
            have = len(results.get(u["id"], {}).get("samples", []))
            prompt = build_prompt(prog, spec, u, cov, src, callers, blind)
            jobs += [(u["id"], prompt)] * max(0, a.samples - have)

        stop = threading.Event()

        def work(job):
            uid, prompt = job
            if stop.is_set():
                return None
            psha = hashlib.sha1(prompt.encode()).hexdigest()
            try:
                text, meta = ask(a.backend, prompt, model, a.temperature, pool, log,
                                 {"run_id": run["run_id"], "prog": prog, "unit": uid, "prompt_sha1": psha})
            except AllKeysExhausted:
                stop.set()
                return None
            except RuntimeError:
                log.counts["gave_up"] += 1
                return None  # gave up on this call; a rerun resumes it
            sample = parse_reply(text)
            with _lock:
                samples = results.setdefault(uid, {"samples": []})["samples"]
                samples.append(sample)
                log.counts["ok"] += 1
                with open(raw_path, "a") as f:
                    f.write(json.dumps({"ts": now_iso(), "run_id": run["run_id"], "unit": uid,
                                        "sample_index": len(samples) - 1, "model": model,
                                        "temperature": a.temperature, "thinking": run["thinking"], **meta,
                                        "prompt_sha1": psha, "prompt": prompt, "reply": text,
                                        "parsed": sample}) + "\n")
                # save after every answer (write-then-rename), so a crash or Ctrl+C loses nothing
                tmp = out_path + ".tmp"
                json.dump(results, open(tmp, "w"), indent=0)
                os.replace(tmp, out_path)
            return uid

        done = 0
        with cf.ThreadPoolExecutor(a.workers) as ex:
            for _ in ex.map(work, jobs):
                done += 1
                if done % 25 == 0 or done == len(jobs):
                    with _lock:
                        json.dump(results, open(out_path, "w"), indent=0)
                    print(f"[{prog}] {done}/{len(jobs)} jobs ({log.counts['ok']} answers so far this run)")
        json.dump(results, open(out_path, "w"), indent=0)
        if stop.is_set():
            stopped = "all keys out of daily quota"
            print(f"[{prog}] STOPPED: every key is out of daily quota. Saved; rerun later to resume.")
            break
        print(f"[{prog}] done: {len(results)} units judged -> {out_path}")

    if not a.dry_run:
        run.update(end=now_iso(), stopped=stopped, counts=log.counts, keys=pool.summary())
        with open(os.path.join(out_dir, "runs.jsonl"), "a") as f:
            f.write(json.dumps(run) + "\n")
        print(f"run {run['run_id']}: {log.counts}")
        if stopped:
            sys.exit(3)


if __name__ == "__main__":
    main()
