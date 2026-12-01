"""No-LLM baseline for the evidence agent: random commands that use kept features only.

A seeded generator (seed 691) builds commands from each program's kept options, small
generated inputs (duplicates, case, blanks, missing final newline, NUL bytes, UTF-8),
error cases (missing file, directory, /nonexistent/..., /dev/full, bad numbers, invalid
option) and the @mem/@file fault builds. Every command is checked with the same rules
as the agent's (agent/tools.py) and run on the same coverage build. A unit reached by
any command has a witness and is kept.

This answers: does the LLM find witnesses that undirected random testing with the same
budget and the same rules does not?

Usage: python3 agent/fuzz.py [N per program, default 1000]  -> results/agent/fuzz.json
"""
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tools  # noqa: E402

SEED = 691
LINES = ["a", "a", "A", "b", "B", "b", "", " a", "a b", "a  b", "b a", "1", "10", "2", "x\ty", "\\303\\251",
         "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa", "a b c d", "  ", "z"]
KEPT = {
    "mkdir": {"flags": ["-p", "--parents"], "valued": {"-m": ["755", "700", "u+x", "a=rwx", "g-w", "bad", "999", "''", "+t", "u=rw,go="],
                                                       "--mode": ["755", "o-r", "bad"]}},
    "uniq": {"flags": ["-c", "-d", "-u", "-i", "--count", "--repeated", "--unique", "--ignore-case"],
             "valued": {"-f": ["0", "1", "2", "-1", "abc", "99999999999999999999"],
                        "-s": ["0", "1", "3", "-2", "x", "99999999999999999999"],
                        "-w": ["0", "1", "2", "-1", "q", "99999999999999999999"],
                        "--skip-fields": ["1"], "--skip-chars": ["2"], "--check-chars": ["1"]}},
    "sort": {"flags": ["-r", "-s", "-u", "-z", "--reverse", "--stable", "--unique", "--zero-terminated"], "valued": {}},
}
INVALID = ["-Q", "--bogus", "-"]


def gen_file(rng, name):
    n = rng.randint(0, 8)
    lines = [rng.choice(LINES) for _ in range(n)]
    sep = "\\0" if rng.random() < 0.15 else "\\n"
    body = sep.join(lines) + (sep if lines and rng.random() < 0.8 else "")
    return f"printf '{body}' > {name}"


def gen(rng, prog):
    k = KEPT[prog]
    setup, args = [], []
    for _ in range(rng.choice([0, 1, 1, 2, 3])):
        if k["valued"] and rng.random() < 0.5:
            opt = rng.choice(sorted(k["valued"]))
            val = rng.choice(k["valued"][opt])
            args.append(f"{opt}={val}" if opt.startswith("--") and rng.random() < 0.5 else f"{opt} {val}")
        else:
            args.append(rng.choice(k["flags"]))
    if rng.random() < 0.05:
        args.append(rng.choice(INVALID))
    if prog == "mkdir":
        if rng.random() < 0.3:
            setup.append(rng.choice(["mkdir d", "touch f", "mkdir -p d/e", "touch d", "ln -s nowhere s"]))
        ops = [rng.choice(["a", "a/b", "a/b/c", "d", "d/x", "f", "f/x", "s", "/nonexistent/x", "./a/", "a//b",
                           "''", "x" * 300, "d/e/f/g"]) for _ in range(rng.choice([1, 1, 2]))]
        cmd = " ".join(["$BIN"] + args + ops)
    else:
        src = rng.random()
        if src < 0.45:
            setup.append(gen_file(rng, "t"))
            ops = ["t"]
        elif src < 0.6:
            setup.append(gen_file(rng, "t"))
            setup.append(gen_file(rng, "u"))
            ops = ["t", "u"] if prog == "sort" else ["t"]
        elif src < 0.7:
            ops = [rng.choice(["missing", "/nonexistent/x", "."])]
        elif src < 0.8:
            fx = tools.fixtures(prog)
            ops = [repr(rng.choice(fx))] if fx else ["missing"]
        else:
            ops = []
        if prog == "uniq" and ops and rng.random() < 0.25:
            ops.append(rng.choice(["out", "/nonexistent/out", "/dev/full"]))
        cmd = " ".join(["$BIN"] + args + ops)
        if not ops:
            cmd = gen_file(rng, "t").replace(" > t", "") + " | " + cmd
        if rng.random() < 0.1:
            cmd += rng.choice([" > /dev/full", " > o", " 2>&1"])
    pre = rng.choices(["", "@mem ", "@file "], weights=[8, 1, 1])[0]
    return pre + "; ".join(setup + [cmd])


def main(n):
    rng = random.Random(SEED)
    out = {"seed": SEED, "per_program": n, "programs": {}}
    for prog in tools.PROGS:
        first, first_i, curve, rejected = {}, {}, {}, 0
        for i in range(1, n + 1):
            cmd = gen(rng, prog)
            r = tools.run_command(prog, cmd)
            if not r["allowed"]:
                rejected += 1
                continue
            for uid in r["units_reached"]:
                first.setdefault(uid, cmd)
                first_i.setdefault(uid, i)  # how many commands it took to reach this unit
            if i in (10, 30, 100, 300, 1000, 3000) or i == n:
                curve[i] = len(first)
        out["programs"][prog] = {"commands": n, "rejected": rejected, "units_reached": len(first),
                                 "reach_by_budget": curve, "witness": first,
                                 "first_command_index": first_i}
        print(f"{prog}: {n} commands ({rejected} rejected by the rules), {len(first)} units reached; {curve}")
    path = os.path.join(tools.ROOT, "results", "agent", "fuzz.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    json.dump(out, open(path, "w"), indent=0, sort_keys=True)
    print("->", path)


if __name__ == "__main__":
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 1000)
