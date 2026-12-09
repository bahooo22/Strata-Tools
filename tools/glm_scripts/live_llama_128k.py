"""Замер llama на длинном промпте с параметризуемыми -t/-tb/-np (наследник bench_dialog.py).

    python live_llama_128k.py --model ... --ctx 131072 --ncmoe 30 --ub 8192 --fill 112000 \
        --tag t4 --t 4 --tb 8

Отличие от bench_dialog.py только в том, что потоки и -np не зашиты: src/llama-context.cpp их
не переопределяет, а sweep A3 меняет именно их.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
SERVER = ROOT / "llama-master" / "build-master" / "bin" / "llama-server.exe"
CUDA_BIN = r"F:\CUDA\cuda-13.3\bin"


def http(url: str, body: dict, timeout: int = 3600) -> dict:
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def wait_health(port: int, proc: subprocess.Popen, limit: int = 600) -> bool:
    t0 = time.time()
    while time.time() - t0 < limit:
        if proc.poll() is not None:
            return False
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2)
            return True
        except Exception:
            time.sleep(1)
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--ctx", type=int, default=131072)
    ap.add_argument("--ncmoe", type=int, default=30)
    ap.add_argument("--ub", type=int, default=8192)
    ap.add_argument("--batch", type=int, default=2048)
    ap.add_argument("--fill", type=int, default=112000)
    ap.add_argument("--cpt", type=float, default=3.0)
    ap.add_argument("--n", type=int, default=64)
    ap.add_argument("--port", type=int, default=8081)
    ap.add_argument("--master", default=r"E:\tmp\master.txt")
    ap.add_argument("--tag", default="llama-128k")
    ap.add_argument("--t", type=int, default=6)
    ap.add_argument("--tb", type=int, default=8)
    ap.add_argument("--np", type=int, default=1)
    ap.add_argument("--load-mode", default="none")
    ap.add_argument("--bin", default=str(SERVER))
    ap.add_argument("--env", action="append", default=[])
    ap.add_argument("--server-arg", action="append", default=[])
    ap.add_argument("--timeout", type=int, default=3600,
                    help="секунд на HTTP-запрос генерации; 160k Q5 требует не меньше 5400")
    a = ap.parse_args()
    master = pathlib.Path(a.master).read_text(encoding="utf-8", errors="replace")
    text = master[: int(a.fill * a.cpt)]
    env = dict(os.environ)
    env["PATH"] = CUDA_BIN + ";" + env.get("PATH", "")
    for kv in a.env:
        k, _, v = kv.partition("=")
        env[k] = v
    cmd = [a.bin, "-m", a.model, "-c", str(a.ctx), "--n-cpu-moe", str(a.ncmoe),
           "-ngl", "99", "-ctk", "q4_0", "-ctv", "q4_0", "-fa", "on",
           "-ub", str(a.ub), "-b", str(a.batch), "--host", "127.0.0.1", "--port", str(a.port),
           "-t", str(a.t), "-tb", str(a.tb), "-np", str(a.np)]
    if a.load_mode:
        cmd += ["--load-mode", a.load_mode]
    cmd += a.server_arg
    log = pathlib.Path(rf"E:\tmp\llama-{a.tag}.log")
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env)
    try:
        if not wait_health(a.port, proc):
            print(json.dumps({"tag": a.tag, "error": "server did not start"}, ensure_ascii=False))
            return 1
        body = {"prompt": text, "n_predict": a.n, "temperature": 0,
                "cache_prompt": False, "ignore_eos": True}
        t0 = time.time()
        data = http(f"http://127.0.0.1:{a.port}/completion", body, timeout=a.timeout)
        t = data.get("timings") or {}
        sha = hashlib.sha256((data.get("content") or "").encode("utf-8")).hexdigest()[:16]
        rec = {"tag": a.tag, "t": a.t, "tb": a.tb, "np": a.np, "ub": a.ub, "b": a.batch,
               "ncmoe": a.ncmoe, "ctx": a.ctx, "bin": str(a.bin),
               "seconds": round(time.time() - t0, 1), "sha": sha,
               "prompt_n": t.get("prompt_n"), "pp": t.get("prompt_per_second"),
               "tg": t.get("predicted_per_second"), "n_predict": t.get("predicted_n")}
        print(json.dumps(rec, ensure_ascii=False), flush=True)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, text=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
