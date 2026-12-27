#!/usr/bin/env python
"""model_smoke.py --model NAME - start a model through ctx_bench.start_server, ask 3 short prompts, print answers and pp/tg."""
import argparse
import pathlib
import sys
import time
import types

ENG = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
sys.path.insert(0, str(ENG / "docs" / "tools"))
import ctx_bench as cb  # noqa: E402

PROMPTS = [
    ("Напиши функцию Python: сумма чисел Фибоначчи до n.", 256),
    ("Сколько будет 17*23? Ответь числом.", 64),
    ("Объясни одним предложением, что такое KV-кэш.", 128),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--window", default="32k")
    ap.add_argument("--out", default=r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-15_session/smoke")
    ap.add_argument("--port", type=int, default=8420)
    a = ap.parse_args()
    out = pathlib.Path(a.out); out.mkdir(parents=True, exist_ok=True)
    s = types.SimpleNamespace(model=a.model, window=a.window, exe="", prefill="4096", port=cb._free_port(a.port), ckpt_n=0, out=str(out), tag="")
    tag = "%s-smoke" % a.model
    logp = out / (tag + "-engine.log")
    if logp.exists():
        logp.unlink()
    p = cb.start_server(s, tag, out)
    try:
        if not cb.wait_health(s.port, 900):
            print("serve did not start"); return 2
        print("health ok port", s.port)
        for i, (q, gen) in enumerate(PROMPTS):
            t0 = time.time()
            ans, usage = cb.ask(s.port, [{"role": "user", "content": q}], gen, timeout=1800)
            print("Q%d (%.1fs): %s" % (i, time.time() - t0, ans[:160].replace("\n", " ")))
        time.sleep(2)
    finally:
        try:
            p.terminate(); p.wait(timeout=90)
        except Exception:
            p.kill()
    lines = cb.engine_lines(logp)
    for l in lines[-3:]:
        print("pp=%.1f tg=%.1f prompt=%d gen=%d" % l)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
