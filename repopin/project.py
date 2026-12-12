"""A shared, read-only workspace for the local app and MCP tools."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import re
import shutil
import subprocess
import threading

from .search import DEFAULT, LIMIT, SKIP, score_docs, rank, excerpts
from .symbols import LANGUAGES, document, grammar, language, links

EXCLUDE = SKIP | {"vendor", "target", "coverage", "out", "generated", "third_party"}
SENSITIVE = re.compile(r"(^|[_.-])(secrets?|credentials?|private[_-]?key)([_.-]|$)", re.I)
MAX_FILES, MAX_BYTES = 6000, 48 * 1024 * 1024


def run(args, root, timeout=15):
    return subprocess.run(args, cwd=root, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=timeout, check=True).stdout


def candidates(root):
    if any((p / ".git").exists() for p in (root, *root.parents)):
        raw = run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", "."], root)
        names = sorted(set(raw.decode("utf8", "replace").split("\0")))
    else:
        import os
        names = []
        for base, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in EXCLUDE and not d.startswith(".")
                             and not (Path(base)/d).is_symlink())
            names.extend((Path(base)/f).relative_to(root).as_posix() for f in sorted(files))
    for name in names:
        path = root / name
        if (path.suffix.lower() not in LANGUAGES or SENSITIVE.search(path.name)
                or ".min." in path.name or any(ord(c) < 32 for c in name)
                or any(p.startswith(".") or p in EXCLUDE for p in Path(name).parts)):
            continue
        try:
            if (path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root)
                    and path.stat().st_size <= LIMIT):
                yield name, path
        except OSError:
            continue


def git_changes(root, allowed):
    """Both index and working tree vs HEAD, plus untracked files. No remote calls."""
    try:
        raw = run(["git", "status", "--porcelain=v1", "-z", "--no-renames",
                   "--untracked-files=all", "--", "."], root)
        prefix = run(["git", "rev-parse", "--show-prefix"], root).decode("utf8").rstrip("\r\n")
        branch = run(["git", "rev-parse", "--abbrev-ref", "HEAD"], root).decode("utf8").strip()
    except (OSError, subprocess.SubprocessError):
        return "", {}
    changes = {}
    for entry in raw.decode("utf8", "replace").split("\0"):
        name = entry[3:].removeprefix(prefix)
        if name in allowed:
            changes[name] = entry[:2].strip()
    return branch, changes


class Project:
    def __init__(self, root):
        self.root = Path(root).resolve(strict=True)
        if not self.root.is_dir():
            raise ValueError("Choose a project directory")
        self.lock = threading.RLock()
        self.generation = 0
        self.docs = {}
        self.stamps = {}
        self.refresh()

    def refresh(self, verify=False):
        with self.lock:
            docs, stamps, size = {}, {}, 0
            limited = False
            for name, path in candidates(self.root):
                try:
                    info = path.stat()
                    size += info.st_size
                    if len(docs) >= MAX_FILES or size > MAX_BYTES:
                        limited = True
                        break
                    stamp = (info.st_mtime_ns, info.st_size)
                    if not verify and self.stamps.get(name) == stamp:
                        docs[name] = self.docs[name]
                    else:
                        raw = path.read_bytes()
                        if b"\0" in raw:
                            continue
                        digest = sha256(raw).hexdigest()
                        if name in self.docs and self.docs[name].digest == digest:
                            docs[name] = self.docs[name]
                        else:
                            text = raw.decode("utf-8-sig", "replace")
                            if not text.strip():
                                continue
                            docs[name] = document(name, text)
                            docs[name].digest = digest
                    stamps[name] = stamp
                except OSError:
                    continue
            changed = self.stamps != stamps or any(self.docs.get(k) is not d for k,d in docs.items())
            self.docs, self.stamps = docs, stamps
            self.edges = links(docs)
            branch, changes = git_changes(self.root, docs)
            if not self.generation or changed or branch != self.branch or changes != self.changes:
                self.generation += 1
            self.branch, self.changes = branch, changes
            self.limited = limited
            return self.summary()

    def summary(self):
        langs = Counter(language(p) for p in self.docs)
        return dict(repo=self.root.name, branch=self.branch, generation=self.generation,
                    files=list(self.docs), changes=self.changes, limited=self.limited,
                    languages=langs, symbols=sum(len(d.defs) for d in self.docs.values()),
                    edges=len(self.edges), parsers=sorted(k for k in langs if grammar(k)),
                    engine="ripgrep" if shutil.which("rg") else "Python")

    def neighborhood(self, paths):
        active = set(paths)
        internal, external = [], []
        for e in self.edges:
            a, b = e["source"] in active, e["target"] in active
            if a and b:
                internal.append(e)
            elif a or b:
                external.append(e)
        return (internal + external)[:60]

    def locate(self, issue, budget=6000, strategy=DEFAULT, changed=False):
        if not isinstance(issue, str) or not issue.strip() or len(issue) > 24000:
            raise ValueError("请输入 1 到 24,000 个字符的问题")
        if type(budget) is not int or not 512 <= budget <= 24000:
            raise ValueError("字符预算需在 512–24,000 之间")
        docs = [d for p, d in self.docs.items() if not changed or p in self.changes]
        if not docs:
            return dict(rows=[], links=[], chars=0)
        scores = score_docs(docs, issue)
        rows = rank(scores, budget=budget, strategy=strategy)
        output = []
        for r in rows:
            fields = {k: r[k] for k in ("path", "rank", "frame", "hits", "symbols", "via", "value")}
            spans = [{k: s[k] for k in ("start", "end", "code")} for s in excerpts(r)]
            output.append(dict(fields, spans=spans, lang=language(r["path"])))
        return dict(rows=output, links=self.neighborhood(r["path"] for r in rows),
                    chars=sum(len(r["markdown"]) for r in rows))

    def open(self, path):
        if path not in self.docs:
            raise ValueError("文件不在当前快照内")
        doc = self.docs[path]
        return dict(path=path, code="\n".join(doc.lines), definitions=doc.defs,
                    lang=language(path), links=self.neighborhood([path]))

    def diff(self, path):
        if path not in self.changes:
            raise ValueError("没有可显示的本地改动")
        if self.changes[path] == "??":
            return "\n".join("+"+line for line in self.docs[path].lines)
        data = run(["git", "--literal-pathspecs", "diff", "--no-ext-diff", "--no-textconv",
                    "--no-color", "HEAD", "--", path], self.root)
        return data.decode("utf8", "replace")[:160000]

    def lookup(self, term):
        if not isinstance(term, str) or not 1 <= len(term) <= 200 or "\n" in term:
            raise ValueError("搜索词需要是 1–200 个字符的单行文本")
        word = term.casefold()
        symbols = []
        for p, d in self.docs.items():
            for name, n in d.defs.items():
                if word in name:
                    symbols.append(dict(path=p, line=n, text=name))
        symbols.sort(key=lambda s: (s["text"] != word, len(s["text"]), s["path"]))
        return dict(symbols=symbols[:30], matches=self.literal(term))

    def literal(self, term):
        hits = []
        # Feed only indexed paths to rg. Return the corresponding in-memory line.
        if shutil.which("rg"):
            try:
                group, size = [], 0
                for name in [*self.docs, None]:
                    if name is None or size + len(name) > 12000:
                        if group and self._rg(group, term, hits):
                            return hits
                        group, size = [], 0
                    if name:
                        group.append(name)
                        size += len(name) + 3
                return hits
            except (OSError, subprocess.SubprocessError, ValueError, KeyError):
                hits.clear()
        for p, d in self.docs.items():
            for i, line in enumerate(d.lines, 1):
                if term.casefold() in line.casefold():
                    hits.append(dict(path=p, line=i, text=line.strip()[:220]))
                    if len(hits) >= 80:
                        return hits
        return hits

    def _rg(self, group, term, hits):
        args = ["rg", "--no-config", "--json", "-i", "-F", "-m", "12", "-e", term, "--", *group]
        with subprocess.Popen(args, cwd=self.root, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              stdin=subprocess.DEVNULL) as process:
            try:
                for line in process.stdout:
                    msg = json.loads(line)
                    if msg["type"] != "match":
                        continue
                    data = msg["data"]
                    p = data["path"]["text"].replace("\\", "/")
                    n = data["line_number"]
                    if p in self.docs and 1 <= n <= len(self.docs[p].lines):
                        text = self.docs[p].lines[n-1]
                        if term.casefold() in text.casefold():
                            hits.append(dict(path=p, line=n, text=text.strip()[:220]))
                    if len(hits) >= 80:
                        return True
                if process.wait() > 1:
                    raise ValueError("rg unavailable")
            finally:
                if process.poll() is None:
                    process.terminate()
        return False
