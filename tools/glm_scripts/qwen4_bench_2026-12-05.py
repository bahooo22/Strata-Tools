#!/usr/bin/env python
"""qwen4_bench_2026-12-05.py - one wall-clock request against a running Qwen4 server.

  python qwen4_bench_2026-12-05.py --port 8187 --prompt-tokens 8192 --gen 64 --repeats 1

The prompt is master.txt (or its repetition) cut to about --prompt-tokens tokens (4 chars a token
on the English text); the answer time and the server's usage counts are printed.
"""
import argparse
import json
import pathlib
import time
import urllib.request

MASTER = pathlib.Path(r"E:\tmp\master.txt")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--prompt-tokens", type=int, default=8192)
    ap.add_argument("--gen", type=int, default=64)
    ap.add_argument("--repeats", type=int, default=1)
    a = ap.parse_args()
    base = MASTER.read_text(encoding="utf-8", errors="replace") if MASTER.is_file() else "The quick brown fox jumps over the lazy dog. "
    text = (base * (1 + a.prompt_tokens * 4 // max(len(base), 1)))[: a.prompt_tokens * 4]
    for i in range(a.repeats):
        body = {"messages": [{"role": "user", "content": text + "\n\nReply with the single word OK and nothing else."}],
                "max_tokens": a.gen, "temperature": 0}
        data = json.dumps(body).encode()
        req = urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % a.port, data=data,
                                     headers={"Content-Type": "application/json"})
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=3600) as r:
            resp = json.load(r)
        dt = time.time() - t0
        usage = resp.get("usage") or {}
        ct = usage.get("completion_tokens") or 0
        pt = usage.get("prompt_tokens") or 0
        print(json.dumps({"repeat": i, "prompt_tokens_usage": pt, "completion_tokens": ct,
                          "seconds": round(dt, 2), "tg_tok_s": round(ct / dt, 2) if dt and ct else None,
                          "answer": ((resp.get("choices") or [{}])[0].get("message") or {}).get("content", "")[:40]},
                         ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
