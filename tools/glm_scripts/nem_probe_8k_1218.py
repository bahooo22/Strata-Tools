#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""8k-приёмка перед коммитом: старт сервера на ctx 8192, зонд 2+2 и связный ответ.

usage: python -X utf8 nem_probe_8k_1218.py <out_dir> [port]
"""
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import nemotron_cb as ncb  # noqa: E402

QUESTIONS = [
    ("Сколько будет 2+2? Ответь одним числом.", "4"),
    ("Назови тремя словами цвета радуги по порядку, начиная с красного.", None),
]


def main():
    out = sys.argv[1]
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8291
    os.makedirs(out, exist_ok=True)
    log = os.path.join(out, "probe8192-engine.log")
    env = {**os.environ, "PATH": ncb.CUDA + os.pathsep + ncb.CUDA_X64 + os.pathsep + os.environ.get("PATH", "")}
    p = None
    rows = []
    try:
        with open(log, "wb") as fh:
            p = subprocess.Popen([ncb.EXE, "--model", ncb.GGUF, "--http", str(port), "--max-ctx", "8192"],
                                 stdout=fh, stderr=subprocess.STDOUT, env=env)
        if not ncb.wait_health(port, secs=900):
            print("health timeout rc=%s" % (p.poll()), flush=True)
            return 1
        for q, expect in QUESTIONS:
            t0 = time.time()
            text, usage, finish = ncb.ask(port, [{"role": "user", "content": q}], 64)
            rows.append({"q": q, "expect": expect, "answer": text.strip()[:400], "finish": finish,
                         "prompt_tokens": usage.get("prompt_tokens"),
                         "completion_tokens": usage.get("completion_tokens"),
                         "wall_s": round(time.time() - t0, 1)})
            print("ask -> %s" % text.strip()[:160], flush=True)
    finally:
        if p and p.poll() is None:
            p.terminate()
            p.wait(timeout=60)
    with open(os.path.join(out, "probe8192-summary.json"), "w", encoding="utf-8") as fh:
        json.dump({"exe": ncb.EXE, "max_ctx": 8192, "rows": rows}, fh, ensure_ascii=False, indent=1)
    print("summary ->", os.path.join(out, "probe8192-summary.json"), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
