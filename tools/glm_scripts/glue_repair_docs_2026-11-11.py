#!/usr/bin/env python3
"""Сухой прогон нового ремонта склейки по принятым документам витрины.

Мера §2.5 краснеет на смешанной письменности в шести принятых файлах. Этот скрипт применяет
к ним `split_chat_export.repair_glue` и печатает построчный дифф; без `--apply` ничего не
меняется. Имена файлов передавать нельзя (они сами с кириллицей), поэтому обход по каталогам.
"""
import difflib
import sys
from pathlib import Path

DOCS = Path(r"C:\Projects\Strata-3060Ti\docs")
sys.path.insert(0, str(DOCS))
import split_chat_export as sce  # noqa: E402

SECTIONS = ["imported", "research", "upstream", "measurements", "issues", "reports"]


def main():
    apply = "--apply" in sys.argv
    touched = changed = 0
    for section in SECTIONS:
        for path in sorted((DOCS / section).glob("*.md")):
            old = path.read_text(encoding="utf-8")
            new = sce.repair_glue(old)
            if new == old:
                continue
            if sce.repair_glue(new) != new:
                print("!! НЕ ИДЕМПОТЕНТНО: %s" % path.name)
            lines = list(difflib.unified_diff(old.split("\n"), new.split("\n"),
                                              lineterm="", n=0))
            here = sum(1 for l in lines if l.startswith("+") and l[1:2] != "+")
            changed += here
            touched += 1
            print("\n=== %s (%d изменённых строк)" % (path.relative_to(DOCS), here))
            for line in lines[2:]:
                print("    " + line[:300])
            if apply:
                path.write_text(new, encoding="utf-8", newline="\n")
    print("\n%s: файлов затронуто %d, строк изменено %d"
          % ("ПРИМЕНЕНО" if apply else "СУХОЙ ПРОГОН", touched, changed))


if __name__ == "__main__":
    main()
