"""Диалоговый замер: длинный первый ход + несколько коротких ходов с кэшем префикса.

    python bench_dialog.py --model ... --ctx 81920 --ncmoe 28 --ub 2048 --fill 77824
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
SERVER = ROOT / "engine" / "third_party" / "llama.cpp" / "build" / "bin" / "llama-server.exe"
CUDA_BIN = r"F:\CUDA\cuda-13.3\bin"
QUESTIONS = ["Кратко: какие три главные мысли этого текста?",
             "Теперь перечисли риски, о которых стоит помнить.",
             "Сформулируй один вывод в двух предложениях."]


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
    ap.add_argument("--ctx", type=int, default=81920)
    ap.add_argument("--ncmoe", type=int, default=28)
    ap.add_argument("--ub", type=int, default=2048)
    ap.add_argument("--batch", type=int, default=2048)
    ap.add_argument("--fill", type=int, default=77824)
    ap.add_argument("--cpt", type=float, default=3.0)
    ap.add_argument("--n", type=int, default=256)
    ap.add_argument("--port", type=int, default=8086)
    ap.add_argument("--master", default=r"E:\tmp\master.txt")
    ap.add_argument("--tag", default="dialog-80k")
    ap.add_argument("--load-mode", default="", help="--load-mode none|auto|mmap (пусто — дефолт llama-server)")
    ap.add_argument("--bin", default=str(SERVER), help="путь к llama-server.exe (например, build-trace/bin)")
    ap.add_argument("--env", action="append", default=[], help="NAME=VALUE для сервера (можно несколько)")
    ap.add_argument("--moe-cache-mib", type=int, default=0, help="--moe-cache-mib для llama-server (0 = не передавать)")
    ap.add_argument("--server-arg", action="append", default=[], help="доп. аргумент llama-server (можно несколько)")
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
           "-t", "6", "-tb", "8"]
    if a.load_mode:
        cmd += ["--load-mode", a.load_mode]
    if a.moe_cache_mib > 0:
        cmd += ["--moe-cache-mib", str(a.moe_cache_mib)]
    cmd += a.server_arg
    log = pathlib.Path(r"E:\tmp\dialog-llama.log")
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env)
    try:
        if not wait_health(a.port, proc):
            print("server did not start", file=sys.stderr)
            return 1
        full = text
        for turn in range(1 + len(QUESTIONS)):
            body = {"prompt": full, "n_predict": a.n, "temperature": 0,
                    "cache_prompt": True, "ignore_eos": True}
            data = http(f"http://127.0.0.1:{a.port}/completion", body)
            t = data.get("timings") or {}
            answer_sha = hashlib.sha256((data.get("content") or "").encode("utf-8")).hexdigest()[:16]
            rec = {"tag": a.tag, "turn": turn + 1, "sha": answer_sha, "prompt_n": t.get("prompt_n"),
                   "cached_n": t.get("cache_n"), "pp": t.get("prompt_per_second"),
                   "tg": t.get("predicted_per_second"), "n_predict": t.get("predicted_n")}
            print(json.dumps(rec, ensure_ascii=False), flush=True)
            answer = data.get("content") or ""
            if turn < len(QUESTIONS):
                full += answer + "\n\n" + QUESTIONS[turn] + "\n"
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
