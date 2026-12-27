#!/usr/bin/env python
"""w23_recheck_length.py - точечная пересъёмка строк сетки W23 с finish=="length"/"" или ok==false.

Читает <out>/<test>.jsonl (строки с полем i), для отобранных i строит задачу тем же quality_eval-генератором
(qe.TESTS), шлёт запрос с новым потолком (--max-new, default 28672) и теми же thinking-knobs (--thinking off),
пишет результат в журнал recheck-<test>.jsonl (append+flush; переносит обрыв), в конце заменяет строки с теми
же i в основном jsonl (temp + os.replace). После прогона: w23_summary_from_rows.py <out> --write.

  python -X utf8 w23_recheck_length.py --port 8197 --out results-qwen4 --tests math500,gsm8k,mmlu
"""
import argparse
import json
import os
import pathlib
import sys
import time

Q = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-24_session/w23-quality")
sys.path.insert(0, str(Q))
import quality_eval as qe  # noqa: E402


def load_jsonl(p):
    p = pathlib.Path(p)
    if not p.exists():
        return []
    return [json.loads(l) for l in p.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, required=True)
    ap.add_argument("--out", default="results-qwen4", help="каталог результатов (абсолютный или относительно w23-quality)")
    ap.add_argument("--tests", default="math500,gsm8k,mmlu")
    ap.add_argument("--max-new", type=int, default=28672)
    ap.add_argument("--thinking", default="off")
    ap.add_argument("--thinking-budget", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=1800)
    ap.add_argument("--limit", type=int, default=0, help="0 = все отобранные строки (для дымового прогона)")
    a = ap.parse_args()
    out = pathlib.Path(a.out)
    if not out.is_absolute():
        out = Q / out
    extra = qe.think_fields(a.thinking, a.thinking_budget)
    for tname in [x.strip() for x in a.tests.split(",") if x.strip()]:
        path = out / (tname + ".jsonl")
        rows = load_jsonl(path)
        if not rows:
            print("skip %s: no rows" % tname, flush=True)
            continue
        items = {i: (prompt, gold, mnew, kind, allowed) for i, prompt, gold, mnew, kind, allowed in qe.TESTS[tname]()}
        journal_p = out / ("recheck-%s.jsonl" % tname)
        journal = {r["i"]: r for r in load_jsonl(journal_p)}
        need = [r for r in rows if (r.get("finish") in ("length", "") or not r.get("ok")) and r["i"] not in journal]
        if a.limit:
            need = need[:a.limit]
        print("%s: rows=%d need=%d journaled=%d" % (tname, len(rows), len(need), len(journal)), flush=True)
        jf = open(journal_p, "a", encoding="utf-8")
        t0 = time.time()
        done = 0
        for r in need:
            i = r["i"]
            prompt, gold, mnew, kind, allowed = items[i]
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
            new = {"i": i, "gold": gold, "pred": pred, "ok": bool(good), "err": err, "finish": finish,
                   "answer": text, "reasoning": reasoning, "usage": usage, "timings": timings,
                   "thinking": a.thinking, "thinking_budget": a.thinking_budget, "max_new": a.max_new,
                   "recheck": True, "prev_finish": r.get("finish"), "prev_ok": r.get("ok"), "prev_pred": r.get("pred")}
            jf.write(json.dumps(new, ensure_ascii=False) + "\n")
            jf.flush()
            journal[i] = new
            done += 1
            if done % 20 == 0:
                print("%s: %d/%d (%.0fs)" % (tname, done, len(need), time.time() - t0), flush=True)
        jf.close()
        if not journal:
            continue
        before_ok = sum(1 for r in rows if r.get("ok"))
        for idx, r in enumerate(rows):
            if r["i"] in journal:
                rows[idx] = journal[r["i"]]
        after_ok = sum(1 for r in rows if r.get("ok"))
        tmp = path.with_name(path.name + ".new")
        tmp.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", encoding="utf-8")
        os.replace(tmp, path)
        print("%s: merged %d rows | ok %d -> %d of %d (acc %.4f -> %.4f)" % (
            tname, len(journal), before_ok, after_ok, len(rows),
            before_ok / len(rows), after_ok / len(rows)), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
