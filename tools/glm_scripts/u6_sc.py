#!/usr/bin/env python
"""u6_sc.py - q36 super-chunk switch probe: the same 12k prompt with --super-chunk N (N=1..8), cache off.

  python -X utf8 u6_sc.py --exe G:/tmp/build-u6/strata-q36.exe --sc 1 --out DIR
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

HUHUI = r"D:/Strata/models/Huihui/Huihui-Qwen3.6-35B-A3B-Claude-4.7-Opus-abliterated.i1-IQ4_XS.gguf"
TOK = r"D:/Strata/packs/qwen36-iq4xs/tokenizer"


def wait(port, secs=900):
    t0 = time.time()
    while time.time() - t0 < secs:
        try:
            urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=3)
            return True
        except Exception:
            time.sleep(3)
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=r"G:/tmp/build-u6/strata-q36.exe")
    ap.add_argument("--sc", type=int, default=1)
    ap.add_argument("--tokens", type=int, default=12000)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    tag = "sc%d" % a.sc
    port = cb._free_port(8220)
    cfg = {"exe": a.exe, "cwd": str(pathlib.Path(a.exe).parent),
           "args": ["--native", HUHUI, "--max-context", "32768", "--chunk", "128", "--batch", "1", "--prefill", "2048",
                    "--mtp", "0", "--kv-type", "q4_0", "--super-chunk", str(a.sc), "--att-mb", "256", "--vram-reserve-mib", "512"],
           "tokenizer": TOK, "model_name": tag, "arch": "qwen35moe",
           "lib_dirs": [str(pathlib.Path(a.exe).parent), str(cb.CUDA)], "log": str(out / (tag + "-engine.log")),
           "port": port, "lazy_load": False, "min_free_vram_mib": 0}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("u6sc-%d.json" % port)
    cfgp.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    env = {**os.environ, "PATH": str(cb.CUDA) + ";" + os.environ.get("PATH", "")}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp), "--port", str(port)],
                         cwd=r"C:/Projects/Strata-3060Ti/engine/terminal", env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    err = ""
    t0 = time.time()
    try:
        if not wait(port):
            print("sc%d: serve did not start" % a.sc); return 2
        corpus = cb.load_corpus(int(a.tokens * cb.CHARS_PER_TOKEN))
        body = {"messages": [{"role": "user", "content": corpus + "\n\nСкажи одним словом: готово?"}],
                "max_tokens": 16, "temperature": 0}
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port,
                                     data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=1800) as r:
            j = json.load(r)
        ans = (((j.get("choices") or [{}])[0].get("message") or {}).get("content") or "")[:60]
    except Exception as e:
        err = "%s: %s" % (type(e).__name__, str(e)[:120]); ans = ""
    finally:
        p.terminate()
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
    res = {"sc": a.sc, "sec": round(time.time() - t0, 1), "error": err, "answer": ans}
    print(json.dumps(res, ensure_ascii=False))
    return 0 if not err else 3


if __name__ == "__main__":
    raise SystemExit(main())
