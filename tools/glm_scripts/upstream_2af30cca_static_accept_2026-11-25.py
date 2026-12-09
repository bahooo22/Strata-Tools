#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib
import subprocess
import time

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
CANDIDATE = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca-candidate")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca/static-acceptance")
PYTHON = REPO / "terminal/.venv/Scripts/python.exe"
LEAKCHECK = pathlib.Path(r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
OURS = "996eb9195b1790f954dd48f50be27893cae93937"


def run(name: str, argv: list[str], cwd: pathlib.Path) -> dict[str, object]:
    started = time.time()
    result = subprocess.run(argv, cwd=cwd, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=600)
    path = OUT / f"{name}.log"
    path.write_text(result.stdout + result.stderr, encoding="utf-8", errors="replace")
    return {"name": name, "argv": argv, "cwd": str(cwd), "rc": result.returncode, "seconds": round(time.time() - started, 2), "log": str(path)}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    candidate_ref = subprocess.run(["git", "rev-parse", "HEAD"], cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True, check=True).stdout.strip()
    checks = [
        run("inkling-tests", [str(PYTHON), "-X", "utf8", "-m", "unittest", "tests.terminal.test_inkling_fit_free", "tests.terminal.test_inkling_fit_hip_window"], CANDIDATE / "terminal"),
        run("setup-tests", [str(PYTHON), "-X", "utf8", "terminal/tools/test_setup_config.py"], CANDIDATE),
        run("release-tests", [str(PYTHON), "-X", "utf8", "tools/test_release_manifest.py"], CANDIDATE),
        run("version-tests", [str(PYTHON), "-X", "utf8", "-m", "unittest", "tests.terminal.test_tui2_023_versions"], CANDIDATE / "terminal"),
        run("merge-selftest", [str(PYTHON), "-X", "utf8", "tools/upstream_merge/upstream_merge.py", "selftest"], CANDIDATE),
        run("diff-check", ["git", "diff", "--check", OURS, candidate_ref, "--", ".", ":(exclude)**/*.diff"], CANDIDATE),
        run("qwen35-diff", ["git", "diff", "--exit-code", OURS, candidate_ref, "--", "engine/src/qwen35", "engine/include/strata/qwen35"], CANDIDATE),
        run("unmerged", ["git", "ls-files", "-u"], CANDIDATE),
    ]
    json_files = [str(path) for path in sorted((CANDIDATE / "docs/workflow/tasks/UPSTREAM-2AF30CCA").rglob("*.json"))]
    for path in json_files:
        result = subprocess.run([str(PYTHON), "-X", "utf8", "-m", "json.tool", path], cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True)
        (OUT / f"json-{pathlib.Path(path).name}.log").write_text(result.stdout + result.stderr, encoding="utf-8", errors="replace")
        checks.append({"name": f"json:{pathlib.Path(path).name}", "argv": [str(PYTHON), "-X", "utf8", "-m", "json.tool", path], "cwd": str(CANDIDATE), "rc": result.returncode, "seconds": 0, "log": str(OUT / f"json-{pathlib.Path(path).name}.log")})
    prose = [str(path) for path in sorted((CANDIDATE / "docs/workflow/tasks/UPSTREAM-2AF30CCA").rglob("*")) if path.is_file() and path.suffix != ".diff"]
    prose += [str(path) for path in sorted((CANDIDATE / "docs/upstream-merges").glob("2af30ccaa072-cc5f3e668ed6-2026-11-25.*.md"))]
    leak = subprocess.run([str(PYTHON), "-X", "utf8", str(LEAKCHECK), "--prose", *prose], cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True)
    (OUT / "leakcheck.log").write_text(leak.stdout + leak.stderr, encoding="utf-8", errors="replace")
    checks.append({"name": "leakcheck", "argv": [str(PYTHON), "-X", "utf8", str(LEAKCHECK), "--prose", *prose], "cwd": str(CANDIDATE), "rc": leak.returncode, "seconds": 0, "log": str(OUT / "leakcheck.log")})
    report = {"ok": all(item["rc"] == 0 for item in checks), "candidate": candidate_ref, "checks": checks}
    (OUT / "summary.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "checks": len(checks)}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
