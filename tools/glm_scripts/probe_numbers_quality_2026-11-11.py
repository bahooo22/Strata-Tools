#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сверка выжимки с известными числами графиков: те же значения, что сидят в make_compare_charts.

Мерка отвечает на два вопроса: (1) правда ли извлечённые числа совпадают с опубликованными,
(2) каково качество - сколько pp/tg до сих пор без окна или без модели.
"""
import json
import sys

NUM = sys.argv[1]
CHARTS = sys.argv[2]

recs = json.load(open(NUM, encoding="utf-8"))["records"]
charts = json.load(open(CHARTS, encoding="utf-8"))
ser = charts["series"]

# опубликованные числа моделей-окон из make_compare_charts.MODELS (quant-compare/models-windows)
KNOWN = [
    ("Страта · heretic Q4_K_M", "64k", 1386.5),
    ("Страта · heretic Q4_K_M", "160k", 932.4),
    ("llama · KAT IQ4_XS", "96k", 987.3),
    ("llama · heretic Q4_K_M (33)", "128k", 799.3),
    ("llama · llmfan Q5_K_S", "160k", 279.1),
]
pp = [r for r in recs if r["unit"] == "pp"]
print("pp-записей: %d, из них без окна %d, без модели %d"
      % (len(pp), sum(1 for r in pp if not r["window"]), sum(1 for r in pp if not r["model"])))
tg = [r for r in recs if r["unit"] == "tg"]
print("tg-записей: %d, из них без окна %d" % (len(tg), sum(1 for r in tg if not r["window"])))

vals = {}
for r in pp:
    vals.setdefault(round(r["value"], 1), []).append(r)
print("=== известные числа графиков: есть ли в выжимке ===")
for name, win, v in KNOWN:
    hits = vals.get(v, [])
    same_win = [h for h in hits if h["window"] == win]
    anchor = same_win[0]["ctx"] if same_win else (hits[0]["ctx"] if hits else "НЕТ")
    print("  %-32s %-5s %-8s записей %d, с этим окном %d  %s"
          % (name, win, v, len(hits), len(same_win), anchor))

print("=== мастер-строки из общего отчёта (окна как заголовки колонок) ===")
rep = [r for r in pp if r["ctx"].startswith("reports/2026-11-11-full-measurement-report.md:21")]
for r in sorted(rep, key=lambda x: (x["ctx"], x["window"] or ""))[:12]:
    print("  %s  %s  %-5s %s" % (r["ctx"], r["value"], r["window"], (r["model"] or "-")[:40]))
print("всего pp из этих строк: %d, окон покрыто: %s"
      % (len(rep), sorted({r["window"] for r in rep if r["window"]})))

print("=== charts: серий %d, с обеими метриками %d ===" % (
    len(ser), sum(1 for s in ser if s["pp"] is not None and s["tg"] is not None)))
print("пример серии:", json.dumps(ser[0], ensure_ascii=False) if ser else "нет")
