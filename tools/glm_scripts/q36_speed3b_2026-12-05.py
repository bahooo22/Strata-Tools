#!/usr/bin/env python
"""q36_speed3b_2026-12-05.py - common-profile speed of main/candidate/baseline (ctx 32768, no fork flags).

Upstream's q36 engine has no --kv-type/--super-chunk/--fa/--att-mb/--vram-reserve-mib, so the 160k/200k
profile is a fork-only capability; this run uses only flags every build accepts, ctx 32768, KV fp16
(the default).  pp/tg from the engine log line.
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
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-05_session/upstream-merge-71/speed3b")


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


def run_one(build, model, port, prompt):
    exe = EXES[build]
    args = ["--native", str(MODELS[model]), "--max-context", "32768", "--chunk", "128", "--batch", "1",
            "--prefill", "2048", "--mtp", "0"]
    log = OUT / ("engine-%s-%s.log" % (build, model))
    cfg = {"exe": str(exe), "cwd": str(exe.parent), "args": args,
           "tokenizer": str(TOKENIZER) if TOKENIZER.is_dir() else "", "model_name": "speed3b", "arch": "qwen35moe",
           "lib_dirs": [str(exe.parent), str(CUDA)], "log": str(log), "port": port,
           "lazy_load": False, "min_free_vram_mib": 0,
           "env": {"PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}}
    cfgp = pathlib.Path(tempfile.gettempdir()) / ("speed3b-%d.json" % port)
    cfgp.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")
    env = {**os.environ, "PATH": str(CUDA) + os.pathsep + os.environ.get("PATH", "")}
    p = subprocess.Popen([sys.executable, "-m", "serve.server", "--engine", "strata", "--config", str(cfgp),
                          "--port", str(port)], cwd=str(ROOT / "terminal"), env=env,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_health(port, 900):
            return {"build": build, "model": model, "error": "serve did not start"}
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
        rec = {"build": build, "model": model, "wall_s": round(wall, 2), "usage": resp.get("usage") or {}}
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
            rec = run_one(build, model, port, prompt)
            rows.append(rec)
            print(json.dumps(rec, ensure_ascii=False), flush=True)
            (OUT / "speed3b.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n",
                                               encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
