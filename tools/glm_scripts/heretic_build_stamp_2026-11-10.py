r"""Мерка: каким бинарем реально снят ряд heretic Q4_K_M и когда.

    python -X utf8 heretic_build_stamp_2026-11-10.py

Зачем: в профиле `"log"` не менялся, поэтому доказательство съёмки надо брать из
`heretic-q4km-<окно>.log`, а не из соседних `strata-heretic-q4km-<окно>.log` — те пишет
другой канал (bat-прогоны), и смешивать их значит приписать ряду чужие старты.
"""
from __future__ import annotations

import datetime as dt
import pathlib
import re

LOGS = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\logs")
WINDOWS = ["64k", "80k", "96k", "128k", "160k"]
START = re.compile(r"\[(strata)\] (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) engine started: (\S+)")

for w in WINDOWS:
    p = LOGS / f"heretic-q4km-{w}.log"
    if not p.exists():
        print(f"{w}: ЛОГА НЕТ — {p}")
        continue
    starts = [(m.group(2), m.group(3)) for m in START.finditer(p.read_text(encoding="utf-8", errors="replace"))]
    if not starts:
        print(f"{w}: стартов не найдено, строк в логе {len(p.read_text(encoding='utf-8', errors='replace').splitlines())}")
        continue
    last_t, last_exe = starts[-1]
    exes = sorted({e for _, e in starts})
    print(f"{w}: стартов={len(starts)} последний={last_t} mtime={dt.datetime.fromtimestamp(p.stat().st_mtime):%m-%d %H:%M}")
    for e in exes:
        print(f"      бинарь: {e}")
