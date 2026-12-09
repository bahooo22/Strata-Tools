#!/usr/bin/env python
"""q36_humaneval_2026-12-05.py - HumanEval pass@1 on a q36 model through serve.server.

Starts the candidate q36 engine (G:/tmp/build-f73230/strata-q36.exe), waits /health, runs
eval_humaneval_2026-12-05.py against the OpenAI endpoint, stops the server.

  python q36_humaneval_2026-12-05.py --model kat|huihui --out DIR [--max-new 800]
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
EXE = pathlib.Path(r"G:/tmp/build-f73230/strata-q36.exe")
TOKENIZER = pathlib.Path(r"D:/Strata/packs/qwen36-iq4xs/tokenizer")
EVAL = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/eval_humaneval_2026-12-05.py")
MODELS = {
    "kat": pathlib.Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"),
    "huihui": pathlib.Path(r"D:/Strata/models/Huihui/Huihui-Qwen3.6-35B-A3B-Claude-4.7-Opus-abliterated.i1-IQ4_XS.gguf"),
}


def wait_health(port, secs=900):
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
    ap.add_argument("--model", required=True, choices=sorted(MODELS))
    ap.add_argument("--port", type=int, default=8186)
    ap.add_argument("--max-new", type=int, default=800)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    args = ["--native", str(MODELS[a.model]), "--max-context", "32768", "--chunk", "128", "--batch", "1",
            "--prefill", "2048", "--mtp", "0"]
    log = out / ("serve-%s.log" % a.model)
    cfg = {"exe": str(EXE), "cwd": str(EXE.parent), "args": args,
           "tokenizer": str(TOKENIZER) if TOKENIZER.is_dir() else "", "model_name": a.model, "arch": "qwen35moe",
           "lib_dirs": [str(EXE.parent), str(CUDA)], "log": str(log), "port": a.port,
           "lazy_load": False, "min_free_vram_mib": 0,
           "env": {"PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("q36he-%d.json" % a.port)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, "PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp),
                          "--port", str(a.port)], cwd=str(ROOT / "terminal"), env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_health(a.port):
            print(json.dumps({"model": a.model, "error": "serve did not start"}))
            return 2
        rc = subprocess.call([sys.executable, str(EVAL), "--port", str(a.port), "--limit", str(a.limit),
                              "--max-new", str(a.max_new), "--out", str(out), "--tag", a.model + "-humaneval",
                        "--resume", str(out / (a.model + "-humaneval.jsonl"))])
        return rc
    finally:
        p.terminate()
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
        time.sleep(5)


if __name__ == "__main__":
    raise SystemExit(main())
