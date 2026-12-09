#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Диагностика перед полным --adopt: все конфликты и пересечение с 23 перенесёнными файлами.

adopt-предпросмотр печатает только первые 60 строк журнала, поэтому 4 конфликта из сводки
не видно поимённо. Скрипт повторяет конвейер (разбор, классификация, adopt без записи) и
печатает каждый конфликт, а затем сверяет целевые пути сегментов с адресами журнала
adopted["relabels"]: совпадение означает «нарезка займёт место свежего документа».

Запуск: python -X utf8 adopt_conflicts_2026-11-11.py
Коды: 0 диагностика снята, 2 конвейер не дал сегментов.
"""
from __future__ import annotations

import json
import pathlib
import sys

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
sys.path.insert(0, str(DOCS))
import inbox_autopilot as ia  # noqa: E402


def main() -> int:
    root = ia.Root()
    entries = ia.iter_inbox(root)
    if not entries:
        print("ПРОВАЛ МЕРЫ: сегментов нет — диагностика не состоялась")
        return 2
    ia.fit_idf(entries)
    ia.classify_entries(root, entries, ia.MIN_CONFIDENCE)
    written, skipped, conflicts, log = ia.adopt(root, entries, "diagnostic", apply=False)
    print("сегментов %d: записать %d, пропустить %d, конфликтов %d"
          % (len(entries), written, skipped, conflicts))
    for line in log:
        if "не перезаписываем" in line or "исключён" in line or "вне docs" in line:
            print("  " + line)

    relabels = (json.loads((root.inbox / "adopted.json").read_text(encoding="utf-8"))
                .get("relabels") or {})
    dsts = {str(pathlib.Path(v["to"]).resolve()) for v in relabels.values() if v.get("to")}
    hits = []
    for e in entries:
        if not e.get("section"):
            continue
        path = ia.target_path(root, e, e["section"])
        if str(path.resolve()) in dsts:
            hits.append((e["id"], str(path)))
    print("целей полного расклада, совпавших с журналом переносов: %d" % len(hits))
    for sid, path in hits:
        print("  %s  %s" % (sid[:6], path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
