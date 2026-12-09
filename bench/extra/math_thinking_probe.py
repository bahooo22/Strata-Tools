#!/usr/bin/env python
"""math_thinking_probe.py - one MATH-500 request with and without thinking, on a live q36/q4 server.

  python -X utf8 math_thinking_probe.py --exe G:/tmp/build-q4lite-merge028/strata.exe --model abiray
"""
import argparse
import json
import pathlib
import sys

sys.path.insert(0, r"C:/Projects/Strata-3060Ti/engine/docs/tools")
import ctx_bench as cb

DATA = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-07_session/bench_new/data/math500.jsonl")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--exe", default="")
    ap.add_argument("--gen", type=int, default=1536)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    it = json.loads(DATA.read_text(encoding="utf-8").splitlines()[0])
    a.window = "32k"; a.prefill = "4096"; a.ckpt_n = 0; a.port = cb._free_port(8260)
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    p = cb.start_server(a, "math-probe-" + a.model, out)
    try:
        if not cb.wait_health(a.port):
            print("no serve"); return 2
        prompt = "Реши задачу. Последняя строка ответа: только финальное значение в \\boxed{...}.\n\n" + it["problem"]
        for thinking in (False, True):
            body = {"messages": [{"role": "user", "content": prompt}], "max_tokens": a.gen, "temperature": 0,
                    "thinking": thinking}
            import urllib.request as u
            req = u.Request("http://127.0.0.1:%d/v1/chat/completions" % a.port, data=json.dumps(body).encode(),
                            headers={"Content-Type": "application/json"})
            with u.urlopen(req, timeout=1800) as r:
                j = json.load(r)
            ch = (j.get("choices") or [{}])[0]
            msg = ch.get("message") or {}
            print("thinking=", thinking, "finish=", ch.get("finish_reason"),
                  "content_len", len(msg.get("content") or ""), "reasoning_len", len(msg.get("reasoning_content") or ""),
                  "boxed_in_content", "\\boxed" in (msg.get("content") or ""))
            print("content tail:", (msg.get("content") or "")[-160:].replace("\n", " | "))
    finally:
        p.terminate()
        try: p.wait(timeout=60)
        except Exception: p.kill()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
