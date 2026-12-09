#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Перенос двузначного вердикта super-chunk N=8 из первичника в прозу отчётов.

Табличную строку генерирует `report_tables_2026-11-11.py`, а прозаические места (ось-абзац
`### super-chunk` и буллет «из чего сложился профиль») правятся руками, поэтому после замера
kit-all 11.11 они остались в старой формулировке «N=8 пробован и отклонён». Эта мера заменяет
её на два среза: no-go на main 08.11 (+1,5 % при гейте 4 %) и принят на kit-all 11.11
(+10,7…14,1 % pp в парах одного шага для 64k/80k/96k/224k), с оговоркой, что для 128k/160k
парного замера нет.

Замена точная, по полному фрагменту: совпадение по слову «N=8» затронуло бы и строки про
потребление памяти (`cap N=8`) и архивные расчёты 05.11. Без `--apply` — только обзор.
"""
from __future__ import annotations

import argparse
import pathlib

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti")
LOCATIONS = (
    REPO / "docs" / "reports",
    REPO / "engine" / "docs" / "research",
    REPO / "engine-kit-kitall" / "docs" / "research",
    REPO / "llama.cpp" / "bench-3060ti",
)

# (старый фрагмент, новый фрагмент) по языкам; порядок не важен, фрагменты не пересекаются.
REPLACEMENTS = {
    "ru": [
        (
            "N=1 — обычный путь, N=4 — профиль сетки, N=8 пробован.",
            "N=1 — обычный путь, N=4 — профиль сетки. У N=8 два среза с разными вердиктами: "
            "на main 08.11 отклонён (+1,5 % при гейте 4 %), на kit-all 11.11 принят для "
            "64k/80k/96k/224k, а для 128k и 160k парного замера нет.",
        ),
        (
            "  (`docs/research/super-chunk.ru.md:85`). N=8 пробован и отклонён: +1,5 % при гейте 4 %\n"
            "  (`harness/reports/profiles.md:353`).\n",
            "  (`docs/research/super-chunk.ru.md:85`). У N=8 два среза: на main 08.11 — 1328,9 против\n"
            "  контроля 1308,9, то есть +1,5 % при гейте 4 %, и это no-go\n"
            "  (`harness/reports/profiles.md:353`); на kit-all 11.11 пары одного шага дают +14,1 % на 64k,\n"
            "  +13,7 % на 80k, +12,3 % на 96k и +10,7 % на 224k pp, и для этих четырёх окон N=8 принят\n"
            "  (`docs/measurements/grid-2026-11-11.md:191`). Для 128k и 160k N=4 — невыбранный вариант,\n"
            "  а не подтверждённый замером минус.\n",
        ),
    ],
    "en": [
        (
            "The prompt is read in chapters; at N=4 a layer loads its experts every few chapters, sparing PCIe.",
            "The prompt is read in chapters; at N=4 a layer loads its experts every few chapters, sparing PCIe. "
            "N=8 comes with two verdicts: rejected on main 08.11 (+1.5 % against the 4 % gate), taken on "
            "kit-all 11.11 at 64k/80k/96k/224k, while 128k and 160k have no paired measurement.",
        ),
        (
            "  (`docs/research/super-chunk.ru.md:85`). N=8 was tried and rejected: +1.5 % against a 4 % gate\n"
            "  (`harness/reports/profiles.md:353`).\n",
            "  (`docs/research/super-chunk.ru.md:85`). N=8 has two slices: on main 08.11 it gives 1328.9 against\n"
            "  the 1308.9 control, i.e. +1.5 % against the 4 % gate, which is a no-go\n"
            "  (`harness/reports/profiles.md:353`); on kit-all 11.11 pairs inside one step give +14.1 % at 64k,\n"
            "  +13.7 % at 80k, +12.3 % at 96k and +10.7 % at 224k pp, and N=8 is taken for those four windows\n"
            "  (`docs/measurements/grid-2026-11-11.en.md:195`). At 128k and 160k N=4 is an unchosen option,\n"
            "  not a measured minus.\n",
        ),
    ],
}
EXPECT = {0: 24, 1: 8}  # сколько файлов должно получить каждую замену


def read_raw(p: pathlib.Path) -> str:
    with p.open(encoding="utf-8", newline="") as fh:
        return fh.read()


def write_raw(p: pathlib.Path, text: str) -> None:
    with p.open("w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="записать (без флага только обзор)")
    a = ap.parse_args()
    hits = {0: set(), 1: set()}
    files = 0
    for loc in LOCATIONS:
        if not loc.is_dir():
            print(f"[ПРОБЛЕМА] нет локации {loc}")
            return 2
        for p in sorted(loc.glob("*.md")):
            text = read_raw(p)
            lang = "ru" if p.name.endswith(".ru.md") else "en"
            crlf = "\r\n" in text
            new_text = text
            changed = []
            for i, (old, new) in enumerate(REPLACEMENTS[lang]):
                if crlf:
                    old, new = old.replace("\n", "\r\n"), new.replace("\n", "\r\n")
                if old in new_text:
                    new_text = new_text.replace(old, new, 1)
                    hits[i].add(str(p))
                    changed.append(i)
            if changed:
                files += 1
                print(f"  {'правка' if a.apply else 'было бы'} [{lang}] {p.relative_to(REPO)} -> замены {changed}")
                if a.apply:
                    write_raw(p, new_text)
    bad = 0
    for i in EXPECT:
        got = len(hits[i])
        mark = "ок" if got == EXPECT[i] else "РАСХОЖДЕНИЕ"
        if got != EXPECT[i]:
            bad += 1
        print(f"замена {i}: файлов {got}, ожидалось {EXPECT[i]} — {mark}")
    print(f"файлов затронуто: {files}")
    if not a.apply:
        print("режим обзора: файлы не изменены (--apply для записи)")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
