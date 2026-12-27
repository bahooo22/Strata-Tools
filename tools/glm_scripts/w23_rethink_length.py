#!/usr/bin/env python
"""w23_rethink_length.py - переснять finish=length строки с МЫШЛЕНИЕМ (бюджет 8192) и сохранить reasoning.

Берёт строки finish=="length" из <out>/{mmlu,math500,gsm8k}.jsonl, строит те же промпты через quality_eval.TESTS,
шлёт с max_tokens=12288 и reasoning_budget_tokens=8192 (thinking on), пишет журнал <out>/rethink10.jsonl
(append+flush, с полным reasoning), печатает ok до/после. Основные jsonl не меняет.
"""
import argparse
import json
import pathlib
import sys
import time

Q = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-24_session/w23-quality")
sys.path.insert(0, str(Q))
import quality_eval as qe  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8197)
    ap.add_argument("--out", default="results-qwen4")
    ap.add_argument("--tests", default="math500,mmlu,gsm8k")
    ap.add_argument("--max-new", type=int, default=12288)
    ap.add_argument("--budget", type=int, default=8192)
    ap.add_argument("--timeout", type=int, default=1200)
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    if not out.is_absolute():
        out = Q / out
    extra = qe.think_fields("on", a.budget)
    jp = out / "rethink10.jsonl"
    done = {}
    if jp.exists():
        for l in jp.read_text(encoding="utf-8", errors="replace").splitlines():
            if l.strip():
                r = json.loads(l)
                done[(r["test"], r["i"])] = r
    jf = open(jp, "a", encoding="utf-8")
    for tname in [x.strip() for x in a.tests.split(",") if x.strip()]:
        rows = [json.loads(l) for l in (out / (tname + ".jsonl")).read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]
        pick = {r["i"]: r for r in rows if r.get("finish") == "length"}
        if not pick:
            continue
        items = {i: (prompt, gold, mnew, kind, allowed) for i, prompt, gold, mnew, kind, allowed in qe.TESTS[tname]()}
        for i, old in pick.items():
            if (tname, i) in done:
                print("skip %s %s (done)" % (tname, i), flush=True)
                continue
            prompt, gold, mnew, kind, allowed = items[i]
            t0 = time.time()
            text, reasoning, finish, usage, timings, err = qe.ask(a.port, prompt, a.max_new, a.timeout, extra=extra)
            if kind == "letter":
                pred = qe.pick_letter(text, set(allowed))
                good = pred == gold
            elif kind == "number":
                pred = qe.parse_number(text)
                good = pred == gold
            else:
                pred = qe.parse_math(text, gold)
                good = pred == qe._norm_math(gold)
            rec = {"test": tname, "i": i, "gold": gold, "pred": pred, "ok": bool(good), "prev_ok": old.get("ok"),
                   "finish": finish, "sec": round(time.time() - t0, 1),
                   "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
                   "completion_tokens": usage.get("completion_tokens"), "budget": a.budget, "max_new": a.max_new,
                   "reasoning": reasoning, "answer": text, "err": err}
            jf.write(json.dumps(rec, ensure_ascii=False) + "\n")
            jf.flush()
            done[(tname, i)] = rec
            print("%s i=%s prev_ok=%s ok=%s finish=%s sec=%.0f reas_tok=%s reas_len=%d ans_len=%d" % (
                tname, i, old.get("ok"), good, finish, rec["sec"], rec["reasoning_tokens"], len(reasoning), len(text)),
                flush=True)
    jf.close()
    prev_ok = sum(1 for r in done.values() if r.get("prev_ok"))
    now_ok = sum(1 for r in done.values() if r.get("ok"))
    print("RETHINK TOTAL: n=%d ok prev=%d -> now=%d" % (len(done), prev_ok, now_ok), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
