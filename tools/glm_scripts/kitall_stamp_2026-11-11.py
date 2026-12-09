#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Штамп съёмки coder-сетки 11.11: бинарь, коммит дерева, временна́я рамка прогонов, длины промптов.

Нужен для шапки первичника docs/measurements/grid-2026-11-11.md: без него в документе были бы
цифры без указания сборки и без рамки времени, как это было в таблице super-chunk 08.11.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import subprocess

ROOT = pathlib.Path(r"C:/Projects/Strata-3060Ti")
EXE = ROOT / "engine-kit-kitall" / "build-kit" / "strata-q36.exe"
SESSION = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session")
JSONL = SESSION / "coder-grid-2026-11-11.jsonl"
LOGS = SESSION / "coder-grid"


def sha256(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def when(p: pathlib.Path) -> str:
    return dt.datetime.fromtimestamp(p.stat().st_mtime).strftime("%d.%m.%Y %H:%M:%S")


def main() -> int:
    rc = 0
    if not EXE.is_file():
        print(f"[FAIL] нет exe: {EXE}")
        return 1
    print(f"exe: {EXE}")
    print(f"     sha256={sha256(EXE)[:16]}  байт={EXE.stat().st_size}  собран={when(EXE)}")
    for sub in ("engine-kit-kitall", "harness"):
        d = ROOT / sub
        r = subprocess.run(["git", "-C", str(d), "log", "-1", "--format=%h %ad %s", "--date=short"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        if r.returncode:
            print(f"[FAIL] git log {d}: {r.stderr.strip()[:160]}")
            rc = 1
            continue
        print(f"{sub}: {r.stdout.strip()}")
    mt = sorted(p.stat().st_mtime for p in LOGS.glob("*.log"))
    if not mt:
        print(f"[FAIL] нет логов в {LOGS}")
        rc = 1
    else:
        lo = dt.datetime.fromtimestamp(mt[0]).strftime("%d.%m.%Y %H:%M")
        hi = dt.datetime.fromtimestamp(mt[-1]).strftime("%d.%m.%Y %H:%M")
        print(f"логи: файлов={len(mt)}, рамка съёмки {lo} -> {hi}")
    print(f"первичник: {JSONL.name} записей={sum(1 for _ in JSONL.open(encoding='utf-8'))} mtime={when(JSONL)}")
    by_window: dict[int, set] = {}
    finish: dict[str, int] = {}
    for line in JSONL.open(encoding="utf-8"):
        rec = json.loads(line)
        usage = rec.get("usage") or {}
        if usage.get("prompt_tokens") and rec["step"] != "max":
            by_window.setdefault(rec["want_ctx"], set()).add(usage["prompt_tokens"])
        finish[rec.get("finish") or "-"] = finish.get(rec.get("finish") or "-", 0) + 1
    for ctx in sorted(by_window):
        print(f"  prompt tokens окно {ctx}: {sorted(by_window[ctx])}")
    print(f"  finish_reason по 48 записям: {finish}")
    print("ВЕРДИКТ: штамп снят" if not rc else "ВЕРДИКТ: штамп неполон")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
