"""#4265: повторная загрузка после unload на синтетической q4 (быстро)."""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
PY = ROOT / "engine" / ".venv" / "Scripts" / "python.exe"
CFG = ROOT / "harness" / "config" / "strata-synthetic-q4.json"
PORT = 8085


def http(path: str, body: dict | None = None, timeout: int = 120) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=data,
                                 headers={"Content-Type": "application/json"},
                                 method="POST" if body is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read())


def wait_health() -> None:
    t0 = time.time()
    while time.time() - t0 < 60:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=2)
            return
        except Exception:
            time.sleep(0.3)
    raise RuntimeError("server did not become healthy")


def main() -> int:
    log = pathlib.Path(r"E:\tmp\reload-synthetic.log")
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen([str(PY), str(ROOT / "engine" / "serve" / "server.py"),
                                 "--engine", "strata", "--config", str(CFG), "--port", str(PORT)],
                                stdout=fh, stderr=subprocess.STDOUT)
    try:
        wait_health()
        for i in range(1, 4):
            t0 = time.time()
            r = http("/v1/chat/completions", {"model": "synthetic-q4",
                                              "messages": [{"role": "user", "content": "hi"}],
                                              "max_tokens": 4, "temperature": 0}, 180)
            text = (r["choices"][0]["message"].get("content") or "")[:40]
            print(f"load {i}: {time.time() - t0:.1f}s answer={text!r}", flush=True)
            u = http("/unload?wait=1", {}, 30)
            print(f"unload {i}: {u}", flush=True)
            time.sleep(1.0)
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=20)
        except subprocess.TimeoutExpired:
            proc.kill()
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                       capture_output=True, text=True)


if __name__ == "__main__":
    raise SystemExit(main())
