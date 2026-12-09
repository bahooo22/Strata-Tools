#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Где конвейер решает язык по вырожденной прозе и что даёт откат на буфер ответов.

Находка осмотра (`seg_view_2026-11-11.py`): у сегментов 4d26ed и adcdf3 нет ни одного «голого»
блока ответа движка (`n_assistant = 0`), поэтому в `prose` парсера попадает только реплика
человека: 86 байт, 2 латинские буквы у одного и 93 байта, 54 кирилличные у другого. На 13 128 и
26 929 байтах сегмента язык решают две буквы — это не измерение, а шум.

Скрипт меряет два вопроса:
  1. сколько сегментов корпуса и всего inbox имеют вырожденную прозу (сумма букв ниже порога);
  2. как ведёт себя правило «если проза вырождена, брать язык из буфера ответов движка»
     (`seg["answer"]` — проза ответа без вывода инструментов) на всём корпусе.
"""
import json
import sys
from pathlib import Path

DOCS = Path("C:/Projects/Strata-3060Ti/docs")
sys.path.insert(0, str(DOCS))
import inbox_autopilot as ap                     # noqa: E402
import parse_inbox as pi                         # noqa: E402

CORPUS = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/"
              "2026-11-11_session/label-corpus.json")
THRESHOLDS = (0, 20, 40, 80, 150, 300)


def letters(text):
    cyr, lat = pi.cyr_lat_ratio(text or "")
    return cyr, lat, cyr + lat


def prose_of(seg):
    """Ровно то окно, которым парсер определяет язык (parse_inbox.index_entry)."""
    head = pi.flat("\n".join(seg["head_buf"]))
    return seg["topic_text"] + "\n" + head + "\n" + " ".join(seg["blocks"])


def main(argv):
    root = ap.Root()
    corpus = json.loads(CORPUS.read_text(encoding="utf-8"))
    if not corpus:
        print("корпус пуст — проверка не состоялась")
        return 2
    entries = list(ap.iter_inbox(root))
    by_id = {e["id"]: e for e in entries}

    # Что вообще происходит в inbox: доля сегментов с вырожденной прозой.
    print("=" * 100)
    print("распределение суммы букв в прозе по всем %d сегментам inbox:" % len(entries))
    counts = {t: 0 for t in THRESHOLDS}
    empty_answer = 0
    for e in entries:
        seg = e["_seg"]
        n = letters(prose_of(seg))[2]
        for t in THRESHOLDS:
            if n < t:
                counts[t] += 1
        if not seg["answer"]:
            empty_answer += 1
    for t in THRESHOLDS:
        print("   проза < %4d букв: %3d из %d (%4.1f %%)"
              % (t, counts[t], len(entries), 100.0 * counts[t] / len(entries)))
    print("   сегментов с пустым буфером ответов: %d из %d" % (empty_answer, len(entries)))

    # Мера по корпусу: текущее окно против правила с откатом на ответы движка.
    print("-" * 100)
    rows = []
    for c in corpus:
        e = by_id.get(c["id"])
        if e is None:
            print("нет сегмента %s" % c["id"][:6])
            continue
        seg = e["_seg"]
        prose = prose_of(seg)
        ans = "\n".join(seg["answer"])
        rows.append((c["id"][:6], c.get("lang"), prose, ans))
    print("%-8s %-5s %8s %8s %-5s %-5s %-5s" %
          ("id", "метка", "букв.проз", "букв.отв", "проза", "ответ", "прав"))
    for i, want, prose, ans in rows:
        lp = letters(prose)
        la = letters(ans)
        cur = pi.detect_lang(prose)
        only = pi.detect_lang(ans)
        print("%-8s %-5s %8d %8d %-5s %-5s %-5s%s" %
              (i, want, lp[2], la[2], cur, only,
                 pi.detect_lang(prose + "\n" + ans), "  <-- ПРОМАХ" if cur != want else ""))

    print("-" * 100)
    for t in THRESHOLDS:
        ok = 0
        for i, want, prose, ans in rows:
            text = prose if letters(prose)[2] >= t else (prose + "\n" + ans)
            ok += 1 if pi.detect_lang(text) == want else 0
        print("правило «проза, при сумме букв < %4d брать ещё и ответы движка»: %2d/%d = %5.1f %%"
              % (t, ok, len(rows), 100.0 * ok / len(rows)))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
