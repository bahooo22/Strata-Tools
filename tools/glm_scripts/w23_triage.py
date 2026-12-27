#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""w23_triage.py — классификация неверных строк сетки W23: что перепрогонять и из-за чего.

Читает results-*/ jsonl (quality_eval, new_bench, ifeval_eval, eval_humaneval),
выводит таблицу suite x why и (по --queue) пишет список кандидатов на перегон.

why:
  ok            — верно;
  trunc_window  — finish=length, ответ срезан ОКНОМ (completion < запрошенного лимита: ctx-кламп);
  trunc_maxnew  — finish=length, упёрлась в --max-new (completion >= запрошенного лимита);
  wrong_value   — ответ завершён (stop), но неверен (или код не прошёл тесты);
  parse_fail    — ответ есть, парсер не извлёк pred (только quality_eval/ifeval);
  empty         — пустой answer;
  http_error    — транспортная ошибка/исключение запроса;
  timeout       — таймаут запроса.

Рекомендация по перегону:
  trunc_window -> тот же вопрос на большем окне (4k/8k), мышление не нужно;
  trunc_maxnew -> перегон с мышлением и бюджетом (w23_rethink_length.py);
  http_error/timeout/empty -> простой повтор без мышления;
  parse_fail   -> сначала парсер, перегон не нужен;
  wrong_value  -> кандидат на перегон с мышлением, выбирать осознанно (массовый класс).

Usage: python -X utf8 w23_triage.py [--dir results-qwen4] [--queue PATH] [--json]
"""
import argparse
import collections
import json
import pathlib
import sys
import time

BASE = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-24_session/w23-quality")

SUITES = [
    ("mmlu", ["mmlu.jsonl"], "i"),
    ("hellaswag", ["hellaswag.jsonl"], "i"),
    ("gsm8k", ["gsm8k.jsonl"], "i"),
    ("math500", ["math500.jsonl"], "i"),
    ("arc", ["arc.jsonl"], "i"),
    ("winogrande", ["winogrande.jsonl"], "i"),
    ("truthfulqa", ["truthfulqa.jsonl"], "i"),
    ("humaneval", ["code/humaneval.jsonl"], "i"),
    ("mbpp", ["code/mbpp-qwen4.jsonl", "code/qwen4.jsonl"], "i"),
    ("ifeval", ["ifeval.jsonl"], "i"),
]

# запрошенный --max-new на строку: стандарт W23 — 8192; humaneval исторически 16384
REQ = {"humaneval": 16384}
DEFAULT_REQ = 8192

REQUEUE = {"trunc_window": "большее окно (4k/8k), без мышления",
           "trunc_maxnew": "мышление + бюджет (w23_rethink_length.py)",
           "http_error": "простой повтор",
           "timeout": "простой повтор",
           "empty": "простой повтор",
           "parse_fail": "сначала парсер",
           "wrong_value": "по выбору, с мышлением (массовый класс)"}


def ct_of(r):
    c = r.get("completion_tokens")
    if c is None:
        c = (r.get("usage") or {}).get("completion_tokens")
    return c or 0


def why_of(suite, r):
    if r.get("ok"):
        return "ok"
    err = (r.get("err") or "").strip()
    if err:
        el = err.lower()
        transport = err.startswith(("URLError", "HTTPError", "TimeoutError", "socket", "http.client",
                                    "RemoteDisconnected", "ConnectionError", "BrokenPipeError")) or "timed out" in el
        if transport:
            return "timeout" if ("timeout" in el or "timed out" in el) else "http_error"
        if suite not in ("mbpp", "humaneval"):
            return "http_error"
        # code-наборы: err = stderr упавших тестов (или 'timeout' прогона теста) -> не транспорт
    ans = r.get("answer") or ""
    if not ans.strip():
        return "empty"
    fin = r.get("finish")
    if fin == "length" or (suite == "humaneval" and r.get("truncated")):
        req = REQ.get(suite, DEFAULT_REQ)
        return "trunc_maxnew" if ct_of(r) >= req else "trunc_window"
    if suite in ("mbpp", "humaneval"):
        return "wrong_value"
    if r.get("pred") is None:
        return "parse_fail"
    return "wrong_value"


def suite_file(res, candidates):
    for c in candidates:
        p = res / c
        if p.exists():
            return p
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="results-qwen4", help="каталог результатов (относительно w23-quality или абсолютный)")
    ap.add_argument("--queue", default="", help="куда записать json со списком кандидатов на перегон")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--max-ids", type=int, default=12, help="сколько id показывать в списке по причине")
    a = ap.parse_args()
    res = pathlib.Path(a.dir)
    if not res.is_absolute():
        res = BASE / res
    if not res.is_dir():
        print("нет каталога:", res)
        return 2

    total = collections.OrderedDict()
    items = []
    for name, cands, idfield in SUITES:
        p = suite_file(res, cands)
        if p is None:
            continue
        n = 0
        why_cnt = collections.Counter()
        ids = collections.defaultdict(list)
        with open(p, "r", encoding="utf-8", errors="replace") as fh:
            for ln in fh:
                ln = ln.strip()
                if not ln:
                    continue
                try:
                    r = json.loads(ln)
                except Exception:
                    continue
                n += 1
                w = why_of(name, r)
                why_cnt[w] += 1
                if w != "ok":
                    rid = r.get("i", r.get("task"))
                    ids[w].append(rid)
                    items.append({"suite": name, "id": rid, "why": w})
        ok = why_cnt.get("ok", 0)
        total[name] = (n, ok, why_cnt, ids)

    if a.json:
        print(json.dumps({k: {"n": v[0], "ok": v[1], "why": dict(v[2])} for k, v in total.items()},
                         ensure_ascii=False, indent=1))
    else:
        print("W23 triage — %s — %s" % (res, time.strftime("%d.%m %H:%M:%S")))
        print("%-11s %6s %6s %6s  %s" % ("suite", "rows", "ok", "wrong", "why (неверные)"))
        allwhy = collections.Counter()
        for name, (n, ok, why_cnt, ids) in total.items():
            wrong = n - ok
            parts = ", ".join("%s=%d" % (w, c) for w, c in sorted(why_cnt.items(), key=lambda x: -x[1]) if w != "ok")
            print("%-11s %6d %6d %6d  %s" % (name, n, ok, wrong, parts or "-"))
            for w, c in why_cnt.items():
                if w != "ok":
                    allwhy[w] += c
                allwhy["TOTAL"] += 0
            allwhy["_rows"] += n
            allwhy["_ok"] += ok
        rows = allwhy.pop("_rows")
        ok_all = allwhy.pop("_ok")
        print("\nИТОГО rows=%d ok=%d wrong=%d (%.1f%%)" % (rows, ok_all, rows - ok_all, 100.0 * (rows - ok_all) / max(1, rows)))
        for w, c in sorted(allwhy.items(), key=lambda x: -x[1]):
            print("  %-13s %6d   -> %s" % (w, c, REQUEUE.get(w, "")))
        print("\nid по (suite, why) — первые %d:" % a.max_ids)
        for name, (n, ok, why_cnt, ids) in total.items():
            for w in sorted(ids):
                if ids[w]:
                    s = ", ".join(str(x) for x in ids[w][:a.max_ids])
                    more = " …(+%d)" % (len(ids[w]) - a.max_ids) if len(ids[w]) > a.max_ids else ""
                    print("  %-11s %-13s %s%s" % (name, w, s, more))
    if a.queue:
        qp = pathlib.Path(a.queue)
        payload = {"generated": time.strftime("%Y-%m-%d %H:%M:%S"), "dir": str(res),
                   "suggested": REQUEUE, "items": items}
        qp.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
        print("queue -> %s (%d items)" % (qp, len(items)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
