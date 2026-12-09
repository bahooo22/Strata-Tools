# -*- coding: utf-8 -*-
"""Сколько текста теряет запись документа при вырезании блоков раздумий.

Вопрос не теоретический: у md-экспорта чата проза ответа лежит в `#### Thinking`, а у
JSONL-лога thinking — настоящие раздумья. Для каждого сегмента снимаем два объёма тела
(default против keep_thinking) и число блоков, на которых работает RU/EN-пара.
"""
import os
import sys
import statistics

sys.path.insert(0, os.path.join("C:", os.sep, "Projects", "Strata-3060Ti", "docs"))
import inbox_autopilot as ap  # noqa: E402
import parse_inbox as pi  # noqa: E402


def main():
    root = ap.Root(os.path.join("C:", os.sep, "Projects", "Strata-3060Ti", "docs"))
    entries = ap.iter_inbox(root)
    print("сегментов: %d" % len(entries))
    for kind, label in ((pi.KIND_MD, "md-экспорт"), (pi.KIND_JSONL, "jsonl-лог")):
        sel = [e for e in entries if e["_seg"]["kind"] == kind]
        if not sel:
            print("%-12s сегментов нет — проверка не состоялась" % label)
            continue
        cut, kept, blocks, empty = [], [], [], 0
        for e in sel:
            b0, _ = ap.body_of(e, keep_thinking=False)
            b1, _ = ap.body_of(e, keep_thinking=True)
            cut.append(len(b0.encode("utf-8")))
            kept.append(len(b1.encode("utf-8")))
            blocks.append(len(e["_seg"].get("blocks") or []))
            if len(b0.encode("utf-8")) < 200:
                empty += 1
        print("%-12s сегментов %4d  тело: вырезано %10d Б  сохранено %10d Б  "
              "медиана %6d -> %6d Б  пусто(<200 Б) %d  блоков медиана %s  блоков>=2 %d"
              % (label, len(sel), sum(cut), sum(kept),
                 statistics.median(cut), statistics.median(kept), empty,
                 statistics.median(blocks), sum(1 for b in blocks if b >= 2)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
