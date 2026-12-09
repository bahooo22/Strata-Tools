#!/usr/bin/env python3
"""Положительный контроль SKIP_DIRS: доказываем, что без вырезки сырьё из inbox реально
попало бы в автоскан, а с вырезкой — не попадает. Без этого шага `--check` = 799 можно было бы
объяснить и тем, что scan_disk просто не видит папку (фильтр по расширению), то есть проверка
не состоялась бы.

Мера делает три замера одним прогоном:
  1. как есть (SKIP_DIRS = {"inbox"})  — ждём 0 файлов из inbox;
  2. с пустым SKIP_DIRS и посаженным маленьким файлом — ждём >=1 (иначе вырезка ничего не защищает);
  3. снова как есть, с тем же файлом на диске — ждём 0.
Посаженный файл убирается в finally: слепок инбокса после контроля обязан совпадать с слепком до.
"""
import os
import sys
from pathlib import Path

DOCS = Path(r"C:\Projects\Strata-3060Ti\docs")
sys.path.insert(0, str(DOCS))
import build_manifest as bm  # noqa: E402

PROBE = DOCS / "inbox" / "probe-skip-dirs-control.md"
BODY = ("# Пробирка\n\n**Exported:** 2026-11-10 12:00\n\n"
        "### **You**\n\nконтроль: этот файл не должен попасть в data.js\n\n"
        "### **Assistant**\n\nитог: 12.3 %\n")


def scan_inbox_files():
    w = []
    files = bm.scan_disk(w)
    in_inbox = [f for f in files if f[0].replace("\\", "/").startswith("inbox/")]
    return files, in_inbox, w


def main():
    total = len(os.listdir(DOCS / "inbox"))
    print("шаг 0: в inbox файлов %d, SKIP_DIRS=%s" % (total, sorted(bm.SKIP_DIRS)))

    files, inbox_hits, warn = scan_inbox_files()
    print("шаг 1 (как есть): всего %d, из inbox %d, предупреждений %d"
          % (len(files), len(inbox_hits), len(warn)))
    ok1 = len(inbox_hits) == 0

    PROBE.write_text(BODY, encoding="utf-8", newline="\n")
    saved = bm.SKIP_DIRS
    try:
        bm.SKIP_DIRS = set()
        files2, inbox_hits2, warn2 = scan_inbox_files()
        print("шаг 2 (без вырезки, пробирка %.0f байт на диске): всего %d, из inbox %d, "
              "предупреждений %d" % (PROBE.stat().st_size, len(files2), len(inbox_hits2), len(warn2)))
        for rel, size, _ in inbox_hits2:
            print("     уехал бы в витрину: %s (%d байт)" % (rel, size))
        for w in warn2:
            print("     отсекается размером: %s" % w)
        ok2 = len(inbox_hits2) >= 1 and any("probe-skip-dirs-control" in h[0] for h in inbox_hits2)
    finally:
        bm.SKIP_DIRS = saved
        PROBE.unlink(missing_ok=True)

    files3, inbox_hits3, _ = scan_inbox_files()
    print("шаг 3 (пробирка убрана, вырезка на месте): всего %d, из inbox %d"
          % (len(files3), len(inbox_hits3)))
    ok3 = len(inbox_hits3) == 0 and len(files3) == len(files)

    verdict = ok1 and ok2 and ok3
    print("вердикт: %s  (1 вырезка держит: %s, 2 без неё файл бы уехал: %s, 3 слепок вернулся: %s)"
          % ("OK" if verdict else "МЕРКА НЕ СОСТОЯЛАСЬ", ok1, ok2, ok3))
    return 0 if verdict else 1


if __name__ == "__main__":
    sys.exit(main())
