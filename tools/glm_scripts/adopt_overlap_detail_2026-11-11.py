#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Почему 8 пересечений с журналом переносов дают только 4 конфликта: разбор каждого пути.

Для каждого сегмента, чей целевой путь занят файлом из adopted["relabels"], печатается:
раздел, есть ли запись реестра, что она хранит, совпадает ли рендер с записанным sha и
попал ли путь в конфликты. Так видно, какие нарезки стоят на месте разложенного документа
(тогда полный --adopt молча пропустит сегмент, и в витрине останется старый фрагмент).

Запуск: python -X utf8 adopt_overlap_detail_2026-11-11.py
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
        print("ПРОВАЛ МЕРЫ: сегментов нет")
        return 2
    ia.fit_idf(entries)
    ia.classify_entries(root, entries, ia.MIN_CONFIDENCE)
    written, skipped, conflicts, log = ia.adopt(root, entries, "diagnostic", apply=False)
    conflict_paths = {line.split(": ", 1)[-1].strip() for line in log
                      if "не перезаписываем" in line}
    adopted = json.loads((root.inbox / "adopted.json").read_text(encoding="utf-8"))
    relabels = adopted.get("relabels") or {}
    dsts = {str(pathlib.Path(v["to"]).resolve()): k for k, v in relabels.items() if v.get("to")}
    print("журнал переносов: %d; конфликтных путей: %d" % (len(dsts), len(conflict_paths)))
    for e in entries:
        if not e.get("section"):
            continue
        path = ia.target_path(root, e, e["section"])
        key = str(path.resolve())
        if key not in dsts:
            continue
        rec = adopted.get(e["id"]) or {}
        files = rec.get("files") or {}
        body, _ = ia.body_of(e, keep_thinking=None)
        pair = ia.split_bilingual(e, body)
        parts = ([("en", pair[0], ""), ("ru", pair[1], ".ru")] if pair else [(e.get("lang") or "ru", body, "")])
        planned = []
        for lang, pbody, sfx in parts:
            p = ia.target_path(root, e, e["section"], sfx)
            text = ia.render_doc(e, e["section"], pbody, lang, part=lang)
            planned.append((str(p), ia.sha1_bytes(text.encode("utf-8"))))
        rec_sha = files.get(key)
        matched = [sha for p, sha in planned if p == key and sha == rec_sha]
        occupied = pathlib.Path(key)
        data = occupied.read_bytes()
        stamp_seen = b"relabel -->" in data[:4000]
        print("  %s  раздел %-12s реестр=%s  конфликт=%s  рендер==реестр=%s  файлов в реестре=%d"
              % (e["id"][:6], e["section"], bool(rec), key in conflict_paths, bool(matched),
                 len(files)))
        print("      занят нарезкой: %s (%d Б; штамп в окне 4000: %s)"
              % (occupied.name, len(data), stamp_seen))
    print("итог предпросмотра: записать %d, пропустить %d, конфликтов %d"
          % (written, skipped, conflicts))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
