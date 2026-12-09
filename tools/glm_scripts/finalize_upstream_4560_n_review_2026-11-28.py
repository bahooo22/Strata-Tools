from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path


REPO = Path("E:/tmp/cand-upstream-4560d0379")
TASK_REL = "docs/workflow/tasks/UPSTREAM-4560D0379"
TASK = REPO / TASK_REL
STORE = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session")
SOURCE = STORE / "N-upstream-4560d0379-candidate-review.md"
DESTINATION = TASK / "evidence/a/N-upstream-4560d0379-candidate-review.md"
PYTHON = Path("C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
LEAKCHECK = Path("E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
EXPECTED_HEAD = "b689b2c2db7222b3d77d0173e11b42e6775fdb44"
VERDICT = "APPROVED_UPSTREAM_4560D0379_CANDIDATE"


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
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, default=SOURCE)
    args = parser.parse_args()
    text = args.report.read_text(encoding="utf-8")
    if VERDICT not in text or EXPECTED_HEAD not in text:
        raise SystemExit("N report не содержит ожидаемый approved verdict и candidate HEAD")
    if git("rev-parse", "HEAD").stdout.strip() != EXPECTED_HEAD or git("status", "--porcelain").stdout:
        raise SystemExit("Candidate не чист или HEAD не совпадает с expected")

    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(args.report, DESTINATION)
    if sha(args.report) != sha(DESTINATION):
        raise SystemExit("SHA N report изменился при копировании")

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
    index["stage"] = "UPSTREAM-4560D0379+metadata-closure+a-build-evidence+code-algorithms+runtime-2026-11-28+fallback-fa1+n-candidate-review"
    index["nCandidateReview"] = {
        "reviewBase": EXPECTED_HEAD,
        "verdict": VERDICT,
        "reviewer": "9ba7a8a6-9973-4bce-8a66-93acde030932",
        "artifact": "evidence/a/N-upstream-4560d0379-candidate-review.md",
        "sha256": sha(DESTINATION),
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
    leak_log = STORE / "upstream-4560d0379-n-review-finalize-leakcheck.log"
    leak_log.write_text("".join(logs), encoding="utf-8", errors="replace")

    status = git("status", "--porcelain").stdout.splitlines()
    checks = {
        "reportVerdict": True,
        "reportSha": sha(args.report) == sha(DESTINATION),
        "diffCheck": diff_check.returncode == 0,
        "leakcheck": leak_rc == 0,
        "onlyTaskDir": bool(status) and all(line[3:].startswith(TASK_REL + "/") for line in status),
    }
    report = {
        "ok": all(checks.values()),
        "checks": checks,
        "indexedFiles": len(files),
        "reportSha256": sha(DESTINATION),
        "status": status,
        "leakcheckLog": str(leak_log),
    }
    (STORE / "upstream-4560d0379-n-review-finalize.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps({"ok": report["ok"], "checks": checks, "indexedFiles": len(files), "reportSha256": report["reportSha256"]}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
