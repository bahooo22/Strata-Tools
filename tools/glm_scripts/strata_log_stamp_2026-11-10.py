r"""Мерка: чем и когда реально снят ряд Страты — привязка каждой prompt-строки к бинарю.

    python -X utf8 strata_log_stamp_2026-11-10.py <имя-лога-без-расширения> [...]

Лог берётся из harness/logs/<имя>.log. Для каждого лога: какие бинари в нём стартовали,
интервал стартов и последние prompt-строки с pp/tg. Нужна потому, что в профиле `"log"`
не менялся при переезде дерева сборки, а соседние `strata-*`-логи пишет другой канал.
"""
from __future__ import annotations

import datetime as dt
import pathlib
import re
import sys

LOGS = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\logs")
START = re.compile(r"\[(strata)\] (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) engine started: (\S+)")
PROMPT = re.compile(
    r"(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}).*?prompt (\d+) tokens = \d+ reused \+ (\d+) read in "
    r"\d+ ms \(([\d.]+) tok/s\), (\d+) generated in \d+ ms \(([\d.]+) tok/s\)"
)
# Логи линии HauhauCS (08.11) пишут session-строку без временной метки:
# "strata serve: session 0: prompt 86589 tokens = ... (1303.5 tok/s), 256 generated ... (13.6 tok/s)"
PLAIN = re.compile(
    r"session \d+: prompt (\d+) tokens = \d+ reused \+ \d+ read in \d+ ms \(([\d.]+) tok/s\), "
    r"(\d+) generated in \d+ ms \(([\d.]+) tok/s\)"
)

for name in sys.argv[1:]:
    p = LOGS / f"{name}.log"
    if not p.exists():
        print(f"{name}: ЛОГА НЕТ — {p}")
        continue
    text = p.read_text(encoding="utf-8", errors="replace")
    starts = [(m.group(2), m.group(3)) for m in START.finditer(text)]
    print(f"== {name}: строк={len(text.splitlines())} "
          f"mtime={dt.datetime.fromtimestamp(p.stat().st_mtime):%m-%d %H:%M}")
    if starts:
        times = sorted(t for t, _ in starts)
        print(f"   стартов={len(starts)} интервал={times[0]} … {times[-1]}")
        for exe in sorted({e for _, e in starts}):
            at = [t for t, e in starts if e == exe]
            print(f"   бинарь {exe}\n     окно стартов {min(at)} … {max(at)}")
    else:
        print("   стартов не найдено")
    rows = PROMPT.findall(text)
    for ts, ptok, _new, pp, ans, tg in rows[-3:]:
        print(f"   {ts} ptok={ptok} pp={pp} ans={ans} tg={tg}")
    print(f"   prompt-строк с меткой: {len(rows)}")
    plain = PLAIN.findall(text)
    for ptok, pp, ans, tg in plain[-3:]:
        print(f"   (без метки) ptok={ptok} pp={pp} ans={ans} tg={tg}")
    print(f"   prompt-строк без метки: {len(plain)}")
