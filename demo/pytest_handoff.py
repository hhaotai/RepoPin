"""Replay pytest #10051 as text. Never import or execute the downloaded code."""
import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.request import urlopen

from repopin.memory import Tasks
from repopin.project import Project

SOURCE = "src/_pytest/logging.py"
BASE = "aa55975c7d3f6c9f6d7f68accc41bb7cadf0eb9a"
MERGED = "966d4fb3e4640de721f87e4190427975ea020c67"
HASHES = {
    BASE: "dc22ed3010314eccc5cf675e1e7650cff9059a059dd21a0b5302178140ac3106",
    MERGED: "cf68c775d4befa30357807106c931b4c48bc38b3976d1c557dd266afdb9d9d4c",
}


def snapshot(commit, directory):
    if directory:
        data = (directory / f"pytest-logging-{commit}.py").read_bytes()
    else:
        url = f"https://raw.githubusercontent.com/pytest-dev/pytest/{commit}/{SOURCE}"
        with urlopen(url, timeout=20) as response:
            data = response.read(512 * 1024)
    if sha256(data).hexdigest() != HASHES[commit]:
        raise ValueError(f"Unexpected source at {commit}")
    return data


def replay(root, directory):
    checkout = root / "pytest"
    source = checkout / SOURCE
    source.parent.mkdir(parents=True)
    source.write_bytes(snapshot(BASE, directory))

    def session():
        tasks = Tasks(Project(checkout))
        tasks.path = root / "handoff.sqlite3"
        return tasks

    # Same claim and line budget for A/C. Swap a call for its old implementation.
    old = session()
    stale = 'get_records("call") still shows the pre-clear log.'
    common = ["388-399", "697-699"]
    notes = {
        "A": (stale, ["441-443", *common]),
        "B": ("caplog.records is empty immediately after clear().", ["441-443", "344-346", "406-409"]),
        "C": (stale, ["344-346", *common]),
    }
    for key, (claim, spans) in notes.items():
        old.watch(claim, [f"{SOURCE}:{span}" for span in spans], title=key)

    source.write_bytes(snapshot(MERGED, directory))
    report = session().impact(include_context=True)
    tasks = {task["task_id"]: task for task in report["tasks"]}
    print("pytest #10051 | one call-stage log, then caplog.clear() | static review")
    for task in sorted(tasks.values(), key=lambda t: t["title"]):
        label = task["title"]
        status = "review" if task["affected"] else "no alert"
        print(f"{label}  {status:8}  {notes[label][0]}")
    for loc in report["locations"]:
        labels = sorted(tasks[key]["title"] for key in loc["tasks"])
        print(f"\n{', '.join(labels)} -> {loc['path']}:{loc['line']} (hint)")
        for number, line in enumerate(loc.get("context", []), loc.get("start", 1)):
            print(f"  {number}  {line}")
    print("\nA and C each cite 18 lines. C kept reset() instead of its caller.")
    print("No alert does not imply correctness.")
    print("Compare list replacement vs in-place clear. See PLAN.md for the manual review.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", type=Path, help="Directory with pytest-logging-<commit>.py snapshots")
    args = parser.parse_args()
    with TemporaryDirectory() as temp:
        replay(Path(temp), args.offline)
