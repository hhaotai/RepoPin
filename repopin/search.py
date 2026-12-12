"""Only read Python source. Neither import nor run code from the target tree."""
from __future__ import annotations

import ast
from collections import Counter, defaultdict
from dataclasses import dataclass, field
import math
from pathlib import Path, PurePosixPath
import re
import subprocess
import warnings

SKIP = {"venv", "env", "dist", "build", "node_modules", "__pycache__", "site-packages"}
LIMIT = 512 * 1024
DEFAULT = "hybrid"
STRATEGIES = ("single", "multi", "learned", "hybrid")
STOP = set("""a an above after all also am and are as at be been below but by can
could def did do does else for from get had has have here how i if import in into
is it its like line my of on or other out please py python return self should so
some than that the their then there these they this to use using was we were
what when where which while will with would you your true false none""".split())
WORD = re.compile(r"[A-Za-z_][A-Za-z_0-9]*|[\u4e00-\u9fff]{2,}")
CAMEL = re.compile(r"[A-Z]+(?=[A-Z][a-z]|\b)|[A-Z]?[a-z]+|[0-9]+")
FRAME = re.compile(r"""(?:File\s+)?["']?([\w./\\:-]+\.py)(?:["'],\s*line\s+|:|#L)(\d+)""", re.I)


def tokens(text):
    for word in WORD.findall(text):
        name = word.lower().strip("_")
        if len(name) > 1 and name not in STOP:
            yield name
        if word[0] >= "\u4e00":
            if len(word) > 2:
                for i in range(len(word)-1):
                    yield word[i:i+2]
        elif "_" in word or not word.islower():
            for chunk in CAMEL.findall(word.replace("_", " ")):
                part = chunk.lower()
                if len(part) > 1 and part != name and part not in STOP:
                    yield part


def eligible(name):
    p = PurePosixPath(name)
    return p.suffix == ".py" and not any(x.startswith(".") or x in SKIP for x in p.parts)


def sources(root: Path):
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Expected a repository directory")
    try:
        data = subprocess.check_output(
            ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others",
             "--exclude-standard", "--", "*.py"], stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL, timeout=12)
        names = {x.decode("utf8", "replace") for x in data.split(b"\0") if x}
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
        if any((folder / ".git").exists() for folder in (root, *root.parents)):
            raise ValueError("Git file listing failed. Check Git and repository access.") from exc
        names = {p.relative_to(root).as_posix() for p in root.rglob("*.py")}
    for name in sorted(names):
        if not eligible(name):
            continue
        path = root / name
        try:
            if (path.is_symlink() or not path.resolve().is_relative_to(root)
                    or not path.is_file() or path.stat().st_size > LIMIT):
                continue
            yield name, path.read_text(encoding="utf-8-sig", errors="replace")
        except OSError:
            continue


@dataclass
class Doc:
    path: str
    lines: list[str]
    freq: Counter
    size: int
    defs: dict[str, int]
    imports: set[str]
    sites: dict[str, int] = field(default_factory=dict)
    digest: str = ""


def parse(path, text):
    definitions, imports, sites = {}, set(), {}
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", SyntaxWarning)
            tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                definitions.setdefault(node.name.lower().strip("_"), node.lineno)
            elif isinstance(node, ast.ImportFrom):
                for item in node.names:
                    name = item.name.lower().strip("_")
                    imports.add(name)
                    sites.setdefault(name, item.lineno)
    except (SyntaxError, RecursionError, ValueError):
        pass
    counts = Counter(tokens(path + "\n" + text))
    return Doc(path, text.splitlines(), counts, sum(counts.values()), definitions, imports, sites)


def analyze(files, query, extra=""):
    return score_docs([parse(path, text) for path, text in files if text.strip()], query, extra)


def score_docs(docs, query, extra=""):
    """Score an immutable snapshot so the workbench can reuse its parsed documents."""
    if not docs:
        raise ValueError("未找到可读的 Python 文件")
    count = len(docs)
    avg = sum(d.size for d in docs) / count or 1
    q = Counter(tokens(query))
    expansion = set(tokens(extra)) - set(q)
    terms = set(q) | expansion
    df = Counter()
    definitions = defaultdict(list)
    for d in docs:
        df.update(terms.intersection(d.freq))
        for name in d.defs:
            definitions[name].append(d.path)
    weights = {t: math.log((count + 1) / (df[t] + .5)) *
               (.55 if t in expansion else 1 + .25 * math.log(q[t]))
               for t in sorted(terms) if df[t]}
    frames = [(p.replace("\\", "/").lower(), int(n)) for p, n in FRAME.findall(query)]
    scores, edges = [], defaultdict(set)
    relations = defaultdict(list)
    for d in docs:
        params = 1.5 * (.45 + .55 * d.size / avg)
        lexical = {t: w * 2.5 * d.freq[t] / (params + d.freq[t]) for t, w in weights.items()
                   if d.freq[t]}
        base = sum(lexical[t] for t in lexical if t in q)
        path = d.path.lower()
        filename = PurePosixPath(path).name
        traces = [n for p, n in frames if (p == path or p.endswith("/" + path) or
                  p == filename) and 1 <= n <= len(d.lines)]
        explicit = path in query.lower().replace("\\", "/") or filename in query.lower()
        symbols = sorted(q.keys() & d.defs.keys(), key=lambda t: (-weights.get(t, 0), t))
        path_terms = set(tokens(path)) & terms
        bonus = 4 * sum(weights.get(t, 0) for t in sorted(path_terms))
        bonus += 5 * sum(weights.get(t, 0) for t in symbols[:5])
        bonus += 18 * explicit + 30 * bool(traces)
        for name in d.imports:
            owners = definitions.get(name, [])
            if len(owners) == 1 and owners[0] != d.path:
                edges[d.path].add(owners[0])
                relations[d.path].append((name, owners[0]))
        test = any(x in {"test", "tests", "testing", "docs", "examples", "vendor", "packages"}
                   or x.startswith("test_") or x.endswith("_test.py") for x in path.split("/"))
        raw = (sum(lexical.values()) + bonus) * (.52 if test and not explicit else 1)
        hits = sorted(lexical, key=lambda t: (-lexical[t], t))
        scores.append(dict(path=d.path, bm25=base,
                           prior=base * (.52 if test and not explicit else 1),
                           local=raw, score=raw, hits=hits[:6],
                           symbols=symbols[:4], frame=traces[-1] if traces else None,
                           explicit=explicit, via=None, imports=sorted(relations[d.path])))
    initial = sorted(scores, key=lambda r: (-r["score"], r["path"]))
    # Propagate once, along unambiguous imported names, without recursive amplification.
    support = {}
    for row in initial[:5]:
        targets = edges[row["path"]]
        for target in targets:
            support.setdefault(target, (.22 * row["score"] / math.sqrt(len(targets)), row["path"]))
    for row in scores:
        if row["path"] in support and support[row["path"]][0] > 0:
            boost, row["via"] = support[row["path"]]
            row["score"] += boost
    return {d.path: d for d in docs}, scores, weights


def snippet(doc, weights, frame, allowance):
    values = [sum(weights.get(t, 0) for t in sorted(set(tokens(line)))) for line in doc.lines]
    if frame:
        center = frame - 1
    else:
        center = max(range(len(values)), key=lambda i:
                     values[i] + .4 * sum(values[max(i-3, 0):i+4]))
    lo, hi = center, center + 1
    if len(doc.lines[center]) > allowance:
        return None
    size = len(doc.lines[center])
    for step in range(1, 21):
        for i in (center + step, center - step):
            if i < 0 or i >= len(values) or i not in (lo - 1, hi):
                continue
            cost = 1 + len(doc.lines[i])
            if size + cost > allowance:
                continue
            size += cost
            lo, hi = min(lo, i), max(hi, i + 1)
    return lo + 1, hi, "\n".join(doc.lines[lo:hi])


def rank(analysis, mode="score", top=5, budget=6000, *, strategy="single", model=None):
    docs, scores, weights = analysis
    ordered = sorted(scores, key=lambda r: (-r[mode], r["path"]))
    if strategy != "single":
        from .windows import select
        rows = [r for r in ordered[:top] if r[mode] > 0]
        return select(rows, docs, weights, mode, budget, strategy, model)
    result, remaining = [], budget
    for i, row in enumerate(r for r in ordered[:top] if r[mode] > 0):
        path = row["path"]
        cap = remaining // max(1, min(len(ordered), top) - i)
        block = snippet(docs[path], weights, row["frame"], cap - len(path) - 60)
        item = dict(row, rank=i+1, value=round(row[mode], 2), start=None, end=None,
                    code="", markdown="")
        if block:
            start, end, code = block
            fence = "~" * max(3, 1 + max(map(len, re.findall(r"~+", code)), default=0))
            md = f"### {path} · L{start}–{end}\n{fence}python\n{code}\n{fence}\n\n"
            if len(md) <= remaining:
                item.update(start=start, end=end, code=code, markdown=md)
                remaining -= len(md)
        result.append(item)
    return result


def pack(items):
    return "".join(item["markdown"] for item in items)


def excerpts(row):
    """Iterate actual selected ranges, never the gap between distant matches."""
    return row.get("spans", [row] if row["markdown"] else [])
