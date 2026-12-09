#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib

CANDIDATE = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca-candidate")


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--final-tip", default="D5")
    parser.add_argument("--repo", type=pathlib.Path, default=CANDIDATE)
    parser.add_argument("--task-id", default="UPSTREAM-2AF30CCA")
    args = parser.parse_args()
    task = args.repo / "docs/workflow/tasks" / args.task_id
    files = []
    for path in sorted(task.rglob("*")):
        if not path.is_file() or path.name in {"evidence-index.json", "PATCH.diff"}:
            continue
        files.append({"path": path.relative_to(task).as_posix(), "bytes": path.stat().st_size, "sha256": sha(path)})
    index = {
        "taskId": "UPSTREAM-2AF30CCA",
        "baseSha": "996eb9195b1790f954dd48f50be27893cae93937",
        "upstream": "2af30ccaa0729177c4725ee2073f72bf550e2f86",
        "candidateCodeRef": "cc5f3e668ed66cba6cc862ab10e1b6ebc569c2b1",
        "docsRef": "c8c939c05a4ef26de6daf55ec27c1677e97b916a",
        "evidenceRef": "dcb524a6fe06f25fc0ba951d2017bb28ec9d07d1",
        "finalTip": args.final_tip,
        "planSha256": sha(task / "PLAN.md"),
        "matrixSha256": sha(task / "anchor-matrix-draft.json"),
        "files": files,
        "patch": {"path": "PATCH.diff", "note": "Historical H aggregate additions diff; excluded from index to avoid circular dependency."},
    }
    (task / "evidence-index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "files": len(files), "finalTip": args.final_tip}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
