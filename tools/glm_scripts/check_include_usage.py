"""Живая проверка stream_options.include_usage: есть ли отдельный usage-чанк.

    python check_include_usage.py

Поднимает serve.server с профилем 64k, шлёт stream=true + include_usage=true,
разбирает SSE и печатает последовательность чанков: у какого пустые choices, где usage.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
PORT = 8093
CFG = "strata-kat-iq4xs-64k-super"


def wait_health(proc, deadline=600.0):
    t0 = time.time()
    while time.time() - t0 < deadline:
        if proc.poll() is not None:
            return False
        try:
            with urllib.request.urlopen("http://127.0.0.1:%d/health" % PORT, timeout=2) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(2)
    return False


def main() -> int:
    cfg = json.loads((ROOT / "harness" / "config" / (CFG + ".json")).read_text(encoding="utf-8"))
    cfg["port"] = PORT
    tmp = pathlib.Path(r"E:\tmp\inc-usage.json")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    log = pathlib.Path(r"E:\tmp\inc-usage-server.log")
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen(
            [str(ROOT / "engine" / ".venv" / "Scripts" / "python.exe"), "-m", "serve.server",
             "--engine", "strata", "--config", str(tmp), "--port", str(PORT)],
            cwd=str(ROOT / "engine"), stdout=fh, stderr=subprocess.STDOUT)
    try:
        if not wait_health(proc):
            print("сервер не поднялся, лог:", log)
            return 2
        body = json.dumps({
            "model": cfg.get("model_name", CFG),
            "messages": [{"role": "user", "content": "Say ok."}],
            "max_tokens": 8, "temperature": 0, "stream": True,
            "stream_options": {"include_usage": True},
        }).encode()
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % PORT, data=body,
                                     headers={"Content-Type": "application/json"})
        chunks = []
        with urllib.request.urlopen(req, timeout=600) as r:
            for raw in r:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                obj = json.loads(data)
                ch = obj.get("choices") or []
                chunks.append({
                    "choices": len(ch),
                    "finish": ch[0].get("finish_reason") if ch else None,
                    "usage": obj.get("usage"),
                })
        print("чанков:", len(chunks))
        for i, c in enumerate(chunks):
            print("  %2d choices=%d finish=%s usage=%s" % (i, c["choices"], c["finish"],
                                                           "да" if c["usage"] else "нет"))
        own = [c for c in chunks if c["choices"] == 0]
        print("отдельный usage-чанк (choices=[]):", "ЕСТЬ" if own else "НЕТ")
        return 0
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()


if __name__ == "__main__":
    sys.exit(main())
