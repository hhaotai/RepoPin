"""One-shot bridge for editors. Read the query on stdin; never put it in process args."""
import json
from pathlib import Path
import sys

from .project import Project
from .memory import Tasks


def main():
    try:
        body = json.loads(sys.stdin.buffer.read(160000))
        project = Project(Path.cwd())
        if body.get("action") == "tasks":
            result = Tasks(project).list()
        elif body.get("action") == "resume":
            result = Tasks(project).resume(body["task_id"])
        else:
            result = project.locate(body["query"], budget=body.get("budget", 6000),
                                    changed=body.get("changed", False))
        sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False).encode("utf8"))
    except (OSError, ValueError, KeyError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
