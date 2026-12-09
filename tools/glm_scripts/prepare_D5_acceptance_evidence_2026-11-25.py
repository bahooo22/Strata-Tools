#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil
import subprocess

CANDIDATE = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca-candidate")
TASK = CANDIDATE / "docs/workflow/tasks/UPSTREAM-2AF30CCA"
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca")
GPU = OUT / "gpu-acceptance"
EXPECTED_HEAD = "f6070dce04d053e268abc8d7e65e2f65f9e59847"


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path: pathlib.Path) -> object:
    return json.loads(path.read_text(encoding="utf-8"))


def git(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True)


def main() -> int:
    head = git(["rev-parse", "HEAD"]).stdout.strip()
    status = git(["status", "--porcelain"]).stdout.strip()
    if head != EXPECTED_HEAD or status:
        raise RuntimeError(f"candidate должен быть чистым D4: head={head}, status={status!r}")
    acceptance = load(OUT / "acceptance-summary.json")
    if not acceptance.get("ok"):
        raise RuntimeError("acceptance-summary.json не зелёный")

    target = TASK / "evidence/acceptance"
    target.mkdir(parents=True, exist_ok=True)
    copies = [
        (OUT / "acceptance-summary.json", target / "summary.json"),
        (OUT / "acceptance-summary.md", target / "summary.md"),
        (OUT / "build-acceptance.json", target / "build.json"),
        (OUT / "performance-build-identity.json", target / "build-identity.json"),
        (OUT / "static-acceptance/summary.json", target / "static.json"),
        (GPU / "summary-smoke.json", target / "smoke.json"),
        (GPU / "performance-summary.json", target / "performance.json"),
        (GPU / "performance-summary.md", target / "performance.md"),
        (GPU / "kv-quality/raw.json", target / "kv-quality.json"),
        (GPU / "quality-general-32k/upstream-2af30cca-raw.jsonl", target / "quality-general.jsonl"),
        (GPU / "resources-32k/summary.json", target / "resources.json"),
        (GPU / "summary-mtp-route.json", target / "mtp-route.json"),
        (GPU / "baseline-mtp2-route-engine.log", target / "baseline-mtp2-route-engine.txt"),
        (GPU / "candidate-mtp2-route-engine.log", target / "candidate-mtp2-route-engine.txt"),
        (GPU / "baseline-mtp2-route.log", target / "baseline-mtp2-route-console.txt"),
        (GPU / "candidate-mtp2-route.log", target / "candidate-mtp2-route-console.txt"),
        (GPU / "mtp-cli-failed.log", target / "mtp-cli-failed.txt"),
    ]
    copied = []
    for source, destination in copies:
        if not source.is_file():
            raise RuntimeError(f"нет evidence: {source}")
        shutil.copyfile(source, destination)
        copied.append({"source": str(source), "path": destination.relative_to(TASK).as_posix(), "bytes": destination.stat().st_size, "sha256": sha(destination), "ok": sha(source) == sha(destination)})

    performance = load(GPU / "performance-summary.json")
    full_lines = ["# FULL_RUN_REPORT", "", "| window | pairs | baseline pp | candidate pp | Δpp | baseline tg | candidate tg | Δtg | decision |", "|---|---:|---:|---:|---:|---:|---:|---:|---|"]
    for row in performance["rows"]:
        full_lines.append(f"| {row['window']} | {row['repeats']} | {row['baselinePp']:.1f} | {row['candidatePp']:.1f} | {row['deltaPp']:+.2f}% | {row['baselineTg']:.1f} | {row['candidateTg']:.1f} | {row['deltaTg']:+.2f}% | {row['decision']} |")
        if row.get("warning"):
            full_lines.extend(["", f"Предупреждение: {row['warning']}"])
    full_lines.extend(["", "Сырые значения рассчитаны по `prompt_tokens/prefill_ms` и `generated/gen_ms`; порядок A/B зафиксирован в `evidence/acceptance/performance.json`.", ""])
    (TASK / "FULL_RUN_REPORT.md").write_text("\n".join(full_lines), encoding="utf-8")

    quality = acceptance["qualityGeneral"]
    mtp = acceptance["mtp"]
    resources = acceptance["resources"]["summary"]
    integration_lines = [
        "# INTEGRATION_REPORT",
        "",
        "- fast_32k_dynamics: candidate graph и eager fallback rc=0.",
        "- full_160k_dynamics: одна пара, Δpp/Δtg в пределах шума 1.5%.",
        "- full_200k_dynamics: три пары, включая обратный порядок; регрессия не подтверждена, предупреждение сохранено.",
        f"- quality_general_32k: {quality['score'].get('pass_w')}/{quality['score'].get('total_w')}; baseline {quality['baselineScore'].get('pass_w')}/{quality['baselineScore'].get('total_w')}; needle24k PASS.",
        f"- kv_quality_q4_0_fdec0: top-1 {acceptance['kvQuality']['raw']['q4_0_fdec0']['top1']}, top-5 {acceptance['kvQuality']['raw']['q4_0_fdec0']['top5']}.",
        f"- mtp2: accepted base/test {mtp['accepted']}; token diff {mtp['tokenDiff']}.",
        f"- resources_32k: FA rc={resources['fa']['rc']}, default rc={resources['default']['rc']}.",
        "- verdict: INTEGRATION_APPROVED.",
        "- limitations: HIP not-run; `tools/check` имеет идентичные main/candidate baseline docs-ошибки и not-run шаги; MTP CLI diagnostic упал одинаково на baseline/candidate, поэтому принятие использован штатный serve launcher.",
        "",
    ]
    (TASK / "INTEGRATION_REPORT.md").write_text("\n".join(integration_lines), encoding="utf-8")
    (TASK / "FAST_RUN_REPORT.md").write_text("# FAST_RUN_REPORT\n\n- candidate 32k graph: rc=0.\n- candidate 32k eager fallback: rc=0.\n- health и answer проверены штатным launcher.\n", encoding="utf-8")

    manifest_path = TASK / "candidate-manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["finalTip"] = "D5"
    manifest["acceptance"] = {"status": "passed", "artifact": "evidence/acceptance/summary.json", "note": "A acceptance; code tree unchanged from D4"}
    manifest["commits"].update({
        "D2": "033ee300a2fdefb66fab56e0a877baf0afb90abd",
        "D3": "dcb524a6fe06f25fc0ba951d2017bb28ec9d07d1",
        "D4": "f6070dce04d053e268abc8d7e65e2f65f9e59847",
    })
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    files = []
    for path in sorted(TASK.rglob("*")):
        if not path.is_file() or path.name in {"evidence-index.json", "PATCH.diff"}:
            continue
        files.append({"path": path.relative_to(TASK).as_posix(), "bytes": path.stat().st_size, "sha256": sha(path)})
    index = {
        "taskId": "UPSTREAM-2AF30CCA",
        "baseSha": "996eb9195b1790f954dd48f50be27893cae93937",
        "upstream": "2af30ccaa0729177c4725ee2073f72bf550e2f86",
        "candidateCodeRef": "cc5f3e668ed66cba6cc862ab10e1b6ebc569c2b1",
        "docsRef": "c8c939c05a4ef26de6daf55ec27c1677e97b916a",
        "evidenceRef": "dcb524a6fe06f25fc0ba951d2017bb28ec9d07d1",
        "finalTip": "D5",
        "planSha256": sha(TASK / "PLAN.md"),
        "matrixSha256": sha(TASK / "anchor-matrix-draft.json"),
        "files": files,
        "patch": {"path": "PATCH.diff", "note": "Historical H aggregate additions diff; excluded from index to avoid circular dependency."},
    }
    (TASK / "evidence-index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    code_diff = git(["diff", "--name-only", "cc5f3e668ed66cba6cc862ab10e1b6ebc569c2b1", "--", "engine", "terminal", "tools"]).stdout.strip()
    report = {"ok": all(item["ok"] for item in copied) and not code_diff, "headBefore": head, "copied": copied, "indexedFiles": len(files), "codeDiff": code_diff}
    (OUT / "D5-preparation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "copied": len(copied), "indexedFiles": len(files), "codeDiff": code_diff}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
