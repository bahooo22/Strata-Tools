#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Leakcheck ровно по тем документам, которые записала автоматика.

Глобы вида `docs/research/2026-11-04-*.ru.md` для записанных документов неверны: автоматика
пишет базовое имя как версию на языке источника, поэтому `.ru.md` есть не у каждого файла,
а нераскрытый гло ядро читает как «НЕЧИТАЕМ» и вердикт становится неинформативным. Здесь
список берётся из реестра `docs/inbox/adopted.json`, то есть меряется фактический носитель.

Код возврата: 0 — чисто, 1 — находки, 2 — реестр пуст или читать нечего (проверка не
состоялась, а не «находок нет»).
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

LEAK = r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py"


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", type=Path, default=Path(r"C:\Projects\Strata-3060Ti\docs"))
    ap.add_argument("--run", default=None, help="мерить только документы этого прогона")
    args = ap.parse_args()

    reg = json.loads((args.root / "inbox" / "adopted.json").read_text(encoding="utf-8"))
    files = sorted({p for rec in reg.values()
                    if not args.run or rec.get("run") == args.run
                    for p in rec["files"]})
    missing = [p for p in files if not (args.root / p).is_file()]
    print("документов в реестре: %d, на месте %d, потеряно %d"
          % (len(files), len(files) - len(missing), len(missing)))
    for p in missing:
        print("  НЕТ НА ДИСКЕ: %s" % p)
    if not files:
        print("реестр пуст — проверка не состоялась")
        return 2

    cmd = [sys.executable, "-X", "utf8", LEAK, "--prose"] + [str(args.root / p) for p in files]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (res.stdout or "") + (res.stderr or "")
    print(out.strip())
    print("rc leakcheck = %d" % res.returncode)
    return res.returncode


if __name__ == "__main__":
    sys.exit(main())
