"""Сравнение выходов fp32-KV и q8-KV Страты на одинаковых промптах (greedy).

    python parity_kv.py --ctx 16384

Запускает сервер дважды (fp32 и q8_0), шлёт три промпта с temperature 0, печатает ответы и
совпадение по префиксу.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import time
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import bench_strata_window as bsw  # noqa: E402

PROMPTS = [
    "Перечисли три причины, почему локальная модель лучше облака. Кратко.",
    "Напиши на Python функцию, которая считает факториал. Только код.",
    "Объясни в двух предложениях, что такое квантование KV-кэша.",
]


def ask(port: int, model: str, text: str, n: int = 48) -> str:
    body = {"model": model, "messages": [{"role": "user", "content": text}], "max_tokens": n,
            "temperature": 0, "chat_template_kwargs": {"enable_thinking": False}}
    data = json.dumps(body).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1200) as r:
        d = json.load(r)
    return d["choices"][0]["message"].get("content") or ""


def run(kv: str, ctx: int, port: int) -> list[str]:
    cfg = json.loads(bsw.BASE_CFG.read_text(encoding="utf-8"))
    args = list(cfg["args"])
    for i, a in enumerate(args):
        if a == "--max-context":
            args[i + 1] = str(ctx)
    args += ["--vram-reserve-mib", "768"]
    if kv:
        args += ["--kv-type", kv]
    cfg["args"] = args
    cfg["port"] = port
    tmp = bsw.ROOT / "config" / f"_parity-{kv or 'fp32'}.json"
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")
    log = pathlib.Path(r"E:\tmp") / f"strata-parity-{kv or 'fp32'}.log"
    env = dict(**__import__("os").environ)
    env["PATH"] = r"F:\CUDA\cuda-13.3\bin;" + env.get("PATH", "")
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen([str(bsw.PY), str(bsw.STRATA / "serve" / "server.py"), "--engine", "strata",
                                 "--config", str(tmp), "--port", str(port)],
                                stdout=fh, stderr=subprocess.STDOUT, env=env)
    out: list[str] = []
    try:
        t0 = time.time()
        while time.time() - t0 < 420:
            if proc.poll() is not None:
                break
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2)
                break
            except Exception:
                time.sleep(2)
        ask(port, cfg.get("model_name", "m"), "привет", 8)
        for p in PROMPTS:
            out.append(ask(port, cfg.get("model_name", "m"), p))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
        subprocess.run(["taskkill", "/F", "/IM", "strata-q36.exe"], capture_output=True, text=True)
        try:
            tmp.unlink()
        except OSError:
            pass
    return out


def common_prefix(a: str, b: str) -> int:
    n = 0
    for x, y in zip(a, b):
        if x != y:
            break
        n += 1
    return n


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ctx", type=int, default=16384)
    ap.add_argument("--a", default="", help="тип KV первого прогона (пусто — fp32)")
    ap.add_argument("--b", default="q8_0", help="тип KV второго прогона")
    a = ap.parse_args()
    fa = run(a.a, a.ctx, 8082)
    fb = run(a.b, a.ctx, 8083)
    same = 0
    for i, (x, y) in enumerate(zip(fa, fb)):
        cp = common_prefix(x, y)
        if x == y:
            same += 1
        print(f"\n--- промпт {i + 1}: совпадение по префиксу {cp} символов, идентично={x == y}")
        print(f"{a.a or 'fp32'}:", x[:200].replace("\n", " "))
        print(f"{a.b or 'fp32'}:", y[:200].replace("\n", " "))
    print(f"\nидентичных ответов: {same} из {len(fa)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
