from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

LEAKCHECK = Path("E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
ELECTRON_NODE = Path("F:/Program Files/Qoder/Qoder.exe")
GLM = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm")
# Режимы, которыми приёмка #94 проверяет реестр механизмов. Если режим ещё не
# живёт в носителе, argparse пишет "unrecognized arguments" — приёмочный бег
# обязан напечатать такой режим как ОТСУТСТВУЮЩИЙ, а не промолчать о нём.
PLAN94_DISTILL_MODES = ("--selftest", "--check", "--check-titles",
                        "--check-links", "--privacy", "--report", "--boundaries")
# Режимы, которым нужен вход: без --path они дают rc=2 собственным сообщением
# "нужен --path", и это дефект вызова, а не носителя.
PLAN94_MODES_NEED_PATH = ("--check-titles", "--boundaries")
PLAN94_WINDOW_LINES = 60001
PLAN94_NEW_CARRIERS = ("distill_jsonl.py", "process-index.js", "process/README.md",
                       "meta/distill-ledger-2026-12-03.files.json",
                       "meta/project-anchors-2026-12-03.files.json",
                       "tests/test_jsonl_distill.py")


def note_absent(name: str, log_path: Path) -> str:
    try:
        text = log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "режим отсутствует в носителе" if "unrecognized arguments" in text else ""



def run_command(name: str, argv: list[str], cwd: Path, log_dir: Path, env: dict[str, str]) -> dict[str, object]:
    log_path = log_dir / f"{name}.log"
    started = time.monotonic()
    with log_path.open("wb") as log:
        proc = subprocess.run(argv, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT, check=False)
    return {
        "name": name,
        "argv": argv,
        "rc": proc.returncode,
        "seconds": round(time.monotonic() - started, 3),
        "log": str(log_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", required=True)
    parser.add_argument("--artifacts", required=True)
    parser.add_argument("--phase", choices=("h1", "h2", "h3", "final", "plan94"), required=True)
    parser.add_argument("--blind-answer", help="файл с выводом классификатора H для слепой сверки")
    parser.add_argument("--blind-dir", help="каталог с метками A и скелетами обоих наборов")
    parser.add_argument("--control-window", help="живой .jsonl для контрольного окна приёмки #94")
    parser.add_argument("--control-limit", type=int, default=PLAN94_WINDOW_LINES)
    args = parser.parse_args()

    root = Path(args.root).resolve()
    artifacts = Path(args.artifacts).resolve()
    log_dir = artifacts / ("accept-logs" if args.phase == "h1" else f"accept-logs-{args.phase}")
    log_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    py = [sys.executable, "-X", "utf8"]
    results: list[dict[str, object]] = []

    results.append(run_command("python-tests", py + ["-m", "unittest", "discover", "-s", str(root / "tests"), "-p", "test_*.py", "-v"], root, log_dir, env))
    if args.phase == "final":
        results.append(run_command("pytest", py + ["-m", "pytest", "-q", "tests"], root, log_dir, env))
    if args.phase in ("h2", "final"):
        if not ELECTRON_NODE.is_file():
            raise SystemExit(f"Electron Node not found: {ELECTRON_NODE}")
        js_env = env.copy()
        js_env["ELECTRON_RUN_AS_NODE"] = "1"
        results.append(run_command("js-tests", [str(ELECTRON_NODE), "--test", str(root / "tests" / "test_charts.js")], root, log_dir, js_env))
    if args.phase in ("h3", "final"):
        results.append(run_command("autopilot-selftest", py + [str(root / "inbox_autopilot.py"), "--selftest"], root, log_dir, env))

    if args.phase == "plan94":
        distill = root / "distill_jsonl.py"
        for mode in PLAN94_DISTILL_MODES:
            if not distill.is_file():
                results.append({"name": f"distill{mode}", "argv": [str(distill), mode], "rc": 127,
                                "seconds": 0.0, "log": str(log_dir / f"distill{mode}.log"),
                                "note": "носитель distill_jsonl.py отсутствует"})
                continue
            if mode in PLAN94_MODES_NEED_PATH and not args.control_window:
                results.append({"name": f"distill{mode}", "argv": [str(distill), mode], "rc": 125,
                                "seconds": 0.0, "log": str(log_dir / f"distill{mode}.log"),
                                "note": "не задан --control-window: режим требует --path"})
                continue
            argv = [str(distill), mode]
            if mode in PLAN94_MODES_NEED_PATH:
                argv += ["--path", args.control_window, "--limit", str(args.control_limit), "--control"]
            row = run_command(f"distill{mode}", py + argv, root, log_dir, env)
            row["note"] = note_absent(mode, Path(str(row["log"])))
            results.append(row)
        results.append(run_command("tag-migrate-check", py + [str(root / "tag_migrate.py"), "--check"], root, log_dir, env))
        results.append(run_command("pytest", py + ["-m", "pytest", "-q", "tests"], root, log_dir, env))
        if args.blind_answer and args.blind_dir:
            compare = GLM / "scripts" / "plan94_blind_compare.py"
            for tag, names in (("setA", ("blind-20-labels.json", "blind-20-episodes-clean.json")),
                               ("setB", ("blind20-setB-labels.json", "blind20-setB-episodes-clean.json"))):
                labels = Path(args.blind_dir) / names[0]
                skeleton = Path(args.blind_dir) / names[1]
                if not (labels.is_file() and skeleton.is_file() and compare.is_file()):
                    continue
                results.append(run_command(
                    f"blind-{tag}",
                    py + [str(compare), "--labels", str(labels), "--skeleton", str(skeleton),
                          "--answer", str(args.blind_answer), "--out-md",
                          str(artifacts / f"blind-compare-{tag}.md"), "--out-json",
                          str(artifacts / f"blind-compare-{tag}.json")], root, log_dir, env))

    if args.phase != "plan94":
        results.append(run_command("build", py + [str(root / "build_manifest.py")], root, log_dir, env))
    external_code = ("import pathlib, sys, build_manifest as bm; "
                     "manual, _ = bm.read_manifest_parts(); "
                     "missing = [e['path'] for e in manual if not pathlib.Path(bm.abs_path(e['path'])).is_file()]; "
                     "print('отсутствует manual-документов: %d' % len(missing)); "
                     "[print('  ' + p) for p in missing]; "
                     "sys.exit(1 if missing else 0)")
    results.append(run_command("external-docs", py + ["-c", external_code], root, log_dir, env))
    results.append(run_command("check", py + [str(root / "build_manifest.py"), "--check"], root, log_dir, env))
    results.append(run_command("budget", py + [str(root / "build_manifest.py"), "--check-budget"], root, log_dir, env))

    leak_paths = [
        "chart_data.py", "build_manifest.py", "split_chat_export.py", "manifest.js", "data.js", "charts-data.js",
        "tests/test_chart_data.py", "tests/test_build_manifest_sanitize.py",
    ]
    if args.phase in ("h2", "final"):
        leak_paths += ["charts.js", "app.js", "index.html", "style.css", "README.md",
                       "tests/test_charts.js", "assets/mermaid.min.js", "assets/mermaid.LICENSE"]
    if args.phase in ("h3", "final"):
        leak_paths += ["inbox_cleanup.py", "inbox_autopilot.py", "sync_docs.bat",
                       "inbox/README.md", "tests/test_inbox_cleanup.py"]
    if args.phase == "plan94":
        leak_paths += list(PLAN94_NEW_CARRIERS) + ["data.js", "manifest.js", "app.js",
                                                   "style.css", "index.html"]
        leak_paths += [p.name for p in sorted(root.glob("process-bodies-*.js"))]
        leak_paths += [str(p) for p in sorted(root.glob("process/**/*.md"))[:40]]
    if args.phase == "final":
        leak_paths += ["tag-catalog.json", "article-tags.json", "article-tags.review.json",
                       "tag_migrate.py", "tag-migration-report.json", "tag-migration-report.md",
                       "projects.js", "tests/test_projects.js", "tests/test_tag_catalog.py"]
    existing = [str(root / rel) for rel in leak_paths if (root / rel).is_file()]
    if not existing:
        results.append({"name": "leakcheck", "argv": [str(LEAKCHECK)], "rc": 127, "seconds": 0.0,
                        "log": str(log_dir / "leakcheck.log"),
                        "note": "ни одного существующего носителя: проверь --root"})
    else:
        results.append(run_command("leakcheck", py + [str(LEAKCHECK)] + existing, root, log_dir, env))

    payload = {
        "phase": args.phase,
        "root": str(root),
        "artifacts": str(artifacts),
        "results": results,
        "passed": all(int(row["rc"]) == 0 for row in results),
    }
    summary = artifacts / f"accept-{args.phase}.json"
    summary.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"phase": args.phase, "passed": payload["passed"], "summary": str(summary),
                      "commands": [{"name": row["name"], "rc": row["rc"],
                                    **({"note": row["note"]} if row.get("note") else {})}
                                   for row in results]},
                     ensure_ascii=False, indent=2))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
