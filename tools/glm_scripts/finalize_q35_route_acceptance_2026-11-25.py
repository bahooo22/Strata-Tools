#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess

CANDIDATE = pathlib.Path(r"E:/tmp/workflow-q35-route-selector-candidate")
TASK = CANDIDATE / "docs/workflow/tasks/Q35-ROUTE-SELECTOR"
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/optimization-workflows/route-matrix")
SCRIPTS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
BUILD = pathlib.Path(r"F:/tmp/q35-route-selector-build")
BUILD_LOG = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/optimization-workflows")
PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
LEAKCHECK = pathlib.Path(r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
EXPECTED_HEAD = "d7edfe48fc538092e15cab32cb18b0fea2201170"
BASE = "65cf2573de2cefddc0adb82613f1a7c5b8043189"
MODES = ("unset", "default", "fused", "int8", "grouped")
SUMMARY_NAMES = ("selftest", "static", "trace", "parity", "kernel-sanitizer", "fallback", "fewrows", "safe-protocol", "mtp", "quality", "performance")


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: pathlib.Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True)


def copy_evidence(source: pathlib.Path, destination: pathlib.Path) -> dict[str, object]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    return {"source": str(source), "path": destination.relative_to(TASK).as_posix(), "bytes": destination.stat().st_size, "sha256": sha(destination), "ok": sha(source) == sha(destination)}


def gpu_info() -> dict[str, str]:
    result = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"], text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=30)
    return {"raw": result.stdout.strip(), "rc": str(result.returncode)}


def report_markdown(summaries: dict[str, dict[str, object]], identity: dict[str, object]) -> str:
    lines = [
        "# STAGE1_ACCEPTANCE_REPORT",
        "",
        f"- candidate HEAD: `{EXPECTED_HEAD}`; code content-label: `C1+D2`.",
        f"- executable SHA-256: `{identity['exeSha256']}`.",
        "- Verdict: `STAGE1_RUNTIME_ACCEPTED_WITH_LIMITATIONS`; merge в main и Stage 2 не выполнялись.",
        "- Performance — описательные raw timings одного порядка запусков; speed progress не заявляется.",
        "",
        "## Проверки",
        "",
        "| Проверка | Результат |",
        "|---|---|",
    ]
    for name in SUMMARY_NAMES:
        lines.append(f"| `{name}` | {'PASS' if summaries[name].get('ok') else 'FAIL'} |")
    lines.extend([
        "",
        "## Raw performance matrix",
        "",
        "| window | mode | pp | tg | prefill_ms | gen_ms |",
        "|---|---|---:|---:|---:|---:|",
    ])
    for row in summaries["performance"]["rows"]:
        lines.append(f"| {row['window']} | {row['mode']} | {row['pp']:.2f} | {row['tg']:.2f} | {row['prefillMs']} | {row['genMs']} |")
    lines.extend([
        "",
        "## Trace",
        "",
        "| window | mode | banner | route stats |",
        "|---|---|---|---|",
    ])
    for row in summaries["trace"]["rows"]:
        lines.append(f"| {row['window']} | {row['mode']} | {row['banner']} | {row['routeStats']} |")
    lines.extend([
        "",
        "## Качество и MTP",
        "",
        f"- exact greedy parity: {summaries['parity']['equal']}.",
        f"- general quality score equal: {summaries['quality']['scoreEqual']}; task pass/fail vector equal: {summaries['quality'].get('taskVectorEqual')}.",
        f"- safe protocol edge cases: {summaries['safe-protocol']['ok']}; полный protocol edge matrix не запускался из-за baseline hybrid CPU illegal memory access.",
        f"- fallback banner/default: {summaries['fallback']['fallbackBanner']}/{summaries['fallback']['effectiveDefault']}.",
        f"- few-rows grouped observed: {summaries['fewrows']['groupedObserved']}.",
        f"- isolated fused/int8 kernel sanitizer: {summaries['kernel-sanitizer']['ok']}; полный engine sanitizer заблокирован JIT NO_BINARY_FOR_GPU.",
        "",
        "| mode | quality pass_w/total_w | MTP2 pp | MTP2 tg |",
        "|---|---:|---:|---:|",
    ])
    mtp_rows = {row["mode"]: row for row in summaries["mtp"]["rows"]}
    for mode in MODES:
        score = summaries["quality"]["modes"][mode]["score"]
        mtp = mtp_rows[mode]
        lines.append(f"| {mode} | {score['pass_w']}/{score['total_w']} | {mtp['pp']:.2f} | {mtp['tg']:.2f} |")
    lines.extend([
        "",
        "## Ограничения",
        "",
        "- HIP/SYCL не запускались.",
        "- Protocol edge matrix выполнена на 8192 context с `--batch 4`: четыре слота 32768 не влезают в 8 ГиБ VRAM.",
        "- Trace намеренно синхронизирует CUDA events и не смешивается с performance.",
        "- Полный `q36_proto_edge.py` не запускался: baseline hybrid CPU path дал illegal memory access; safe subset прошёл.",
        "- Полный engine compute-sanitizer заблокирован JIT/library API errors; изолированные fused/int8 kernels дали ERROR SUMMARY 0.",
        "- Stage 1 не выбирает auto-policy и не утверждает порог 5%.",
        "",
    ])
    return "\n".join(lines)


def main() -> int:
    head = git("rev-parse", "HEAD").stdout.strip()
    status = git("status", "--porcelain").stdout.strip()
    if head != EXPECTED_HEAD or status:
        raise RuntimeError(f"candidate должен быть чистым D5: head={head}, status={status!r}")
    summaries = {name: load(OUT / f"summary-{name}.json") for name in SUMMARY_NAMES}
    failed = [name for name, value in summaries.items() if not value.get("ok")]
    if failed:
        raise RuntimeError(f"не зелёные summary: {failed}")

    exe = BUILD / "strata-q36.exe"
    source = CANDIDATE / "engine/src/qwen35/q36_engine.cu"
    identity = {
        "head": head,
        "base": BASE,
        "exe": str(exe),
        "exeBytes": exe.stat().st_size,
        "exeSha256": sha(exe),
        "source": "engine/src/qwen35/q36_engine.cu",
        "sourceSha256": sha(source),
        "routeTestBuildCommand": 'cmd.exe /d /c E:\\tmp\\build-q36-route-test.cmd',
        "gpu": gpu_info(),
    }
    target = TASK / "evidence/acceptance"
    copied = []
    for name in SUMMARY_NAMES:
        copied.append(copy_evidence(OUT / f"summary-{name}.json", target / f"summary-{name}.json"))
    copied.append(copy_evidence(OUT / "summary-sanitizer.json", target / "summary-full-engine-sanitizer.json"))
    session_dir = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session")
    for name in ("q35-performance-analysis.json", "q35-stage1-status.json", "q35-sanitizer-blocker.json", "q35-safe-protocol-approved.json", "q35-grouped-retry-provenance.json"):
        copied.append(copy_evidence(session_dir / name, target / name))
    for path in sorted(OUT.glob("*.log")):
        copied.append(copy_evidence(path, target / "logs" / path.name))
    for path in sorted(OUT.glob("quality-*/*.jsonl")):
        copied.append(copy_evidence(path, target / "quality" / path.parent.name / path.name))
    for path in sorted(OUT.glob("quality-*/*.log")):
        copied.append(copy_evidence(path, target / "quality" / path.parent.name / path.name))
    if (OUT / "fewrows-prompts.ids").exists():
        copied.append(copy_evidence(OUT / "fewrows-prompts.ids", target / "fewrows-prompts.ids"))
    copied.append(copy_evidence(OUT / "grouped-160k-retry-task.output", target / "grouped-160k-retry-task.output"))
    for name in ("q35_route_matrix_2026-11-25.py", "q35_route_static_accept_2026-11-25.py", "q36_proto_safe_2026-11-26.py", "build_strata_nommq_2026-11-19.ps1"):
        copied.append(copy_evidence(SCRIPTS / name, target / "scripts" / name))
    copied.append(copy_evidence(pathlib.Path(r"E:/tmp/build-q36-route-test.cmd"), target / "scripts/build-q36-route-test.cmd"))
    copied.append(copy_evidence(pathlib.Path(r"E:/tmp/build-q35-kernel-tests.cmd"), target / "scripts/build-q35-kernel-tests.cmd"))
    workflow_dir = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/optimization-workflows")
    for name in ("Q35-PROTOCOL-BASELINE-h-report.md", "Q35-PROTOCOL-BASELINE-h-report.json",
                 "Q35-PROTOCOL-BASELINE-n-review.md", "Q35-PROTOCOL-BASELINE-n-review.json",
                 "Q35-PROTOCOL-BASELINE-n-rereview.md", "Q35-PROTOCOL-BASELINE-n-rereview.json",
                 "Q35-PROTOCOL-BASELINE-n-stop-rereview.md", "Q35-PROTOCOL-BASELINE-n-stop-rereview.json",
                 "Q35-GROUPED-160K-STALL-h-report.md", "Q35-GROUPED-160K-STALL-h-report.json",
                 "Q35-GROUPED-160K-STALL-n-review.md", "Q35-GROUPED-160K-STALL-n-review.json",
                 "Q35-GROUPED-160K-STALL-n-rereview.md", "Q35-GROUPED-160K-STALL-n-rereview.json",
                 "safe-protocol.patch"):
        copied.append(copy_evidence(workflow_dir / name, target / "workflow" / name))
    build_logs = sorted(BUILD_LOG.glob("*all-final*.log"))
    if not build_logs:
        raise RuntimeError("нет build all-final log")
    copied.append(copy_evidence(build_logs[-1], target / "build-all-final.log"))
    identity["buildLogSha256"] = sha(build_logs[-1])
    (target / "build-identity.json").write_text(json.dumps(identity, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (target / "summary.md").write_text(report_markdown(summaries, identity), encoding="utf-8")

    manifest_path = TASK / "candidate-manifest.json"
    manifest = load(manifest_path)
    manifest["testsBuildGpu"] = "Stage 1 passed: static/trace/parity/sanitizer/fallback/fewrows/protocol/MTP2/quality/raw-performance"
    manifest["acceptance"] = {"status": "STAGE1_RUNTIME_ACCEPTED_WITH_LIMITATIONS", "artifact": "evidence/acceptance/summary.md", "codeTree": "C1 unchanged", "speedProgress": False, "integrationApproved": False, "limitations": ["full protocol edge matrix not-run", "full-engine sanitizer blocked by JIT/library errors", "grouped-160k original stall retained as warning; retry passed"]}
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    decision_path = TASK / "DECISION_RECORD.md"
    decision = decision_path.read_text(encoding="utf-8")
    marker = "- runtime_acceptance:"
    if marker not in decision:
        decision += "- runtime_acceptance: `STAGE1_RUNTIME_ACCEPTED_WITH_LIMITATIONS`; все обязательные Stage 1 summary зелёные, code C1 не изменялся.\n- limitations: full protocol edge matrix не запускался; полный engine sanitizer заблокирован JIT; grouped-160k исходный stall сохранён как warning, retry прошёл.\n- integration: main merge и Stage 2 не выполнялись; требуют отдельного решения.\n"
        decision_path.write_text(decision, encoding="utf-8")

    files = []
    for path in sorted(TASK.rglob("*")):
        if not path.is_file() or path.name in {"evidence-index.json", "PATCH.diff"}:
            continue
        files.append({"path": path.relative_to(TASK).as_posix(), "bytes": path.stat().st_size, "sha256": sha(path)})
    index = load(TASK / "evidence-index.json")
    index["stage"] = "C1+D2+approval+acceptance"
    index["files"] = files
    (TASK / "evidence-index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    code_diff = git("diff", "--name-only", BASE, "HEAD", "--", "engine", "terminal", "tools").stdout.strip()
    diff_check = git("diff", "--check", BASE, "HEAD", "--", ".", ":(exclude)**/*.diff")
    task_files = [str(path) for path in sorted(TASK.rglob("*")) if path.is_file()]
    leak = subprocess.run([str(PYTHON), "-X", "utf8", str(LEAKCHECK), "--prose", *task_files], cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=600)
    (OUT / "finalize-leakcheck.log").write_text(leak.stdout + leak.stderr, encoding="utf-8", errors="replace")
    status_after = git("status", "--porcelain").stdout.splitlines()
    checks = {
        "copied": all(item["ok"] for item in copied),
        "codeDiff": code_diff == "engine/src/qwen35/q36_engine.cu",
        "diffCheck": diff_check.returncode == 0,
        "leakcheck": leak.returncode == 0,
        "onlyTaskDir": bool(status_after) and all(line[3:].startswith("docs/workflow/tasks/Q35-ROUTE-SELECTOR/") for line in status_after),
    }
    report = {"ok": all(checks.values()), "checks": checks, "copied": copied, "indexedFiles": len(files), "identity": identity, "status": status_after}
    (OUT / "finalize-acceptance.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "checks": checks, "copied": len(copied), "indexedFiles": len(files)}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
