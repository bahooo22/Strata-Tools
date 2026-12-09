from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path


REPO = Path("E:/tmp/cand-upstream-4560d0379")
TASK_REL = "docs/workflow/tasks/UPSTREAM-4560D0379"
TASK = REPO / TASK_REL
STORE = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session")
PYTHON = Path("C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
LEAKCHECK = Path("E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
EXPECTED_HEAD = "94f2e6c190982ccc76187f274d635f118ffb3b67"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(REPO), *args],
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    if git("rev-parse", "HEAD").stdout.strip() != EXPECTED_HEAD:
        raise SystemExit("HEAD не совпадает с N review base")
    acceptance = TASK / "evidence/runtime-2026-11-28/RUNTIME-ACCEPTANCE.md"
    if "85 passed, 2 skipped, 1 baseline-identical failure" not in acceptance.read_text(encoding="utf-8"):
        raise SystemExit("RUNTIME-ACCEPTANCE не содержит исправленный skipped count")
    blocked = TASK / "evidence/a/N-upstream-4560d0379-blocked-review.md"
    if not blocked.is_file() or "BLOCKED" not in blocked.read_text(encoding="utf-8"):
        raise SystemExit("Blocked N report отсутствует")

    files = []
    for path in sorted(TASK.rglob("*")):
        if path.is_file() and path.name != "evidence-index.json":
            files.append({
                "path": path.relative_to(TASK).as_posix(),
                "bytes": path.stat().st_size,
                "sha256": sha(path),
            })
    index_path = TASK / "evidence-index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    index["stage"] = "UPSTREAM-4560D0379+metadata-closure+a-build-evidence+code-algorithms+runtime-2026-11-28+fallback-fa1+n-blocked-review+metadata-corrections"
    index["nBlockedReview"] = {
        "reviewBase": EXPECTED_HEAD,
        "verdict": "BLOCKED",
        "artifact": "evidence/a/N-upstream-4560d0379-blocked-review.md",
        "sha256": sha(blocked),
    }
    index["files"] = files
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    diff_check = git(
        "-c", "core.whitespace=cr-at-eol", "diff", "--check", EXPECTED_HEAD, "--", TASK_REL,
        f":(exclude){TASK_REL}/evidence/**", f":(exclude){TASK_REL}/PATCH.diff",
    )
    task_files = [str(path) for path in sorted(TASK.rglob("*")) if path.is_file() and path.stat().st_size > 0]
    logs = []
    leak_rc = 0
    for offset in range(0, len(task_files), 32):
        result = subprocess.run(
            [str(PYTHON), "-X", "utf8", str(LEAKCHECK), "--prose", *task_files[offset:offset + 32]],
            cwd=REPO,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=600,
        )
        logs.append(f"=== batch {offset // 32 + 1} ===\n{result.stdout}{result.stderr}")
        leak_rc = max(leak_rc, result.returncode)
    leak_log = STORE / "upstream-4560d0379-metadata-corrections-leakcheck.log"
    leak_log.write_text("".join(logs), encoding="utf-8", errors="replace")
    status = git("status", "--porcelain").stdout.splitlines()
    checks = {
        "skippedCount": True,
        "blockedReview": True,
        "diffCheck": diff_check.returncode == 0,
        "leakcheck": leak_rc == 0,
        "onlyTaskDir": bool(status) and all(line[3:].startswith(TASK_REL + "/") for line in status),
    }
    report = {
        "ok": all(checks.values()),
        "checks": checks,
        "indexedFiles": len(files),
        "status": status,
        "leakcheckLog": str(leak_log),
    }
    (STORE / "upstream-4560d0379-metadata-corrections.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps({"ok": report["ok"], "checks": checks, "indexedFiles": len(files)}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
