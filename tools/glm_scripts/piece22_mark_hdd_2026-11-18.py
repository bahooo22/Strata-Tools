"""Кусок 5 §5 (задача #22): пометка строк Q4_K_M в своде RU+EN.

Зачем. Первичники сетки 10.11 (`grid-hereticq4km-2026-11-10.jsonl`, `grid-heretic-q4km-2026-11-10.jsonl`,
`needle-strata-heretic-q4km-*.jsonl`) несут поля `cfg, pass, rc, window, src` - поля о носителе
прогона (диск модели, каталог сборки) в них нет. Проверено 18.11: `src` содержит только строку
движка. С 16.11 файл Q4_K_M лежит на G: (HDD, 20 695 252 КБ), на D: SSD его нет, поэтому новые
числа q4km нельзя сопоставлять с SSD-семействами. Строки помечаются маркером `HDD*`, расшифровка -
в сноске в конце файла (строки выше не сдвигаются: сноска добавляется после последней строки,
а правки ячеек не меняют число строк).

Режимы: без флага - только показать план; --apply - записать; --footnote-only - только сноска.
Карта строк снята 18.11 и сверяется по содержанию перед правкой: расхождение = отказ.
"""
from __future__ import annotations

import argparse
import pathlib
import sys

BASE = pathlib.Path(r"C:\Projects\Strata-3060Ti\engine\docs\research")
EN = BASE / "full-measurement-report.md"
RU = BASE / "full-measurement-report.ru.md"

# строка -> обязательная подстрока, по которой проверяем, что не мажем мимо
MAP_EN = {
    329: "heretic-q4km-128k",
    330: "heretic-q4km-96k",
    458: "Strata fork, heretic Q4_K_M (q4) / 64k",
    459: "Strata fork, heretic Q4_K_M (q4) / 80k",
    460: "Strata fork, heretic Q4_K_M (q4) / 96k",
    461: "Strata fork, heretic Q4_K_M (q4) / 128k",
    462: "Strata fork, heretic Q4_K_M (q4) / 160k",
    473: "llama fork, heretic Q4_K_M (q4) / 64k",
    474: "llama fork, heretic Q4_K_M (q4) / 80k",
    475: "llama fork, heretic Q4_K_M (q4) / 96k",
    476: "llama fork, heretic Q4_K_M (q4) / 128k",
    477: "llama fork, heretic Q4_K_M (q4) / 160k",
}
MAP_RU = {
    328: "heretic-q4km-128k",
    329: "heretic-q4km-96k",
    455: "Страта форка, heretic Q4_K_M (q4) / 64k",
    456: "Страта форка, heretic Q4_K_M (q4) / 80k",
    457: "Страта форка, heretic Q4_K_M (q4) / 96k",
    458: "Страта форка, heretic Q4_K_M (q4) / 128k",
    459: "Страта форка, heretic Q4_K_M (q4) / 160k",
    470: "llama форка, heretic Q4_K_M (q4) / 64k",
    471: "llama форка, heretic Q4_K_M (q4) / 80k",
    472: "llama форка, heretic Q4_K_M (q4) / 96k",
    473: "llama форка, heretic Q4_K_M (q4) / 128k",
    474: "llama форка, heretic Q4_K_M (q4) / 160k",
}

FOOTNOTE_EN = [
    "",
    "## Marker `HDD*` (added 18.11)",
    "",
    "Rows tagged `HDD*` come from primary records that do not store the medium of the run: the",
    "10.11 grid and needle journals for Q4_K_M carry only `cfg`, `pass`, `rc`, `window` and a",
    "quoted engine line in `src` - no model path, no build directory. That was verified on 18.11",
    "by reading `grid-hereticq4km-2026-11-10.jsonl:17` field by field.",
    "",
    "Since 16.11 the file `Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf` (20 695 252 KiB) lives",
    "on G:, which is an HDD; there is no copy on the D: SSD any more. Consequence: these rows",
    "cannot be re-measured under the SSD conditions they were taken in, and any new Q4_K_M number",
    "is not comparable with the SSD families in the same tables. Treat the marked rows as",
    "historical context, not as a baseline for a percentage.",
]

FOOTNOTE_RU = [
    "",
    "## Пометка `HDD*` (добавлено 18.11)",
    "",
    "Строки с маркером `HDD*` взяты из первичников, где носитель прогона не записан: в журналах",
    "Q4_K_M сетки и игл 10.11 есть только `cfg`, `pass`, `rc`, `window` и цитата строки движка в",
    "`src` - ни пути модели, ни каталога сборки. Проверено 18.11 по полям",
    "`grid-hereticq4km-2026-11-10.jsonl:17`.",
    "",
    "С 16.11 файл `Qwen3.6-35B-A3B-uncensored-heretic-Q4_K_M.gguf` (20 695 252 КБ) лежит на G:, а",
    "это HDD; на D: SSD его копии нет. Следствие: эти строки нельзя переснять в тех условиях, в",
    "каких они сняты, и любое новое число Q4_K_M не сопоставимо с SSD-семействами этих же таблиц.",
    "Помеченные строки - исторический контекст, а не база для процента.",
]


def mark(lines: list[str], mapping: dict[int, str], apply: bool) -> int:
    changed = 0
    for num, needle in sorted(mapping.items()):
        idx = num - 1
        if idx >= len(lines):
            print(f"ОТКАЗ: строки {num} нет (файл короче)"); return -1
        line = lines[idx]
        if needle not in line:
            print(f"ОТКАЗ: строка {num} не содержит «{needle}»: {line[:100]}"); return -1
        if "HDD*" in line:
            print(f"  {num}: маркер уже стоит"); continue
        # вставляем маркер в конец первой ячейки: перед первым « | 	» после метки
        head, sep, rest = line.partition(" | ")
        if not sep:
            print(f"ОТКАЗ: строка {num} не похожа на таблицу"); return -1
        new = f"{head} HDD*{sep}{rest}"
        if apply:
            lines[idx] = new
        print(f"  {num}: -> {new[:150]}")
        changed += 1
    return changed


def add_footnote(lines: list[str], note: list[str]) -> list[str]:
    if any(l.startswith("## Пометка `HDD*`") or l.startswith("## Marker `HDD*`") for l in lines):
        print("  сноска уже есть - не дублирую"); return lines
    return lines + note


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    rc = 0
    for path, mapping, note in ((EN, MAP_EN, FOOTNOTE_EN), (RU, MAP_RU, FOOTNOTE_RU)):
        raw = path.read_bytes().decode("utf-8")
        crlf = "\r\n" in raw
        lines = raw.splitlines()
        print(f"== {path.name} | строк {len(lines)} | endings {'CRLF' if crlf else 'LF'} ==")
        n = mark(lines, mapping, args.apply)
        if n < 0:
            print("  пропуск файла: карта строк не совпала"); rc = 1; continue
        print(f"  помечено строк: {n}")
        lines = add_footnote(lines, note) if args.apply else lines + note
        if args.apply:
            data = ("\r\n" if crlf else "\n").join(lines) + ("\r\n" if crlf else "\n")
            path.write_bytes(data.encode("utf-8"))
            print(f"  записано, строк стало: {len(lines)}")
    print("режим:", "запись" if args.apply else "план (без --apply)")
    return rc


if __name__ == "__main__":
    sys.exit(main())
