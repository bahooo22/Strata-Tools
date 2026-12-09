#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Почему конкретный сегмент размечен не так, как решил конвейер: полный trace по промахам.

    python labelcheck_diagnose_2026-11-11.py [--corpus ФАЙЛ] [--ids 0791c4,22c1b4]

`--labelcheck` печатает только две первые строки trace, а этого мало чтобы править признак:
нужны и тема, и итог, и длина тела, и все голоса разделов. Скрипт ничего не пишет и ничего
не меняет — только читает inbox и корпус. Код возврата: 0 если хотя бы один промах найден и
напечатан, 2 если корпус пуст или ни одного id не совпало (проверка не состоялась).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DOCS = Path(r"C:\Projects\Strata-3060Ti\docs")
sys.path.insert(0, str(DOCS))
import inbox_autopilot as ap  # noqa: E402


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--corpus", type=Path,
                   default=Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm"
                                r"\2026-11-11_session\label-corpus.json"))
    p.add_argument("--ids", default="", help="префиксы id через запятую; пусто = все промахи секции")
    p.add_argument("--body", type=int, default=0, help="печатать N первых знаков тела")
    p.add_argument("--grep", default="", help="сводка по сегментам, чей trace содержит подстроку: "
                                              "разметка корпуса против решения конвейера")
    a = p.parse_args(argv)

    corpus = json.loads(a.corpus.read_text(encoding="utf-8"))
    if not isinstance(corpus, list) or not corpus:
        print("корпус пуст: %s — проверка не состоялась" % a.corpus)
        return 2

    root = ap.Root()
    entries = list(ap.iter_inbox(root))
    rules, secs, topics = ap.load_rules(root), ap.allowed_sections(root), ap.topics_of()
    ap.fit_idf(entries)
    for e in entries:
        ap.classify(e, rules, secs, topics, ap.MIN_CONFIDENCE)
    by_id = {e["id"]: e for e in entries}

    if a.grep:
        # Сводка «на чём держится решение»: прежде чем ослабить признак, надо увидеть, сколько
        # правильных воздержаний он даёт и сколько промахов. Печатается пара «разметка корпуса ->
        # решение конвейера» по каждому сегменту, чей trace содержит подстроку.
        # Подстроки через запятую — разбор 561 МБ лога один раз, а не по числу вопросов.
        want_by_id = {c.get("id"): c.get("section") for c in corpus}
        for needle in [s.strip() for s in a.grep.split(",") if s.strip()]:
            rows = []
            for e in entries:
                if not any(needle in t for t in (e.get("trace") or [])):
                    continue
                label = want_by_id.get(e["id"], "(вне корпуса)")
                rows.append((label, e["section"], len(ap.wide_text(e))))
            pairs = {}
            for label, got, _n in rows:
                pairs[(label, got)] = pairs.get((label, got), 0) + 1
            print("=== сегментов с «%s» в trace: %d из %d ===" % (needle, len(rows), len(entries)))
            for (label, got), n in sorted(pairs.items(), key=lambda kv: (-kv[1], kv[0])):
                verdict = "совпало" if label == got else "ПРОМАХ"
                print("  %-16s -> %-14s %3d  %s" % (label, got, n, verdict))
            body_sizes = sorted(n for _l, _g, n in rows)
            if body_sizes:
                print("  размер тела: медиана %d, минимум %d, максимум %d знаков"
                      % (body_sizes[len(body_sizes) // 2], body_sizes[0], body_sizes[-1]))
        return 0

    want_ids = [s.strip() for s in a.ids.split(",") if s.strip()]
    shown = 0
    for c in corpus:
        cid = (c.get("id") or "")
        short = cid[:6]
        bad_section = c.get("section") != (by_id.get(cid) or {}).get("section")
        e = by_id.get(cid)
        if e is None:
            print("нет сегмента %s (корпус снят до переразбора?)" % short)
            continue
        if want_ids:
            if not any(w in cid for w in want_ids):
                continue
        elif not bad_section:
            continue
        shown += 1
        body = ap.wide_text(e)
        print("=" * 100)
        print("%s  ждём %-13s получили %-13s  язык %s/%s  уверенность %+0.2f"
              % (short, c.get("section"), e["section"], c.get("lang"), e.get("lang"),
                 e.get("confidence", 0.0)))
        print("  теги: ждут %s, конвейер %s"
              % (",".join(sorted(c.get("tags") or [])) or "—", ",".join(sorted(e.get("tags") or [])) or "—"))
        print("  носитель %s [%s..%s], тело %d знаков, чисел %s"
              % (Path(e["src"]).name, e["start"], e["end"], len(body), e.get("has_numbers")))
        print("  ТЕМА: %r" % ap.raw(e, "topic"))
        print("  ИТОГ: %r" % ap.raw(e, "outcome")[:300])
        if a.body:
            print("  ТЕЛО: %r" % body[:a.body])
        for line in (e.get("trace") or []):
            print("    | %s" % line)
    print("=" * 100)
    print("показано сегментов: %d (корпус %d, носителей %d, сегментов inbox %d)"
          % (shown, len(corpus), len(ap.inventory(root)), len(entries)))
    return 0 if shown else 2


if __name__ == "__main__":
    raise SystemExit(main())
