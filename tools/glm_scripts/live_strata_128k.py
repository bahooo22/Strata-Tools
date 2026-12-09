"""Одна точка Страты на 128k: поднять serve.server с конфигом, заполнить master.txt, снять pp/tg из лога движка."""
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
CFG = ROOT / "harness" / "config" / "strata-kat-iq4xs-128k.json"
ENGINE_LOG = ROOT / "harness" / "logs" / "strata-kat-iq4xs-128k.log"
SERVER_LOG = pathlib.Path(r"E:\tmp\strata128_server.log")
TMP_CFG = pathlib.Path(r"E:\tmp\strata128-prefill.json")
PORT = 8096
prefill = sys.argv[1] if len(sys.argv) > 1 else "2048"
master = pathlib.Path(r"E:\tmp\master.txt").read_text(encoding="utf-8", errors="replace")[:368640]

cfg = json.loads(CFG.read_text(encoding="utf-8"))
args = cfg["args"]
args[args.index("--prefill") + 1] = prefill
cfg["port"] = PORT
TMP_CFG.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")

log_start = ENGINE_LOG.stat().st_size if ENGINE_LOG.exists() else 0
with SERVER_LOG.open("w", encoding="utf-8", errors="replace") as fh:
    proc = subprocess.Popen(
        [str(ROOT / "engine" / ".venv" / "Scripts" / "python.exe"), "-m", "serve.server",
         "--engine", "strata", "--config", str(TMP_CFG), "--port", str(PORT)],
        cwd=str(ROOT / "engine"), stdout=fh, stderr=subprocess.STDOUT)
try:
    for _ in range(120):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2) as r:
                if r.status == 200:
                    break
        except Exception:
            pass
        time.sleep(2)
    body = json.dumps({"model": "kat-iq4xs-128k", "messages": [{"role": "user", "content": master}],
                       "max_tokens": 256, "temperature": 0}).encode()
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/v1/chat/completions", data=body,
                                 headers={"Content-Type": "application/json"})
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=2400) as r:
        resp = json.load(r)
    print(json.dumps({"prefill": prefill, "seconds": round(time.time() - t0, 1),
                      "usage": resp.get("usage"), "finish": resp.get("choices", [{}])[0].get("finish_reason")},
                     ensure_ascii=False))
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
        break
