#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Мерка справочных чисел manifest.js с саботаж-контролем (находка §2.5, задача 306).

Что проверяем: сборка обновляет lines/bytes в записях manifest.js фактом с диска, --check печатает
отставшие числа отдельным блоком (а не «замечание, не влияет на сборку») и не краснеет из-за них,
если data.js соответствует диску. Саботаж: числа одной записи портятся на +1 — блок обязан
появиться, а сборка обязана вернуть файл побайтово.

Файл manifest.js рукописный, поэтому исходные байты снимаются до опыта и возвращаются в finally.

Запуск: python -X utf8 manifest_counts_gate_2026-11-11.py
Коды: 0 все проверки зелёные, 1 провал, 2 проверка не состоялась (нет файла/записей).
"""
from __future__ import annotations

import pathlib
import re
import subprocess
import sys

DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
MANIFEST = DOCS / "manifest.js"
SCRIPT = DOCS / "build_manifest.py"
ENTRY = re.compile(r'(\{\s*path:\s*"(?:[^"\\]|\\.)*"[^\n]*?lines:\s*)(\d+)([^\n]*?bytes:\s*)(\d+)')


def run(*args):
    p = subprocess.run([sys.executable, "-X", "utf8", str(SCRIPT), *args],
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       cwd=str(DOCS))
    return p.returncode, p.stdout + p.stderr


def main() -> int:
    if not MANIFEST.is_file() or not SCRIPT.is_file():
        print("ПРОВАЛ МЕРЫ: нет manifest.js или build_manifest.py")
        return 2
    original = MANIFEST.read_bytes()
    text = original.decode("utf-8")
    # Саботаж обязан попасть в ручную запись блока STRATA_DOCS: автозаписи при --check
    # перегенерируются с диска, и испорченное число в них мерки не задевает.
    docs_at = text.index("window.STRATA_DOCS = [")
    auto_at = text.find("// >>> AUTO-ENTRIES", docs_at)
    region_end = auto_at if auto_at > docs_at else len(text)
    hits = list(ENTRY.finditer(text, docs_at, region_end))
    if not hits:
        print("ПРОВАЛ МЕРЫ: в ручной части STRATA_DOCS нет записей с lines/bytes - проверять нечего")
        return 2
    ok = total = 0

    def check(name, cond, detail=""):
        nonlocal ok, total
        total += 1
        print("%s  %s%s" % ("PASS" if cond else "FAIL", name, (" | " + detail) if detail else ""))
        if cond:
            ok += 1

    try:
        rc, out = run("--check")
        check("исходное состояние: --check зелёный", rc == 0, "rc=%d" % rc)
        check("в исходном состоянии блок устаревших чисел пуст",
              "устаревших справочных чисел" not in out)
        m = hits[0]
        broken = (text[:m.start()] + m.group(1) + str(int(m.group(2)) + 1)
                  + m.group(3) + str(int(m.group(4)) + 1) + text[m.end():])
        MANIFEST.write_bytes(broken.encode("utf-8"))
        rc, out = run("--check")
        check("саботаж: --check печатает блок устаревших чисел",
              "устаревших справочных чисел 2" in out, "rc=%d" % rc)
        check("саботаж: числа не маскируются под «не влияет на сборку»",
              "замечание (не влияет на сборку)" not in out)
        rc, out = run()
        check("сборка после саботажа зелёная", rc == 0, "rc=%d" % rc)
        check("сборка вернула manifest.js побайтово", MANIFEST.read_bytes() == original,
              "%d Б против %d Б" % (MANIFEST.stat().st_size, len(original)))
        rc, out = run("--check")
        check("после сборки блок устаревших чисел снова пуст",
              rc == 0 and "устаревших справочных чисел" not in out, "rc=%d" % rc)
        rc, out = run("--check-budget")
        check("бюджет витрины в норме", rc == 0, "rc=%d" % rc)
    finally:
        MANIFEST.write_bytes(original)
        run()
    print("самопроверка: %d/%d зелёных, записей с числами в manifest.js %d"
          % (ok, total, len(hits)))
    return 0 if ok == total else 1


if __name__ == "__main__":
    raise SystemExit(main())