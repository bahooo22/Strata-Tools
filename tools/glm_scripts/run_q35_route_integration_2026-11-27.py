from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(r"E:/tmp/cand-q35-route-selector-integration")
EXE = pathlib.Path(r"F:/tmp/q35-route-selector-integration-build/strata-q36.exe")
BUILD = pathlib.Path(r"F:/tmp/q35-route-selector-integration-build")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session/route-selector-integration")
MATRIX = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/q35_route_matrix_2026-11-25.py")
PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
MODES = "unset,default,fused,int8,grouped"


def now() -> str:
    return datetime.datetime.now().astimezone().isoformat()


def sha256(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def run(name: str, argv: list[str], ledger: pathlib.Path, cwd: pathlib.Path) -> int:
    started = now()
    result = subprocess.run(argv, cwd=cwd, text=True, encoding="utf-8", errors="replace",
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=3900)
    ended = now()
    log = OUT / f"{name}.console.log"
    log.write_text(result.stdout + result.stderr, encoding="utf-8", errors="replace")
    row = {"name": name, "argv": argv, "cwd": str(cwd), "startedAt": started, "endedAt": ended,
           "rc": result.returncode, "consoleLog": str(log), "consoleSha256": sha256(log)}
    with ledger.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    print(json.dumps(row, ensure_ascii=False), flush=True)
    return result.returncode


def matrix(mode: str, name: str, ledger: pathlib.Path, extra: list[str] | None = None) -> int:
    argv = [str(PYTHON), "-X", "utf8", str(MATRIX), "--exe", str(EXE), "--candidate", str(ROOT),
            "--out", str(OUT), "--mode", mode]
    if mode in {"performance", "trace", "parity", "protocol", "safe-protocol", "mtp", "quality"}:
        argv.extend(["--modes", MODES])
    if extra:
        argv.extend(extra)
    return run(name, argv, ledger, ROOT)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-full", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    ledger = OUT / "integration-ledger.jsonl"
    ledger.write_text("", encoding="utf-8")
    identity = {
        "capturedAt": now(), "candidate": str(ROOT), "head": subprocess.run(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True, capture_output=True, check=True).stdout.strip(),
        "exe": str(EXE), "exeSha256": sha256(EXE), "buildDir": str(BUILD), "modes": MODES.split(","),
    }
    (OUT / "integration-identity.json").write_text(json.dumps(identity, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    ctest = PYTHON.parent / "ctest.exe"
    route_build = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/build-q36-route-test-integration-2026-11-27.cmd")
    results = {
        "route-test-build": run("route-test-build", ["cmd.exe", "/d", "/c", str(route_build)], ledger, BUILD),
        "route-test": run("route-test", [str(BUILD / "q36_prompt_route_test.exe")], ledger, BUILD),
        "ctest-route": run("ctest-route", [str(ctest), "--test-dir", str(BUILD), "-R", "q36_prompt_route_test", "--output-on-failure"], ledger, BUILD),
        "matrix-selftest": matrix("selftest", "matrix-selftest", ledger),
    }
    if not args.skip_full:
        results["performance"] = matrix("performance", "performance", ledger)
    results["parity"] = matrix("parity", "parity", ledger)
    results["fallback"] = matrix("fallback", "fallback", ledger)
    results["fewrows"] = matrix("fewrows", "fewrows", ledger)
    results["safe-protocol"] = matrix("safe-protocol", "safe-protocol", ledger)
    results["mtp"] = matrix("mtp", "mtp", ledger)
    results["quality"] = matrix("quality", "quality", ledger)
    report = {"ok": all(rc == 0 for rc in results.values()), "results": results,
              "fullPerformanceRun": not args.skip_full, "finishedAt": now(),
              "notRun": ["full q36_proto_edge.py: baseline hybrid CPU illegal memory access",
                         "full engine sanitizer: baseline JIT NO_BINARY_FOR_GPU",
                         "N integration review, merge and push"]}
    (OUT / "integration-result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False), flush=True)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
