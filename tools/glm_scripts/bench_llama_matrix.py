"""Одна точка матрицы llama.cpp: поднять сервер, прогреть, снять pp/tg, погасить.

Запуск:
    python bench_llama_matrix.py --model <gguf> --tag iq4xs --ctx 48000 --ncmoe 32 \
        --ctk q8_0 --ctv q8_0 --ub 512 --b 2048 --load-mode none [--spec draft-mtp]

Печатает одну JSON-строку с результатом; журнал сервера — E:\\tmp\\llama-bench-<tag>.log.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import time
import urllib.request

LLAMA = pathlib.Path(r"E:\eXample\Documents\Source\Github\Fork\Strata\third_party\llama.cpp\build\bin\llama-server.exe")
CUDA_BIN = r"F:\CUDA\cuda-13.3\bin"
LOG_DIR = pathlib.Path(r"E:\tmp")


def http_json(url: str, body: dict | None, timeout: int = 300) -> dict | None:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def wait_health(port: int, proc: subprocess.Popen, limit: int = 300) -> bool:
    t0 = time.time()
    while time.time() - t0 < limit:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(2)
    return False


def nvidia() -> dict:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=15).stdout.strip()
        used, total = [int(x) for x in out.split(",")]
        return {"vram_used_mib": used, "vram_total_mib": total}
    except Exception:
        return {}


def free_ram_gib() -> float | None:
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command",
                              "(Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory"],
                             capture_output=True, text=True, timeout=20).stdout.strip().splitlines()[-1]
        return round(int(out) / 1024 / 1024, 2)
    except Exception:
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--tag", default="run")
    ap.add_argument("--ctx", type=int, default=48000)
    ap.add_argument("--ncmoe", type=int, default=32)
    ap.add_argument("--ctk", default="q8_0")
    ap.add_argument("--ctv", default="q8_0")
    ap.add_argument("--ub", type=int, default=512)
    ap.add_argument("--b", type=int, default=2048)
    ap.add_argument("--load-mode", default="none")
    ap.add_argument("--spec", default="")
    ap.add_argument("--gen", type=int, default=256)
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--bin", default=str(LLAMA), help="путь к llama-server.exe (mainline или ik)")
    ap.add_argument("--extra", default="", help="дополнительные флаги через пробел")
    ap.add_argument("--no-load-mode", action="store_true", help="для ik: флага --load-mode нет")
    ap.add_argument("--port", type=int, default=8091)
    a = ap.parse_args()

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log = LOG_DIR / f"llama-bench-{a.tag}.log"
    cmd = [a.bin, "-m", a.model, "-ngl", "99",
           "--n-cpu-moe", str(a.ncmoe), "-c", str(a.ctx), "-np", "1", "-fa", "on",
           "-ctk", a.ctk, "-ctv", a.ctv, "-ub", str(a.ub), "-b", str(a.b),
           "-t", "6", "-tb", "8", "--host", "127.0.0.1", "--port", str(a.port)]
    if not a.no_load_mode:
        cmd += ["--load-mode", a.load_mode]
    if a.extra:
        cmd += a.extra.split()
    if a.spec:
        cmd += ["--spec-type", a.spec]
    env = dict(**__import__("os").environ)
    env["PATH"] = CUDA_BIN + ";" + env.get("PATH", "")
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(cmd, stdout=fh, stderr=subprocess.STDOUT, env=env)
    result: dict = {"tag": a.tag, "model": pathlib.Path(a.model).name, "ctx": a.ctx, "ncmoe": a.ncmoe,
                    "ctk": a.ctk, "ctv": a.ctv, "ub": a.ub, "b": a.b, "load_mode": a.load_mode,
                    "spec": a.spec, "log": str(log)}
    try:
        ok = wait_health(a.port, proc)
        result["loaded"] = ok
        if not ok:
            tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-3:]
            result["fail_tail"] = tail
            return_code = 1
        else:
            result.update(nvidia())
            result["free_ram_gib"] = free_ram_gib()
            para = ("Локальная модель считает токены на своём железе и не отправляет данные наружу. "
                    "Ответ приходит медленнее облака, зато работает без сети и без подписки. ")
            long_prompt = (para * 60)[:6000]
            http_json(f"http://127.0.0.1:{a.port}/completion", {"prompt": "Привет", "n_predict": 8,
                                                               "temperature": 0}, timeout=120)
            import statistics
            pps: list[float] = []
            tgs: list[float] = []
            all_pp: list[float] = []
            all_tg: list[float] = []
            timings: dict = {}
            for i in range(max(1, a.repeats)):
                time.sleep(5)
                data = http_json(f"http://127.0.0.1:{a.port}/completion",
                                 {"prompt": long_prompt, "n_predict": 1, "temperature": 0, "cache_prompt": False},
                                 timeout=600)
                pp = (data or {}).get("timings", {}).get("prompt_per_second")
                t0 = time.time()
                data = http_json(f"http://127.0.0.1:{a.port}/completion",
                                 {"prompt": long_prompt, "n_predict": a.gen, "temperature": 0, "cache_prompt": True,
                                  "ignore_eos": True},
                                 timeout=900)
                result[f"wall_s_{i}"] = round(time.time() - t0, 2)
                timings = (data or {}).get("timings", {})
                tg = timings.get("predicted_per_second", 0)
                if pp:
                    pps.append(pp)
                    all_pp.append(round(pp, 2))
                tgs.append(tg)
                all_tg.append(round(tg, 2))
            result["pp_all"] = all_pp
            result["tg_all"] = all_tg
            result["pp_tok_s"] = round(statistics.median(pps), 2) if pps else None
            result["tg_tok_s"] = round(statistics.median(tgs), 2) if tgs else None
            result["timings"] = timings
            result.update(nvidia())
            return_code = 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
    print(json.dumps(result, ensure_ascii=False))
    return return_code


if __name__ == "__main__":
    raise SystemExit(main())
