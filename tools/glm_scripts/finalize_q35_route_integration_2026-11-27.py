from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess

CANDIDATE = pathlib.Path(r"E:/tmp/cand-q35-route-selector-integration")
TASK = CANDIDATE / "docs/workflow/tasks/Q35-ROUTE-SELECTOR"
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session/route-selector-integration")
BUILD = pathlib.Path(r"F:/tmp/q35-route-selector-integration-build")
PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
LEAKCHECK = pathlib.Path(r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
RUNTIME_BUILD_HEAD = "d33a274be0868ee0aa5f05828351629190112434"
EVIDENCE_BASE_HEAD = "90d9cfd65bb26f42665d84716a78c13dba47c4c0"
EXPECTED_HEAD = EVIDENCE_BASE_HEAD
BASE = "34bd46b86641d4fe34b3ab523e31b816718347e1"
INTEGRATION_CODE_COMMIT = "2af1bd575fa580f2055783550d9825860455fb7d"
HISTORICAL_BASE = "65cf2573de2cefddc0adb82613f1a7c5b8043189"
HISTORICAL_CODE_COMMIT = "0c3da4e785327e110899005f976ab37b9b923cd3"
MODES = ("unset", "default", "fused", "int8", "grouped")
SUMMARIES = ("selftest", "performance", "parity", "fallback", "fewrows", "safe-protocol", "mtp", "quality")


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: pathlib.Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def git(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True)


def copy(source: pathlib.Path, destination: pathlib.Path) -> dict[str, object]:
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, destination)
    return {"source": str(source), "path": destination.relative_to(TASK).as_posix(),
            "bytes": destination.stat().st_size, "sha256": sha(destination), "ok": sha(source) == sha(destination)}


def gpu_info() -> dict[str, str]:
    result = subprocess.run(["nvidia-smi", "--query-gpu=name,driver_version,memory.total", "--format=csv,noheader"],
                            text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=30)
    return {"raw": result.stdout.strip(), "rc": str(result.returncode)}


def integration_refs() -> dict[str, str]:
    return {
        "runtimeBuildHead": RUNTIME_BUILD_HEAD,
        "evidenceBaseHead": EVIDENCE_BASE_HEAD,
        "baseMain": BASE,
        "integrationCodeCommit": INTEGRATION_CODE_COMMIT,
        "historicalContentLabel": "C1+D2",
        "historicalBase": HISTORICAL_BASE,
        "historicalCodeCommit": HISTORICAL_CODE_COMMIT,
        "reviewTipPolicy": "Фактический immutable review tip передаётся в N request отдельно; docs-only closure commit не меняет runtime/code.",
    }


def markdown(summaries: dict[str, dict[str, object]], identity: dict[str, object]) -> str:
    lines = [
        "# Q35-ROUTE-SELECTOR — Stage 1 integration acceptance",
        "",
        f"- runtime/build HEAD: `{RUNTIME_BUILD_HEAD}`.",
        f"- evidence base HEAD: `{EVIDENCE_BASE_HEAD}`; docs-only closure review tip передаётся отдельно.",
        f"- base/main: `{BASE}`; integration code commit: `{INTEGRATION_CODE_COMMIT}`.",
        f"- historical C1 content-label `C1+D2`: base `{HISTORICAL_BASE}`, code `{HISTORICAL_CODE_COMMIT}`.",
        f"- executable SHA-256: `{identity['exeSha256']}`.",
        "- Verdict: `STAGE1_INTEGRATION_RUNTIME_ACCEPTED_PENDING_N`; merge/push/Stage 2 not performed.",
        "- Performance is descriptive; Stage 1 does not claim speed progress.",
        "",
        "| Check | Result |",
        "|---|---|",
    ]
    for name in SUMMARIES:
        lines.append(f"| `{name}` | {'PASS' if summaries[name].get('ok') else 'FAIL'} |")
    lines.extend(["", "## Performance", "", "| window | mode | pp | tg | prefill_ms | gen_ms |", "|---|---|---:|---:|---:|---:|"])
    for row in summaries["performance"]["rows"]:
        lines.append(f"| {row['window']} | {row['mode']} | {row['pp']:.2f} | {row['tg']:.2f} | {row['prefillMs']} | {row['genMs']} |")
    lines.extend(["", "## Quality and MTP", "", f"- exact greedy parity: {summaries['parity']['equal']}.",
                  f"- quality score equal: {summaries['quality']['scoreEqual']}.",
                  f"- safe protocol: {summaries['safe-protocol']['ok']}.",
                  f"- fallback banner/default: {summaries['fallback']['fallbackBanner']}/{summaries['fallback']['effectiveDefault']}.",
                  f"- few-rows grouped observed: {summaries['fewrows']['groupedObserved']}.", "",
                  "| mode | quality pass_w/total_w | MTP2 pp | MTP2 tg |", "|---|---:|---:|---:|"])
    mtp_rows = {row["mode"]: row for row in summaries["mtp"]["rows"]}
    for mode in MODES:
        score = summaries["quality"]["modes"][mode]["score"]
        mtp = mtp_rows[mode]
        lines.append(f"| {mode} | {score['pass_w']}/{score['total_w']} | {mtp['pp']:.2f} | {mtp['tg']:.2f} |")
    lines.extend(["", "## Limitations", "",
                  "- Full `q36_proto_edge.py` not run: baseline hybrid CPU illegal memory access; safe subset passed.",
                  "- Full engine sanitizer not run: baseline JIT `NO_BINARY_FOR_GPU`; prior isolated kernel sanitizer evidence remains in C1 package.",
                  "- HIP/SYCL not run.",
                  "- N integration review, merge and push pending.", ""])
    return "\n".join(lines)


def main() -> int:
    head = git("rev-parse", "HEAD").stdout.strip()
    status_lines = git("status", "--porcelain").stdout.splitlines()
    if head != EXPECTED_HEAD or (status_lines and not all(line[3:].startswith("docs/workflow/tasks/Q35-ROUTE-SELECTOR/") for line in status_lines)):
        raise RuntimeError(f"candidate must be clean or task-local {EXPECTED_HEAD}: head={head}, status={status_lines!r}")
    (TASK / ".gitattributes").write_bytes(b"* -text\n")
    integration = load(OUT / "integration-result.json")
    if integration.get("ok") is not True or integration.get("fullPerformanceRun") is not True:
        raise RuntimeError("integration result is not a full green run")
    summaries = {name: load(OUT / f"summary-{name}.json") for name in SUMMARIES}
    failed = [name for name, value in summaries.items() if not value.get("ok")]
    if failed:
        raise RuntimeError(f"non-green summaries: {failed}")
    identity = {
        **integration_refs(), "exe": str(BUILD / "strata-q36.exe"),
        "exeBytes": (BUILD / "strata-q36.exe").stat().st_size,
        "exeSha256": sha(BUILD / "strata-q36.exe"),
        "source": "engine/src/qwen35/q36_engine.cu",
        "sourceSha256": sha(CANDIDATE / "engine/src/qwen35/q36_engine.cu"),
        "gpu": gpu_info(), "buildLogSha256": sha(OUT / "build-all-all-final.log"),
    }
    target = TASK / "evidence/integration-2026-11-27"
    copied = []
    for name in SUMMARIES:
        copied.append(copy(OUT / f"summary-{name}.json", target / f"summary-{name}.json"))
    for name in ("integration-identity.json", "integration-result.json", "integration-ledger.jsonl"):
        copied.append(copy(OUT / name, target / name))
    excluded = {f"summary-{name}.json" for name in SUMMARIES}
    excluded.update({"integration-identity.json", "integration-result.json", "integration-ledger.jsonl", "build-all-all-final.log"})
    for path in sorted(OUT.rglob("*")):
        if not path.is_file() or path.name.startswith("finalize-"):
            continue
        relative = path.relative_to(OUT)
        if relative.as_posix() in excluded:
            continue
        copied.append(copy(path, target / "raw" / relative))
    for name in ("q35_route_matrix_2026-11-25.py", "q36_proto_safe_2026-11-26.py",
                 "run_one_160k_2026-11-20.py", "hard_suite_2026-11-22.py",
                 "build_strata_nommq_2026-11-19.ps1", "run_q35_route_integration_2026-11-27.py",
                 "finalize_q35_route_integration_2026-11-27.py", "build-q36-route-test-integration-2026-11-27.cmd"):
        copied.append(copy(pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts") / name,
                           target / "scripts" / name))
    copied.append(copy(OUT / "build-all-all-final.log", target / "build-all-final.log"))
    (target / "build-identity.json").write_text(json.dumps(identity, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (target / "summary.md").write_text(markdown(summaries, identity), encoding="utf-8")
    (TASK / "INTEGRATION_REPORT.md").write_text(
        "# INTEGRATION_REPORT\n\n"
        f"- runtime/build HEAD: `{RUNTIME_BUILD_HEAD}`; evidence base HEAD: `{EVIDENCE_BASE_HEAD}`.\n"
        f"- base/main: `{BASE}`; integration code commit: `{INTEGRATION_CODE_COMMIT}` unchanged.\n"
        f"- historical C1 content-label `C1+D2`: base `{HISTORICAL_BASE}`, code `{HISTORICAL_CODE_COMMIT}`.\n"
        "- docs-only closure review tip передаётся в N request отдельно; runtime/code не меняются.\n"
        f"- executable SHA-256: `{identity['exeSha256']}`.\n"
        "- clean build/hygiene/markers: PASS.\n"
        "- route test/ctest: PASS.\n"
        "- full performance 15/15, parity, fallback, few-rows, safe protocol, MTP2 and quality: PASS.\n"
        "- verdict: `STAGE1_INTEGRATION_RUNTIME_ACCEPTED_PENDING_N`.\n"
        "- evidence: `evidence/integration-2026-11-27/`.\n"
        "- merge/push/Stage 2 not performed; N integration review pending.\n", encoding="utf-8")
    (TASK / "FAST_RUN_REPORT.md").write_text(
        "# FAST_RUN_REPORT\n\n- window: 32k\n- runs: 5 modes (`unset/default/fused/int8/grouped`) on integration executable\n"
        "- result: PASS; exact parity, fallback, few-rows, safe protocol, MTP2 and quality green\n"
        "- raw: `evidence/integration-2026-11-27/`\n", encoding="utf-8")
    full_lines = ["# FULL_RUN_REPORT.md", "", "| window | mode | pp | tg | decision |", "|---|---|---:|---:|---|"]
    for row in summaries["performance"]["rows"]:
        if row["window"] != "32k":
            full_lines.append(f"| {row['window']} | {row['mode']} | {row['pp']:.2f} | {row['tg']:.2f} | descriptive |")
    full_lines.extend(["", "Stage 1 does not claim speed progress; comparison uses identical window/profile and trace off.", ""])
    (TASK / "FULL_RUN_REPORT.md").write_text("\n".join(full_lines), encoding="utf-8")
    manifest_path = TASK / "candidate-manifest.json"
    manifest = load(manifest_path)
    manifest["integration"] = integration_refs()
    manifest["testsBuildGpu"] = "Stage 1 integration passed: clean build/route test/ctest/performance 15/15/parity/fallback/fewrows/safe-protocol/MTP2/quality"
    manifest["acceptance"] = {
        "status": "STAGE1_INTEGRATION_RUNTIME_ACCEPTED_PENDING_N",
        "artifact": "evidence/integration-2026-11-27/summary.md",
        "codeTree": "C1 unchanged",
        "speedProgress": False,
        "integrationApproved": False,
        "limitations": [
            "full protocol edge matrix not-run",
            "full-engine sanitizer blocked by JIT/library errors",
            "grouped-160k original stall retained as warning; retry passed",
            "performance descriptive; short decode 3-4 tokens",
            "Stage 2 NO_GO; Stage 1 merge requires separate manual-fused decision",
        ],
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    decision_path = TASK / "DECISION_RECORD.md"
    decision = decision_path.read_text(encoding="utf-8")
    marker = "- integration_runtime:"
    if marker not in decision:
        decision += ("- integration_runtime: `STAGE1_INTEGRATION_RUNTIME_ACCEPTED_PENDING_N`; clean build, route test, full matrix, parity, fallback, few-rows, safe protocol, MTP2 и quality PASS.\n"
                     "- integration_limits: full protocol edge matrix и full engine sanitizer not-run по baseline blockers; HIP/SYCL not-run.\n"
                     "- integration_next: постоянный N read-only review; merge/push/Stage 2 не выполнялись.\n")
    refs_marker = "- integration_refs:"
    if refs_marker not in decision:
        decision += (f"- integration_refs: runtime/build HEAD `{RUNTIME_BUILD_HEAD}`; evidence base HEAD `{EVIDENCE_BASE_HEAD}`; base/main `{BASE}`; integration code `{INTEGRATION_CODE_COMMIT}`; historical C1 base `{HISTORICAL_BASE}`/code `{HISTORICAL_CODE_COMMIT}`.\n"
                     "- integration_review_tip: фактический immutable docs-only closure HEAD передаётся в N request отдельно; runtime/code не меняются.\n")
    decision_path.write_text(decision, encoding="utf-8")
    files = []
    for path in sorted(TASK.rglob("*")):
        if not path.is_file() or path.name in {"evidence-index.json", "PATCH.diff"}:
            continue
        files.append({"path": path.relative_to(TASK).as_posix(), "bytes": path.stat().st_size, "sha256": sha(path)})
    index = load(TASK / "evidence-index.json")
    index["stage"] = "C1+D2+approval+acceptance+integration-2026-11-27+refs-closure"
    index["integration"] = integration_refs()
    index["files"] = files
    (TASK / "evidence-index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    code_diff = git("diff", "--name-only", BASE, "HEAD", "--", "engine", "terminal", "tools").stdout.strip()
    diff_check = git("-c", "core.whitespace=cr-at-eol", "diff", "--check", BASE, "--", "engine", "terminal", "tools",
                     "docs/workflow/tasks/Q35-ROUTE-SELECTOR/INTEGRATION_REPORT.md",
                     "docs/workflow/tasks/Q35-ROUTE-SELECTOR/FAST_RUN_REPORT.md",
                     "docs/workflow/tasks/Q35-ROUTE-SELECTOR/FULL_RUN_REPORT.md",
                     "docs/workflow/tasks/Q35-ROUTE-SELECTOR/DECISION_RECORD.md",
                     "docs/workflow/tasks/Q35-ROUTE-SELECTOR/candidate-manifest.json",
                     "docs/workflow/tasks/Q35-ROUTE-SELECTOR/evidence-index.json",
                     "docs/workflow/tasks/Q35-ROUTE-SELECTOR/.gitattributes",
                     "docs/workflow/tasks/Q35-ROUTE-SELECTOR/evidence/integration-2026-11-27/summary.md")
    task_files = [str(path) for path in sorted(TASK.rglob("*")) if path.is_file()]
    leak_outputs = []
    leak_rc = 0
    for offset in range(0, len(task_files), 64):
        batch = task_files[offset:offset + 64]
        leak_outputs.append(f"=== batch {offset // 64 + 1}: {len(batch)} files ===\n")
        result = subprocess.run([str(PYTHON), "-X", "utf8", str(LEAKCHECK), "--prose", *batch], cwd=CANDIDATE,
                                text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=600)
        leak_outputs.append(result.stdout + result.stderr)
        leak_rc = max(leak_rc, result.returncode)
    (OUT / "finalize-leakcheck.log").write_text("".join(leak_outputs), encoding="utf-8", errors="replace")
    status_after = git("status", "--porcelain").stdout.splitlines()
    checks = {
        "copied": all(item["ok"] for item in copied),
        "codeDiff": code_diff == "engine/src/qwen35/q36_engine.cu",
        "diffCheck": diff_check.returncode == 0,
        "leakcheck": leak_rc == 0,
        "onlyTaskDir": bool(status_after) and all(line[3:].startswith("docs/workflow/tasks/Q35-ROUTE-SELECTOR/") for line in status_after),
    }
    report = {"ok": all(checks.values()), "checks": checks, "copied": copied, "indexedFiles": len(files),
              "identity": identity, "status": status_after}
    (OUT / "finalize-integration.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "checks": checks, "copied": len(copied), "indexedFiles": len(files)}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
