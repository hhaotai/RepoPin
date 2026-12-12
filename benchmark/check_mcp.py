"""Real stdio smoke test using the official client and server, without any model."""
import asyncio
from pathlib import Path
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def run():
    params = StdioServerParameters(command=sys.executable,
        args=["-m", "repopin.server", "demo/shop"])
    async with stdio_client(params) as (read, write):
        async with ClientSession(read, write) as client:
            await client.initialize()
            names = {t.name for t in (await client.list_tools()).tools}
            assert {"locate_issue", "check_citations"} <= names
            found = await client.call_tool("locate_issue", {
                "issue": Path("demo/issue.txt").read_text(encoding="utf8")})
            assert not found.isError
            records = found.structuredContent["evidence"]
            sid = next(i for i, r in records.items() if r["path"] == "payments.py")
            test = {"text": "charge rejects negative amounts", "evidence_ids": [sid]}
            ok = await client.call_tool("check_citations", {"claims": [test]})
            assert not ok.isError and "payments.py" in str(ok.structuredContent)
            test["evidence_ids"] = ["E-missing"]
            bad = await client.call_tool("check_citations", {"claims": [test]})
            assert bad.isError
            print("PASS: tools listed, source located, valid citation accepted, fake ID rejected")


if __name__ == "__main__":
    asyncio.run(run())
