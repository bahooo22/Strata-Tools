#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Сколько места займёт полная раскладка inbox в витрине.

Перед полной записью надо знать не «куда лягут сегменты» (это печатает `--plan`), а влезет ли
это в бюджет `data.js`. Считается по сайдкару: поле `bytes` = размер тела сегмента, уже
ограниченный при записи `SEG_MAX_BYTES`. Заодно снимаются три числа, по которым видно,
какую часть корпуса автоматика в действительности не разметила: доля low-confidence,
доля сегментов с мусорной темой (заголовок-обёртка экспорта вместо запроса человека) и
сумма байт по разделам.

Код возврата: 0 — прогноз в бюджете, 1 — бюджет превышен (полную запись делать нельзя),
2 — сайдеккар не найден или пуст (проверка не состоялась).
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

RE_HEAD = re.compile(r"window\.STRATA_INBOX\s*=\s*(\[.*\]);?\s*$", re.S)

# Мусорная тема — то, что парсер собрал из обёртки экспорта, а не из запроса человека.
GARBAGE = ("assistant", "you", "exported", "thinking", "segment")
INLINE_MAX = 128 * 1024


def load(path):
    text = path.read_text(encoding="utf-8")
    m = RE_HEAD.search(text.strip())
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except ValueError:
        return None


def record_cost(path):
    """Средняя цена одной строки витрины без тела — по записям, которые уже не инлайнятся.

    Блок читается как в build_manifest.read_data: искать его конец по «;» нельзя, точка с
    запятой встречается внутри содержимого документов.
    """
    if not path.is_file():
        return None, 0, 0
    text = path.read_text(encoding="utf-8")
    marker = "window.STRATA_DOCS = "
    if marker not in text:
        return None, 0, 0
    docs, _ = json.JSONDecoder().raw_decode(text[text.index(marker) + len(marker):])
    plain = [d for d in docs if not d.get("inline")]
    if not plain:
        return None, 0, len(docs)
    costs = [len(json.dumps({k: v for k, v in d.items() if k != "content"},
                            ensure_ascii=False, indent=1).encode("utf-8")) for d in plain]
    return sum(costs) / float(len(costs)), len(plain), len(docs)


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--index", type=Path,
                    default=Path(r"C:\Projects\Strata-3060Ti\docs\inbox-index.js"))
    ap.add_argument("--data", type=Path,
                    default=Path(r"C:\Projects\Strata-3060Ti\docs\data.js"),
                    help="data.js витрины: по нему меряется цена одной записи без тела")
    ap.add_argument("--budget", type=int, default=8 * 1024 * 1024,
                    help="полный бюджет data.js, байт")
    ap.add_argument("--now", type=int, default=None,
                    help="сколько data.js занимает сейчас, байт (по умолчанию — с диска)")
    args = ap.parse_args()

    if not args.index.is_file():
        print("сайдеккар не найден: %s — проверка не состоялась" % args.index)
        return 2
    rows = load(args.index)
    if not rows:
        print("сайдеккар пуст или неразбираем: %s — проверка не состоялась" % args.index)
        return 2

    per_section = Counter()
    bytes_section = Counter()
    low = garbage = too_big = 0
    inline_sum = 0
    for r in rows:
        sec = r.get("section") or "без раздела"
        b = int(r.get("bytes") or 0)
        per_section[sec] += 1
        bytes_section[sec] += b
        if (r.get("confidence") or 0) < 0.6:
            low += 1
        topic = (r.get("topic") or "").strip().lower()
        if not topic or any(topic.startswith(g) for g in GARBAGE):
            garbage += 1
        if b > INLINE_MAX:
            too_big += 1
        inline_sum += min(b, INLINE_MAX)

    print("сегментов: %d" % len(rows))
    print("низкая уверенность (<0.60): %d (%.1f %%)" % (low, 100.0 * low / len(rows)))
    print("мусорная или пустая тема:   %d (%.1f %%)" % (garbage, 100.0 * garbage / len(rows)))
    print("крупнее INLINE_MAX:         %d" % too_big)
    print()
    print("%-14s %6s %14s %12s" % ("раздел", "сегм.", "байт тела", "среднее"))
    for sec, n in per_section.most_common():
        print("%-14s %6d %14d %12d" % (sec, n, bytes_section[sec], bytes_section[sec] // n))
    print()
    if args.now is None:
        if not args.data.is_file():
            print("data.js не найден: %s — проверка не состоялась" % args.data)
            return 2
        args.now = args.data.stat().st_size
    cost, n_plain, n_docs = record_cost(args.data)

    print("байт тел всего:        %d" % sum(bytes_section.values()))
    print("если бы инлайнилась:   %d" % (args.now + inline_sum))
    if cost is None:
        print("цена записи без тела:  не измерена (в витрине нет ни одной не-inline записи)")
        forecast = args.now + inline_sum
    else:
        print("цена записи без тела:  %.0f байт (среднее по %d не-inline записям из %d)"
              % (cost, n_plain, n_docs))
        forecast = args.now + int(len(rows) * cost)
        print("полная раскладка:      %d (тела в витрину не идут)" % forecast)
    print("сейчас data.js:        %d" % args.now)
    print("бюджет:                %d" % args.budget)
    over = forecast > args.budget
    print("ВЕРДИКТ: %s (прогноз %d байт)" % ("БЮДЖЕТ ПРЕВЫШЕН — полную запись делать нельзя"
                                             if over else "в бюджете", forecast))
    return 1 if over else 0


if __name__ == "__main__":
    sys.exit(main())
