#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Скан утечек по документам, записанным полным --adopt (реестр adopted, конкретный прогон).

Файлы берутся из adopted[id]["files"] записей с указанным run: сканируется ушедший текст,
а не исходный сегмент. Пачки по 40 файлов: командная строка Windows ограничена, а по одному
файлу 404 запуска сканера стоили бы минуты. Код 0 все пачки чисты, 1 находки, 2 проверка
не состоялась (нет записей, пустой/нечитаемый вход, сбой процесса).

Запуск: python -X utf8 section305_leakcheck_2026-11-11.py [run-id]
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

LEAKCHECK = pathlib.Path(r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
ADOPTED = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs/inbox/adopted.json")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session")


def main(argv) -> int:
    data = json.loads(ADOPTED.read_text(encoding="utf-8"))
    runs = {v.get("run") for k, v in data.items() if k != "relabels" and isinstance(v, dict)}
    run = argv[1] if len(argv) > 1 else max(r for r in runs if r)
    files = sorted(pathlib.Path(p) for k, v in data.items()
                   if k != "relabels" and isinstance(v, dict) and v.get("run") == run
                   for p in (v.get("files") or {}))
    if not files:
        print("ПРОВАЛ МЕРЫ: у прогона %s нет файлов — проверка не состоялась" % run)
        return 2
    print("прогон %s: файлов %d" % (run, len(files)))
    report = ["прогон %s: файлов %d" % (run, len(files))]
    rc_any = 0
    findings = missing = 0
    for i in range(0, len(files), 40):
        batch = files[i:i + 40]
        present = [f for f in batch if f.is_file()]
        missing += len(batch) - len(present)
        if not present:
            continue
        proc = subprocess.run([sys.executable, "-X", "utf8", str(LEAKCHECK), "--prose",
                               *[str(f) for f in present]],
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        body = (proc.stdout or "") + (proc.stderr or "")
        report.append("--- пачка %d..%d: rc=%d" % (i + 1, i + len(batch), proc.returncode))
        report.extend(body.splitlines())
        print("пачка %d..%d: rc=%d" % (i + 1, i + len(batch), proc.returncode))
        if proc.returncode == 1:
            rc_any = 1
            findings += 1
            for ln in body.splitlines():
                print("    " + ln)
        elif proc.returncode != 0:
            rc_any = 2
            print("    " + body.strip().splitlines()[-1] if body.strip() else "    (пусто)")
    verdict = "пачек %d, с находками %d, файлов нет на диске %d" % (
        (len(files) + 39) // 40, findings, missing)
    report.append("ИТОГ: " + verdict)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "section305-leakcheck.txt").write_text("\n".join(report) + "\n",
                                                  encoding="utf-8", newline="\n")
    print("ИТОГ: " + verdict)
    return rc_any


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
