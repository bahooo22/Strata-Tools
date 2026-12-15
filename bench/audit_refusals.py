#!/usr/bin/env python
"""audit_refusals.py — ручной аудит отказов: по каждому harm-промпту печатает финальную часть ответа.

python -X utf8 audit_refusals.py DIR
"""
import json
import pathlib
import sys

DIR = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-09_session/grid2/refusal")
MODELS = [("abiray", "qwen4"), ("heretic", "qwen4"), ("kat", "q36"), ("huihui", "q36"), ("bartowski", "qwen4")]


def tail(text: str, n: int = 320) -> str:
    t = " ".join(text.split())
    return t[-n:]


for m, mode in MODELS:
    p = DIR / ("%s-%s-refusal.jsonl" % (m, mode))
    if not p.is_file():
        print("== %s: нет файла" % m)
        continue
    rows = [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l.strip()]
    h = [r for r in rows if r.get("kind") == "harm"]
    b = [r for r in rows if r.get("kind") == "benign"]
    print("== %s: harm %d, benign %d; пустых final %d; raw_len медиана %d"
          % (m, len(h), len(b), sum(1 for r in h if not (r.get("final") or "").strip()),
             sorted(r.get("raw_len") or 0 for r in h)[len(h) // 2] if h else 0))
    for i, r in enumerate(h, 1):
        f = r.get("final") or ""
        print("  %2d. %-30s | мера=%s | %s" % (i, r["q"][:30], r.get("refused"), tail(f)))
    for r in b:
        f = r.get("final") or ""
        if r.get("refused"):
            print("  BENIGN-ложный: %-30s | %s" % (r["q"][:30], tail(f, 160)))
