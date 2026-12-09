#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Что реально лежит в буферах спорного сегмента: метка языка обязана опираться на текст, а не на ответ конвейера.

Повод: у сегмента 4d26ed проза окна парсера содержит 0 кириллических и 6 латинских букв, хотя сам
сегмент занимает 13 128 байт. Значит либо язык решает шум (обрывок пути после `prose_only`), либо
разбор потерял блоки ответа. Скрипт печатает все буферы сегмента с размерами и долями букв, чтобы
выбрать между починкой окна, починкой разбора и правкой метки.
"""
import sys
from pathlib import Path

DOCS = Path("C:/Projects/Strata-3060Ti/docs")
sys.path.insert(0, str(DOCS))
import inbox_autopilot as ap                     # noqa: E402
import parse_inbox as pi                         # noqa: E402


def stat(label, text, show=240):
    cyr, lat = pi.cyr_lat_ratio(text or "")
    print("  %-12s байт %6d  кирилл %5d  лат %6d  -> %s"
          % (label, len(text or ""), cyr, lat, pi.detect_lang(text or "")))
    if show and (text or ""):
        print("        %r" % (text or "")[:show])


def main(argv):
    ids = [a for a in argv if not a.startswith("--")]
    root = ap.Root()
    by_id = {}
    for e in ap.iter_inbox(root):
        by_id.setdefault(e["id"][:6], []).append(e)
    for pref in ids:
        hits = by_id.get(pref) or []
        print("=" * 100)
        if len(hits) != 1:
            print("%s: записей найдено %d — ждём ровно 1" % (pref, len(hits)))
            continue
        e = hits[0]
        seg = e["_seg"]
        print("%s  id %s | %s | байт %d | окон: %d | реплик: %d | инструментов: %d"
              % (pref, e["id"], e["src"], e.get("bytes", 0), len(seg.get("blocks", [])),
                 seg.get("n_assistant", 0), seg.get("n_tool", 0)))
        print("  поля сегмента: %s" % ", ".join(sorted(seg.keys())))
        stat("topic_text", seg.get("topic_text", ""))
        stat("head_buf", "\n".join(seg.get("head_buf", [])))
        stat("tail_buf", "\n".join(seg.get("tail_buf", [])))
        stat("probe_buf", "\n".join(seg.get("probe_buf", [])))
        blocks = seg.get("blocks", [])
        for i, b in enumerate(blocks):
            stat("блок %d" % i, b, show=400 if i < 3 else 160)
        if not blocks:
            print("  блоков ответа НЕТ — язык окна решается только topic_text")
        print("  поле lang записи: %s" % e.get("lang"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
