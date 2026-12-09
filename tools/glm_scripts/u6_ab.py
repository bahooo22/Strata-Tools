#!/usr/bin/env python
"""u6_ab.py - q36 prompt-checkpoint A/B: a long prompt, then the same prompt + a tail (the checkpoint must resume it).

  python -X utf8 u6_ab.py --exe G:/tmp/build-u6/strata-q36.exe --unused-arg 0|1024 --out DIR
Prints the engine's prompt lines (reused) for both requests and the wall times.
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


def ask(port, text, gen=32):
    return ask_messages(port, [{"role": "user", "content": text}], gen)


def ask_messages(port, messages, gen=32):
    body = {"messages": messages, "max_tokens": gen, "temperature": 0}
    req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port,
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=1800) as r:
        j = json.load(r)
    return j, time.time() - t0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default=r"G:/tmp/build-u6/strata-q36.exe")
    ap.add_argument("--cache-mib", type=int, default=0, help="legacy U6 ring size; 0 = off (R2 uses STRATA_Q36_CKPT_N)")
    ap.add_argument("--prompt-tokens", type=int, default=12000)
    ap.add_argument("--out", required=True)
    ap.add_argument("--env", action="append", default=[])
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    tag = "u6-cache%d" % a.cache_mib
    port = cb._free_port(8210)
    cfg = {"exe": a.exe, "cwd": str(pathlib.Path(a.exe).parent),
           "args": ["--native", HUHUI, "--max-context", "32768", "--chunk", "128", "--batch", "1", "--prefill", "2048",
                    "--mtp", "0", "--kv-type", "q4_0", "--super-chunk", "8", "--att-mb", "256", "--vram-reserve-mib", "512"],
           "tokenizer": TOK, "model_name": tag, "arch": "qwen35moe",
           "lib_dirs": [str(pathlib.Path(a.exe).parent), str(cb.CUDA)], "log": str(out / (tag + "-engine.log")),
           "port": port, "lazy_load": False, "min_free_vram_mib": 0}
    if a.cache_mib > 0:
        cfg["env"] = {"STRATA_Q36_CONV_CACHE_MIB": str(a.cache_mib)}
    for e in a.env:
        k, _, v = e.partition("=")
        cfg.setdefault("env", {})[k] = v
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("u6ab-%d.json" % port)
    cfgp.write_text(json.dumps(cfg, indent=1), encoding="utf-8")
    env = {**os.environ, "PATH": str(cb.CUDA) + ";" + os.environ.get("PATH", "")}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp), "--port", str(port)],
                         cwd=r"C:/Projects/Strata-3060Ti/engine/terminal", env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait(port):
            print("serve did not start"); return 2
        corpus = cb.load_corpus(int(a.prompt_tokens * cb.CHARS_PER_TOKEN))
        first = corpus + "\n\nСкажи одним словом: готово?"
        r1, t1 = ask(port, first)
        msg1 = (r1.get("choices") or [{}])[0].get("message") or {}
        ans1 = json.dumps(msg1, ensure_ascii=False, sort_keys=True)
        r2, t2 = ask_messages(port, [{"role": "user", "content": first},
                                     {"role": "assistant", "content": ans1},
                                     {"role": "user", "content": "Хвост: продолжение разговора номер два."}])
        import hashlib as _h
        msg2 = (r2.get("choices") or [{}])[0].get("message") or {}
        ans2 = json.dumps(msg2, ensure_ascii=False, sort_keys=True)
        rows = {"tag": tag, "cache_mib": a.cache_mib, "t1": round(t1, 1), "t2": round(t2, 1),
                "usage1": r1.get("usage"), "usage2": r2.get("usage"),
                "ans1_sha": _h.sha256(ans1.encode()).hexdigest(), "ans2_sha": _h.sha256(ans2.encode()).hexdigest()}
        (out / (tag + ".json")).write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(json.dumps(rows, ensure_ascii=False))
    finally:
        p.terminate()
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
