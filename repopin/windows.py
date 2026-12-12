"""Select several short, non-overlapping source ranges under an exact Markdown cap."""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
import json
import math
from pathlib import Path
import re

from .search import tokens, snippet

FEATURES = ("line", "nearby", "coverage", "definition", "control", "doc", "density", "frame", "rare")
RULE = (.85, .8, .35, .18, .16, -.22, .16, 2.0, .5)


@dataclass(frozen=True)
class Anchor:
    line: int  # zero-based
    terms: frozenset
    features: tuple


def anchors(doc, weights, frame):
    """Use only issue and snapshot data. Normalize within a file, not across tasks."""
    matched = [frozenset(t for t in tokens(line) if t in weights) for line in doc.lines]
    def total(terms):
        return sum(weights[t] for t in sorted(terms))

    values = [total(terms) for terms in matched]
    counts = Counter(t for line in matched for t in line)
    local = [sum(weights[t] / math.sqrt(counts[t]) for t in sorted(line)) for line in matched]
    rare_peak = max(local, default=0) or 1
    peak = max(values, default=0) or 1
    positions = [i for i, terms in enumerate(matched) if terms or i + 1 == frame]
    if not positions:
        positions = [next((i for i, line in enumerate(doc.lines) if line.strip()), 0)]
    points = []
    for i in positions:
        a, b = max(0, i - 4), i + 5
        terms = frozenset().union(*matched[a:b])
        line = doc.lines[i].lstrip()
        features = (values[i] / peak, sum(values[a:b]) / (peak * 9),
                    math.log1p(total(terms) / peak),
                    float(line.startswith(("def ", "class ", "async def "))),
                    float(line.startswith(("if ", "elif ", "return ", "raise ", "except ", "for "))),
                    float(line.startswith(("#", '"""', "'''", "from ", "import "))),
                    sum(bool(t) for t in matched[a:b]) / 9, float(i + 1 == frame),
                    max(local[a:b]) / rare_peak)
        points.append(Anchor(i, terms, features))
    return points


@lru_cache(maxsize=1)
def fitted():
    model = json.loads(Path(__file__).with_name("ranker.json").read_text(encoding="utf8"))
    if tuple(model["features"]) != FEATURES:
        raise ValueError("Incompatible window ranker")
    return tuple(model["weights"])


def prioritize(points, coeffs, count):
    scores = {p: sum(v*w for v, w in zip(p.features, coeffs)) for p in points}
    chosen, seen = [], set()
    while points and len(chosen) < count:
        def utility(p):
            novelty = len(p.terms - seen) / max(1, len(p.terms))
            return (p.features[-1], scores[p] + .32 * novelty, -p.line)
        best = max(points, key=utility)
        chosen.append(best.line)
        seen.update(best.terms)
        points = [p for p in points if abs(p.line - best.line) >= 24]
    return chosen


def block(doc, lo, hi):
    code = "\n".join(doc.lines[lo:hi])
    fence = "~" * max(3, 1 + max(map(len, re.findall(r"~+", code)), default=0))
    md = f"### {doc.path} · L{lo+1}–{hi}\n{fence}python\n{code}\n{fence}\n\n"
    return dict(path=doc.path, start=lo+1, end=hi, code=code, markdown=md)


def grow(doc, centers, allowance, reserved=(0, 0)):
    """Reserve an anchor first, then expand outwards. Never pay for a gap."""
    chosen = {}
    for i in centers:
        if len(doc.lines[i]) > allowance:
            continue
        part = block(doc, i, i + 1)
        if len(part["markdown"]) <= allowance:
            chosen[i] = part
            allowance -= len(part["markdown"])
    # The strongest match gets more following lines. Keep windows disjoint.
    for radius in range(1, 56):
        changed = False
        for index, (i, part) in enumerate(chosen.items()):
            if index and radius % 2 == 1:
                continue
            for direction in (1, -1):
                lo, hi = part["start"]-1, part["end"]
                line = hi if direction == 1 else lo - 1
                if not 0 <= line < len(doc.lines) or len(doc.lines[line]) > allowance:
                    continue
                if reserved[0] <= line+1 <= reserved[1] or any(
                        r["start"] <= line+1 <= r["end"] for r in chosen.values()):
                    continue
                candidate = block(doc, min(lo, line), max(hi, line+1))
                cost = len(candidate["markdown"]) - len(part["markdown"])
                if cost <= allowance:
                    allowance -= cost
                    chosen[i] = part = candidate
                    changed = True
        if not changed and radius % 2 == 0:
            break
    return list(chosen.values())


def anchored(doc, weights, frame, coeffs, cap, base):
    """Protect the strongest lexical neighborhood, then explore distant hypotheses."""
    primary = snippet(doc, weights, frame, min(cap, base) - len(doc.path) - 60)
    if not primary:
        return grow(doc, prioritize(anchors(doc, weights, frame), coeffs, 1), cap)
    lo, hi, _ = primary
    first = block(doc, lo-1, hi)
    left = cap - len(first["markdown"])
    if left < 0:
        return []
    if left < 180:
        return [first]
    points = [p for p in anchors(doc, weights, frame)
              if p.line < lo - 7 or p.line >= hi + 6]
    centers = prioritize(points, coeffs, min(3, max(1, left // 500)))
    return [first, *grow(doc, centers, left, reserved=(lo, hi))]


def select(rows, docs, weights, mode, budget, strategy, model):
    if strategy not in ("multi", "learned", "hybrid"):
        raise ValueError("Unknown window strategy")
    coeffs = RULE if strategy == "multi" else (model if model is not None else fitted())
    result = []
    # Higher ranked files get a larger share. Redistribute unused space forward.
    shares = [1 / math.sqrt(n+1) for n in range(len(rows))]
    if strategy == "hybrid":
        shares = [1.5 - i / max(1, len(rows)-1) for i in range(len(rows))]
    base = budget // max(len(rows), 1)
    for i, row in enumerate(rows):
        doc = docs[row["path"]]
        cap = budget if i == len(rows)-1 else int(budget * shares[i] / sum(shares[i:]))
        # With very small budgets, prefer a usable first snippet to five empty ones.
        cap = min(budget, max(cap, 240))
        count = min(3, max(1, cap // 620))
        if strategy == "hybrid":
            spans = anchored(doc, weights, row["frame"], coeffs, cap, base)
        else:
            centers = prioritize(anchors(doc, weights, row["frame"]), coeffs, count)
            spans = grow(doc, centers, cap)
        md = "".join(s["markdown"] for s in spans)
        budget -= len(md)
        primary = spans[0] if spans else dict(start=None, end=None, code="")
        result.append(dict(row, rank=i+1, value=round(row[mode], 2), spans=spans,
                           start=primary["start"], end=primary["end"],
                           code=primary["code"], markdown=md))
    return result
