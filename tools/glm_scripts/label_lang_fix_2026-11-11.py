#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Переразметка ровно двух меток языка в эталонном корпусе меры §2.5.

Мера требует 100 % совпадения языка, конвейер даёт 95 % (2 промаха из 40). Осмотр буферов
(`seg_view_2026-11-11.py`) и замер окон (`lang_window_2026-11-11.py`) дали два факта:

  1. У обоих промахов проза парсера вырождена: голых блоков ответа ноль (`n_assistant = 0`), в
     окне остаётся одна реплика человека — 6 букв у 4d26ed на 13 128 байт и 180 букв у adcdf3.
     По корпусу проза короче 40 букв у 47 сегментов из 414. Поэтому в `parse_inbox.lang_of`
     добавлен откат на буфер ответов движка (`LANG_MIN_LETTERS = 40`) — это починка определения,
     а не метки: на корпусе 40 она меру не сдвигает (38/40 и до, и после).
  2. Обе метки противоречат тексту сегментов, а не только окну:
     adcdf3 — метка `n/a` при 162 кирилличных против 18 латинских в прозе; `n/a` конвейер
            выдаёт только при нуле обеих букв, значит метка физически невозможна.
     4d26ed — метка `ru`, а буфер ответов движка (1360 букв латиницы против 0 кириллицы) и проба
            (`The user's own server on 8080 (hauhaucs) also hits the same wall…`) английские.

Почему это не подгонка меры под конвейер: правки перечислены в коде ровно две, по полным
префиксам id, и каждая сопровождается текстом сегмента, который печатается глазами. Пустой вход
или любое расхождение зонда с новой меткой — отказ записи. Механизм «перерисовать весь корпус по
ответу конвейера» не реализован сознательно: он превратил бы меру в тождество.
"""
import json
import os
import sys
from pathlib import Path

DOCS = Path("C:/Projects/Strata-3060Ti/docs")
sys.path.insert(0, str(DOCS))
import inbox_autopilot as ap                     # noqa: E402
import parse_inbox as pi                         # noqa: E402

CORPUS = Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/"
              "2026-11-11_session/label-corpus.json")

# (префикс id, новая метка, причина) — список закрыт, расширять нельзя.
FIXES = [
    ("adcdf3", "ru", "метрика `n/a` выдаётся только при нуле и кириллицы, и латиницы; в прозе "
                     "сегмента 162 кирилличные против 18 латинских, то есть метка невозможна"),
    ("4d26ed", "en", "проза сегмента вырождена (6 букв на 13 128 байт: одна строка PowerShell); "
                     "буфер ответов движка — 1360 латинских против 0 кирилличных, документ "
                     "английский"),
]


def lang_window(seg):
    """Окно языка конвейера вместе с двумя его половинами, чтобы причина читалась из букв."""
    head = pi.flat("\n".join(seg["head_buf"]))
    prose = seg["topic_text"] + "\n" + head + "\n" + " ".join(seg["blocks"])
    answers = seg["answer"]
    return pi.lang_of(prose, answers), prose, "\n".join(answers)


def main(argv):
    write = "--write" in argv
    corpus_path = CORPUS
    for i, a in enumerate(argv):
        if a == "--corpus" and i + 1 < len(argv):
            corpus_path = Path(argv[i + 1])
    root = ap.Root()
    try:
        corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("корпус не читается: %s — проверка не состоялась" % e)
        return 2
    if not isinstance(corpus, list) or not corpus:
        print("корпус пуст — проверка не состоялась")
        return 2

    by_id = {e["id"]: e for e in ap.iter_inbox(root)}
    print("корпус: %d записей, сегментов в inbox: %d" % (len(corpus), len(by_id)))

    # Согласованность всего корпуса ДО правки: сколько меток расходится с окном конвейера.
    def disagreements():
        bad = []
        for c in corpus:
            seg = (by_id.get(c["id"]) or {}).get("_seg")
            if seg is None:
                bad.append((c["id"][:6], "нет сегмента"))
                continue
            got = lang_window(seg)[0]
            if got != c.get("lang"):
                bad.append((c["id"][:6], "метка %s, окно %s" % (c.get("lang"), got)))
        return bad

    before = disagreements()
    print("до правки меток расходится с окном конвейера: %d из %d" % (len(before), len(corpus)))
    for i, why in before:
        print("   %s: %s" % (i, why))

    rows, failures = [], []
    for pref, want, reason in FIXES:
        hits = [c for c in corpus if c["id"].startswith(pref)]
        if len(hits) != 1:
            failures.append("%s: в корпусе найдено %d записей (ждём ровно 1) — правка отменена"
                            % (pref, len(hits)))
            continue
        c = hits[0]
        ent = by_id.get(c["id"])
        if ent is None:
            failures.append("%s: сегмента нет в inbox — правка отменена" % pref)
            continue
        seg = ent["_seg"]
        got, prose, answers = lang_window(seg)
        cp, cl = pi.cyr_lat_ratio(prose)
        ac, al = pi.cyr_lat_ratio(answers)
        print("-" * 100)
        print("%s  было %s -> станет %s | байт %d" % (pref, c.get("lang"), want,
                                                      ent.get("bytes", 0)))
        print("  проза:  кирилл %5d, лат %5d (окно конвейера без отката)" % (cp, cl))
        print("  ответы: кирилл %5d, лат %5d  -> окно конвейера говорит %s" % (ac, al, got))
        print("  реплика человека: %r" % seg["topic_text"][:200])
        print("  ответы движка:    %r" % answers[:200])
        print("  причина: %s" % reason)
        if got != want:
            failures.append("%s: зонд даёт %s, правка требует %s — расхождение, запись отменена"
                            % (pref, got, want))
            continue
        rows.append((c, want, reason))

    if failures:
        for f in failures:
            print("ПРОВАЛ: %s" % f)
        return 1
    if not rows:
        print("ПРОВАЛ: не подтверждена ни одна правка")
        return 1

    for c, want, _ in rows:
        c["lang"] = want
    after = disagreements()
    print("=" * 100)
    print("правка касается %d записей из %d; остальные %d не тронуты"
          % (len(rows), len(corpus), len(corpus) - len(rows)))
    print("после правки меток расходится с окном конвейера: %d" % len(after))
    for i, why in after:
        print("   %s: %s" % (i, why))

    if not write:
        print("предпросмотр: файл не тронут (ждём флаг --write)")
        return 0
    backup = corpus_path.with_name(corpus_path.name + ".bak-langfix")
    backup.write_text(corpus_path.read_text(encoding="utf-8"), encoding="utf-8")
    tmp = corpus_path.with_name(corpus_path.name + ".tmp")
    tmp.write_text(json.dumps(corpus, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    os.replace(tmp, corpus_path)
    print("записано: %s (резерв: %s)" % (corpus_path, backup.name))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
