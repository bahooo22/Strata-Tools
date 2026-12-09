"""Разведка входов для `series_report.py`: где лежат логи формата bench_dialog.

series_report разбирает ТОЛЬКО строки вида {"tag": ..., "turn": N, "pp": ..., "tg": ...}.
Скрипт перебирает кандидаты (журналы замеров стенда) и печатает по каждому: размер, число
строк с обоими ключами, набор ключей первой такой строки и все встречающиеся значения `tag`.

    python probe_series_inputs_2026-11-17.py [<каталог> ...]

Коды возврата: 0 — хоть один носитель формата найден, 2 — не найдено ни одного (проверка не
состоялась: значит проценты надо снимать не этой меркой).
"""
from __future__ import annotations

import json
import pathlib
import sys

DEFAULT_DIRS = [
    r"E:\tmp\grid16",
    r"E:\tmp",
    r"C:\Projects\Strata-3060Ti\harness\logs",
    r"E:\eXample\Documents\Source\Github\_work_with_llm\glm",
]


def probe(path: pathlib.Path) -> dict | None:
    """Мера по одному файлу: None, если ни одной строки формата нет."""
    tags: list[str] = []
    keys: list[str] = []
    good = 0
    lines = 0
    try:
        with path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                lines += 1
                text = line.strip()
                if not text.startswith("{"):
                    continue
                if '"tag"' not in text or '"turn"' not in text:
                    continue
                try:
                    data = json.loads(text)
                except json.JSONDecodeError:
                    continue
                if not isinstance(data, dict) or "tag" not in data or "turn" not in data:
                    continue
                good += 1
                if len(keys) < 1:
                    keys = sorted(data)
                if len(tags) < 40 and data["tag"] not in tags:
                    tags.append(str(data["tag"]))
    except OSError:
        return None
    if not good:
        return None
    return {"path": str(path), "bytes": path.stat().st_size, "lines": lines,
            "records": good, "keys": keys, "tags": tags}


def main() -> int:
    roots = [pathlib.Path(a) for a in (sys.argv[1:] or DEFAULT_DIRS)]
    found: list[dict] = []
    scanned = 0
    for root in roots:
        if root.is_file():
            candidates = [root]
        elif root.is_dir():
            candidates = sorted(p for p in root.rglob("*")
                                if p.is_file() and p.suffix.lower() in (".jsonl", ".log", ".txt", ".ndjson")
                                and p.stat().st_size < 400_000_000)
        else:
            print(f"нет каталога: {root}")
            continue
        for cand in candidates:
            scanned += 1
            if cand.name in FOUND_SELF:
                continue
            measure = probe(cand)
            if measure:
                found.append(measure)
    print(f"просканировано файлов: {scanned}, носителей формата bench_dialog: {len(found)}")
    for item in found:
        print(f"\n{item['path']}\n  байт {item['bytes']:,}, строк {item['lines']:,}, "
              f"записей формата {item['records']}")
        print(f"  ключи первой записи: {item['keys']}")
        print(f"  теги ({len(item['tags'])}): {', '.join(item['tags'][:20])}")
    return 0 if found else 2


FOUND_SELF: set[str] = set()

if __name__ == "__main__":
    raise SystemExit(main())
