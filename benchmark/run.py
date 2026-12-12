"""Run with python -m benchmark.run --cache PATH. No target code is executed."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import subprocess
import zipfile

from repopin.search import LIMIT, analyze, eligible, rank, pack, excerpts

REV = "c104f840cc67f8b6eec6f759ebc8b2693d585d4a"
SHA = "a45b1fe4e2f0c8390b2b2938ac83e92ed5979000856808f3679c07812e9e6dcd"
REPOS = {"psf/requests", "pallets/flask", "mwaskom/seaborn", "pytest-dev/pytest", "pylint-dev/pylint"}
MODES = ("bm25", "prior", "local", "score")


def fetch(url, path):
    if not path.exists():
        tmp = path.with_suffix(".part")
        subprocess.run(["curl", "-fsSL", "--retry", "2", "--max-time", "150",
                        url, "-o", str(tmp)], check=True)
        tmp.replace(path)
    return path


def archived(path, commit):
    with zipfile.ZipFile(path) as archive:
        prefix = archive.namelist()[0].split("/")[0] + "/"
        if not prefix.endswith("-" + commit + "/"):
            raise ValueError(f"Wrong snapshot {path}")
        for f in sorted(archive.infolist(), key=lambda f: f.filename):
            name = f.filename.removeprefix(prefix)
            if eligible(name) and f.file_size <= LIMIT and not f.is_dir():
                yield name, archive.read(f).decode("utf-8-sig", "replace")


def gold(diff):
    """Old-side changed lines, including the insertion anchor for pure additions."""
    found = defaultdict(set)
    for file_diff in re.split(r"^diff --git ", diff, flags=re.M):
        match = re.search(r"^--- a/(.+\.py)$", file_diff, re.M)
        if not match:
            continue
        loc = found[match[1]]
        old = None
        for line in file_diff.splitlines():
            header = re.match(r"@@ -(\d+)", line)
            if header:
                old = int(header[1])
            elif old is not None:
                if line.startswith("-"):
                    loc.add(old)
                    old += 1
                elif line.startswith("+"):
                    loc.add(max(1, old - 1))
                elif line.startswith(" "):
                    old += 1
    return found


def measure(items, truth):
    hits = [r["rank"] for r in items if r["path"] in truth]
    span = any(s["start"] <= n <= s["end"] for r in items for s in excerpts(r)
               for n in truth.get(r["path"], []))
    return dict(first=min(hits, default=None), span=bool(span),
                chars=len(pack(items)), files=[r["path"] for r in items])


def dataset(cache, repos):
    import duckdb
    cache.mkdir(parents=True, exist_ok=True)
    path = fetch(f"https://huggingface.co/datasets/princeton-nlp/SWE-bench_Verified/resolve/{REV}"
                 "/data/test-00000-of-00001.parquet", cache / "verified.parquet")
    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA:
        raise ValueError("Unexpected parquet SHA256")
    rows = duckdb.execute("SELECT repo, instance_id, base_commit, problem_statement, patch "
                          "FROM read_parquet(?) ORDER BY instance_id", [str(path)]).fetchall()
    for repo, task, commit, issue, patch in rows:
        if repo in repos:
            snap = fetch(f"https://codeload.github.com/{repo}/zip/{commit}", cache / (task+".zip"))
            yield repo, task, commit, analyze(archived(snap, commit), issue), patch


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, default=Path(".cache"))
    parser.add_argument("--out", type=Path, default=Path("benchmark/results.json"))
    args = parser.parse_args()
    results = []
    for repo, task, commit, index, patch in dataset(args.cache, REPOS):
        predictions = {m: rank(index, m) for m in MODES}
        truth = gold(patch)
        results.append(dict(task=task, commit=commit, gold=sorted(truth), candidates=len(index[0]),
                            **{m: measure(p, truth) for m, p in predictions.items()}))
        print(task, flush=True)
    if len(results) != 40:
        raise ValueError("Unexpected cohort size")
    args.out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf8")
    for m in MODES:
        print(m, "Hit@1 / Hit@5 / Span@5",
              sum(r[m]["first"] == 1 for r in results),
              sum(bool(r[m]["first"]) for r in results),
              sum(r[m]["span"] for r in results))


if __name__ == "__main__":
    main()
