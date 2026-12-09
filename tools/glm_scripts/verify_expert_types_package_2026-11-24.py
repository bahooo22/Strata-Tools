#!/usr/bin/env python3
"""Независимая проверка полного expert-пакета на разреженных archive-копиях."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path


for stream in (sys.stdout, sys.stderr):
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure is not None:
        reconfigure(encoding="utf-8")


EXPECTED_FILES = {
    "engine/CMakeLists.txt",
    "engine/cmake/strata_gpu_engine.cmake",
    "engine/src/kernels/cuda/iq_kernels.cu",
    "engine/src/kernels/iq_multi_parity.cpp",
    "engine/src/kernels/native_grouped_parity.cpp",
    "engine/tests/cuda/nvfp4_decode_sm120_test.cpp",
    "terminal/strata_control/q36_types.py",
    "terminal/tests/terminal/test_q36_types.py",
    "terminal/tools/qwen4_intake.py",
}
ARCHIVE_PATHS = sorted(EXPECTED_FILES | {
    "engine/src/kernels/cuda/native_mmvq.cu",
    "engine/src/kernels/native_expert_parity.cpp",
    "engine/src/qwen35/q36_engine.cu",
    "terminal/strata_control",
    "terminal/tests/terminal",
    "terminal/tools/gguf_reader.py",
    "tools/packaging/build_cuda_linux.sh",
})
CTEST_FILES = {"engine/CMakeLists.txt", "engine/cmake/strata_gpu_engine.cmake"}
PAIRS = ("q3_K/q3_K", "q2_K/q2_K", "iq3_xxs/q2_K", "iq3_s/q2_K")
FINAL_SHA256 = "bf19d55dc7ba600f5ef621b4ecace234524129e910badb2bffa8dbe69ec7f11c"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(argv: list[str], cwd: Path | None = None) -> dict:
    proc = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return {"argv": argv, "rc": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr}


def extract_archive(repo: Path, ref: str, destination: Path) -> None:
    proc = subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", ref, "--", *ARCHIVE_PATHS], capture_output=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr.decode("utf-8", "replace"))
    with tarfile.open(fileobj=io.BytesIO(proc.stdout), mode="r:") as archive:
        archive.extractall(destination, filter="data")


def prepare(repo: Path, ref: str, destination: Path) -> str:
    extract_archive(repo, ref, destination)
    init = run(["git", "init", "-q"], destination)
    add = run(["git", "add", "-A"], destination)
    if init["rc"] or add["rc"]:
        raise RuntimeError(json.dumps({"init": init, "add": add}, ensure_ascii=False))
    native_path = destination / "engine/src/kernels/native_expert_parity.cpp"
    return hashlib.sha256(native_path.read_bytes()).hexdigest()


def numstat(text: str) -> tuple[set[str], int, int]:
    names: set[str] = set()
    added = 0
    deleted = 0
    for line in text.splitlines():
        parts = line.split("\t", 2)
        if len(parts) != 3:
            continue
        plus, minus, name = parts
        names.add(name)
        added += int(plus)
        deleted += int(minus)
    return names, added, deleted


def check_ctest_text(work: Path, ctest_patch: Path) -> dict:
    cmake = (work / "engine/CMakeLists.txt").read_text(encoding="utf-8")
    gpu = (work / "engine/cmake/strata_gpu_engine.cmake").read_text(encoding="utf-8")
    patch = ctest_patch.read_text(encoding="utf-8")
    block_match = re.search(
        r"foreach\(_pair q3_K/q3_K q2_K/q2_K iq3_xxs/q2_K iq3_s/q2_K\)(.*?)endforeach\(\)",
        cmake,
        re.S,
    )
    block = block_match.group(1) if block_match else ""
    checks = {
        "syntheticLoopPresentOnce": cmake.count("foreach(_pair q3_K/q3_K q2_K/q2_K iq3_xxs/q2_K iq3_s/q2_K)") == 1,
        "syntheticLoopUsesPair": 'string(REPLACE "/" "_" _name "${_pair}")' in block,
        "syntheticLoopUsesSynthetic": "add_test(NAME native_expert_parity_${_name} COMMAND native_expert_parity --synthetic ${_pair})" in block,
        "syntheticTimeout180": "TIMEOUT 180" in block,
        "syntheticEnvironment": 'ENVIRONMENT "Q4KQ_PARITY_EMBD=2048;Q4KQ_PARITY_FF=512"' in block,
        "sub8OffTestPresentOnce": gpu.count("add_test(NAME native_grouped_parity_down_sub8_off COMMAND native_grouped_parity)") == 1,
        "sub8OffEnvironment": 'set_tests_properties(native_grouped_parity_down_sub8_off PROPERTIES ENVIRONMENT "STRATA_DOWN_SUB8=0")' in gpu,
        "mode8NotAdded": "STRATA_EXP_MODE=8" not in patch,
    }
    return {"checks": checks, "passed": all(checks.values()), "pairs": list(PAIRS), "timeout": 180}


def verify_ref(repo: Path, ref: str, label: str, store: Path, scripts: Path, combined: Path, ctest: Path, final: Path) -> dict:
    resolved = run(["git", "-C", str(repo), "rev-parse", ref])["stdout"].strip()
    with tempfile.TemporaryDirectory(prefix=f"expert-types-{label}-") as temp:
        root = Path(temp)
        work = root / "final"
        baseline_blob = prepare(repo, resolved, work)
        final_check = run(["git", "apply", "--check", str(final)], work)
        final_apply = run(["git", "apply", str(final)], work)
        diff_check = run(["git", "diff", "--check"], work)
        changed = run(["git", "diff", "--name-only"], work)
        stats = run(["git", "diff", "--numstat"], work)
        final_diff = run(["git", "diff", "--binary"], work)
        names, added, deleted = numstat(stats["stdout"])

        checker_json = store / f"expert-types-complete-check-{label}-2026-11-24.json"
        checker = run([sys.executable, str(scripts / "check_expert_types_full.py"), "--repo", str(work), "--json", str(checker_json)])
        mirror = run(
            [sys.executable, "-m", "unittest", "tests.terminal.test_q36_types.MirrorEqualsTheEngine.test_the_type_sets_are_the_cuda_sources"],
            work / "terminal",
        )
        ctest_static = check_ctest_text(work, ctest)
        native_path = work / "engine/src/kernels/native_expert_parity.cpp"
        native_raw = hashlib.sha256(native_path.read_bytes()).hexdigest()

        sequential = root / "sequential"
        prepare(repo, resolved, sequential)
        combined_check = run(["git", "apply", "--check", str(combined)], sequential)
        combined_apply = run(["git", "apply", str(combined)], sequential)
        ctest_check = run(["git", "apply", "--check", str(ctest)], sequential)
        ctest_apply = run(["git", "apply", str(ctest)], sequential)
        sequential_diff = run(["git", "diff", "--binary"], sequential)

        checks = {
            "finalApplyCheck": final_check["rc"] == 0,
            "finalApply": final_apply["rc"] == 0,
            "diffCheck": diff_check["rc"] == 0,
            "expectedFilesExact": names == EXPECTED_FILES,
            "numstat": added == 224 and deleted == 25,
            "expertChecker": checker["rc"] == 0,
            "q36Mirror": mirror["rc"] == 0,
            "nativeExpertParityUnchanged": baseline_blob == native_raw,
            "ctestStatic": ctest_static["passed"],
            "combinedApplyCheck": combined_check["rc"] == 0,
            "combinedApply": combined_apply["rc"] == 0,
            "ctestApplyCheckOverCombined": ctest_check["rc"] == 0,
            "ctestApply": ctest_apply["rc"] == 0,
            "sequentialEqualsFinal": sequential_diff["stdout"] == final_diff["stdout"],
        }
        return {
            "label": label,
            "ref": ref,
            "resolved": resolved,
            "checks": checks,
            "passed": all(checks.values()),
            "changedFiles": sorted(names),
            "missingFiles": sorted(EXPECTED_FILES - names),
            "unexpectedFiles": sorted(names - EXPECTED_FILES),
            "numstat": {"added": added, "deleted": deleted},
            "nativeExpertParityBaselineSha256": baseline_blob,
            "nativeExpertParityWorkSha256": native_raw,
            "commands": {
                "finalCheck": final_check,
                "finalApply": final_apply,
                "diffCheck": diff_check,
                "changed": changed,
                "numstat": stats,
                "checker": checker,
                "mirror": mirror,
                "combinedCheck": combined_check,
                "combinedApply": combined_apply,
                "ctestCheck": ctest_check,
                "ctestApply": ctest_apply,
            },
            "ctestStatic": ctest_static,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Проверка полного expert-пакета на HEAD и main")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--head", default="3a44a352aac04efcdc1a2c101835cdfeccd1bbd7")
    parser.add_argument("--main", default="main")
    args = parser.parse_args()

    scripts = Path(__file__).resolve().parent
    combined = args.store / "expert-types-combined-2026-11-24.patch"
    ctest = args.store / "helper-tests-ctest-registration-2026-11-24.patch"
    final = args.store / "helper-tests-final-with-ctest-2026-11-24.patch"
    final_hash = sha256(final)
    ctest_numstat = run(["git", "apply", "--numstat", str(ctest)], args.repo)
    ctest_names, _, _ = numstat(ctest_numstat["stdout"])
    results = [
        verify_ref(args.repo, args.head, "head", args.store, scripts, combined, ctest, final),
        verify_ref(args.repo, args.main, "main", args.store, scripts, combined, ctest, final),
    ]
    report = {
        "status": "ok" if final_hash == FINAL_SHA256 and all(item["passed"] for item in results) else "failed",
        "repo": str(args.repo),
        "finalPatch": {"name": final.name, "bytes": final.stat().st_size, "sha256": final_hash, "expectedSha256": FINAL_SHA256},
        "combinedPatch": {"name": combined.name, "bytes": combined.stat().st_size, "sha256": sha256(combined)},
        "ctestPatch": {
            "name": ctest.name,
            "bytes": ctest.stat().st_size,
            "sha256": sha256(ctest),
            "changedFiles": sorted(ctest_names),
            "onlyExpectedFiles": ctest_names == CTEST_FILES,
            "numstatRc": ctest_numstat["rc"],
        },
        "results": results,
    }
    json_path = args.store / "expert-types-complete-check-2026-11-24.json"
    log_path = args.store / "expert-types-complete-check-2026-11-24.log"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    lines = [
        f"STATUS={report['status']}",
        f"FINAL_SHA256={final_hash}",
        f"FINAL_BYTES={report['finalPatch']['bytes']}",
        f"CTEST_SHA256={report['ctestPatch']['sha256']}",
        f"CTEST_FILES={','.join(report['ctestPatch']['changedFiles'])}",
    ]
    for item in results:
        prefix = item["label"].upper()
        lines.append(f"{prefix}_REF={item['resolved']}")
        lines.append(f"{prefix}_PASSED={str(item['passed']).lower()}")
        lines.append(f"{prefix}_NUMSTAT=+{item['numstat']['added']}/-{item['numstat']['deleted']}")
        lines.append(f"{prefix}_FILES={len(item['changedFiles'])}")
        for name, ok in item["checks"].items():
            lines.append(f"{prefix}_{name}={'ok' if ok else 'FAIL'}")
    log_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
