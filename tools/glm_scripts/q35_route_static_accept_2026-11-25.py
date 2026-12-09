#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib
import subprocess

CANDIDATE = pathlib.Path(r"E:/tmp/workflow-q35-route-selector-candidate")
BUILD = pathlib.Path(r"F:/tmp/q35-route-selector-build")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/optimization-workflows/route-matrix")
PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
LEAKCHECK = pathlib.Path(r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")


def run(name: str, argv: list[str], cwd: pathlib.Path) -> dict[str, object]:
    result = subprocess.run(argv, cwd=cwd, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=600)
    log = OUT / f"static-{name}.log"
    text = result.stdout + result.stderr
    if not text:
        text = f"rc={result.returncode}\n"
    log.write_text(text, encoding="utf-8", errors="replace")
    return {"name": name, "argv": argv, "rc": result.returncode, "log": str(log), "output": text[-2000:]}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    source = (CANDIDATE / "engine/src/qwen35/q36_engine.cu").read_text(encoding="utf-8")
    checks = [
        run("q36-prompt-route", [str(BUILD / "q36_prompt_route_test.exe")], BUILD),
        run("ctest-route", [str(PYTHON.parent / "ctest.exe"), "--test-dir", str(BUILD), "-R", "q36_prompt_route_test", "--output-on-failure"], BUILD),
        run("diff-check", ["git", "diff", "--check", "65cf2573de2cefddc0adb82613f1a7c5b8043189", "HEAD", "--", ".", ":(exclude)**/*.diff"], CANDIDATE),
        run("leakcheck", [str(PYTHON), "-X", "utf8", str(LEAKCHECK), "--prose", str(CANDIDATE / "docs/workflow/tasks/Q35-ROUTE-SELECTOR/TASK_IDEA.md"), str(CANDIDATE / "docs/workflow/tasks/Q35-ROUTE-SELECTOR/PLAN.md"), str(CANDIDATE / "docs/workflow/tasks/Q35-ROUTE-SELECTOR/DOC_IMPL.md")], CANDIDATE),
    ]
    source_checks = {
        "manualModes": all(value in source for value in ("RouteMode::Fused", "RouteMode::Int8", "RouteMode::Grouped")),
        "traceFlag": "STRATA_Q36_ROUTE_TRACE" in source,
        "stage2Absent": all(value not in source for value in ("RouteMode::Auto", "EWMA", "bandit", "microbenchmark")),
        "defaultGuarded": "route_mode == RouteMode::Default" in source,
    }
    report = {"ok": all(item["rc"] == 0 for item in checks) and all(source_checks.values()), "checks": checks, "sourceChecks": source_checks}
    (OUT / "summary-static.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "checks": len(checks), "sourceChecks": source_checks}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
