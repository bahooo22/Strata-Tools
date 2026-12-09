#!/usr/bin/env python3
"""Combo-приёмка main: default/FA/FDEC/both на реальном тексте 160k/200k."""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import time

import psutil

HERE = pathlib.Path(__file__).resolve().parent
RUNNER = HERE / "run_one_160k_2026-11-20.py"
DEFAULT_PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
DEFAULT_SESSION = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-24_session")
DEFAULT_MODEL = pathlib.Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")


def barrier() -> None:
    deadline = time.time() + 300
    busy = [p for p in psutil.process_iter(["name"]) if p.info["name"] in {"strata.exe", "strata-q36.exe"}]
    while busy and time.time() < deadline:
        time.sleep(3)
        busy = [p for p in psutil.process_iter(["name"]) if p.info["name"] in {"strata.exe", "strata-q36.exe"}]
    if busy:
        raise RuntimeError("strata-процесс не завершился за 300 s; чужой прогон не прерываю")
    out = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                  text=True, encoding="utf-8", errors="replace")
    used = int(re.search(r"\d+", out).group())
    free = psutil.virtual_memory().available / (1 << 30)
    deadline = time.time() + 300
    while (used >= 50 or free < 20) and time.time() < deadline:
        time.sleep(3)
        out = subprocess.check_output(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                      text=True, encoding="utf-8", errors="replace")
        used = int(re.search(r"\d+", out).group())
        free = psutil.virtual_memory().available / (1 << 30)
    print(f"barrier VRAM={used} MiB RAM={free:.2f} GiB", flush=True)
    if used >= 50 or free < 20:
        raise RuntimeError("RAM/VRAM barrier not met")


def point_args(args: argparse.Namespace, variant: str, window: str) -> list[str]:
    ctx, chars = ("163840", "440000") if window == "160k" else ("204800", "616000")
    master = args.master_160k if window == "160k" else args.master_200k
    argv = [str(args.python), "-X", "utf8", str(RUNNER), "--exe", str(args.exe), "--model", str(args.model),
            "--port", str(args.port), "--ctx", ctx, "--chars", chars, "--master", str(master),
            "--super", "8", "--att", "256", "--reserve", "512", "--mtp", "0", "--prefill", "2048",
            "--kv-type", "q4_0", "--max-tokens", "256", "--server-root", str(args.server_root),
            "--log", str(args.session / f"combo-{variant}-{window}.log")]
    if variant in {"fa", "both"}:
        argv += ["--fa", "-2", "--fa-tile", "4"]
    if variant in {"fdec", "both"}:
        argv += ["--fdec", "1"]
    if args.graph:
        argv += ["--graph"]
    return argv


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", type=pathlib.Path, required=True)
    parser.add_argument("--model", type=pathlib.Path, default=DEFAULT_MODEL)
    parser.add_argument("--python", type=pathlib.Path, default=DEFAULT_PYTHON)
    parser.add_argument("--session", type=pathlib.Path, default=DEFAULT_SESSION)
    parser.add_argument("--port", type=int, default=8186)
    parser.add_argument("--master-160k", type=pathlib.Path, default=pathlib.Path(r"E:/tmp/master.txt"))
    parser.add_argument("--master-200k", type=pathlib.Path, default=pathlib.Path(r"E:/tmp/master616k.txt"))
    parser.add_argument("--server-root", type=pathlib.Path, default=pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal"))
    parser.add_argument("--graph", action="store_true", default=True)
    parser.add_argument("--eager", action="store_false", dest="graph")
    parser.add_argument("--variants", default="default,fa,fdec,both")
    parser.add_argument("--windows", default="160k,200k")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    args.session.mkdir(parents=True, exist_ok=True)
    variants = [x.strip() for x in args.variants.split(",") if x.strip()]
    windows = [x.strip() for x in args.windows.split(",") if x.strip()]
    if any(v not in {"default", "fa", "fdec", "both"} for v in variants):
        raise SystemExit("unknown variant")
    if any(w not in {"160k", "200k"} for w in windows):
        raise SystemExit("unknown window")
    summary_path = args.session / "integration-combo-summary.json"
    rows = json.loads(summary_path.read_text(encoding="utf-8")) if args.resume and summary_path.exists() else []
    done = {(row["window"], row["variant"]) for row in rows if row.get("rc") == 0}
    for window in windows:
        for variant in variants:
            if (window, variant) in done:
                print(f"SKIP {variant} {window}: уже принята", flush=True)
                continue
            barrier()
            env = {**os.environ, "PYTHONUTF8": "1"}
            if variant in {"fdec", "both"}:
                env.update({"STRATA_Q36_FDEC": "1", "STRATA_Q36_FDEC_CHECK": "1"})
            argv = point_args(args, variant, window)
            started = time.time()
            result = subprocess.run(argv, env=env, text=True, encoding="utf-8", errors="replace",
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=3600)
            console = args.session / f"combo-{variant}-{window}-console.log"
            console.write_text(result.stdout, encoding="utf-8", errors="replace")
            match = re.search(r"RESULT pp=([\d.]+) tg=([\d.]+) prefill_ms=(\d+) gen_ms=(\d+) chars=(\d+)", result.stdout)
            log = args.session / f"combo-{variant}-{window}.log"
            text = log.read_text(encoding="utf-8", errors="replace") if log.exists() else ""
            prompt = re.search(r"reading the prompt: ([\d,]+) tokens", text)
            row = {"window": window, "variant": variant, "rc": result.returncode,
                   "seconds": round(time.time() - started, 2), "console": str(console), "log": str(log),
                   "prompt_tokens": int(prompt.group(1).replace(",", "")) if prompt else None,
                   "pp": float(match.group(1)) if match else None, "tg": float(match.group(2)) if match else None,
                   "prefill_ms": int(match.group(3)) if match else None, "gen_ms": int(match.group(4)) if match else None,
                   "graph": args.graph, "fdec_check": variant in {"fdec", "both"}}
            rows.append(row)
            summary_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            print(f"END {variant} {window}: rc={row['rc']} pp={row['pp']} tg={row['tg']} prompt={row['prompt_tokens']}", flush=True)
            minimum_prompt = 130000 if window == "160k" else 190000
            if result.returncode != 0 or row["pp"] is None or row["tg"] is None:
                return result.returncode or 1
            if row["prompt_tokens"] is None or row["prompt_tokens"] < minimum_prompt:
                print(f"FAIL {variant} {window}: prompt_tokens={row['prompt_tokens']} < {minimum_prompt}", flush=True)
                return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
