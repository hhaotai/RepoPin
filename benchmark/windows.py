"""Compare window strategies. Cross-fit by repository, then replay frozen weights."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import random

from .run import REPOS, dataset, gold, measure
from repopin.search import rank, excerpts
from repopin.windows import anchors, FEATURES, RULE, fitted

UNSEEN = {"sphinx-doc/sphinx", "pydata/xarray"}
STRATEGIES = ("single", "multi", "learned", "hybrid")
MODEL = Path(__file__).parent.parent / "repopin" / "ranker.json"


def examples(index, truth):
    """Mix hard and uniform negatives within files, capping pairs per issue."""
    docs, _, weights = index
    pairs = []
    for row in rank(index):
        targets = truth.get(row["path"])
        if not targets:
            continue
        points = anchors(docs[row["path"]], weights, row["frame"])
        def distance(p):
            return min(abs(p.line + 1 - n) for n in targets)
        def relevance(point):
            return sum(x*y for x, y in zip(point.features, RULE))
        good = sorted((p for p in points if distance(p) <= 6), key=relevance, reverse=True)[:3]
        pool = [p for p in points if distance(p) > 15]
        bad = sorted(pool, key=relevance, reverse=True)[:1]
        others = [p for p in pool if p not in bad]
        bad += random.Random(42).sample(others, min(9, len(others)))
        for a in good:
            for b in bad:
                pairs.append(tuple(x-y for x, y in zip(a.features, b.features)))
    return pairs[:32]


def fit(groups):
    from sklearn.linear_model import LogisticRegression
    pairs = [pair for g in groups for pair in g]
    x = pairs + [tuple(-x for x in row) for row in pairs]
    y = [1]*len(pairs) + [0]*len(pairs)
    # Equal total weight per task; mirror examples to remove any class offset.
    w = [1/len(g) for g in groups for _ in g] * 2
    clf = LogisticRegression(C=.5, fit_intercept=False, solver="lbfgs", tol=1e-10)
    clf.fit(x, y, sample_weight=w)
    return [round(float(v), 7) for v in clf.coef_[0]]


def evaluate(repo, task, commit, index, patch, model):
    output = dict(repo=repo, task=task, commit=commit)
    predictions = {s: rank(index, strategy=s, model=model) for s in STRATEGIES}
    truth = gold(patch)
    output["gold"] = sorted(truth)
    for s, items in predictions.items():
        stats = measure(items, truth)
        if stats["chars"] > 6000:
            raise ValueError("Over budget")
        if s == "single":
            output["first"] = stats["first"]
            output["files"] = stats["files"]
        elif stats["files"] != output["files"]:
            raise ValueError("File ordering changed")
        ranges = [[[v["start"], v["end"]] for v in excerpts(row)] for row in items]
        output[s] = dict(span=stats["span"], chars=stats["chars"], ranges=ranges)
    return output


def dev(cache):
    data, training = [], []
    for repo, task, commit, index, patch in dataset(cache, REPOS):
        docs, rows, weights = index
        paths = {r["path"] for r in rank(index)}
        small = ({p: docs[p] for p in paths}, rows, weights)
        data.append((repo, task, commit, small, patch))
        training.append((repo, examples(small, gold(patch))))
    if len(data) != 40:
        raise ValueError("Incomplete development set")
    folds = {r: fit([p for project, p in training if project != r]) for r in sorted(REPOS)}
    results = [evaluate(*case, folds[case[0]]) for case in data]
    model = dict(features=FEATURES, weights=fit([p for _, p in training]),
                 tasks=sum(bool(p) for _, p in training), pairs=sum(len(p) for _, p in training))
    MODEL.write_text(json.dumps(model, indent=2) + "\n", encoding="utf8")
    print("Final model:", model)
    return results


def paired(rows, strategy):
    diffs = [int(r[strategy]["span"]) - int(r["single"]["span"]) for r in rows]
    rng = random.Random(42)
    boot = sorted(sum(rng.choices(diffs, k=len(rows))) / len(rows) for _ in range(5000))
    return diffs.count(1), diffs.count(-1), round(boot[124], 3), round(boot[4874], 3)


def summarize(results):
    groups = defaultdict(list)
    for row in results:
        groups[row["repo"]].append(row)
    for name, rows in [*groups.items(), ("all", results)]:
        print(name, len(rows), "Hit@5", sum(bool(r["first"]) for r in rows))
        for s in STRATEGIES:
            print(s, sum(r[s]["span"] for r in rows), "avg chars",
                  round(sum(r[s]["chars"] for r in rows)/len(rows), 1),
                  paired(rows, s) if s != "single" else "")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("split", choices=["dev", "unseen"])
    parser.add_argument("--cache", type=Path, default=Path(".cache"))
    parser.add_argument("--summary-only", action="store_true")
    args = parser.parse_args()
    out = Path("benchmark") / (args.split + ".json")
    if args.summary_only:
        return summarize(json.loads(out.read_text(encoding="utf8")))
    if args.split == "dev":
        results = dev(args.cache)
    else:
        results = []
        for case in dataset(args.cache, UNSEEN):
            results.append(evaluate(*case, fitted()))
            print(case[1], flush=True)
        if len(results) != 66:
            raise ValueError("Incomplete unseen set")
    out.write_text("[\n" + ",\n".join(json.dumps(r) for r in results) + "\n]\n", encoding="utf8")
    summarize(results)


if __name__ == "__main__":
    main()
