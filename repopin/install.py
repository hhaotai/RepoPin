"""Project-local MCP and UserPromptSubmit configuration for trusted Git checkouts."""
import json
from pathlib import Path
import subprocess
import tempfile

from .agent import configuration, definition
from .project import run

EVENT = "UserPromptSubmit"
HOOK = {"hooks": [{"type": "mcp_tool", "server": "repopin", "tool": "prompt_context",
                   "input": {"prompt": "${prompt}"}, "timeout": 4}]}
BEGIN, END = "# >>> RepoPin", "# <<< RepoPin"


def codex_config(root, old, remove):
    block = "\n" + BEGIN + "\n" + configuration("codex", root) + """
[[hooks.UserPromptSubmit]]
[[hooks.UserPromptSubmit.hooks]]
type = "mcp_tool"
server = "repopin"
tool = "prompt_context"
input = { prompt = "${prompt}" }
timeout = 4
""" + END + "\n"
    if block in old:
        return old.replace(block, "", 1) if remove else old
    if BEGIN in old or END in old:
        raise ValueError("Different RepoPin configuration found. Review .codex/config.toml manually.")
    if remove:
        return old
    if old.strip():
        try:
            import tomllib
        except ImportError:
            raise ValueError("Use Python 3.11+ to merge existing TOML.") from None
        tomllib.loads(old + block)  # Reject duplicate keys before writing.
    return old + block


def claude_config(root, old, remove, server):
    doc = json.loads(old) if old else {}
    if not isinstance(doc, dict):
        raise ValueError("Expected a JSON object for Claude Code")
    if server:
        expected = dict(type="stdio", **definition(root))
        servers = doc.setdefault("mcpServers", {})
        if not isinstance(servers, dict):
            raise ValueError("Expected an mcpServers object in .mcp.json")
        if "repopin" in servers and servers["repopin"] != expected:
            raise ValueError("Another repopin server already exists in .mcp.json")
        if remove:
            if "repopin" not in servers:
                return old
            servers.pop("repopin")
            if not servers:
                doc.pop("mcpServers")
        else:
            servers["repopin"] = expected
    else:
        hooks = doc.setdefault("hooks", {})
        if not isinstance(hooks, dict):
            raise ValueError("Expected a hooks object in Claude settings")
        groups = hooks.setdefault(EVENT, [])
        if not isinstance(groups, list):
            raise ValueError("Expected a UserPromptSubmit array in Claude settings")
        if remove:
            if HOOK not in groups:
                return old
            groups.remove(HOOK)
            if not groups:
                hooks.pop(EVENT)
            if not hooks:
                doc.pop("hooks")
        elif HOOK not in groups:
            groups.append(HOOK)
    if old and json.loads(old) == doc:
        return old
    return json.dumps(doc, ensure_ascii=False, indent=2) + "\n" if doc else ""


def write(path, data):
    if not data:
        path.unlink(missing_ok=True)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(data)
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def configure(root, client, remove=False):
    if run(["git", "rev-parse", "--show-prefix"], root).strip():
        raise ValueError("Choose the Git repository root")
    if not remove:
        # Same isolated interpreter that the client will launch.
        subprocess.run([definition(root)["command"], "-I", "-c",
                        "import repopin.prompt, mcp.server.fastmcp"], check=True)
    names = [".codex/config.toml"] if client == "codex" else [".mcp.json", ".claude/settings.local.json"]
    pending = []
    excludes = []
    for name in names:
        path = root / name
        if path.is_symlink() or path.resolve() != path or run(["git", "ls-files", "--", name], root):
            raise ValueError(f"Won't modify tracked or redirected {name}. Use the session launcher.")
        before = path.read_bytes() if path.exists() else b""
        old = before.decode("utf-8").replace("\r\n", "\n")
        new = (codex_config(root, old, remove) if client == "codex"
               else claude_config(root, old, remove, name == ".mcp.json"))
        if old != new:
            pending.append((path, before, new.encode("utf-8")))
        if not remove:
            ignored = subprocess.run(["git", "check-ignore", "-q", "--", name], cwd=root)
            if ignored.returncode == 1:
                excludes.append("/" + name)
            elif ignored.returncode != 0:
                raise ValueError(f"Cannot check Git exclusions for {name}")
    if excludes:
        info = run(["git", "rev-parse", "--git-path", "info/exclude"], root).decode().strip()
        target = root / info
        if target.is_symlink():
            raise ValueError("Refusing redirected Git exclusion file")
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a", encoding="utf8") as stream:
            stream.write("\n# RepoPin local client settings\n" + "\n".join(excludes) + "\n")
        for name in excludes:
            run(["git", "check-ignore", "-q", "--", name[1:]], root)
    done = []
    try:
        for path, before, after in pending:
            if (path.read_bytes() if path.exists() else b"") != before:
                raise ValueError(f"Settings changed during installation: {path.name}")
            write(path, after)
            done.append((path, before))
    except Exception:
        for path, before in reversed(done):
            write(path, before)
        raise
    if remove:
        print("RepoPin disconnected. Local notes and Git ignore rules retained.")
    else:
        print(f"RepoPin configured for {client} in {root}. Reopen the project and review MCP and /hooks.")
        print("Prompts are matched locally. The assistant may save non-sensitive findings in local notes.")
