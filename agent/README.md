# Prove-it-or-keep-it: evidence-seeking agent and MCP server

The LLM judge (`judge/`) decides keep/remove by reading code. Its typical mistake is
the *removed-feature trap*: it recognises what shared code does and wrongly ties it to a
removed option. This agent replaces "argue from reading" with "show me":

> Before a unit is deleted, the LLM must try to write a command that uses **only kept
> features** and **executes the unit**. The command is really run and its coverage is
> measured. If any command reaches the unit, the unit is kept.

The LLM can only add evidence for keeping code. It can never cause more deletion.

## Pieces

| File | What it does |
|---|---|
| `tools.py` | deterministic checker and runner: kept-features check (getopt-style parsing of `$BIN` arguments against `spec.json`), command allowlist, sandbox, per-command coverage |
| `prove.py` | the experiment, in rounds: `propose` (LLM writes up to 3 commands per unit, temperature 0) and `verify` (run them, record witnesses); round 2 shows the LLM what its round-1 commands did |
| `prompt_prove.txt` | the fixed prompt (its SHA-1 is logged with every run) |
| `fuzz.py` | no-LLM baseline: seeded random commands using kept features only, same rules and runner |
| `selftest.py` | checks the checker against the ground truth with no LLM involved |
| `mcp_server.py` | the same tools exposed over the Model Context Protocol, for interactive agents |
| `test_mcp.py` | starts the server as an MCP client would and calls every tool |

## Sandbox (required for `verify`, `fuzz`, `selftest`, the MCP server)

Each command runs via `unshare -rnm` (Linux user namespaces, no root needed): no network,
the whole filesystem read-only except the command's own scratch directory and the
coverage-data directory, a private empty `/tmp`, a fixed environment (`LC_ALL=C`,
`TMPDIR=/tmp`, minimal `PATH`), and a 10 s timeout. Machine-specific paths are removed
from recorded output. Before running, `check_command` also rejects anything outside a
small allowlist (helpers such as `printf`, `seq`, `cat`; no command substitution,
background jobs, other variables, or paths outside the sandbox).

## Reproducing

```bash
python3 agent/selftest.py                       # checker vs ground truth
python3 agent/fuzz.py 1000                      # no-LLM baseline
python3 agent/prove.py verify --round 1 --model gemini-3.5-flash-lite   # re-run saved LLM commands
python3 agent/prove.py verify --round 2 --model gemini-3.5-flash-lite
python3 harness/score.py                        # adds the agent and baseline rows
```

`verify` needs no API key: it re-runs the commands saved in `results/agent/<model>/round<N>.json`
and is byte-for-byte repeatable. Only `propose` calls the LLM:

```bash
./run_gemini.sh prove 1      # round 1 (needs keys; see run_gemini.sh)
python3 agent/prove.py verify --round 1
./run_gemini.sh prove 2      # round 2 uses verify1.json as feedback
python3 agent/prove.py verify --round 2
```

## Using the MCP server

```bash
pip install "mcp>=2.3"
python3 agent/mcp_server.py          # stdio transport
```

Client configuration (any MCP client, for example Gemini CLI):

```json
{"mcpServers": {"debloat-bench": {"command": "python3", "args": ["/path/to/repo/agent/mcp_server.py"]}}}
```

Tools: `list_programs`, `list_units`, `show_unit`, `check_command`, `run_command`
(with `unit_id`: did it reach the unit?), `rebuild_and_test` (trap whole-function units,
rebuild, run the benchmark's own tests). Ground-truth labels and held-out eval tests are
never exposed. Interactive sessions are for demonstration; reported numbers come only
from the scripted `prove.py` runs.
