#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Launch the Strata qwen4 OpenAI-compatible HTTP server (terminal/serve/server.py --engine strata) for the quality grid."""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import tempfile

CUDA_BIN = pathlib.Path(r"F:/CUDA/cuda-13.3/bin/x64")
TOKENIZER = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/qt4-tokenizer")
PROFILE = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/qwen4-profile.bin")
TERMINAL = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal")
PACK = r"D:/Strata/packs/qwen4-abiray-iq4"
TRUNK = r"D:/Strata/models/Abiray/trunk-abiray-iq4.gguf"
PLE = r"D:/Strata/models/Abiray/Qwen4-35B-A3B-Uncensored-i1-IQ4_XS.gguf"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=r"F:/tmp/build-w13-up/strata.exe")
    ap.add_argument("--port", type=int, default=8197)
    ap.add_argument("--ctx", type=int, default=8192)
    ap.add_argument("--log", default=str(pathlib.Path(__file__).parent / "serve_qwen4.log"))
    ap.add_argument("--tag", default="qwen4")
    ap.add_argument("--extra", default="")
    ap.add_argument("--kv", default="", help="KV dtype; empty = engine default (fp8 mix, W20 max-speed = финальная сетка)")
    a = ap.parse_args()
    # --spec 2 = окно MTP (mtp_max=2); дефолтный prompt-lookup поднимает общее окно верификации до 12
    # (generate.cpp: suffix_draft+2, lookup_max_t=12 из default_lookup_max_t) — фиксируем его явно,
    # чтобы cmdline 1:1 совпадал с /metrics: spec: 12, mtp_max: 2, lookup: 3.
    args = ["--pack", PACK, "--native", TRUNK, "--native-dense-gguf", TRUNK, "--ple-gguf", PLE,
            "--expert-profile", str(PROFILE), "--expert-cache", "auto",
            "--spec", "2", "--suffix-draft", "3", "--lookup-max-t", "12",
            "--prefill", "2048", "--ple-io", "direct", "--max-context", str(a.ctx)]
    if a.kv:
        args += ["--kv", a.kv]
    if a.extra:
        args += a.extra.split()
    cfg = {
        "exe": a.exe, "cwd": str(pathlib.Path(a.exe).parent), "args": args,
        "tokenizer": str(TOKENIZER) if TOKENIZER.is_dir() else "",
        "model_name": a.tag, "arch": "qwen4exp_q4_lite",
        "lib_dirs": [str(pathlib.Path(a.exe).parent), str(CUDA_BIN)],
        "log": a.log, "port": a.port, "lazy_load": False, "min_free_vram_mib": 0,
        "env": {"PATH": str(CUDA_BIN) + os.pathsep + os.environ.get("PATH", "")},
    }
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("qwen4-quality-%d.json" % a.port)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    cmd = [sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp), "--port", str(a.port)]
    env = dict(os.environ)
    env["PATH"] = str(CUDA_BIN) + os.pathsep + env.get("PATH", "")
    print("cfg:", cfgp)
    print("cmd:", " ".join(cmd), flush=True)
    return subprocess.call(cmd, cwd=str(TERMINAL), env=env)


if __name__ == "__main__":
    raise SystemExit(main())
