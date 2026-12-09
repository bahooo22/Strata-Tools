"""Одна точка стокового llama-server: поднять, прогреть, снять pp/tg по master.txt.

    python stock_llama_point.py <ctx> <chars> <port> [server_exe]

Пишет JSONL в glm/2026-11-08_session/stock-llama-<ctx>.jsonl и завершает сервер.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(r"C:\Projects\Strata-3060Ti")
ART = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
MODEL = pathlib.Path(r"D:\Strata\models\katcoder\KAT-Coder-V2.5-Dev-35B-A3B-MTP-ABLITERATED.i1-IQ4_XS.gguf")
MASTER = pathlib.Path(r"E:\tmp\master.txt")

ctx = int(sys.argv[1])
chars = int(sys.argv[2])
port = int(sys.argv[3])
server = pathlib.Path(sys.argv[4]) if len(sys.argv) > 4 else ROOT / "llama-3cf" / "build-stock" / "bin" / "llama-server.exe"

ART.mkdir(parents=True, exist_ok=True)
out = ART / f"stock-llama-{ctx}.jsonl"
log = ART / f"stock-llama-{ctx}.log"
text = MASTER.read_text(encoding="utf-8", errors="replace")

proc = subprocess.Popen(
    [str(server), "-m", str(MODEL), "-c", str(ctx), "--host", "127.0.0.1", "--port", str(port), "-t", "4"],
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
)
try:
    for _ in range(300):
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                if r.status == 200:
                    break
        except Exception:
            pass
        time.sleep(2)
    else:
        raise SystemExit("server did not become healthy")

    def ask(prompt: str, n: int) -> dict:
        body = json.dumps({
            "model": "stock",
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0,
            "max_tokens": n,
            "stream": False,
        }).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/v1/chat/completions", data=body,
            headers={"Content-Type": "application/json"},
        )
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=6 * 3600) as r:
            data = json.loads(r.read().decode("utf-8", errors="replace"))
        data["wall_s"] = round(time.time() - t0, 1)
        return data

    ask(text[:512], 8)
    data = ask(text[:chars], 64)
    t = data.get("timings", {})
    row = {
        "tag": f"stock-llama-{ctx}",
        "ctx": ctx,
        "prompt_n": t.get("prompt_n"),
        "pp": t.get("prompt_per_second"),
        "tg": t.get("predicted_per_second"),
        "prompt_ms": t.get("prompt_ms"),
        "predicted_ms": t.get("predicted_ms"),
        "wall_s": data["wall_s"],
    }
    with out.open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(json.dumps(row, ensure_ascii=False))
finally:
    proc.terminate()
    try:
        proc.wait(timeout=20)
    except subprocess.TimeoutExpired:
        proc.kill()
