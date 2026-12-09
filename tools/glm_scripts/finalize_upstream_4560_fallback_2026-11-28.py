from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path


REPO = Path("E:/tmp/cand-upstream-4560d0379")
TASK_REL = "docs/workflow/tasks/UPSTREAM-4560D0379"
TASK = REPO / TASK_REL
RUNTIME = TASK / "evidence/runtime-2026-11-28"
SOURCE = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session/upstream-4560d0379-fallback-fa1")
HARNESS = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/run_upstream_4560_ab_2026-11-28.py")
STORE = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session")
PYTHON = Path("C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
LEAKCHECK = Path("E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
EXPECTED_HEAD = "135ddea4efbb0f78ad0ac6b82dd1f574b3132e60"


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


def copy_file(source: Path, destination: Path) -> dict[str, object]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    return {
        "source": str(source),
        "path": destination.relative_to(TASK).as_posix(),
        "bytes": destination.stat().st_size,
        "sha256": sha(destination),
        "ok": sha(source) == sha(destination),
    }


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    summary_path = SOURCE / "summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    if not summary.get("ok") or summary.get("fa") != -1:
        raise SystemExit("Fallback summary не подтверждает успешный --fa -1")
    if git("rev-parse", "HEAD").stdout.strip() != EXPECTED_HEAD or git("status", "--porcelain").stdout:
        raise SystemExit("Candidate не чист или HEAD не совпадает с expected")

    target = RUNTIME / "fallback-fa1"
    copied: list[dict[str, object]] = []
    for path in sorted(SOURCE.rglob("*")):
        if path.is_file():
            copied.append(copy_file(path, target / path.relative_to(SOURCE)))
    copied.append(copy_file(HARNESS, RUNTIME / "scripts" / HARNESS.name))

    acceptance = RUNTIME / "RUNTIME-ACCEPTANCE.md"
    text = acceptance.read_text(encoding="utf-8")
    text = text.replace(
        "- Candidate runtime/build HEAD: `2195f9b0f`; immutable review tip: `81dccf482`.",
        "- Candidate runtime/build HEAD: `2195f9b0f`; evidence review base: `135ddea4e`.",
    )
    if "Fallback cuBLAS" not in text:
        per_window = summary["perWindow"]["32k"]
        text += (
            "\n## Fallback cuBLAS\n\n"
            "- `--fa -1 --fa-tile 0`, 32k AB/BA: exact answer parity.\n"
            f"- Baseline pp/tg: {per_window['baselinePp']:.2f}/{per_window['baselineTg']:.2f}; "
            f"candidate: {per_window['candidatePp']:.2f}/{per_window['candidateTg']:.2f}.\n"
            "- Performance является descriptive; fallback acceptance подтверждает корректность, не speed progress.\n"
        )
        acceptance.write_text(text, encoding="utf-8", newline="\n")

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
    index["stage"] = "UPSTREAM-4560D0379+metadata-closure+a-build-evidence+code-algorithms+runtime-2026-11-28+fallback-fa1"
    index["fallbackEvidence"] = {
        "reviewBase": EXPECTED_HEAD,
        "route": "cuBLAS attention fallback",
        "fa": -1,
        "faTile": 0,
        "window": "32k",
        "summary": "evidence/runtime-2026-11-28/fallback-fa1/summary.json",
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
    leak_log = STORE / "upstream-4560d0379-fallback-finalize-leakcheck.log"
    leak_log.write_text("".join(logs), encoding="utf-8", errors="replace")

    status = git("status", "--porcelain").stdout.splitlines()
    checks = {
        "copied": all(item["ok"] for item in copied),
        "fallback": summary["ok"],
        "diffCheck": diff_check.returncode == 0,
        "leakcheck": leak_rc == 0,
        "onlyTaskDir": bool(status) and all(line[3:].startswith(TASK_REL + "/") for line in status),
    }
    report = {
        "ok": all(checks.values()),
        "checks": checks,
        "copied": len(copied),
        "indexedFiles": len(files),
        "summary": summary,
        "status": status,
        "leakcheckLog": str(leak_log),
    }
    (STORE / "upstream-4560d0379-fallback-finalize.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    print(json.dumps({"ok": report["ok"], "checks": checks, "copied": len(copied), "indexedFiles": len(files)}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
