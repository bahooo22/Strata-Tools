#!/usr/bin/env python3
"""Последовательная GPU-приёмка routed-expert типов 10/11/18/21."""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

import psutil

for stream in (sys.stdout, sys.stderr):
    reconfigure = getattr(stream, "reconfigure", None)
    if reconfigure:
        reconfigure(encoding="utf-8")


def barrier() -> dict:
    processes = [p.info["name"] for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower().startswith("strata")]
    memory = psutil.virtual_memory()
    probe = subprocess.run(
        ["nvidia-smi", "--query-compute-apps=pid,process_name,used_memory", "--format=csv,noheader"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    apps = [line.strip() for line in probe.stdout.splitlines() if line.strip()]
    result = {
        "strataProcesses": processes,
        "ramAvailableGiB": round(memory.available / (1 << 30), 2),
        "gpuProbeRc": probe.returncode,
        "gpuComputeApps": apps,
    }
    if processes or memory.available < 20 * (1 << 30) or probe.returncode or apps:
        raise RuntimeError("барьер RAM/VRAM не пройден: " + json.dumps(result, ensure_ascii=False))
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="GPU-приёмка полного routed-expert пакета")
    parser.add_argument("--build", type=pathlib.Path, required=True)
    parser.add_argument("--store", type=pathlib.Path, required=True)
    parser.add_argument("--ctest", default="")
    parser.add_argument("--only", default="", help="запускать только перечисленные case через запятую")
    parser.add_argument("--summary", default="expert-types-runtime-summary.json")
    args = parser.parse_args()
    args.store.mkdir(parents=True, exist_ok=True)
    ctest = args.ctest or shutil.which("ctest")
    if not ctest:
        cache = (args.build / "CMakeCache.txt").read_text(encoding="utf-8", errors="replace")
        import re
        match = re.search(r"^CMAKE_COMMAND:INTERNAL=(.+)$", cache, re.M)
        if match:
            candidate = pathlib.Path(match.group(1)).with_name("ctest.exe")
            if candidate.is_file():
                ctest = str(candidate)
    if not ctest:
        raise RuntimeError("ctest не найден")
    exe = lambda name: args.build / (name + ".exe")

    cases = [
        ("ctest-new", [ctest, "--test-dir", str(args.build), "--output-on-failure", "-R",
                       r"^(native_expert_parity_(q3_K_q3_K|q2_K_q2_K|iq3_xxs_q2_K|iq3_s_q2_K)|native_grouped_parity_down_sub8_off)$"], {}),
        ("grouped-default", [str(exe("native_grouped_parity"))], {}),
        ("grouped-sub8-off", [str(exe("native_grouped_parity"))], {"STRATA_DOWN_SUB8": "0"}),
        ("grouped-sub8-on", [str(exe("native_grouped_parity"))], {"STRATA_DOWN_SUB8": "1"}),
        ("grouped-mode0", [str(exe("native_grouped_parity"))], {"STRATA_EXP_MODE": "0"}),
        ("grouped-mode8", [str(exe("native_grouped_parity"))], {"STRATA_EXP_MODE": "8"}),
        ("mmvq-default", [str(exe("iq_multi_parity"))], {}),
        ("mmvq-kq-split", [str(exe("iq_multi_parity"))], {"STRATA_KQ_SPLIT": "1"}),
        ("sm120", [str(exe("nvfp4_decode_sm120_test"))], {}),
    ]
    if args.only:
        selected = {name.strip() for name in args.only.split(",") if name.strip()}
        unknown = selected - {case[0] for case in cases}
        if unknown:
            raise RuntimeError("неизвестные case: " + ", ".join(sorted(unknown)))
        cases = [case for case in cases if case[0] in selected]
    needed = set()
    for name, _, _ in cases:
        if name.startswith("grouped-"):
            needed.add("native_grouped_parity")
        elif name.startswith("mmvq-"):
            needed.add("iq_multi_parity")
        elif name == "sm120":
            needed.add("nvfp4_decode_sm120_test")
        elif name == "ctest-new":
            needed.update(("native_grouped_parity", "native_expert_parity"))
    missing = [str(exe(name)) for name in sorted(needed) if not exe(name).is_file()]
    if missing:
        raise RuntimeError("нет бинарников: " + ", ".join(missing))
    rows = []
    for name, argv, extra in cases:
        before = barrier()
        env = os.environ.copy()
        env.update(extra)
        started = time.monotonic()
        proc = subprocess.run(argv, cwd=args.build, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=900)
        seconds = round(time.monotonic() - started, 3)
        log = args.store / f"expert-types-runtime-{name}.log"
        log.write_text(proc.stdout + proc.stderr, encoding="utf-8", newline="\n")
        row = {"name": name, "argv": argv, "env": extra, "rc": proc.returncode,
               "skipped": proc.returncode == 77, "seconds": seconds, "barrier": before, "log": str(log)}
        rows.append(row)
        print(f"{name}: rc={proc.returncode} skipped={row['skipped']} seconds={seconds:.3f}", flush=True)
        if proc.returncode not in (0, 77):
            print((proc.stdout + proc.stderr)[-5000:], flush=True)
            break
    after = barrier()
    failed = [row["name"] for row in rows if row["rc"] not in (0, 77)]
    summary = {"status": "ok" if not failed and len(rows) == len(cases) else "failed",
               "build": str(args.build), "cases": rows, "failed": failed, "afterBarrier": after}
    path = args.store / args.summary
    path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"STATUS={summary['status']} summary={path}")
    return 0 if summary["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
