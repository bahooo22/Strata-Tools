"""Одна точка перебора параметров Страты: поднять serve.server с overrides, снять pp/tg.

    python grid_sweep.py <cfg-name> <chars> <port> [--set --att-mb=256] [--set --mtp=0] ...

cfg-name — файл harness/config/<cfg-name>.json без расширения.
Переменные окружения STRATA_Q36_SUPER_CHUNK и STRATA_Q36_FA_LAYER наследуются движком.
Печатает одну JSON-строку: параметры, prompt_tokens, pp, tg, prefill_ms, gen_ms, seconds, error.
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")

args_in = sys.argv[1:]
if len(args_in) < 3:
    print(__doc__)
    raise SystemExit(2)
name, chars, port = args_in[0], int(args_in[1]), int(args_in[2])
overrides = {}
i = 3
while i < len(args_in):
    if args_in[i] == "--set" and i + 1 < len(args_in):
        key, _, value = args_in[i + 1].partition("=")
        overrides[key] = value
        i += 2
        continue
    i += 1

CFG = ROOT / "harness" / "config" / f"{name}.json"
cfg = json.loads(CFG.read_text(encoding="utf-8"))
args = cfg["args"]
for key, value in overrides.items():
    if key in args:
        args[args.index(key) + 1] = value
    else:
        args.extend([key, value])
cfg["port"] = port
TMP_CFG = pathlib.Path(rf"E:\tmp\sweep-{port}.json")
TMP_CFG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
ENGINE_LOG = pathlib.Path(cfg["log"])

master = pathlib.Path(r"E:\tmp\master.txt").read_text(encoding="utf-8", errors="replace")[:chars]
log_start = ENGINE_LOG.stat().st_size if ENGINE_LOG.exists() else 0
SERVER_LOG = pathlib.Path(rf"E:\tmp\sweep-{port}_server.log")
result = {"cfg": name, "chars": chars, "overrides": overrides,
          "super": os.environ.get("STRATA_Q36_SUPER_CHUNK"), "fa": os.environ.get("STRATA_Q36_FA_LAYER")}

proc = None
try:
    with SERVER_LOG.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(
            [str(ROOT / "engine" / ".venv" / "Scripts" / "python.exe"), "-m", "serve.server",
             "--engine", "strata", "--config", str(TMP_CFG), "--port", str(port)],
            cwd=str(ROOT / "engine"), stdout=fh, stderr=subprocess.STDOUT)
    healthy = False
    for _ in range(240):
        if proc.poll() is not None:
            break
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                if r.status == 200:
                    healthy = True
                    break
        except Exception:
            pass
        time.sleep(2)
    if not healthy:
        result["error"] = "server did not become healthy"
    else:
        body = json.dumps({"model": cfg.get("model_name", name),
                           "messages": [{"role": "user", "content": master}],
                           "max_tokens": 256, "temperature": 0}).encode()
        req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
                                     headers={"Content-Type": "application/json"})
        t0 = time.time()
        resp = None
        for attempt in range(60):
            try:
                with urllib.request.urlopen(req, timeout=3600) as r:
                    resp = json.load(r)
                break
            except urllib.error.HTTPError as e:
                if e.code != 503 or attempt == 59:
                    raise
                time.sleep(5)
        result["seconds"] = round(time.time() - t0, 1)
        result["usage"] = resp.get("usage") if resp else None
finally:
    if proc is not None:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()

text = ENGINE_LOG.read_text(encoding="utf-8", errors="replace")[log_start:] if ENGINE_LOG.exists() else ""
result["engine"] = ""
for line in reversed(text.splitlines()):
    if "prompt" in line and "generated" in line:
        result["engine"] = line.strip()
        m = re.search(r"read in (\d+) ms \(([\d.]+) tok/s\), (\d+) generated in (\d+) ms \(([\d.]+) tok/s\)", line)
        if m:
            result["prefill_ms"] = int(m.group(1))
            result["pp"] = float(m.group(2))
            result["gen_ms"] = int(m.group(4))
            result["tg"] = float(m.group(5))
        break
print(json.dumps(result, ensure_ascii=False))
