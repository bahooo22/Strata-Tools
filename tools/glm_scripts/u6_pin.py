#!/usr/bin/env python
"""u6_pin.py - q36 pinned-layers probe: the 12k prompt with STRATA_Q36_PINNED_LAYERS unset / -1 / 4.

  python -X utf8 u6_pin.py --exe EXE --pin -1 --out DIR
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
    ap.add_argument("--exe", default=r"G:/tmp/build-u6-main/strata-q36.exe")
    ap.add_argument("--pin", default="unset")
    ap.add_argument("--tokens", type=int, default=12000)
    ap.add_argument("--out", required=True)
    ap.add_argument("--env", action="append", default=[])
    a = ap.parse_args()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    tag = "pin%s" % a.pin
    port = cb._free_port(8240)
    cfg = {"exe": a.exe, "cwd": str(pathlib.Path(a.exe).parent),
           "args": ["--native", HUHUI, "--max-context", "32768", "--chunk", "128", "--batch", "1", "--prefill", "2048",
                    "--mtp", "0", "--kv-type", "q4_0", "--super-chunk", "8", "--att-mb", "256", "--vram-reserve-mib", "512"],
           "tokenizer": TOK, "model_name": tag, "arch": "qwen35moe",
           "lib_dirs": [str(pathlib.Path(a.exe).parent), str(cb.CUDA)], "log": str(out / (tag + "-engine.log")),
           "port": port, "lazy_load": False, "min_free_vram_mib": 0}
    envs = {}
    if a.pin != "unset":
        envs["STRATA_Q36_PINNED_LAYERS"] = str(a.pin)
    for e in a.env:
        k, _, v = e.partition("=")
        envs[k] = v
    if envs:
        cfg["env"] = envs
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("u6pin-%d.json" % port)
    cfgp.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    env = {**os.environ, "PATH": str(cb.CUDA) + ";" + os.environ.get("PATH", "")}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp), "--port", str(port)],
                         cwd=r"C:/Projects/Strata-3060Ti/engine/terminal", env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    err = ""
    t0 = time.time()
    try:
        if not wait(port):
            print("pin%s: serve did not start" % a.pin); return 2
        corpus = cb.load_corpus(int(a.tokens * cb.CHARS_PER_TOKEN))
        body = {"messages": [{"role": "user", "content": corpus + "\n\nСкажи одним словом: готово?"}],
                "max_tokens": 16, "temperature": 0}
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port,
                                     data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=1800) as r:
            j = json.load(r)
        ans = (((j.get("choices") or [{}])[0].get("message") or {}).get("content") or "")[:40]
    except Exception as e:
        err = "%s: %s" % (type(e).__name__, str(e)[:100]); ans = ""
    finally:
        p.terminate()
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
    print(json.dumps({"pin": a.pin, "sec": round(time.time() - t0, 1), "error": err, "answer": ans}, ensure_ascii=False))
    return 0 if not err else 3


if __name__ == "__main__":
    raise SystemExit(main())
