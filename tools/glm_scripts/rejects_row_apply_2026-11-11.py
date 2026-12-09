#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Перенос строки super-chunk N=8 из реестра во все копии отчётов и сверка каждой копии.

Таблица «что не сработало» в отчётах 11.11 не пишется руками: её генерирует
`report_tables_2026-11-11.py` из `rejects.json`, поэтому после правки реестра строку надо
переложить во все копии (три семейства отчётов в четырёх локациях, по два языка), и каждую
копию сверить тем же генератором (`--verify ФАЙЛ --lang ЯЗЫК --only REJECTS`).

Язык копии определяется по самой строке, а не по имени файла: в `docs/reports/` база `.md` —
английская, `.ru.md` — русская, и ту же конвенцию носят копии в форках; полагаться на суффикс
значит молча вставить английский текст в русскую таблицу.
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import re
import subprocess
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
HERE = GLM / "scripts"


def _gen():
    """Генератор отчётов как модуль: нужен его же разбор якорей, чтобы не заводить
    вторую регулярку, которая разъедется с первой."""
    spec = importlib.util.spec_from_file_location(
        "rt", str(HERE / "report_tables_2026-11-11.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GEN = _gen()
ART = GLM / "2026-11-11_session"
REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti")
CYR = re.compile(r"[А-Яа-яЁё]")
PREFIX = "| super-chunk N=8 |"
LOCATIONS = (
    REPO / "docs" / "reports",
    REPO / "engine" / "docs" / "research",
    REPO / "engine-kit-kitall" / "docs" / "research",
    REPO / "llama.cpp" / "bench-3060ti",
)


def generated_rows() -> dict[str, str]:
    out = {}
    for lang in ("ru", "en"):
        f = ART / f"tables-{lang}-2026-11-11.md"
        if not f.is_file():
            print(f"[FAIL] нет генерированных таблиц: {f}")
            raise SystemExit(2)
        row = next((line for line in f.read_text(encoding="utf-8").splitlines()
                    if line.startswith(PREFIX)), None)
        if row is None:
            print(f"[FAIL] в {f.name} нет строки {PREFIX}")
            raise SystemExit(2)
        out[lang] = row
    return out


def read_raw(p: pathlib.Path) -> str:
    with p.open(encoding="utf-8", newline="") as fh:
        return fh.read()


def write_raw(p: pathlib.Path, text: str) -> None:
    with p.open("w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="записать изменения (без флага только обзор)")
    a = ap.parse_args()
    rows = generated_rows()
    touched, problems = [], []
    for loc in LOCATIONS:
        if not loc.is_dir():
            problems.append(f"нет локации {loc}")
            continue
        for p in sorted(loc.glob("*.md")):
            text = read_raw(p)
            hits = [line for line in text.split("\n") if line.startswith(PREFIX)]
            if not hits:
                continue
            lang = "ru" if CYR.search(hits[0]) else "en"
            if len(set(hits)) > 1:
                problems.append(f"{p}: разных строк {len(set(hits))}, нужна одна")
            if hits[0] == rows[lang]:
                print(f"  уже верная  [{lang}]  {p.relative_to(REPO)}")
                touched.append((p, lang))
                continue
            print(f"  {'правка' if a.apply else 'было бы'}  [{lang}]  {p.relative_to(REPO)}")
            if a.apply:
                write_raw(p, text.replace(hits[0], rows[lang]))
            touched.append((p, lang))
    print(f"копий со строкой таблицы: {len(touched)}")
    if not a.apply:
        print("режим обзора: файлы не изменены (--apply для записи)")
        return 1 if problems else 0
    bad = 0
    for p, lang in touched:
        declared = sorted(GEN.declared_anchors(read_raw(p)))
        if not declared:
            problems.append(f"{p.relative_to(REPO)}: ни одного якоря блока, сверять нечего")
            continue
        r = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "report_tables_2026-11-11.py"),
                            "--verify", str(p), "--lang", lang, "--only", ",".join(declared)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        tail = [line for line in r.stdout.splitlines() if "расхождений" in line]
        if r.returncode:
            bad += 1
            print(f"[ПЛОХО] {p.relative_to(REPO)} rc={r.returncode} {' '.join(tail)}")
            print("   " + "\n   ".join(r.stdout.splitlines()[-6:]))
        else:
            print(f"  сверено   {p.relative_to(REPO)} -> {tail[-1] if tail else 'ok'}")
    for msg in problems:
        print(f"[ПРОБЛЕМА] {msg}")
        bad += 1
    print(f"ИТОГ: копий {len(touched)}, сверка не прошла {bad}")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
