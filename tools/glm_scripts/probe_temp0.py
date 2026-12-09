"""#4059: одинаковые temp=0 запросы — совпадают ли токены и logprobs.

    python probe_temp0.py --config harness/config/strata-synthetic-q4.json --model synthetic-q4
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
PY = ROOT / "engine" / ".venv" / "Scripts" / "python.exe"


def post(port: int, model: str, prompt: str, max_tokens: int = 64, budget: int = 16,
         deterministic: bool = False) -> dict:
    body = {"model": model, "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens, "temperature": 0,
            "logprobs": True, "top_logprobs": 5}
    if budget >= 0:                       # #123: without it the reply is all thinking under a small max_tokens
        body["reasoning_budget_tokens"] = budget
    if deterministic:                     # #4604: restore the expert placement for this request
        body["strata_deterministic"] = True
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                                 data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=1800) as r:
        return json.loads(r.read())


def wait_health(port: int, limit: int = 600) -> None:
    t0 = time.time()
    while time.time() - t0 < limit:
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=2)
            return
        except Exception:
            time.sleep(1)
    raise RuntimeError("server did not become healthy")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--port", type=int, default=8085)
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--max-tokens", type=int, default=64)
    ap.add_argument("--reasoning-budget", type=int, default=16)
    ap.add_argument("--deterministic", action="store_true", help="#4604: send strata_deterministic=true")
    ap.add_argument("--prompt", default="Перечисли три причины, почему локальная модель лучше облака. Кратко.")
    a = ap.parse_args()
    log = pathlib.Path(r"E:\tmp\probe-temp0.log")
    with log.open("w", encoding="utf-8", errors="replace") as fh:
        proc = subprocess.Popen([str(PY), str(ROOT / "engine" / "serve" / "server.py"),
                                 "--engine", "strata", "--config", a.config, "--port", str(a.port)],
                                stdout=fh, stderr=subprocess.STDOUT)
    try:
        wait_health(a.port)
        answers, lps, dumps = [], [], []
        for i in range(a.runs):
            d = post(a.port, a.model, a.prompt, a.max_tokens, a.reasoning_budget, a.deterministic)
            dumps.append(d)
            ch = d["choices"][0]
            msg = ch["message"]
            content = (msg.get("content") or "") + (msg.get("reasoning_content") or "")
            lp = ch.get("logprobs") or {}
            answers.append(content)
            lps.append(lp)
            print(f"{i + 1}: {content[:80]!r} lp={bool(lp.get('content') or lp.get('reasoning_content'))} "
                  f"finish={ch.get('finish_reason')}", flush=True)
        pathlib.Path(r"E:\tmp\probe-temp0-runs.json").write_text(
            json.dumps(dumps, ensure_ascii=False, indent=1), encoding="utf-8")
        ua = len(set(answers))
        ul = len({json.dumps(x, sort_keys=True) for x in lps})
        print("unique answers:", ua, "unique logprobs:", ul)
        for i in range(1, len(answers)):
            if answers[i] != answers[0]:
                print("first answer diff at run", i + 1)
                break
        if ul > 1:
            for i in range(1, len(lps)):
                if lps[i] != lps[0]:
                    print("first logprobs diff at run", i + 1)
                    break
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
