#!/usr/bin/env python3
"""Снятие дубля блока ссылок на отчёты 11.11 из корневого README.

Произошло это из-за маркера идемпотентности, который смотрел на EN-имя файла, пока вставлялись
RU-ссылки: второй прогон издателя не узнавал собственный блок и печатал его ещё раз. Правка сама
по себе в `patch_root_readme`, а этот скрипт убирает уже нанесённое: вырезает ВСЕ блоки с этим
заголовком и все ссылки вида `reports/2026-11-11-*.ru.md`, после чего издатель ставит один блок с
проверенными путями `docs/reports/...`.

Запуск:  python strip_root_readme_doubles.py [--apply]
Без --apply — только показать, что будет вырезано. rc=1, если блок так и остался (значит правка
издателя снова идемпотентность не держит).
"""
import pathlib
import re
import sys

README = pathlib.Path(r"C:\Projects\Strata-3060Ti\README.md")
HEAD = "## Сводные отчёты 11.11 по всем замерам"
BLOCK = re.compile(r"\n*" + re.escape(HEAD) + r"\n.*?(?=\n## )", re.S)


def main() -> int:
    text = README.read_text(encoding="utf-8")
    found = BLOCK.findall(text)
    print(f"вход: {len(text.encode('utf-8'))} байт, блоков «{HEAD}»: {len(found)}")
    if not found:
        print("дублей нет — вырезать нечего")
        return 0
    for i, b in enumerate(found, 1):
        print(f"  блок {i}: {len(b.splitlines())} строк, {len(b.encode('utf-8'))} байт, "
              f"{b.count('- [')} ссылок")
    cut = BLOCK.sub("\n", text)
    left = len(re.findall(r"\]\(reports/2026-11-11-", cut))
    if left:
        print(f"[FAIL] после вырезания осталось ссылок `reports/2026-11-11-…`: {left}")
        return 1
    if "--apply" not in sys.argv[1:]:
        print(f"сухой прогон: было {len(text.splitlines())} строк, станет {len(cut.splitlines())}"
              " — с --apply запишу")
        return 0
    README.write_text(cut, encoding="utf-8")
    print(f"записано: {len(text.splitlines())} → {len(cut.splitlines())} строк, "
          f"{len(text.encode('utf-8'))} → {len(cut.encode('utf-8'))} байт")
    again = len(BLOCK.findall(README.read_text(encoding="utf-8")))
    if again:
        print(f"[FAIL] на диске по-прежнему {again} блок(ов)")
        return 1
    print("корневой README чист от блоков 11.11 — издатель поставит один")
    return 0


if __name__ == "__main__":
    sys.exit(main())
