#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скан утечек по файлам, перенесённым §2.6: берём пути из журнала adopted["relabels"].

Сканируется ушедший текст (новые файлы в imported/), а не черновик плана. Каждый файл
проверяется отдельно: rc=0 чисто, 1 находки, 2 проверка не состоялась (пустой/нечитаемый вход).
Пустой список файлов — провал меры, а не «чисто».

Запуск: python -X utf8 section26_leakcheck_2026-11-11.py [adopted.json]
Коды: 0 все чисто, 1 есть находки или несостоявшиеся проверки, 2 журнал пуст.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

LEAKCHECK = pathlib.Path(r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
ADOPTED = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs/inbox/adopted.json")
OUT_DIR = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session")


def main(argv) -> int:
    adopted = pathlib.Path(argv[1]) if len(argv) > 1 else ADOPTED
    data = json.loads(adopted.read_text(encoding="utf-8"))
    relabels = data.get("relabels") or {}
    if not relabels:
        print("ПРОВАЛ МЕРЫ: в %s нет adopted['relabels'] — проверка не состоялась" % adopted)
        return 2
    files = sorted(pathlib.Path(v["to"]) for v in relabels.values() if v.get("to"))
    print("файлов в журнале: %d" % len(files))
    clean = findings = broken = missing = 0
    report = [f"файлов в журнале: {len(files)}"]
    for f in files:
        if not f.is_file():
            missing += 1
            report.append("НЕТ ФАЙЛА   %s" % f)
            print("НЕТ ФАЙЛА   %s" % f)
            continue
        size = f.stat().st_size
        proc = subprocess.run([sys.executable, "-X", "utf8", str(LEAKCHECK), "--prose", str(f)],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        body = (proc.stdout or "") + (proc.stderr or "")
        if proc.returncode == 0:
            clean += 1
        elif proc.returncode == 1:
            findings += 1
        else:
            broken += 1
        report.append("rc=%d  %s (%d Б)" % (proc.returncode, f, size))
        report.extend("    " + ln for ln in body.splitlines())
        print("rc=%d  %s (%d Б)" % (proc.returncode, f.relative_to(f.parent.parent), size))
        if proc.returncode != 0:
            for ln in body.splitlines():
                print("    " + ln)
    verdict = ("чисто %d, с находками %d, проверка не состоялась %d, нет файла %d"
               % (clean, findings, broken, missing))
    report.append("ИТОГ: " + verdict)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "section26-leakcheck.txt").write_text("\n".join(report) + "\n",
                                                     encoding="utf-8", newline="\n")
    print("ИТОГ: " + verdict)
    return 0 if clean == len(files) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
