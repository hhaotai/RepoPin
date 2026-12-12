"""Prepare a disposable two-session investigation using the actual stdio MCP client."""
import asyncio
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def prepare(folder, log=None):
    root = folder / "shop"
    root.mkdir()
    for source in Path(__file__).with_name("shop").glob("*.py"):
        shutil.copyfile(source, root / source.name)
    home = folder / "memory"
    params = StdioServerParameters(command=sys.executable,
        args=["-m", "repopin.server", str(root)], env={"REPOPIN_HOME": str(home), "PYTHONUTF8": "1"})
    async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
        await client.initialize()

        async def call(name, **args):
            result = await client.call_tool(name, args)
            if result.isError:
                raise RuntimeError(result.content[0].text)
            if log is not None:
                log.append(dict(tool=name, args=args, result=result.structuredContent))
            return result.structuredContent

        first = await call("locate_issue", issue="checkout apply_coupon negative payable amount payments.py")
        edge = next(e for e in first["links"] if e["symbol"] == "apply_coupon")
        pricing = await call("follow_reference", handle=edge["handle"], side="target", radius=8)
        checkout = await call("follow_reference", handle=edge["handle"], side="source", radius=8)
        payment = await call("follow_reference", path="payments.py", line=4)
        p, c, g = [next(iter(item["evidence"])) for item in (pricing, checkout, payment)]
        task = await call("save_checkpoint", title="19 元订单使用 30 元固定券后支付报错",
            evidence_ids=[p, c, g], findings=[
                dict(id="discount", kind="fact", text="定价函数直接扣除固定券面额，可返回 −11 元。原价低于 99 元时运费为 8 元。", evidence_ids=[p]),
                dict(id="guard", kind="fact", text="支付网关拒绝负金额。", evidence_ids=[g]),
                dict(id="amount", kind="inference", text="结账时将 −11 元与 8 元运费相加，网关收到 −3 元。",
                     evidence_ids=[c], depends_on=["discount"],
                     condition=dict(path="checkout.py", line=8, low=-11, high=-11, op="==", value="old")),
                dict(id="failure", kind="inference", text="这笔订单会因负金额抛错。", depends_on=["amount", "guard"]),
                dict(id="discard", kind="rejected", text="移除支付层保护无法修正负金额的计算。", depends_on=["guard"])],
            question="优惠券是否可以抵扣运费？", next_step="重新核对结账时传给网关的金额。")
        await call("new_investigation")
        other = await call("locate_issue", issue="checkout shipping 100 元减 30 元，按什么金额算运费？")
        ids = [key for key, ref in other["evidence"].items() if ref["path"] in ("pricing.py","checkout.py")]
        await call("save_checkpoint", title="100 元订单减 30 元是否免邮", evidence_ids=ids,
                   findings=[dict(id="shipping", kind="inference", text="按用券前金额判断免邮，应付 70 元。",
                                  evidence_ids=ids,
                                  # A deliberately wider integer domain containing the example's 70.
                                  condition=dict(path="checkout.py", line=8, low=0, high=1000, op="==", value="old"))])

    # Only the private copy changes. A new process must recover the task from disk.
    caller = root / "checkout.py"
    caller.write_text(caller.read_text(encoding="utf8").replace(
        "total = apply_coupon(total, coupon)", "total = max(0, apply_coupon(total, coupon))"), encoding="utf8")
    return task["task_id"]


def main():
    with TemporaryDirectory(prefix="repopin-") as name:
        folder = Path(name)
        task_id = asyncio.run(prepare(folder))
        print("在「变更影响」中选择 19 元订单。任务编号", task_id, flush=True)
        subprocess.run([sys.executable, "-m", "repopin.workbench", str(folder / "shop")],
                       env={**os.environ, "REPOPIN_HOME": str(folder / "memory")}, check=True)


if __name__ == "__main__":
    main()
