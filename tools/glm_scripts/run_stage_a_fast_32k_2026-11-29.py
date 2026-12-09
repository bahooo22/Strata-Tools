#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import time

import psutil

ROOT = Path(r"E:/tmp/workflow-adapter-extraction")
RUN_ONE = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/run_one_160k_2026-11-20.py")
PYTHON = Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
MODEL = Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
MASTER = Path(r"E:/tmp/master.txt")
OUT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-29_session/adapter-extraction/fast-32k-2026-11-29")
EXES = {
    "baseline": Path(r"F:/tmp/fix-manual-fused-parity-build/strata-q36.exe"),
    "candidate": Path(r"F:/tmp/workflow-adapter-extraction-build/strata-q36.exe"),
}
RESULT = re.compile(r"RESULT pp=([\d.]+) tg=([\d.]+) prefill_ms=(\d+) gen_ms=(\d+) chars=(\d+)")


def iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat()


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def barrier() -> None:
    deadline = time.time() + 300
    while time.time() < deadline:
        gpu = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10)
        used = int(gpu.stdout.strip()) if gpu.returncode == 0 and gpu.stdout.strip().isdigit() else 99999
        sock = socket.socket()
        sock.settimeout(1)
        port_open = sock.connect_ex(("127.0.0.1", 8186)) == 0
        sock.close()
        free = psutil.virtual_memory().available / (1 << 30)
        if used < 50 and not port_open and free >= 20:
            return
        time.sleep(3)
    raise RuntimeError("barrier not met")


def run(side: str, index: int) -> dict:
    exe = EXES[side]
    prefix = OUT / f"32k-{side}-{index}"
    console = prefix.with_suffix(".console.log")
    engine_log = prefix.with_suffix(".engine.log")
    answer = prefix.with_suffix(".answer.json")
    provenance = prefix.with_suffix(".provenance.json")
    started = iso()
    argv = [
        str(PYTHON), "-X", "utf8", str(RUN_ONE),
        "--exe", str(exe), "--model", str(MODEL), "--port", "8186",
        "--ctx", "32768", "--chars", "80000", "--master", str(MASTER),
        "--super", "8", "--att", "256", "--reserve", "512", "--mtp", "0",
        "--prefill", "2048", "--kv-type", "q4_0", "--max-tokens", "32",
        "--fa", "-2", "--fa-tile", "4", "--server-root", str(ROOT / "terminal"),
        "--log", str(engine_log), "--answer-out", str(answer), "--provenance-out", str(provenance),
        "--run-id", f"stage-a-fast-32k-{side}-{index}", "--started-at", started,
        "--order", "BC", "--instruction", "Write a detailed explanation of mixture-of-experts inference.",
        "--graph", "--no-thinking",
    ]
    env = dict(os.environ)
    env.update({"STRATA_PF_FUSED_I8_PARITY": "1", "STRATA_PF_FUSED_I8_DP4A": "0", "STRATA_Q36_ROUTE_SELECTOR": "default", "STRATA_Q36_ROUTE_TRACE": "0"})
    barrier()
    result = subprocess.run(argv, cwd=ROOT / "terminal", env=env, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=1200)
    output = result.stdout + result.stderr
    console.write_text(output, encoding="utf-8", errors="replace")
    match = RESULT.findall(output)
    data = json.loads(answer.read_text(encoding="utf-8")) if answer.exists() else {}
    row = {
        "side": side, "index": index, "startedAt": started, "endedAt": iso(), "rc": result.returncode,
        "pp": float(match[-1][0]) if match else None, "tg": float(match[-1][1]) if match else None,
        "prefillMs": int(match[-1][2]) if match else None, "genMs": int(match[-1][3]) if match else None,
        "completionTokens": (data.get("usage") or {}).get("completion_tokens"),
        "finishReason": data.get("finishReason"),
        "contentSha256": hashlib.sha256(str(data.get("content", "")).encode("utf-8")).hexdigest(),
        "answerSha256": sha256(answer) if answer.exists() else None,
        "exeSha256": sha256(exe), "console": str(console), "engineLog": str(engine_log), "answer": str(answer),
    }
    print(json.dumps(row, ensure_ascii=False), flush=True)
    return row


def median(values: list[float]) -> float:
    ordered = sorted(values)
    mid = len(ordered) // 2
    return ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2


def selftest() -> int:
    assert RESULT.findall("RESULT pp=1.0 tg=2.0 prefill_ms=3 gen_ms=4 chars=5")[-1] == ("1.0", "2.0", "3", "4", "5")
    assert median([1.0, 3.0]) == 2.0
    assert median([3.0, 1.0, 2.0]) == 2.0
    print("selftest PASS")
    return 0


def main() -> int:
    global OUT, EXES, ROOT
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--baseline-exe", type=Path, default=EXES["baseline"])
    parser.add_argument("--candidate-exe", type=Path, default=EXES["candidate"])
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    OUT = args.out.resolve()
    ROOT = args.root.resolve()
    EXES = {"baseline": args.baseline_exe.resolve(), "candidate": args.candidate_exe.resolve()}
    OUT.mkdir(parents=True, exist_ok=True)
    ledger = OUT / "ledger.jsonl"
    ledger.write_text("", encoding="utf-8")
    rows = []
    for index in range(1, 4):
        for side in ("baseline", "candidate"):
            row = run(side, index)
            rows.append(row)
            with ledger.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    summary = {}
    for side in ("baseline", "candidate"):
        selected = [row for row in rows if row["side"] == side]
        summary[side] = {
            "ppMedian": median([row["pp"] for row in selected]),
            "tgMedian": median([row["tg"] for row in selected]),
            "contentSha256": sorted({row["contentSha256"] for row in selected}),
            "valid": all(row["rc"] == 0 and row["completionTokens"] == 32 for row in selected),
        }
    summary["deltaPpPct"] = (summary["candidate"]["ppMedian"] / summary["baseline"]["ppMedian"] - 1) * 100
    summary["deltaTgPct"] = (summary["candidate"]["tgMedian"] / summary["baseline"]["tgMedian"] - 1) * 100
    summary["contentParity"] = summary["baseline"]["contentSha256"] == summary["candidate"]["contentSha256"]
    (OUT / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return 0 if summary["baseline"]["valid"] and summary["candidate"]["valid"] and summary["contentParity"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
