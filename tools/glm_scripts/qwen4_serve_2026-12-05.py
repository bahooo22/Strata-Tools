#!/usr/bin/env python
"""qwen4_serve_2026-12-05.py - HTTP server for a Qwen4-35B-A3B GGUF on the q4_lite-geometry engine.

The engine is a separate build (build_q4lite_geom_f73230_2026-12-05.bat): the flash-next geometry
has FF=640 and refuses the Qwen4 expert geometry (FF=512).  The GGUF must be the trunk view
(qwen4_split_gguf.py); the experts live in the native pack (iq_pack.py) and the PLE table stays in the
original shard (--ple-gguf).

  python qwen4_serve_2026-12-05.py --pack D:/Strata/packs/qwen4-heretic-iq4 --trunk G:/qwen4/trunk-heretic-iq4.gguf \
      --ple D:/Strata/models/mondk/Qwen4-35B-A3B-Heretic-IQ4_XS.gguf --port 8187 --ctx 4096
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import tempfile

CUDA_BIN = pathlib.Path(r"F:/CUDA/cuda-13.3/bin")
TOKENIZER = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/qt4-tokenizer")
PROFILE = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/qwen4-profile.bin")
ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--trunk", required=True)
    ap.add_argument("--ple", required=True)
    ap.add_argument("--exe", default=r"G:/tmp/build-q4lite-geom/strata.exe")
    ap.add_argument("--port", type=int, default=8187)
    ap.add_argument("--ctx", type=int, default=4096)
    ap.add_argument("--ple-io", default="direct")
    ap.add_argument("--kv", default="fp16")
    ap.add_argument("--expert-cache", default="auto")
    ap.add_argument("--log", default=r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-05_session/upstream-merge-71/qwen4-serve.log")
    ap.add_argument("--tag", default="qwen4")
    a = ap.parse_args()
    args = ["--pack", str(pathlib.Path(a.pack)), "--native", str(pathlib.Path(a.trunk)),
            "--native-dense-gguf", str(pathlib.Path(a.trunk)), "--ple-gguf", str(pathlib.Path(a.ple)),
            "--expert-profile", str(PROFILE), "--expert-cache", str(a.expert_cache),
            "--spec", "2", "--prefill", "2048", "--ple-io", a.ple_io, "--max-context", str(a.ctx), "--kv", a.kv]
    cfg = {
        "exe": a.exe, "cwd": str(pathlib.Path(a.exe).parent), "args": args,
        "tokenizer": str(TOKENIZER) if TOKENIZER.is_dir() else "",
        "model_name": a.tag, "arch": "qwen4exp_q4_lite",
        "lib_dirs": [str(pathlib.Path(a.exe).parent), str(CUDA_BIN)],
        "log": a.log, "port": a.port, "lazy_load": False, "min_free_vram_mib": 0,
        "env": {"PATH": str(CUDA_BIN) + os.pathsep + os.environ.get("PATH", "")},
    }
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("qwen4-probe-%d.json" % a.port)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    cmd = [sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp), "--port", str(a.port)]
    env = dict(os.environ)
    env["PATH"] = str(CUDA_BIN) + os.pathsep + env.get("PATH", "")
    print("cfg:", cfgp)
    print("cmd:", " ".join(cmd))
    return subprocess.call(cmd, cwd=str(ROOT / "terminal"), env=env)


if __name__ == "__main__":
    raise SystemExit(main())
