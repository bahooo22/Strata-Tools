#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import time

import psutil

SCRIPTS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
SAFE_PROTOCOL = SCRIPTS / "q36_proto_safe_2026-11-26.py"
CANDIDATE = pathlib.Path(r"E:/tmp/workflow-q35-route-selector-candidate")
EXE = pathlib.Path(r"F:/tmp/q35-route-selector-build/strata-q36.exe")
MODEL = pathlib.Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/optimization-workflows/route-matrix")
MODES = ("unset", "default", "fused", "int8", "grouped")


def barrier() -> dict[str, object]:
    deadline = time.time() + 300
    while time.time() < deadline:
        busy = [p.info["name"] for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() in {"strata.exe", "strata-q36.exe"}]
        sample = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10)
        used = int(sample.stdout.strip()) if sample.returncode == 0 and sample.stdout.strip().isdigit() else 99999
        free = psutil.virtual_memory().available / (1 << 30)
        if not busy and used < 50 and free >= 20:
            return {"vramUsedMiB": used, "ramAvailableGiB": round(free, 2)}
        time.sleep(3)
    raise RuntimeError("RAM/VRAM barrier not met")


def run(name: str, argv: list[str], env: dict[str, str], cwd: pathlib.Path) -> dict[str, object]:
    started = time.time()
    result = subprocess.run(argv, cwd=cwd, env=env, text=True, encoding="utf-8", errors="replace", capture_output=True, timeout=3600)
    log = OUT / f"{name}.log"
    log.write_text(result.stdout + result.stderr, encoding="utf-8", errors="replace")
    return {"name": name, "argv": argv, "rc": result.returncode, "seconds": round(time.time() - started, 2), "log": str(log), "stdout": result.stdout, "stderr": result.stderr}


def point(mode: str, window: str, trace: bool) -> dict[str, object]:
    ctx, chars, tokens = (32768, 30000, 64) if window == "32k" else ((163840, 440000, 256) if window == "160k" else (204800, 616000, 256))
    name = f"{mode}-{window}-{'trace' if trace else 'perf'}"
    engine_log = OUT / f"{name}-engine.log"
    argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "run_one_160k_2026-11-20.py"), "--exe", str(EXE), "--model", str(MODEL), "--port", "8186", "--ctx", str(ctx), "--chars", str(chars), "--master", "E:/tmp/master.txt" if window == "32k" else ("E:/tmp/master.txt" if window == "160k" else "E:/tmp/master616k.txt"), "--super", "8", "--att", "256", "--reserve", "512", "--mtp", "0", "--prefill", "2048", "--kv-type", "q4_0", "--max-tokens", str(tokens), "--fa", "-2", "--fa-tile", "4", "--server-root", str(CANDIDATE / "terminal"), "--log", str(engine_log), "--graph", "--no-thinking"]
    env = dict(os.environ)
    if mode == "unset":
        env.pop("STRATA_Q36_ROUTE_SELECTOR", None)
    else:
        env["STRATA_Q36_ROUTE_SELECTOR"] = mode
    env["STRATA_Q36_ROUTE_TRACE"] = "1" if trace else "0"
    env["STRATA_ENGINE_STALL_S"] = "120"
    barrier()
    result = run(name, argv, env, CANDIDATE)
    text = pathlib.Path(engine_log).read_text(encoding="utf-8", errors="replace") if engine_log.exists() else ""
    match = re.search(r"RESULT pp=([\d.]+) tg=([\d.]+) prefill_ms=(\d+) gen_ms=(\d+) chars=(\d+)", result["stdout"])
    stats = re.search(r"route stats: ([^\n]+)", text)
    banner = re.search(r"prompt route selector: ([^\n]+)", text)
    return {**{key: value for key, value in result.items() if key not in {"stdout", "stderr"}}, "mode": mode, "window": window, "trace": trace, "pp": float(match.group(1)) if match else None, "tg": float(match.group(2)) if match else None, "prefillMs": int(match.group(3)) if match else None, "genMs": int(match.group(4)) if match else None, "routeStats": stats.group(1).strip() if stats else None, "banner": banner.group(1).strip() if banner else None, "engineLog": str(engine_log)}


def parity() -> dict[str, object]:
    args = f'--native "{MODEL}" --max-context 32768 --chunk 128 --batch 1 --prefill 2048 --kv-type q4_0 --super-chunk 8 --mtp 0 --fa -2 --fa-tile 4 --vram-reserve-mib 512 --att-mb 256'
    rows = {}
    for mode in MODES:
        barrier()
        out = OUT / f"parity-{mode}.json"
        engine_log = OUT / f"parity-{mode}-engine.log"
        log = OUT / f"parity-{mode}.log"
        env = dict(os.environ)
        if mode == "unset":
            env.pop("STRATA_Q36_ROUTE_SELECTOR", None)
        else:
            env["STRATA_Q36_ROUTE_SELECTOR"] = mode
        env["STRATA_Q36_ROUTE_TRACE"] = "0"
        argv = [str(PYTHON), "-X", "utf8", str(CANDIDATE / "terminal/tools/qwen35/q36_solo_gate.py"), "--exe", str(EXE), "--args", args, "--out", str(out), "--n", "64", "--prompts", str(CANDIDATE / "terminal/tools/qwen35/parity_prompts.ids"), "--log", str(engine_log)]
        result = run(f"parity-{mode}", argv, env, CANDIDATE / "terminal/tools/qwen35")
        rows[mode] = {"rc": result["rc"], "tokens": json.loads(out.read_text(encoding="utf-8"))["tokens"] if out.exists() else None, "log": str(log), "engineLog": str(engine_log)}
    equal = all(rows[mode]["tokens"] == rows["unset"]["tokens"] for mode in MODES)
    return {"ok": equal and all(row["rc"] == 0 for row in rows.values()), "equal": equal, "modes": rows}


def protocol_point(name: str, env: dict[str, str], prompts: pathlib.Path, n: int) -> dict[str, object]:
    barrier()
    out = OUT / f"{name}.json"
    engine_log = OUT / f"{name}-engine.log"
    log = OUT / f"{name}.log"
    args = f'--native "{MODEL}" --max-context 32768 --chunk 128 --batch 1 --prefill 2048 --kv-type q4_0 --super-chunk 8 --mtp 0 --fa -2 --fa-tile 4 --vram-reserve-mib 512 --att-mb 256'
    argv = [str(PYTHON), "-X", "utf8", str(CANDIDATE / "terminal/tools/qwen35/q36_solo_gate.py"), "--exe", str(EXE), "--args", args, "--out", str(out), "--n", str(n), "--prompts", str(prompts), "--log", str(engine_log)]
    result = run(name, argv, env, CANDIDATE / "terminal/tools/qwen35")
    text = pathlib.Path(engine_log).read_text(encoding="utf-8", errors="replace") if engine_log.exists() else ""
    return {**{key: value for key, value in result.items() if key not in {"stdout", "stderr"}}, "tokens": json.loads(out.read_text(encoding="utf-8"))["tokens"] if out.exists() else None, "log": str(log), "engineLog": str(engine_log), "text": text}


def fallback() -> dict[str, object]:
    prompts = CANDIDATE / "terminal/tools/qwen35/parity_prompts.ids"
    rows = {}
    for name in ("control", "fused-disabled"):
        env = dict(os.environ)
        env.pop("STRATA_Q36_ROUTE_SELECTOR", None)
        env["STRATA_Q36_ROUTE_TRACE"] = "1"
        env["STRATA_PF_FUSED"] = "0"
        if name == "fused-disabled":
            env["STRATA_Q36_ROUTE_SELECTOR"] = "fused"
        rows[name] = protocol_point(f"fallback-{name}", env, prompts, 16)
    forced = rows["fused-disabled"]
    text = forced["text"]
    report = {
        "ok": all(row["rc"] == 0 for row in rows.values()) and rows["control"]["tokens"] == forced["tokens"]
        and "route selector fallback:" in text and "prompt route selector: mode=default" in text,
        "equal": rows["control"]["tokens"] == forced["tokens"],
        "fallbackBanner": "route selector fallback:" in text,
        "effectiveDefault": "prompt route selector: mode=default" in text,
        "rows": {key: {k: v for k, v in value.items() if k != "text"} for key, value in rows.items()},
    }
    return report


def fewrows() -> dict[str, object]:
    prompts = OUT / "fewrows-prompts.ids"
    base = [int(x) for x in (CANDIDATE / "terminal/tools/qwen35/parity_prompts.ids").read_text(encoding="utf-8").splitlines()[0].split(",") if x]
    lengths = (129, 512)
    prompts.write_text("\n".join(",".join(str(base[i % len(base)]) for i in range(length)) for length in lengths) + "\n", encoding="utf-8")
    rows = {}
    for mode in ("unset", "int8", "grouped"):
        env = dict(os.environ)
        if mode == "unset":
            env.pop("STRATA_Q36_ROUTE_SELECTOR", None)
        else:
            env["STRATA_Q36_ROUTE_SELECTOR"] = mode
        env["STRATA_Q36_ROUTE_TRACE"] = "1"
        rows[mode] = protocol_point(f"fewrows-{mode}", env, prompts, 8)
    text = rows["int8"]["text"]
    stats = re.findall(r"route stats: ([^\n]+)", text)
    grouped = any(any(int(value) > 0 for value in re.findall(r"grouped=(\d+)", line)) for line in stats)
    int8_boundary = any(any(int(value) > 0 for value in re.findall(r"int8=(\d+)", line)) for line in stats)
    fallback_equal = bool(rows["unset"]["tokens"]) and rows["unset"]["tokens"][0] == rows["int8"]["tokens"][0] == rows["grouped"]["tokens"][0]
    report = {
        "ok": all(row["rc"] == 0 for row in rows.values()) and fallback_equal and grouped and int8_boundary,
        "fallbackEqual": fallback_equal,
        "groupedObserved": grouped,
        "int8BoundaryObserved": int8_boundary,
        "routeStats": stats,
        "rows": {key: {k: v for k, v in value.items() if k != "text"} for key, value in rows.items()},
    }
    return report


def protocol() -> dict[str, object]:
    args = '--native "%s" --max-context 8192 --chunk 128 --batch 4 --prefill 2048 --kv-type q4_0 --super-chunk 8 --mtp 0 --fa -2 --fa-tile 4 --vram-reserve-mib 512 --att-mb 256' % MODEL
    rows = {}
    for mode in MODES:
        barrier()
        env = dict(os.environ)
        if mode == "unset":
            env.pop("STRATA_Q36_ROUTE_SELECTOR", None)
        else:
            env["STRATA_Q36_ROUTE_SELECTOR"] = mode
        env["STRATA_Q36_ROUTE_TRACE"] = "0"
        engine_log = OUT / f"protocol-{mode}-engine.log"
        log = OUT / f"protocol-{mode}.log"
        argv = [str(PYTHON), "-X", "utf8", str(CANDIDATE / "terminal/tools/qwen35/q36_proto_edge.py"), "--exe", str(EXE), "--args", args, "--log", str(engine_log)]
        result = run(f"protocol-{mode}", argv, env, CANDIDATE / "terminal/tools/qwen35")
        rows[mode] = {**{key: value for key, value in result.items() if key not in {"stdout", "stderr"}}, "engineLog": str(engine_log)}
    return {"ok": all(row["rc"] == 0 for row in rows.values()), "modes": rows}


def safe_protocol() -> dict[str, object]:
    args = '--native "%s" --max-context 8192 --chunk 128 --batch 4 --prefill 2048 --kv-type q4_0 --super-chunk 8 --mtp 0 --fa -2 --fa-tile 4 --vram-reserve-mib 512 --att-mb 256' % MODEL
    rows = {}
    for mode in MODES:
        barrier()
        env = dict(os.environ)
        if mode == "unset":
            env.pop("STRATA_Q36_ROUTE_SELECTOR", None)
        else:
            env["STRATA_Q36_ROUTE_SELECTOR"] = mode
        env["STRATA_Q36_ROUTE_TRACE"] = "0"
        engine_log = OUT / f"safe-protocol-{mode}-engine.log"
        log = OUT / f"safe-protocol-{mode}.log"
        argv = [str(PYTHON), "-X", "utf8", str(SAFE_PROTOCOL), "--exe", str(EXE), "--args", args, "--log", str(engine_log)]
        result = run(f"safe-protocol-{mode}", argv, env, CANDIDATE)
        rows[mode] = {**{key: value for key, value in result.items() if key not in {"stdout", "stderr"}}, "engineLog": str(engine_log)}
    return {"ok": all(row["rc"] == 0 for row in rows.values()), "modes": rows, "fullProtocol": "not-run: baseline hybrid CPU illegal memory access"}


def mtp_smoke() -> dict[str, object]:
    rows = []
    for mode in MODES:
        name = f"mtp2-{mode}"
        engine_log = OUT / f"{name}-engine.log"
        argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "run_one_160k_2026-11-20.py"), "--exe", str(EXE), "--model", str(MODEL), "--port", "8186", "--ctx", "32768", "--chars", "80000", "--master", "E:/tmp/master.txt", "--super", "8", "--att", "256", "--reserve", "512", "--mtp", "2", "--prefill", "2048", "--kv-type", "q4_0", "--max-tokens", "64", "--fa", "-2", "--fa-tile", "4", "--server-root", str(CANDIDATE / "terminal"), "--log", str(engine_log), "--graph", "--no-thinking"]
        env = dict(os.environ)
        if mode == "unset":
            env.pop("STRATA_Q36_ROUTE_SELECTOR", None)
        else:
            env["STRATA_Q36_ROUTE_SELECTOR"] = mode
        env["STRATA_Q36_ROUTE_TRACE"] = "0"
        barrier()
        result = run(name, argv, env, CANDIDATE)
        match = re.search(r"RESULT pp=([\d.]+) tg=([\d.]+) prefill_ms=(\d+) gen_ms=(\d+) chars=(\d+)", result["stdout"])
        rows.append({**{key: value for key, value in result.items() if key not in {"stdout", "stderr"}}, "mode": mode, "pp": float(match.group(1)) if match else None, "tg": float(match.group(2)) if match else None, "engineLog": str(engine_log)})
    return {"ok": all(row["rc"] == 0 and row["pp"] is not None and row["tg"] is not None for row in rows), "rows": rows}


def quality() -> dict[str, object]:
    rows = {}
    for mode in MODES:
        barrier()
        env = dict(os.environ)
        if mode == "unset":
            env.pop("STRATA_Q36_ROUTE_SELECTOR", None)
        else:
            env["STRATA_Q36_ROUTE_SELECTOR"] = mode
        env["STRATA_Q36_ROUTE_TRACE"] = "0"
        target = OUT / f"quality-{mode}"
        tag = f"route-{mode}"
        argv = [str(PYTHON), "-X", "utf8", str(SCRIPTS / "hard_suite_2026-11-22.py"), "--model", "kat-iq4xs", "--profile", "general", "--exe", str(EXE), "--port", "8186", "--ctx", "32768", "--tag", tag, "--out", str(target), "--server-root", str(CANDIDATE / "terminal")]
        result = run(f"quality-{mode}", argv, env, CANDIDATE)
        raw = target / f"{tag}-raw.jsonl"
        records = [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines() if line.strip()] if raw.exists() else []
        record = records[-1] if records else {}
        rows[mode] = {**{key: value for key, value in result.items() if key not in {"stdout", "stderr"}}, "score": record.get("score"), "tasks": len(record.get("tasks", [])), "raw": str(raw)}
    scores = {mode: row["score"] for mode, row in rows.items()}
    equal = bool(scores["unset"]) and all(scores[mode] == scores["unset"] for mode in MODES)
    return {"ok": all(row["rc"] == 0 and row["tasks"] == 12 for row in rows.values()) and equal, "scoreEqual": equal, "modes": rows}


def parser_selftest() -> dict[str, object]:
    samples = {
        "hybridOnly": "fused=0/0.000ms int8=0/0.000ms grouped=0/0.000ms hybrid=40/3.950ms",
        "grouped": "fused=0/0.000ms int8=0/0.000ms grouped=40/3.950ms hybrid=0/0.000ms",
        "int8": "fused=0/0.000ms int8=40/3.950ms grouped=0/0.000ms hybrid=0/0.000ms",
    }
    observed = {name: any(any(int(value) > 0 for value in re.findall(r"grouped=(\d+)", line)) for line in [text]) for name, text in samples.items()}
    expected = {"hybridOnly": False, "grouped": True, "int8": False}
    return {"ok": observed == expected, "observed": observed, "expected": expected}


def sanitizer() -> dict[str, object]:
    sanitizer_exe = pathlib.Path(r"F:/CUDA/cuda-13.3-kit/compute-sanitizer/compute-sanitizer.exe")
    args = f'--native "{MODEL}" --max-context 32768 --chunk 128 --batch 1 --prefill 2048 --kv-type q4_0 --super-chunk 8 --mtp 0 --fa -2 --fa-tile 4 --vram-reserve-mib 512 --att-mb 256'
    rows = {}
    for mode in ("fused", "int8"):
        barrier()
        wrapper = pathlib.Path(rf"E:/tmp/q35-route-compute-sanitizer-{mode}.cmd")
        sanitizer_log = OUT / f"sanitizer-{mode}-sanitizer.log"
        wrapper.write_text(f'@echo off\n"{sanitizer_exe}" --tool memcheck --target-processes all --error-exitcode 1 --log-file "{sanitizer_log}" "{EXE}" %*\n', encoding="utf-8")
        out = OUT / f"sanitizer-{mode}.json"
        engine_log = OUT / f"sanitizer-{mode}-engine.log"
        log = OUT / f"sanitizer-{mode}.log"
        env = dict(os.environ)
        env["STRATA_Q36_ROUTE_SELECTOR"] = mode
        env["STRATA_Q36_ROUTE_TRACE"] = "0"
        argv = [str(PYTHON), "-X", "utf8", str(CANDIDATE / "terminal/tools/qwen35/q36_solo_gate.py"), "--exe", str(wrapper), "--args", args, "--out", str(out), "--n", "16", "--prompts", str(CANDIDATE / "terminal/tools/qwen35/parity_prompts.ids"), "--log", str(engine_log)]
        result = run(f"sanitizer-{mode}", argv, env, CANDIDATE / "terminal/tools/qwen35")
        text = pathlib.Path(sanitizer_log).read_text(encoding="utf-8", errors="replace") if sanitizer_log.exists() else ""
        summaries = re.findall(r"ERROR SUMMARY: (\d+) errors?", text)
        rows[mode] = {"rc": result["rc"], "errorSummaries": summaries, "clean": bool(summaries) and all(int(value) == 0 for value in summaries), "log": str(log), "engineLog": str(engine_log), "sanitizerLog": str(sanitizer_log)}
    return {"ok": all(row["rc"] == 0 and row["clean"] for row in rows.values()), "modes": rows}


def main() -> int:
    global EXE, CANDIDATE, OUT, MODES
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", type=pathlib.Path)
    parser.add_argument("--candidate", type=pathlib.Path)
    parser.add_argument("--out", type=pathlib.Path)
    parser.add_argument("--modes")
    parser.add_argument("--mode", choices=["selftest", "performance", "trace", "parity", "sanitizer", "fallback", "fewrows", "protocol", "safe-protocol", "mtp", "quality"], required=True)
    args = parser.parse_args()
    if args.exe:
        EXE = args.exe
    if args.candidate:
        CANDIDATE = args.candidate
    if args.out:
        OUT = args.out
    if args.modes:
        MODES = tuple(args.modes.split(","))
    OUT.mkdir(parents=True, exist_ok=True)
    if args.mode in {"performance", "trace"}:
        windows = ("32k", "160k", "200k") if args.mode == "performance" else ("32k",)
        rows = [point(mode, window, args.mode == "trace") for window in windows for mode in MODES]
        report = {"ok": all(row["rc"] == 0 and row["pp"] is not None and row["tg"] is not None for row in rows), "mode": args.mode, "rows": rows}
    else:
        report = {"selftest": parser_selftest, "parity": parity, "sanitizer": sanitizer, "fallback": fallback, "fewrows": fewrows, "protocol": protocol, "safe-protocol": safe_protocol, "mtp": mtp_smoke, "quality": quality}[args.mode]()
    (OUT / f"summary-{args.mode}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "mode": args.mode, "rows": len(report.get("rows", []))}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
