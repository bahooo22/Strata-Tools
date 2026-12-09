#!/usr/bin/env python
"""qwen4_speed_2026-12-05.py - pp/tg of a Qwen4 GGUF server on the q4_lite geometry engine.

Starts serve.server with the model's pack/trunk/PLE, waits /health, sends one 12k-token prompt with
256 new tokens, reads pp/tg from the engine log line, stops the server.

  python qwen4_speed_2026-12-05.py --pack P --trunk T --ple G --ctx 32768 --port 8187 --tag heretic-32k --out DIR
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
import urllib.request

CUDA = pathlib.Path(r"F:/CUDA/cuda-13.3/bin")
ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/wt-f73230dbd")
EXE = pathlib.Path(r"G:/tmp/build-q4lite-geom/strata.exe")
TOKENIZER = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/qt4-tokenizer")
PROFILE = pathlib.Path(r"C:/Projects/Strata-3060Ti/tmp/qwen4-profile.bin")
MASTER = pathlib.Path(r"E:\tmp\master.txt")
LINE = re.compile(r"prompt\s+(\d+)\s+tokens.*?read in\s+\d+\s*ms\s*\(([\d.]+)\s*tok/s\).*?(\d+)\s+generated in\s+\d+\s*ms\s*\(([\d.]+)\s*tok/s\)", re.S)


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
    ap.add_argument("--ctx", type=int, default=32768)
    ap.add_argument("--kv", default="fp16")
    ap.add_argument("--port", type=int, default=8187)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--prompt-tokens", type=int, default=12000)
    ap.add_argument("--gen", type=int, default=256)
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    log = out / (a.tag + "-engine.log")
    args = ["--pack", a.pack, "--native", a.trunk, "--native-dense-gguf", a.trunk, "--ple-gguf", a.ple,
            "--expert-profile", str(PROFILE), "--expert-cache", "auto", "--spec", "2", "--prefill", "2048",
            "--ple-io", "direct", "--max-context", str(a.ctx), "--kv", a.kv]
    cfg = {"exe": str(EXE), "cwd": str(EXE.parent), "args": args,
           "tokenizer": str(TOKENIZER) if TOKENIZER.is_dir() else "", "model_name": a.tag, "arch": "qwen4exp_q4_lite",
           "lib_dirs": [str(EXE.parent), str(CUDA)], "log": str(log), "port": a.port,
           "lazy_load": False, "min_free_vram_mib": 0,
           "env": {"PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("q4speed-%d.json" % a.port)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, "PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp),
                          "--port", str(a.port)], cwd=str(ROOT / "terminal"), env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        t0 = time.time()
        if not wait_health(a.port, 1200):
            rec = {"tag": a.tag, "ctx": a.ctx, "error": "serve did not start"}
        else:
            start_s = time.time() - t0
            master = MASTER.read_text(encoding="utf-8", errors="replace") if MASTER.is_file() else "The quick brown fox. "
            prompt = (master * (1 + a.prompt_tokens * 4 // max(len(master), 1)))[: a.prompt_tokens * 4]
            body = {"messages": [{"role": "user", "content": prompt + "\n\nReply with the single word OK."}],
                    "max_tokens": a.gen, "temperature": 0}
            req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % a.port,
                                         data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
            t1 = time.time()
            with urllib.request.urlopen(req, timeout=3600) as r:
                resp = json.load(r)
            wall = time.time() - t1
            time.sleep(1.5)
            text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
            m = LINE.search(text[-20000:])
            rec = {"tag": a.tag, "ctx": a.ctx, "start_s": round(start_s, 1), "wall_s": round(wall, 2),
                   "usage": resp.get("usage") or {}}
            if m:
                rec.update({"pp_tok_s": float(m.group(2)), "tg_tok_s": float(m.group(4)),
                            "prompt_tokens": int(m.group(1)), "generated": int(m.group(3))})
        print(json.dumps(rec, ensure_ascii=False), flush=True)
        with (out / "speed.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    finally:
        p.terminate()
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
        time.sleep(5)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
