#!/usr/bin/env python
"""q36_ab65_2026-12-05.py - A/B of #65 (STRATA_Q36_ADAPT_REBALANCE 0/1) on KAT/Huihui at 160k/200k.

One engine build (G:/tmp/build-65/strata-q36.exe), the env switch is the only difference.  For each
(model, ctx) the run starts the server (serve.server, same profile as the plan: graph on, q4_0,
MTP0, super-chunk 8, att 256, reserve 512), waits /health, sends one request with a ~12k-token prompt
and 256 new tokens, then reads pp/tg from the engine log's own line
("prompt N tokens = ... read in ... (X tok/s), ... generated in ... (Y tok/s)").

  python q36_ab65_2026-12-05.py --out DIR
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
EXE = pathlib.Path(r"G:/tmp/build-65/strata-q36.exe")
TOKENIZER = pathlib.Path(r"D:/Strata/packs/qwen36-iq4xs/tokenizer")
MODELS = {
    "kat": pathlib.Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"),
    "huihui": pathlib.Path(r"D:/Strata/models/Huihui/Huihui-Qwen3.6-35B-A3B-Claude-4.7-Opus-abliterated.i1-IQ4_XS.gguf"),
}
MASTER = pathlib.Path(r"E:\tmp\master.txt")
LINE = re.compile(r"prompt\s+(\d+)\s+tokens.*?read in\s+\d+\s*ms\s*\(([\d.]+)\s*tok/s\).*?(\d+)\s+generated in\s+\d+\s*ms\s*\(([\d.]+)\s*tok/s\)", re.S)


def http_json(url, body, timeout):
    data = json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def wait_health(port, secs=600):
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


def run_one(model, ctx, env_val, port, log, prompt):
    args = ["--native", str(MODELS[model]), "--max-context", str(ctx), "--chunk", "128", "--batch", "1",
            "--prefill", "2048", "--mtp", "0", "--kv-type", "q4_0", "--vram-reserve-mib", "512",
            "--att-mb", "256", "--super-chunk", "8", "--fa", "-2"]
    cfg = {"exe": str(EXE), "cwd": str(EXE.parent), "args": args,
           "tokenizer": str(TOKENIZER) if TOKENIZER.is_dir() else "",
           "model_name": "ab65", "arch": "qwen35moe",
           "lib_dirs": [str(EXE.parent), str(CUDA)], "log": str(log), "port": port,
           "lazy_load": False, "min_free_vram_mib": 0,
           "env": {"STRATA_Q36_ADAPT_REBALANCE": env_val, "PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("ab65-%d.json" % port)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, "PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp),
                          "--port", str(port)], cwd=str(ROOT / "terminal"), env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_health(port, 900):
            return {"model": model, "ctx": ctx, "env": env_val, "error": "serve did not start"}
        t0 = time.time()
        body = {"messages": [{"role": "user", "content": prompt + "\n\nReply with the single word OK."}],
                "max_tokens": 256, "temperature": 0}
        resp = http_json("http://127.0.0.1:%d/v1/chat/completions" % port, body, timeout=3600)
        wall = time.time() - t0
        usage = resp.get("usage") or {}
        time.sleep(1.5)
        text = pathlib.Path(log).read_text(encoding="utf-8", errors="replace") if pathlib.Path(log).is_file() else ""
        m = LINE.search(text[-20000:])
        rec = {"model": model, "ctx": ctx, "env": env_val, "wall_s": round(wall, 2),
               "prompt_tokens": usage.get("prompt_tokens"), "completion_tokens": usage.get("completion_tokens"),
               "answer": ((resp.get("choices") or [{}])[0].get("message") or {}).get("content", "")[:30]}
        if m:
            rec.update({"pp_tok_s": float(m.group(2)), "prompt_tokens_log": int(m.group(1)),
                        "tg_tok_s": float(m.group(4)), "generated_log": int(m.group(3))})
        return rec
    finally:
        p.terminate()
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
        time.sleep(5)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--port", type=int, default=8186)
    ap.add_argument("--prompt-tokens", type=int, default=12000)
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    master = MASTER.read_text(encoding="utf-8", errors="replace") if MASTER.is_file() else "The quick brown fox. "
    prompt = (master * (1 + a.prompt_tokens * 4 // max(len(master), 1)))[: a.prompt_tokens * 4]
    rows = []
    for model in ("kat", "huihui"):
        for ctx in (163840, 204800):
            for env_val in ("0", "1"):
                log = out / ("engine-%s-%d-env%s.log" % (model, ctx, env_val))
                rec = run_one(model, ctx, env_val, a.port, log, prompt)
                rows.append(rec)
                print(json.dumps(rec, ensure_ascii=False), flush=True)
                (out / "ab65.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                                                encoding="utf-8")
    # the paired verdict: tg(on) vs tg(off) per (model, ctx)
    print("== pairs ==")
    for model in ("kat", "huihui"):
        for ctx in (163840, 204800):
            off = [r for r in rows if r.get("model") == model and r.get("ctx") == ctx and r.get("env") == "0"]
            on = [r for r in rows if r.get("model") == model and r.get("ctx") == ctx and r.get("env") == "1"]
            if off and on and "tg_tok_s" in off[0] and "tg_tok_s" in on[0]:
                d = (on[0]["tg_tok_s"] / off[0]["tg_tok_s"] - 1) * 100
                print(json.dumps({"model": model, "ctx": ctx, "tg_off": off[0]["tg_tok_s"],
                                  "tg_on": on[0]["tg_tok_s"], "delta_pct": round(d, 2),
                                  "pp_off": off[0].get("pp_tok_s"), "pp_on": on[0].get("pp_tok_s")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
