#!/usr/bin/env python
"""u7_probe.py — замер q36 при разных настройках VRAM (слоты экспертов): 32k full, один прогон на конфиг.

python -X utf8 u7_probe.py --out DIR --tag A
Конфиги задаются аргументами: --att-mb, --reserve, --staging-one, --expert-vram
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request

CUDA = pathlib.Path(r"F:/CUDA/cuda-13.3/bin")
ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
EXE = pathlib.Path(r"G:/tmp/build-r2/strata-q36.exe")
TRUNK = r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"
TOK = r"D:/Strata/packs/qwen36-iq4xs/tokenizer"
CORPUS = [pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/docs"), pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/README.md")]


def corpus(target_chars=100000):
    pass
    out = []
    size = 0
    for d in CORPUS:
        files = [d] if d.is_file() else sorted(d.rglob("*.md"))
        for f in files:
            try:
                t = f.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            out.append("\n\n=== FILE %s ===\n" % f.name + t)
            size += len(t)
            if size >= target_chars:
                return "".join(out)[:target_chars]
    return "".join(out)[:target_chars]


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
    ap.add_argument("--out", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--att-mb", type=int, default=256)
    ap.add_argument("--reserve", type=int, default=512)
    ap.add_argument("--staging-one", action="store_true")
    ap.add_argument("--expert-vram", default="")
    ap.add_argument("--port", type=int, default=8361)
    ap.add_argument("--gen", type=int, default=256)
    ap.add_argument("--window", choices=("32k","200k"), default="32k")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ctx = {"32k": 32768, "200k": 204800}[a.window]
    args = ["--native", TRUNK, "--max-context", str(ctx), "--chunk", "128", "--batch", "1",
            "--prefill", "2048", "--mtp", "0", "--draft-vocab", "8192", "--kv-type", "q4_0",
            "--vram-reserve-mib", str(a.reserve), "--att-mb", str(a.att_mb), "--super-chunk", "8"]
    if a.window != "32k":
        args += ["--no-graph"]
    if a.expert_vram:
        args += ["--expert-vram", a.expert_vram]
    env = {**os.environ, "PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}
    if a.staging_one:
        env["STRATA_Q36_STAGING_ONE"] = "1"
    cfg = {"exe": str(EXE), "cwd": str(EXE.parent), "args": args, "tokenizer": TOK, "model_name": a.tag,
           "arch": "qwen35moe", "lib_dirs": [str(EXE.parent), str(CUDA)],
           "log": str((out / (a.tag + "-engine.log")).resolve()), "port": a.port, "lazy_load": False,
           "min_free_vram_mib": 0, "env": {k: v for k, v in env.items() if k.startswith("STRATA_")}}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("u7-%s.json" % a.tag)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp),
                          "--port", str(a.port)], cwd=str(ROOT / "engine/terminal"), env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait(a.port):
            print("serve did not start"); return 2
        nchars = 100000 if a.window == "32k" else 540000
        body = {"messages": [{"role": "user", "content": corpus(nchars)}], "max_tokens": a.gen, "temperature": 0}
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % a.port, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=3600) as r:
                json.load(r)
        except urllib.error.HTTPError as e:
            raise RuntimeError("HTTP %d: %s" % (e.code, e.read()[:500].decode("utf-8", "replace")))
    finally:
        p.terminate()
        try:
            p.wait(timeout=90)
        except Exception:
            p.kill()
    log = (out / (a.tag + "-engine.log")).read_text(encoding="utf-8", errors="replace")
    m = re.search(r"hybrid experts: (\d+) of", log)
    pp = re.search(r"prompt (\d+) tokens.*?read in \d+ ms \(([\d.]+) tok/s\).*?(\d+) generated in \d+ ms \(([\d.]+) tok/s\)", log)
    res = {"tag": a.tag, "slots": int(m.group(1)) if m else None,
           "prompt_tokens": int(pp.group(1)) if pp else None,
           "pp": float(pp.group(2)) if pp else None, "tg": float(pp.group(4)) if pp else None,
           "att_mb": a.att_mb, "reserve": a.reserve, "staging_one": a.staging_one, "expert_vram": a.expert_vram}
    (out / (a.tag + "-result.json")).write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
