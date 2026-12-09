#!/usr/bin/env python
"""serve_launcher_2026-11-19.py - start the 0.2.16 HTTP server the way live_strata.py does.

The engine (strata-q36.exe --serve) speaks the stdio protocol; the HTTP API on --port is served by
`python -m serve.server --engine strata --config <json>` run from engine/terminal (the 0.2.16 layout).
A probe that starts the exe directly binds no HTTP and every /health poll fails - this launcher is the
single place that knows the layout.

start() writes the profile JSON (exe, cwd, args, tokenizer, lib_dirs, log, port, env) and returns Popen.
"""
import json
import os
import pathlib
import subprocess
import sys
import tempfile

ENGINE = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
PY = pathlib.Path(sys.executable)
CWD = ENGINE / "terminal"
TOKENIZER = pathlib.Path(r"D:/Strata/packs/qwen36-iq4xs/tokenizer")
CUDA_BIN = pathlib.Path(r"F:/CUDA/cuda-13.3/bin")


def profile(exe, model, port, log, args_extra=None, env_extra=None, att_mb=256, ctx=163840,
            model_name="probe", lazy=False, arch="qwen35moe") -> dict:
    args = ["--native", str(model), "--max-context", str(ctx), "--chunk", "128", "--batch", "1",
            "--no-graph", "--prefill", "2048", "--mtp", "0", "--draft-vocab", "8192",
            "--kv-type", "q4_0", "--vram-reserve-mib", "512", "--att-mb", str(att_mb)]
    if args_extra:
        args += list(args_extra)
    return {
        "exe": str(exe), "cwd": str(pathlib.Path(exe).parent), "args": args,
        "tokenizer": str(TOKENIZER if TOKENIZER.is_dir() else ""),
        "model_name": model_name, "arch": arch,
        "lib_dirs": [str(pathlib.Path(exe).parent), str(CUDA_BIN)],
        "log": str(log), "port": int(port), "lazy_load": bool(lazy), "min_free_vram_mib": 0,
        "env": dict(env_extra or {}),
    }


def start(exe, model, port, log, args_extra=None, env_extra=None, att_mb=256, ctx=163840,
          model_name="probe", lazy=False):
    log = pathlib.Path(log)
    log.parent.mkdir(parents=True, exist_ok=True)
    cfg = profile(exe, model, port, log, args_extra, env_extra, att_mb, ctx, model_name, lazy)
    cfgp = pathlib.Path(tempfile.gettempdir()) / f"strata-probe-{port}.json"
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    cmd = [str(PY), "-m", "serve.server", "--engine", "strata", "--config", str(cfgp), "--port", str(port)]
    env = {**os.environ, **(env_extra or {})}
    if not TOKENIZER.is_dir():
        env.setdefault("STRATA_TOKENIZER", "")
    fh = log.open("w", encoding="utf-8", errors="replace")
    return subprocess.Popen(cmd, cwd=str(CWD), stdout=fh, stderr=subprocess.STDOUT, env=env)