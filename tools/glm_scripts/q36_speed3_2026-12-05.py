#!/usr/bin/env python
"""q36_speed3_2026-12-05.py - q36 speed of three builds on KAT/Huihui at 160k/200k.

main      = G:/tmp/build-65/strata-q36.exe with STRATA_Q36_ADAPT_REBALANCE=0 (the default-off code)
candidate = G:/tmp/build-f73230/strata-q36.exe (fork + upstream 0.2.27 merge)
baseline  = G:/tmp/build-upstream-f73230/strata-q36.exe (clean upstream f73230dbd)

pp/tg come from the engine log line "prompt N tokens = ... read in ... (X tok/s), ... generated ... (Y tok/s)".
"""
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
TOKENIZER = pathlib.Path(r"D:/Strata/packs/qwen36-iq4xs/tokenizer")
MASTER = pathlib.Path(r"E:\tmp\master.txt")
EXES = {
    "main": pathlib.Path(r"G:/tmp/build-65/strata-q36.exe"),
    "candidate": pathlib.Path(r"G:/tmp/build-f73230/strata-q36.exe"),
    "baseline": pathlib.Path(r"G:/tmp/build-upstream-f73230/strata-q36.exe"),
}
MODELS = {
    "kat": pathlib.Path(r"D:/Strata/models/katcoder/KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf"),
    "huihui": pathlib.Path(r"D:/Strata/models/Huihui/Huihui-Qwen3.6-35B-A3B-Claude-4.7-Opus-abliterated.i1-IQ4_XS.gguf"),
}
LINE = re.compile(r"prompt\s+(\d+)\s+tokens.*?read in\s+\d+\s*ms\s*\(([\d.]+)\s*tok/s\).*?(\d+)\s+generated in\s+\d+\s*ms\s*\(([\d.]+)\s*tok/s\)", re.S)
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-05_session/upstream-merge-71/speed3")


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


def run_one(build, model, ctx, port, prompt):
    exe = EXES[build]
    args = ["--native", str(MODELS[model]), "--max-context", str(ctx), "--chunk", "128", "--batch", "1",
            "--prefill", "2048", "--mtp", "0", "--kv-type", "q4_0", "--vram-reserve-mib", "512",
            "--att-mb", "256", "--super-chunk", "8", "--fa", "-2"]
    log = OUT / ("engine-%s-%s-%d.log" % (build, model, ctx))
    cfg = {"exe": str(exe), "cwd": str(exe.parent), "args": args,
           "tokenizer": str(TOKENIZER) if TOKENIZER.is_dir() else "", "model_name": "speed3", "arch": "qwen35moe",
           "lib_dirs": [str(exe.parent), str(CUDA)], "log": str(log), "port": port,
           "lazy_load": False, "min_free_vram_mib": 0,
           "env": {"STRATA_Q36_ADAPT_REBALANCE": "0", "PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("speed3-%d.json" % port)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, "PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp),
                          "--port", str(port)], cwd=str(ROOT / "terminal"), env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_health(port, 900):
            return {"build": build, "model": model, "ctx": ctx, "error": "serve did not start"}
        body = {"messages": [{"role": "user", "content": prompt + "\n\nReply with the single word OK."}],
                "max_tokens": 256, "temperature": 0}
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port,
                                     data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=3600) as r:
            resp = json.load(r)
        wall = time.time() - t0
        time.sleep(1.5)
        text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
        m = LINE.search(text[-20000:])
        rec = {"build": build, "model": model, "ctx": ctx, "wall_s": round(wall, 2),
               "usage": resp.get("usage") or {}}
        if m:
            rec.update({"pp_tok_s": float(m.group(2)), "tg_tok_s": float(m.group(4)),
                        "prompt_tokens": int(m.group(1)), "generated": int(m.group(3))})
        return rec
    finally:
        p.terminate()
        try:
            p.wait(timeout=60)
        except subprocess.TimeoutExpired:
            p.kill()
        time.sleep(5)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    port = 8186
    master = MASTER.read_text(encoding="utf-8", errors="replace") if MASTER.is_file() else "The quick brown fox. "
    prompt = (master * (1 + 12000 * 4 // max(len(master), 1)))[: 12000 * 4]
    rows = []
    for build in ("main", "candidate", "baseline"):
        for model in ("kat", "huihui"):
            for ctx in (163840, 204800):
                rec = run_one(build, model, ctx, port, prompt)
                rows.append(rec)
                print(json.dumps(rec, ensure_ascii=False), flush=True)
                (OUT / "speed3.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                                                  encoding="utf-8")
    print("== table ==")
    for model in ("kat", "huihui"):
        for ctx in (163840, 204800):
            line = {"model": model, "ctx": ctx}
            for build in ("main", "candidate", "baseline"):
                r = [x for x in rows if x.get("build") == build and x.get("model") == model and x.get("ctx") == ctx]
                if r and "tg_tok_s" in r[0]:
                    line[build + "_tg"] = r[0]["tg_tok_s"]
                    line[build + "_pp"] = r[0]["pp_tok_s"]
            print(json.dumps(line, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
