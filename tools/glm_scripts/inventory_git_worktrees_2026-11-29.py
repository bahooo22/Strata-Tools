from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path


TOOLS_PREFIXES = ("docs/", "tools/", ".github/", "workflow/", "engine/docs/")


def git(repo: Path, *args: str) -> str:
    result = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {result.stderr.strip()}")
    return result.stdout


def worktrees(repo: Path) -> list[dict]:
    rows = []
    current: dict = {}
    for line in git(repo, "worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            if current:
                rows.append(current)
            current = {"path": line[len("worktree "):], "locked": False}
        elif line.startswith("HEAD "):
            current["head"] = line[len("HEAD "):]
        elif line.startswith("branch "):
            current["branch"] = line[len("branch refs/heads/"):]
        elif line == "detached":
            current["branch"] = None
        elif line == "locked":
            current["locked"] = True
    if current:
        rows.append(current)
    for row in rows:
        status = subprocess.run(["git", "-C", row["path"], "status", "--porcelain"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        row["dirtyPaths"] = len([line for line in status.stdout.splitlines() if line.strip()])
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path)
    parser.add_argument("--main", default="main")
    parser.add_argument("--current", default="fix/manual-fused-parity")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    repo = args.repo.resolve()
    branches = []
    for line in git(repo, "for-each-ref", "--format=%(refname:short)%00%(objectname)%00%(upstream:short)", "refs/heads").splitlines():
        name, head, upstream = line.split("\0")
        merged = subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", head, args.main]).returncode == 0
        paths = git(repo, "diff", "--name-only", f"{args.main}...{head}").splitlines()
        tools_docs_only = bool(paths) and all(path.startswith(TOOLS_PREFIXES) for path in paths)
        remote_ref = f"refs/remotes/origin/{name}"
        remote_exists = subprocess.run(["git", "-C", str(repo), "show-ref", "--verify", "--quiet", remote_ref]).returncode == 0
        branches.append({
            "name": name, "head": head, "upstream": upstream or None,
            "mergedIntoMain": merged, "remoteTrackingRefExists": remote_exists,
            "changedPathCount": len(paths), "changedPaths": paths,
            "toolsDocsOnly": tools_docs_only,
            "keep": name in {args.main, args.current} or tools_docs_only,
        })
    report = {
        "repo": str(repo), "main": args.main, "current": args.current,
        "worktrees": worktrees(repo), "branches": branches,
        "deleteCandidates": [row["name"] for row in branches if not row["keep"] and (row["mergedIntoMain"] or row["remoteTrackingRefExists"] or row["upstream"])],
        "keepUnpushed": [row["name"] for row in branches if not row["keep"] and not (row["mergedIntoMain"] or row["remoteTrackingRefExists"] or row["upstream"])],
    }
    args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"repo": str(repo), "branches": len(branches), "deleteCandidates": report["deleteCandidates"], "keepUnpushed": report["keepUnpushed"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
