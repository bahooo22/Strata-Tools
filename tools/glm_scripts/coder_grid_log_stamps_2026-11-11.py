#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Что логи движка говорят о окне и памяти в coder-сетке 11.11.

Нужно, чтобы первичник называл фактическое окно и остаток VRAM по каждому прогону: в JSONL
поле `n_ctx` пустое (сервер не отдал его в `/props`), поэтому окно и память берутся из логов
движка, а не из записи.
"""
from __future__ import annotations

import pathlib
import re

LOGS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session/coder-grid")
CTX = re.compile(r"context (\d+) cells")
FREE = re.compile(r"([\d.]+) GiB of VRAM free")
SUPER = re.compile(r"super-chunk[^\n]{0,80}")


def main() -> int:
    files = sorted(LOGS.glob("coder-*.log"))
    if not files:
        print(f"[FAIL] нет логов в {LOGS}")
        return 1
    print(f"логов: {len(files)}")
    for p in files:
        text = p.read_text(encoding="utf-8", errors="replace")
        ctx = CTX.findall(text)
        free = FREE.findall(text)
        sp = SUPER.findall(text)
        print(f"  {p.name:<28} ctx={','.join(dict.fromkeys(ctx)) or '-':<16}"
              f" free={','.join(dict.fromkeys(free)) or '-':<12} super={sp[-1] if sp else '-'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
