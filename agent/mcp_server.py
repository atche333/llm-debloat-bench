"""MCP server: the debloating benchmark as tools any MCP client (an LLM agent) can call.

The same functions are used by the scripted experiment (agent/prove.py), so what an
interactive agent sees here is exactly what the evaluated agent saw. Ground-truth labels
and the held-out eval tests are never exposed.

Tools
  list_programs()                          kept / removed features of each program
  list_units(program, judge_removes_only)  candidate units (code the tests never ran)
  show_unit(program, unit_id)              the unit in its function, as the judge saw it
  check_command(program, command)          allowed? (sandbox rules + kept features only)
  run_command(program, command, unit_id)   run on the coverage build; did it reach the unit?
  rebuild_and_test(program, unit_ids)      trap the given whole-function units, rebuild,
                                           run the benchmark's own tests, report changes

Run (stdio):      python3 agent/mcp_server.py
Client config:    {"mcpServers": {"debloat-bench": {"command": "python3",
                   "args": ["<repo>/agent/mcp_server.py"]}}}
Needs Linux with gcc and gcov (the programs are built and measured locally).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tools  # noqa: E402
import prove  # noqa: E402
import judge  # noqa: E402  (path set up by prove)
import rebuild  # noqa: E402  (harness/)

from mcp.server.mcpserver import MCPServer  # noqa: E402

mcp = MCPServer(
    name="debloat-bench",
    instructions=(
        "Benchmark for safe software debloating (GNU mkdir, uniq, sort from ChiselBench). "
        "Each program has KEPT and REMOVED features. A unit is code the benchmark tests never ran. "
        "Before removing a unit, try to prove it is needed: find a command that uses only kept "
        "features and reaches it (run_command with unit_id). Keep any unit you can reach."),
)


def _ctx(program):
    if program not in tools.PROGS:
        raise ValueError(f"unknown program {program!r}; choose from {tools.PROGS}")
    return prove.load(program)


@mcp.tool()
def list_programs() -> dict:
    """Programs in the benchmark with their kept and removed features."""
    out = {}
    for p in tools.PROGS:
        s = tools.facts(p)["spec"]
        out[p] = {"version": s["version"], "keep": s["keep"], "remove": s["remove"],
                  "description": s["description"], "fixture_files": tools.fixtures(p)[:10]}
    return out


@mcp.tool()
def list_units(program: str, judge_removes_only: bool = False) -> list[dict]:
    """Units of never-tested code in a program. With judge_removes_only, only the units
    the LLM judge (doc inputs + gemini-3.5-flash-lite, >=3/5 votes) would delete."""
    ctx = _ctx(program)
    units = ctx["units"]
    if judge_removes_only:
        removed = prove.score.llm_method(prove.JUDGE_MODEL, True, 3)(ctx) or set()  # labels not used
        units = [u for u in units if u["id"] in removed]
    return [{"id": u["id"], "function": u["function"], "kind": u["kind"], "lines": f"{u['start']}-{u['end']}",
             "executable_lines": len(u["lines"])} for u in units]


@mcp.tool()
def show_unit(program: str, unit_id: str) -> str:
    """The unit's function source. '>>' marks the unit's lines, 'ran' marks lines the
    benchmark tests executed. Also lists the functions that reference it."""
    ctx = _ctx(program)
    u = tools.unit(program, unit_id)
    callers = judge.callers_of(ctx["cov"], ctx["src"]).get(u["function"], set())
    head = (f"{program}: unit {unit_id}, {u['kind']} in `{u['function']}`, lines {u['start']}-{u['end']}\n"
            f"referenced by: {', '.join(sorted(callers)) or '(none found)'}\n\n")
    return head + judge.function_context(u, ctx["cov"], ctx["src"])


@mcp.tool()
def check_command(program: str, command: str) -> dict:
    """Is this command allowed? Rules: run the program as $BIN in a fresh sandbox directory
    with the fixture files; only kept options; small allowlist of helper commands
    (printf, echo, seq, cat, ...); prefix '@mem ' or '@file ' for fault-injection builds."""
    return tools.check_command(program, command)


@mcp.tool()
def run_command(program: str, command: str, unit_id: str = "") -> dict:
    """Run a command on the coverage build. Returns exit code, output, and (with unit_id)
    whether it executed any line of that unit plus which lines of its function ran."""
    r = tools.run_command(program, command)
    hit = r.pop("lines_hit", [])
    reached = r.pop("units_reached", [])
    if unit_id and r.get("allowed"):
        u = tools.unit(program, unit_id)
        f = tools.facts(program)["cov"]["functions"].get(u["function"], {"start": u["start"], "end": u["end"]})
        r["reached_unit"] = unit_id in reached
        r["function_lines_executed"] = prove.ranges([n for n in hit if f["start"] <= n <= f["end"]])
    elif r.get("allowed"):
        r["units_reached"] = len(reached)
    return r


@mcp.tool()
def rebuild_and_test(program: str, unit_ids: list[str]) -> dict:
    """Delete the given whole-function units (each function's body starts with a trap),
    rebuild without coverage, and run the benchmark's own tests (the held-out tests are
    never used here) on the original and the debloated binary. Lists tests whose exit
    code or output changed. Block units ('stretch') cannot be trapped and are skipped."""
    ctx = _ctx(program)
    chosen = [tools.unit(program, i) for i in unit_ids]
    funcs = [ctx["cov"]["functions"][u["function"]] for u in chosen if u["kind"] == "function"]
    skipped = [u["id"] for u in chosen if u["kind"] != "function"]
    work = os.path.join(tools.BUILD, "rebuild", program)
    orig = rebuild.compile_plain("\n".join(ctx["src"]), program, os.path.join(work, "orig"))
    debl = rebuild.compile_plain("\n".join(rebuild.trap_source(ctx["src"], funcs)), program, os.path.join(work, "trap"))
    changed, ran = [], 0
    for line in rebuild.cov.read_inputs(program, "bench"):
        a = rebuild.run_test(line, orig, program)
        if a is None:
            continue
        ran += 1
        if rebuild.run_test(line, debl, program) != a:
            changed.append(line)
    return {"functions_trapped": len(funcs), "skipped_block_units": skipped, "tests_run": ran,
            "tests_changed": len(changed), "changed": changed[:20]}


if __name__ == "__main__":
    mcp.run()
