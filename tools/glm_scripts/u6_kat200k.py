#!/usr/bin/env python
"""u6_kat200k.py - KAT (q36) on the harness 256k profile: full ~190k-token prompt, needle in the middle.

Uses the parameters the harness verifies: engine/terminal config strata-kat-iq4xs-256k.json
(ctx 262144, chunk 128, no-graph, prefill 2048, mtp 0, draft-vocab 8192, kv q4_0, reserve 512, att-mb 256)
plus STRATA_Q36_SUPER_CHUNK=4 / STRATA_Q36_NO_MMQ=1.

  python -X utf8 u6_kat200k.py --exe G:/tmp/build-f73230/strata-q36.exe --out DIR [--tokens 190000]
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

KAT = r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
TOK = r"D:/Strata/packs/qwen36-iq4xs/tokenizer"


def wait(port, secs=1200):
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
    ap.add_argument("--exe", default=r"G:/tmp/build-f73230/strata-q36.exe")
    ap.add_argument("--tokens", type=int, default=190000)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    tag = "kat-%dk" % (a.tokens // 1000)
    port = cb._free_port(8230)
    cfg = {"exe": a.exe, "cwd": str(pathlib.Path(a.exe).parent),
           "args": ["--native", KAT, "--max-context", "262144", "--chunk", "128", "--batch", "1", "--no-graph",
                    "--prefill", "2048", "--mtp", "0", "--draft-vocab", "8192", "--kv-type", "q4_0",
                    "--vram-reserve-mib", "512", "--att-mb", "256"],
           "tokenizer": TOK, "model_name": tag, "arch": "qwen35moe",
           "lib_dirs": [str(pathlib.Path(a.exe).parent), str(cb.CUDA)], "log": str(out / (tag + "-engine.log")),
           "port": port, "lazy_load": False, "min_free_vram_mib": 0,
           "env": {"STRATA_Q36_SUPER_CHUNK": "4", "STRATA_Q36_NO_MMQ": "1"}}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("kat200k-%d.json" % port)
    cfgp.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    env = {**os.environ, "PATH": str(cb.CUDA) + ";" + os.environ.get("PATH", "")}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp), "--port", str(port)],
                         cwd=r"C:/Projects/Strata-3060Ti/engine/terminal", env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    res = {"tag": tag, "tokens": a.tokens}
    try:
        if not wait(port):
            print("serve did not start"); return 2
        corpus = cb.load_corpus(int(a.tokens * cb.CHARS_PER_TOKEN))
        import random
        n = cb.make_needle(random.Random(5))
        prompt = cb.insert_at(corpus, n["text"], 0.5) + "\n\n" + cb.needle_question(n)
        body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": 64, "temperature": 0}
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port,
                                     data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=3600) as r:
            j = json.load(r)
        ans = (((j.get("choices") or [{}])[0].get("message") or {}).get("content") or "")
        res.update({"sec": round(time.time() - t0, 1), "usage": j.get("usage"), "answer": ans[:200],
                    **cb.hit(ans, n)})
    except Exception as e:
        res["error"] = "%s: %s" % (type(e).__name__, str(e)[:160])
    finally:
        p.terminate()
        try:
            p.wait(timeout=90)
        except subprocess.TimeoutExpired:
            p.kill()
    (out / (tag + ".json")).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False))
    return 0 if "error" not in res else 3


if __name__ == "__main__":
    raise SystemExit(main())
