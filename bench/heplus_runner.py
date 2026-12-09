#!/usr/bin/env python
"""heplus_runner.py - HumanEval+ (EvalPlus test set) for a model: start serve, run eval_humaneval with --data.

  python -X utf8 heplus_runner.py --model abiray --limit 164 --max-new 1600 --out DIR
  python -X utf8 heplus_runner.py --model kat --exe G:/tmp/build-r2/strata-q36.exe --out DIR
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

sys.path.insert(0, r"C:/Projects/Strata-3060Ti/engine/docs/tools")
import ctx_bench as cb

EVAL = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/eval_humaneval_2026-12-05.py")
DATA = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-07_session/bench_new/data/HumanEvalPlus.jsonl")


def wait(port, secs=1500):
    t0 = time.time()
    while time.time() - t0 < secs:
        try:
            urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=3)
            return True
        except Exception:
            time.sleep(4)
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=sorted(cb.MODELS), required=True)
    ap.add_argument("--limit", type=int, default=164)
    ap.add_argument("--max-new", type=int, default=4096)
    ap.add_argument("--port", type=int, default=8270)
    ap.add_argument("--out", required=True)
    ap.add_argument("--exe", default="")
    ap.add_argument("--data", default=str(DATA))
    a = ap.parse_args()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    a.window = "32k"; a.prefill = "4096"; a.ckpt_n = 0
    a.port = cb._free_port(a.port)
    tag = "%s-heplus" % a.model
    p = cb.start_server(a, tag, out)
    rc = 1
    try:
        if not wait(a.port):
            print("serve did not start"); return 2
        rc = subprocess.call([sys.executable, str(EVAL), "--port", str(a.port), "--limit", str(a.limit),
                              "--max-new", str(a.max_new), "--out", str(out), "--tag", tag,
                              "--data", a.data,
                              "--resume", str(out / (tag + ".jsonl"))])
    finally:
        p.terminate()
        try: p.wait(timeout=90)
        except Exception: p.kill()
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
