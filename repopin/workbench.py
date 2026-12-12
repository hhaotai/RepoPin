"""A local, read-only Starlette workbench with one project per process."""
import argparse
from pathlib import Path
import json
import secrets
import socket
import subprocess
import threading
import time
import webbrowser

from .assistant import Assistant
from .memory import Tasks, anchor, inspect
from .evidence import Ledger
from .project import Project
from .search import DEFAULT, STRATEGIES

STATIC = Path(__file__).with_name("static")
ASSETS = {"vendor/cytoscape.min.js", "vendor/highlight.min.js"}


def create_app(project, port, assistant=None):
    from starlette.applications import Starlette
    from starlette.middleware.base import BaseHTTPMiddleware
    from starlette.requests import Request
    from starlette.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse
    from starlette.routing import Route
    from starlette.concurrency import run_in_threadpool

    nonce = secrets.token_urlsafe(32)
    tasks = Tasks(project)
    host = f"127.0.0.1:{port}"
    # Deliver the shell in one response. Only optional highlighting and graph libraries
    # depend on subsequent asset requests. Directly opening the template shows launch help.
    def static(name):
        return (STATIC / name).read_text(encoding="utf8")

    index = (static("index.html").replace("{{nonce}}", nonce)
             .replace("/* styles */", static("app.css") + "\n" + static("overview.css"))
             .replace("/* application */", static("app.js") + "\n" + static("overview.js")))

    async def page(request):
        return HTMLResponse(index)

    async def asset(request):
        name = request.path_params["name"]
        if name not in ASSETS:
            return PlainTextResponse("Not found", 404)
        return FileResponse(STATIC / name, media_type="text/javascript" if name.endswith(".js") else "text/css")

    def dispatch(method, body):
        with project.lock:
            if method == "state":
                return dict(project.summary(), ai=assistant.description() if assistant else None)
            if method == "refresh":
                items = body.get("items", [])
                if len(items) > 32 or (items and body.get("generation") != project.generation):
                    raise ValueError("请先导出当前材料，重新加载页面后继续")
                before = [anchor(project, item) for item in items]
                result = project.refresh(verify=True)
                return dict(result, ai=assistant.description() if assistant else None,
                            rechecked=[inspect(project, item) for item in before])
            if method == "tasks":
                return tasks.list()
            if method == "watch":
                preview = body.get("preview") is True
                result = tasks.watch(body["claim"], body["locations"], body.get("title", ""),
                                     preview=preview, expected=body.get("indexed") or "")
                return dict(result, generation=project.generation)
            if method == "impact":
                result = tasks.impact(offset=body.get("offset", 0), include_context=True)
                return dict(result, index=dict(project.summary(), ai=assistant.description() if assistant else None))
            if method == "resume":
                result = tasks.resume(body["task_id"], body.get("revision", 0))
                return dict(result, index=dict(project.summary(), ai=assistant.description() if assistant else None))
            if method == "delete":
                return tasks.delete(body["task_id"], body["revision"])
            if body.get("generation") != project.generation:
                raise ValueError("索引已更新，请刷新页面")
            if method == "save":
                ledger = Ledger(project.root, project)
                selected, findings = {}, []
                for item in body["items"]:
                    key = ledger.remember(item["path"], item["start"], item["end"], item["text"])
                    selected[key] = item
                if body.get("conclusion", "").strip():
                    findings.append(dict(id="summary", kind="inference", text=body["conclusion"],
                                         evidence_ids=list(selected)))
                result = tasks.save(body["title"], selected, findings, body["question"], body["next_step"],
                                    body.get("task_id", ""), body.get("revision", 0))
                return dict(result, generation=project.generation)
            if method in {"prepare", "answer"}:
                if assistant is None:
                    raise ValueError("当前未启用模型接入")
                return assistant.prepare(project, body)
            if method == "locate":
                strategy = body.get("strategy", DEFAULT)
                if strategy not in STRATEGIES:
                    raise ValueError("未知策略")
                return project.locate(body.get("query"), body.get("budget", 6000),
                                      strategy, bool(body.get("changed")))
            if method == "lookup":
                return project.lookup(body.get("term"))
            if method == "file":
                return project.open(body.get("path"))
            if method == "diff":
                return {"diff": project.diff(body.get("path"))}
            raise ValueError("未知操作")

    async def api(request: Request):
        if (request.headers.get("origin") != "http://" + host
                or not secrets.compare_digest(request.headers.get("x-repopin", ""), nonce)
                or request.headers.get("content-type") != "application/json"):
            return PlainTextResponse("Forbidden", 403)
        try:
            if int(request.headers.get("content-length", "999999")) > 160000:
                raise ValueError("请求过长")
            body = await request.json()
            if not isinstance(body, dict):
                raise ValueError("需要 JSON 对象")
            start = time.perf_counter()
            method = request.path_params["method"]
            result = await run_in_threadpool(dispatch, method, body)
            if method == "answer":
                if body.get("confirmed") is not True:
                    raise ValueError("请先确认发送资料")
                result = await assistant.answer(result)
            return JSONResponse(dict(result, elapsed=round((time.perf_counter()-start)*1000)))
        except (ValueError, json.JSONDecodeError) as err:
            return JSONResponse({"error": str(err)}, status_code=400)
        except (OSError, subprocess.SubprocessError, TypeError, KeyError):
            return JSONResponse({"error": "无法读取本地项目，请检查文件或重新索引。"}, status_code=400)

    app = Starlette(routes=[Route("/", page), Route("/assets/{name:path}", asset),
                            Route("/api/{method}", api, methods=["POST"])])

    async def local_only(request, call_next):
        if request.headers.get("host") != host:
            return PlainTextResponse("Forbidden", 403)
        response = await call_next(request)
        response.headers.update({
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'self'; object-src 'none'; frame-ancestors 'none'; "
                                       f"script-src 'self' 'nonce-{nonce}'; "
                                       "base-uri 'none'; style-src 'self' 'unsafe-inline'; img-src 'self' data:",
        })
        return response
    app.add_middleware(BaseHTTPMiddleware, dispatch=local_only)
    return app


def choose():
    import tkinter as tk
    from tkinter import filedialog
    window = tk.Tk()
    window.withdraw()
    try:
        return filedialog.askdirectory(title="RepoPin · 选择要阅读的项目", mustexist=True)
    finally:
        window.destroy()


def main():
    import uvicorn
    parser = argparse.ArgumentParser(description="Open RepoPin on loopback. Ctrl+C stops it.")
    parser.add_argument("root", nargs="?", type=Path)
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--enable-ai", action="store_true", help="Allow confirmed, selected excerpts to be sent to the configured model")
    args = parser.parse_args()
    root = args.root or choose()
    if not root:
        return
    print("Indexing local project…", flush=True)
    project = Project(root)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", args.port))
        port = sock.getsockname()[1]
        app = create_app(project, port, Assistant() if args.enable_ai else None)
        url = f"http://127.0.0.1:{port}/"
        print(f"{project.root.name} · {len(project.docs)} files · {url} · Ctrl+C to stop", flush=True)
        if not args.no_browser:
            threading.Timer(.8, webbrowser.open, args=(url,)).start()
        config = uvicorn.Config(app, access_log=False, log_level="warning", proxy_headers=False)
        uvicorn.Server(config).run(sockets=[sock])


if __name__ == "__main__":
    main()
