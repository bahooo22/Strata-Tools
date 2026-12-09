#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
CANDIDATE = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca-candidate")
MAIN_TASK = REPO / "docs/workflow/tasks/UPSTREAM-2AF30CCA"
TASK = CANDIDATE / "docs/workflow/tasks/UPSTREAM-2AF30CCA"
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca")
OURS = "996eb9195b1790f954dd48f50be27893cae93937"
UPSTREAM = "2af30ccaa0729177c4725ee2073f72bf550e2f86"
M = "cc5f3e668ed66cba6cc862ab10e1b6ebc569c2b1"
D1 = "c8c939c05a4ef26de6daf55ec27c1677e97b916a"
COMMITS = {
    "C1": "ce67d696cef760f462518bc63623d27bd43b6523",
    "C2": "d484ccdeb4193c82188ae745b13f36e37ed6257b",
    "C3": "194b68c7c247a8fba8664d3d55ac196184a1c99f",
    "C4": "b1c2c937753cfd2e4c88c9cea93721ac6b41d500",
    "C5": "9ec1982ff3a75e2b5698fefc83af77a8973b71c0",
    "M": M,
    "D1": D1,
}


def run(argv: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(argv, cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True)


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    TASK.mkdir(parents=True, exist_ok=True)
    for path in MAIN_TASK.rglob("*"):
        if path.is_file():
            target = TASK / path.relative_to(MAIN_TASK)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    for path in TASK.rglob("*.log"):
        path.unlink()
    for name in ["provisional-merge-plan.json", "conflict-decisions.json", "content-commits.json", "M-audit.log", "pre-M-audit.log", "h-package-verification.json", "h-package-copy-verify.json"]:
        target_name = name[:-4] + ".txt" if name.endswith(".log") else name
        shutil.copyfile(OUT / name, TASK / "evidence" / target_name)

    matrix_path = TASK / "merge-matrix.json"
    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    matrix["status"] = "candidate-M"
    matrix["candidateCreated"] = True
    matrix["candidateRef"] = M
    matrix["docsRef"] = D1
    for row in matrix["rows"]:
        row["commitRef"] = COMMITS[row.pop("commitRefPlan")]
    matrix_path.write_text(json.dumps(matrix, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    anchor_path = TASK / "anchor-evidence.json"
    anchors = json.loads(anchor_path.read_text(encoding="utf-8"))
    anchors["status"] = "candidate-M-evidence"
    anchors["candidateCreated"] = True
    anchors["candidateRef"] = M
    for row in anchors["rows"]:
        row["candidateAnchor"]["ref"] = M
        row["commitRef"] = COMMITS[row.pop("commitRefPlan")]
    anchor_path.write_text(json.dumps(anchors, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    audit = []
    commands = [
        ["git", "rev-list", "--parents", "-n", "1", M],
        ["git", "merge-base", "--is-ancestor", OURS, M],
        ["git", "merge-base", "--is-ancestor", UPSTREAM, M],
        ["git", "diff", "--exit-code", f"{M}^1", M],
        ["git", "diff", "--exit-code", OURS, M, "--", "engine/src/qwen35", "engine/include/strata/qwen35"],
        ["git", "grep", "-n", "-F", "IQ4_XS-KAT", M, "--", "terminal/setup.py"],
        ["git", "grep", "-n", "-F", "IQ4_XS-Huihui", M, "--", "terminal/setup.py"],
        ["git", "grep", "-n", "-F", "STRATA_Q6K_EXPERTS", M, "--", "engine/CMakeLists.txt"],
        ["git", "grep", "-n", "-F", "STRATA_NATIVE_EXPERTS", M, "--", "engine/CMakeLists.txt"],
        ["git", "grep", "-n", "-F", "HIP_KV_WINDOW_TOKENS", M, "--", "terminal/strata_control/inkling_fit.py"],
        ["git", "grep", "-n", "-F", "RAM_TIER_SLACK_GIB", M, "--", "terminal/setup.py"],
        ["git", "grep", "-n", "-F", 'PRODUCT_VERSION = "0.2.21.1"', M, "--", "terminal/strata_cli/__init__.py"],
    ]
    for command in commands:
        result = run(command)
        audit.append({"command": command, "rc": result.returncode, "output": (result.stdout + result.stderr).strip()})
        if result.returncode != 0:
            raise RuntimeError(f"anchor audit failed: {command}: {result.stdout}{result.stderr}")
    (TASK / "evidence/candidate-anchor-audit.txt").write_text("\n".join(f"rc={item['rc']} {' '.join(item['command'])}\n{item['output']}" for item in audit) + "\n", encoding="utf-8")
    history = run(["git", "log", "--oneline", "--reverse", f"{OURS}..HEAD"]).stdout
    (TASK / "evidence/commit-history.txt").write_text(history, encoding="utf-8")
    manifest = {"taskId": "UPSTREAM-2AF30CCA", "ours": OURS, "upstream": UPSTREAM, "mergeBase": "d46f5f268f8ed797e83a5c63a69bffbd7a581cf6", "candidateCodeRef": M, "docsRef": D1, "finalTip": "D2", "commits": COMMITS, "qwen35Unchanged": True, "textualConflicts": 0}
    (TASK / "candidate-manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    files = []
    for path in sorted(TASK.rglob("*")):
        if not path.is_file() or path.name in {"evidence-index.json", "PATCH.diff"}:
            continue
        files.append({"path": path.relative_to(TASK).as_posix(), "bytes": path.stat().st_size, "sha256": sha(path)})
    index = {"taskId": "UPSTREAM-2AF30CCA", "baseSha": OURS, "upstream": UPSTREAM, "candidateCodeRef": M, "docsRef": D1, "planSha256": sha(TASK / "PLAN.md"), "matrixSha256": sha(TASK / "anchor-matrix-draft.json"), "files": files, "patch": {"path": "PATCH.diff", "note": "Historical H aggregate additions diff; excluded from index to avoid circular dependency."}}
    (TASK / "evidence-index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "files": len(files), "candidateCodeRef": M, "docsRef": D1}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
