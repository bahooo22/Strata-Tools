#!/usr/bin/env python
"""qwen4_humaneval_2026-12-05.py - HumanEval pass@1 on a Qwen4 GGUF through the q4_lite engine.

  python qwen4_humaneval_2026-12-05.py --pack P --trunk T --ple G --tag name --out DIR [--max-new 800]
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import urllib.request

CUDA = pathlib.Path(r"F:/CUDA/cuda-13.3/bin")
ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd")
EXE = pathlib.Path(r"G:/tmp/build-q4lite-geom/strata.exe")
TOKENIZER = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/qt4-tokenizer")
PROFILE = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/qwen4-profile.bin")
EVAL = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/eval_humaneval_2026-12-05.py")


def wait_health(port, secs=1200):
    t0 = time.time()
    while time.time() - t0 < secs:
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=3) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(5)
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", required=True)
    ap.add_argument("--trunk", required=True)
    ap.add_argument("--ple", required=True)
    ap.add_argument("--exe", default=str(EXE))
    ap.add_argument("--port", type=int, default=8187)
    ap.add_argument("--max-new", type=int, default=800)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    args = ["--pack", a.pack, "--native", a.trunk, "--native-dense-gguf", a.trunk, "--ple-gguf", a.ple,
            "--expert-profile", str(PROFILE), "--expert-cache", "auto", "--spec", "2", "--prefill", "2048",
            "--ple-io", "direct", "--max-context", "32768", "--kv", "fp16"]
    log = out / ("serve-%s.log" % a.tag)
    cfg = {"exe": a.exe, "cwd": str(pathlib.Path(a.exe).parent), "args": args,
           "tokenizer": str(TOKENIZER) if TOKENIZER.is_dir() else "", "model_name": a.tag, "arch": "qwen4exp_q4_lite",
           "lib_dirs": [str(pathlib.Path(a.exe).parent), str(CUDA)], "log": str(log), "port": a.port,
           "lazy_load": False, "min_free_vram_mib": 0,
           "env": {"PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("q4he-%d.json" % a.port)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, "PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp),
                          "--port", str(a.port)], cwd=str(ROOT / "terminal"), env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_health(a.port):
            print(json.dumps({"tag": a.tag, "error": "serve did not start"}))
            return 2
        return subprocess.call([sys.executable, str(EVAL), "--port", str(a.port), "--limit", str(a.limit),
                                "--max-new", str(a.max_new), "--out", str(out), "--tag", a.tag + "-humaneval"])
    finally:
        p.terminate()
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
        time.sleep(5)


if __name__ == "__main__":
    raise SystemExit(main())
