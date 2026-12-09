from __future__ import annotations

import ast
import contextlib
import difflib
import hashlib
import importlib.util
import io
import json
import re
import subprocess
import sys
from pathlib import Path

SESSION = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-26_session")
PACKAGE = SESSION / "Q35-PREFIX-CACHE-boundary-fix-package"
GENERATOR = SESSION / "build_q35_prefix_cache_patch_b2.py"
GEOMETRY_RUNNER = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/q35_prefix_cache_geometry_check_2026-11-26.py")
PATCH = SESSION / "Q35-PREFIX-CACHE-BOUNDARY-FIX-PATCH.diff"
BASE_REPO = Path(r"E:/tmp/workflow-q35-prefix-cache")
CANDIDATE_REPO = Path(r"E:/tmp/cand-q35-prefix-cache/engine")
MAIN_REPO = Path(r"C:/Projects/Strata-3060Ti/engine")
WORKFLOW = MAIN_REPO / "tools/workflow/workflow.py"
LEAKCHECK = Path(r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
EVIDENCE = SESSION / "prefix-cache/summary-correctness.json"
LONG_EVIDENCE = SESSION / "prefix-cache/summary-long-dialog.json"
GEOMETRY_EVIDENCE = SESSION / "prefix-cache/summary-geometry-check.json"
GEOMETRY_EVIDENCE_MD = SESSION / "prefix-cache/summary-geometry-check.md"
BASE_SHA = "65cf2573de2cefddc0adb82613f1a7c5b8043189"
CANDIDATE_SHA = "fa38ad2003b474bee425774d17f4a89f1b286c56"
TASK_ID = "Q35-PREFIX-CACHE"


def run(argv: list[str], *, cwd: Path | None = None) -> str:
    result = subprocess.run(argv, cwd=cwd, text=True, encoding="utf-8", errors="strict",
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if result.returncode != 0:
        raise RuntimeError(f"command failed ({result.returncode}): {' '.join(argv)}\n{result.stdout}{result.stderr}")
    return result.stdout


def git(repo: Path, *args: str) -> str:
    return run(["git", "-C", str(repo), *args]).strip()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def file_record(path: Path, label: str) -> dict[str, object]:
    return {"path": label, "sha256": sha256(path), "bytes": path.stat().st_size}


def load_generator() -> tuple[str, dict[str, object]]:
    source = GENERATOR.read_text(encoding="utf-8")
    ast.parse(source)
    ast.parse(GEOMETRY_RUNNER.read_text(encoding="utf-8"))
    namespace: dict[str, object] = {}
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        exec(compile(source, str(GENERATOR), "exec"), namespace)
    return output.getvalue(), namespace


def main() -> int:
    generated, namespace = load_generator()
    files = namespace["files"]
    if not isinstance(files, dict):
        raise RuntimeError("generator files is not a dict")

    patch_text = PATCH.read_text(encoding="utf-8")
    if generated != patch_text:
        raise RuntimeError("generator output differs from session patch")
    if (PACKAGE / "PATCH.diff").read_text(encoding="utf-8") != patch_text:
        raise RuntimeError("package patch differs from session patch")

    for name, pair in files.items():
        old, new = pair
        if not isinstance(old, str) or not isinstance(new, str):
            raise RuntimeError(f"bad generator file pair: {name}")
        expected = new.replace("\r\n", "\n")
        actual = (PACKAGE / name).read_text(encoding="utf-8")
        if actual != expected:
            raise RuntimeError(f"package source differs from generator: {name}")

    run(["git", "-C", str(BASE_REPO), "apply", "--check", "--cached", str(PATCH)])
    run(["git", "-C", str(BASE_REPO), "apply", "--check", "--cached", "--whitespace=error-all", str(PATCH)])
    numstat_text = git(BASE_REPO, "apply", "--numstat", str(PATCH))
    numstat: dict[str, str] = {}
    for line in numstat_text.splitlines():
        added, removed, name = line.split("\t", 2)
        numstat[name] = f"{added}/{removed}"

    for path in PACKAGE.rglob("*.json"):
        json.loads(path.read_text(encoding="utf-8"))

    spec = importlib.util.spec_from_file_location("q35_workflow", WORKFLOW)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load workflow renderer")
    workflow = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(workflow)
    task_dir = PACKAGE / "docs/workflow/tasks" / TASK_ID
    algorithm = workflow.validate_diagram_spec(workflow.read_json(task_dir / "algorithm.json"), TASK_ID)
    rendered = workflow.render_diagram(algorithm)
    if (task_dir / "algorithm-flow.mmd").read_text(encoding="utf-8") != rendered:
        raise RuntimeError("algorithm diagram differs from canonical render")

    q36 = (PACKAGE / "engine/src/qwen35/q36_engine.cu").read_text(encoding="utf-8")
    static_assertions = {
        "checkpointHelperUsedTwice": q36.count("strata::qwen35::checkpoint_chunk_limit(") == 2,
        "variableSuperLoop": "for (int64_t i = 0; i < n;) {" in q36,
        "restorePlacementUnchanged": "if (smp.deterministic) E.restore_placement();" in q36,
        "noPlacementSnapshot": "CheckpointPlacement" not in q36 and "ckpt_restore_placement" not in q36,
        "checkpointPayloadUnchanged": "c.pos = at;" in q36 and "c.rdelta = ss.rdelta;" in q36,
        "resumeLine": 'std::printf("RESUME %zu\\n", reuse);' in q36,
    }
    if not all(static_assertions.values()):
        raise RuntimeError(f"static source assertions failed: {static_assertions}")

    boundary_header = PACKAGE / "engine/include/strata/qwen35/prefix_cache_boundary.hpp"
    if "cuda_runtime.h" in boundary_header.read_text(encoding="utf-8"):
        raise RuntimeError("boundary helper must stay CPU-only")

    candidate_head = git(CANDIDATE_REPO, "rev-parse", "HEAD")
    candidate_status = git(CANDIDATE_REPO, "status", "--porcelain=v1")
    main_head = git(MAIN_REPO, "rev-parse", "HEAD")
    main_status = git(MAIN_REPO, "status", "--porcelain=v1")
    if candidate_head != CANDIDATE_SHA or candidate_status:
        raise RuntimeError("candidate changed during H work")
    if main_status:
        raise RuntimeError("main engine is dirty; H will not attribute or overwrite it")

    package_text_files = [
        PATCH,
        GENERATOR,
        GEOMETRY_RUNNER,
        *[PACKAGE / name for name in files],
        task_dir / "DOC_IMPL.md",
        task_dir / "ACCEPTANCE.md",
        task_dir / "CONTROLLED_CHECK.md",
        task_dir / "controlled-check.json",
        task_dir / "CONTROLLED_CHECK_RESULT.md",
        task_dir / "controlled-check-result.json",
        task_dir / "algorithm.json",
        task_dir / "algorithm-flow.mmd",
    ]
    leak_args = [sys.executable, "-X", "utf8", str(LEAKCHECK), *map(str, package_text_files)]
    leak_result = subprocess.run(leak_args, text=True, encoding="utf-8", errors="strict",
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if leak_result.returncode != 0 or "Чисто." not in leak_result.stdout:
        raise RuntimeError(f"canonical leakcheck failed:\n{leak_result.stdout}{leak_result.stderr}")

    evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    long_evidence = json.loads(LONG_EVIDENCE.read_text(encoding="utf-8"))
    geometry_evidence = json.loads(GEOMETRY_EVIDENCE.read_text(encoding="utf-8"))
    if (geometry_evidence.get("fullStable") is not True or geometry_evidence.get("splitStable") is not True or
            geometry_evidence.get("geometryDiff") is not True or geometry_evidence.get("resumeMatchesSplit") is not True or
            geometry_evidence.get("decision", {}).get("code") != "GEOMETRY_ONLY"):
        raise RuntimeError("controlled check did not prove GEOMETRY_ONLY")
    if (task_dir / "controlled-check-result.json").read_bytes() != GEOMETRY_EVIDENCE.read_bytes():
        raise RuntimeError("packaged controlled-check JSON differs from raw evidence")
    if (task_dir / "CONTROLLED_CHECK_RESULT.md").read_bytes() != GEOMETRY_EVIDENCE_MD.read_bytes():
        raise RuntimeError("packaged controlled-check MD differs from raw evidence")
    geometry_logs = []
    for label, row in geometry_evidence["rows"].items():
        log_path = Path(row["engineLog"])
        if not log_path.is_file() or log_path.stat().st_size == 0:
            raise RuntimeError(f"missing controlled-check engine log: {label}")
        geometry_logs.append(file_record(log_path, f"prefix-cache/{log_path.name}"))
    if evidence.get("metricsOk") is not True or evidence.get("candidateReuseOk") is not False:
        raise RuntimeError("unexpected correctness evidence")
    if evidence.get("equal", {}).get("extension") is not False:
        raise RuntimeError("extension evidence changed")
    if long_evidence.get("tokensEqual") is not True:
        raise RuntimeError("long-dialog evidence changed")

    records = [file_record(PACKAGE / name, name) for name in sorted(files)]
    records.insert(0, file_record(PATCH, "PATCH.diff"))
    manifest = {
        "taskId": TASK_ID,
        "role": "H",
        "date": "2026-11-26",
        "status": "frozen-proposed",
        "verdict": "boundary alignment готов к review A/N; controlled check доказал GEOMETRY_ONLY",
        "refs": {
            "baseSha": BASE_SHA,
            "candidateSha": CANDIDATE_SHA,
            "candidatePath": str(CANDIDATE_REPO),
            "mainObservedSha": main_head,
            "mainChangedByH": False,
            "candidateChangedByH": False,
        },
        "patch": {
            "path": "PATCH.diff",
            "sessionCopy": str(PATCH),
            "sha256": sha256(PATCH),
            "bytes": PATCH.stat().st_size,
            "numstat": numstat,
        },
        "generator": file_record(GENERATOR, "build_q35_prefix_cache_patch_b2.py"),
        "controlledCheckRunner": file_record(GEOMETRY_RUNNER, GEOMETRY_RUNNER.name),
        "files": records,
        "diagnosis": {
            "fullPrefillDeterministicParity": True,
            "extensionResume": 7000,
            "extensionFresh": 500,
            "extensionTokensEqual": False,
            "checkpointPayloadCompleteForTextOnly": True,
            "primaryBlocker": "proven: unaligned checkpoint 7000 changes cold super-chunk geometry",
            "controlledCheckDecision": "GEOMETRY_ONLY",
            "controlledCheckRequired": False,
            "expectedAfterBoundaryAlignment": {"resume": 4096, "fresh": 3404},
            "restorePayloadStatus": "unchanged; R==S proved exact restore for controlled profile",
            "qualityAcceptanceSelected": False,
            "qualityAcceptanceReason": "decoded answers F/S differ",
            "traceArtifact": "boundary-fix checkpoint save/resume trace requires runtime acceptance",
        },
        "evidence": {
            "correctness": file_record(EVIDENCE, "prefix-cache/summary-correctness.json"),
            "longDialog": file_record(LONG_EVIDENCE, "prefix-cache/summary-long-dialog.json"),
            "longDialogResume": long_evidence["candidate"]["resume"],
            "longDialogTtftReductionPct": long_evidence["ttftReductionPct"],
            "geometryCheckJson": file_record(GEOMETRY_EVIDENCE, "prefix-cache/summary-geometry-check.json"),
            "geometryCheckMd": file_record(GEOMETRY_EVIDENCE_MD, "prefix-cache/summary-geometry-check.md"),
            "packagedGeometryJson": file_record(task_dir / "controlled-check-result.json", "docs/workflow/tasks/Q35-PREFIX-CACHE/controlled-check-result.json"),
            "packagedGeometryMd": file_record(task_dir / "CONTROLLED_CHECK_RESULT.md", "docs/workflow/tasks/Q35-PREFIX-CACHE/CONTROLLED_CHECK_RESULT.md"),
            "geometryDecision": geometry_evidence["decision"]["code"],
            "geometryFirstDiff": geometry_evidence["firstDiffFullSplit"],
            "geometryDecodedAnswersEqual": geometry_evidence["decodedAnswersEqual"],
            "geometryEngineLogs": geometry_logs,
        },
        "checks": {
            "generatorAst": "pass",
            "controlledCheckRunnerAst": "pass",
            "controlledCheckRuntime": "completed-by-A",
            "controlledCheckDecision": "GEOMETRY_ONLY",
            "generatorReproducesPatch": True,
            "packageSourcesMatchGenerator": True,
            "patchCopiesIdentical": True,
            "gitApplyCheckAgainstBaseIndex": "pass",
            "whitespaceErrorAll": "pass",
            "algorithmJson": "pass",
            "algorithmDiagramDeterministic": "pass",
            "staticSourceAssertions": static_assertions,
            "canonicalLeakcheck": "pass",
            "candidateUnchanged": True,
            "mainUnchangedByH": True,
        },
        "notRun": {
            "tests": True,
            "build": True,
            "gpuByH": True,
            "modelByH": True,
            "controlledCheck": False,
            "runtime160k": True,
            "runtime200k": True,
            "mtp2": True,
            "image": True,
            "cancel": True,
            "batch": True,
            "resources": True,
            "commits": True,
            "push": True,
            "merge": True,
            "subagents": True,
        },
        "next": "A применяет boundary fix в отдельном candidate, запускает runtime acceptance и передаёт N; restore не патчить",
    }
    manifest_path = PACKAGE / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    report_md = f"""# Q35-PREFIX-CACHE — boundary fix freeze

- Дата: 2026-11-26.
- Роль: H; статус `frozen-proposed`.
- Base: `{BASE_SHA}`.
- Candidate: `{CANDIDATE_SHA}`; H не менял candidate/main.
- Patch: `{PATCH}`.
- SHA-256 patch: `{sha256(PATCH)}`.
- Размер patch: `{PATCH.stat().st_size}` байт.
- Numstat: `{json.dumps(numstat, ensure_ascii=False)}`.
- Manifest: `{manifest_path}`; SHA-256 `{sha256(manifest_path)}`.
- Controlled check JSON: `{GEOMETRY_EVIDENCE}`; SHA-256 `{sha256(GEOMETRY_EVIDENCE)}`.
- Controlled check MD: `{GEOMETRY_EVIDENCE_MD}`; SHA-256 `{sha256(GEOMETRY_EVIDENCE_MD)}`.

## Доказательство

Controlled check завершён A: `fullStable=true`, `splitStable=true`, `geometryDiff=true`, `resumeMatchesSplit=true`, decision `GEOMETRY_ONLY`. R1 использует override token `27326`, S3 использует тот же override; R1 действительно resumes checkpoint `7000` и совпадает с S3. Первое различие F/S — token index `1`; decoded answers различаются.

Restore payload точен: `conv/S/hlast/rdelta/pos` сохраняются и восстанавливаются, KV остаётся в session cells, suffix перезаписывает cells `>= at`, `live/imgs` и будущие checkpoints инвалидируются, D2H/H2D синхронизированы. Спескулятивный placement patch удалён; restore и placement logic не изменяются.

## Выбранный fix

- Prefix-aware chunk limit ограничивает multi-token chunk следующей границей `ckpt_every` только при включённом prefix cache.
- Для profile `4096 = 2 * 2048` primer `7000` создаёт checkpoint `4096`; extension получает `resume=4096`, `fresh=3404` и те же sub-chunk boundaries, что cold `7500`.
- Default-off и VRAM не меняются.
- Quality/answer acceptance не выбран, потому что decoded answers F/S различаются.

## Checks

- Generator AST и воспроизводимость: PASS.
- Package source совпадает с generator: PASS.
- `git apply --check --cached` и whitespace: PASS.
- Algorithm JSON и canonical Mermaid render: PASS.
- Controlled-check evidence побитово совпадает с raw JSON/MD: PASS.
- Canonical leakcheck: PASS.
- Candidate clean на `{CANDIDATE_SHA}`: PASS.
- Main H не менял; observed `{main_head}`.

## Not-run

H не запускал tests/build/GPU. A завершил controlled check F/S/R. Runtime acceptance boundary fix, 160k/200k, MTP2, image, cancel, batch, resources, commits, push и merge не запускались.

## Маршрут

H возвращает frozen-proposed пакет A. A применяет boundary fix в отдельном candidate, запускает runtime acceptance и передаёт N; restore не патчить. Прямой H→N и self-approval запрещены.
"""
    report_path = SESSION / "Q35-PREFIX-CACHE-boundary-fix-report.md"
    report_path.write_text(report_md, encoding="utf-8", newline="\n")

    report_json = {
        "taskId": TASK_ID,
        "role": "H",
        "date": "2026-11-26",
        "status": "frozen-proposed",
        "patch": manifest["patch"],
        "manifest": file_record(manifest_path, "manifest.json"),
        "reportMd": file_record(report_path, report_path.name),
        "diagnosis": manifest["diagnosis"],
        "evidence": manifest["evidence"],
        "checks": manifest["checks"],
        "notRun": manifest["notRun"],
        "next": manifest["next"],
    }
    report_json_path = SESSION / "Q35-PREFIX-CACHE-boundary-fix-report.json"
    report_json_path.write_text(json.dumps(report_json, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    final_files = [PATCH, manifest_path, report_path, report_json_path, GENERATOR, GEOMETRY_RUNNER]
    final_leak = subprocess.run([sys.executable, "-X", "utf8", str(LEAKCHECK), *map(str, final_files)],
                                text=True, encoding="utf-8", errors="strict",
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if final_leak.returncode != 0 or "Чисто." not in final_leak.stdout:
        raise RuntimeError(f"final canonical leakcheck failed:\n{final_leak.stdout}{final_leak.stderr}")

    freeze = {
        "taskId": TASK_ID,
        "status": "frozen-proposed",
        "files": [file_record(path, path.name) for path in final_files],
        "checks": {"canonicalLeakcheckFinal": "pass", "controlledCheck": "completed-by-A", "boundaryRuntime": "not-run"},
    }
    freeze_path = SESSION / "Q35-PREFIX-CACHE-boundary-fix-freeze.json"
    freeze_path.write_text(json.dumps(freeze, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    print(json.dumps({
        "ok": True,
        "patchSha256": sha256(PATCH),
        "patchBytes": PATCH.stat().st_size,
        "manifestSha256": sha256(manifest_path),
        "reportSha256": sha256(report_path),
        "freeze": str(freeze_path),
        "numstat": numstat,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
