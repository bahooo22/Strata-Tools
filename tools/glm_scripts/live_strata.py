"""Одна точка Страты: поднять serve.server с конфигом, заполнить master.txt, снять pp/tg из лога.

    python live_strata.py <cfg-name> <prefill> <chars> <port> [reserve]

cfg-name — файл harness/config/<cfg-name>.json без расширения (например strata-kat-iq4xs-80k).
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
name, prefill, chars, port = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
reserve = sys.argv[5] if len(sys.argv) > 5 else None
CFG = ROOT / "harness" / "config" / f"{name}.json"
ENGINE_LOG = ROOT / "harness" / "logs" / f"{name}.log"
SERVER_LOG = pathlib.Path(rf"E:\tmp\strata-{port}_server.log")
TMP_CFG = pathlib.Path(rf"E:\tmp\strata-{port}.json")

master = pathlib.Path(r"E:\tmp\master.txt").read_text(encoding="utf-8", errors="replace")[:chars]

cfg = json.loads(CFG.read_text(encoding="utf-8"))
args = cfg["args"]
args[args.index("--prefill") + 1] = prefill
if reserve is not None and "--vram-reserve-mib" in args:
    args[args.index("--vram-reserve-mib") + 1] = reserve
cfg["port"] = port
TMP_CFG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

log_start = ENGINE_LOG.stat().st_size if ENGINE_LOG.exists() else 0
with SERVER_LOG.open("w", encoding="utf-8", errors="replace") as fh:
    proc = subprocess.Popen(
        [str(ROOT / "engine" / ".venv" / "Scripts" / "python.exe"), "-m", "serve.server",
         "--engine", "strata", "--config", str(TMP_CFG), "--port", str(port)],
        cwd=str(ROOT / "engine"), stdout=fh, stderr=subprocess.STDOUT)
try:
    for _ in range(180):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                if r.status == 200:
                    break
        except Exception:
            pass
        time.sleep(2)
    body = json.dumps({"model": cfg.get("model_name", name), "messages": [{"role": "user", "content": master}],
                       "max_tokens": 256, "temperature": 0}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    resp = None
    for attempt in range(60):   # 503 while the engine is still loading: health answers before the model is ready
        try:
            with urllib.request.urlopen(req, timeout=3600) as r:
                resp = json.load(r)
            break
        except urllib.error.HTTPError as e:
            if e.code != 503 or attempt == 59:
                raise
            time.sleep(5)
    print(json.dumps({"cfg": name, "prefill": prefill, "chars": chars,
                      "seconds": round(time.time() - t0, 1), "usage": resp.get("usage"),
                      "finish": resp.get("choices", [{}])[0].get("finish_reason")}, ensure_ascii=False))
finally:
    proc.terminate()
    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        proc.kill()

text = ENGINE_LOG.read_text(encoding="utf-8", errors="replace")[log_start:]
for line in reversed(text.splitlines()):
    if "prompt" in line and "generated" in line:
        print("engine:", line.strip())
