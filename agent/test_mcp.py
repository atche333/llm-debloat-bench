"""Smoke test: start the MCP server over stdio as a real client would and call each tool.

Usage: python3 agent/test_mcp.py
"""
import asyncio
import json
import os
import sys

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client

HERE = os.path.dirname(os.path.abspath(__file__))


def text(res):
    sc = getattr(res, "structuredContent", None) or getattr(res, "structured_content", None)
    if sc is not None:
        return json.dumps(sc.get("result", sc) if isinstance(sc, dict) and set(sc) == {"result"} else sc)
    return "".join(getattr(c, "text", "") for c in res.content)


async def main():
    params = StdioServerParameters(command=sys.executable, args=[os.path.join(HERE, "mcp_server.py")])
    async with stdio_client(params) as (r, w):
        async with ClientSession(r, w) as s:
            await s.initialize()
            names = [t.name for t in (await s.list_tools()).tools]
            print("tools:", names)
            units = json.loads(text(await s.call_tool("list_units", {"program": "uniq", "judge_removes_only": True})))
            print("uniq units the judge removes:", len(units), units[0])
            print(json.loads(text(await s.call_tool("show_unit", {"program": "uniq", "unit_id": units[0]["id"]})))[:300], "...")
            print("check -D:", text(await s.call_tool("check_command", {"program": "uniq", "command": "$BIN -D data.txt"})))
            print("run:", text(await s.call_tool("run_command", {"program": "uniq", "command": "printf 'a\\na\\n' | $BIN -c",
                                                                "unit_id": units[0]["id"]})))
            fn = next(u["id"] for u in units if u["kind"] == "function")
            print("rebuild:", text(await s.call_tool("rebuild_and_test", {"program": "uniq", "unit_ids": [fn]})))


asyncio.run(main())
