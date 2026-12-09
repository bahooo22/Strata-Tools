#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Штампы и хеши носителей пинов: менялось ли что-то, кроме exe, между утром и вечером.

Зачем. Хрономерка журнала сетки (pp_time_shift_probe_2026-11-18.py) показала, что падение pp
на 34 % в классе «тот же день, разные половины суток» дают ТОЛЬКО клетки двух пинованных сборок
(sync1622, sync1636), а клетки сборки build-head-1811, снятые 15:5x и 19:5x одного дня, стоят на
x1,00. Значит «вечером машина медленнее» - не общемашинный факт: в один и тот же вечер одна сборка
держала скорость, две другие - нет. Exe у пинов байт-в-байт тот же (замерено в #33), поэтому
следующий кандидат - не exe, а остальное содержимое каталога запуска: ggml-*.dll, llama.dll,
strata_kq.dll и т. п., которые могут быть перезаписаны перекладкой bin/ или чужой сборкой.

Мера печатает по каждому каталогу-носителю mtime, размер и sha256 всех exe/dll и отдельно
списывает файлы ШТАМПОМ ПОЗЖЕ границы (по умолчанию - полдень 18.11, между быстрым утром и
медленным вечером). Никаких выводов о причине здесь нет: это проверка предпосылки «носитель
прогона не менялся целиком, а не только exe».

Запуск:  python -X utf8 glm/scripts/pin_tree_stamp_scan_2026-11-18.py
         python -X utf8 glm/scripts/pin_tree_stamp_scan_2026-11-18.py --since 2000-01-01T00:00
Контроли неизбирательности (саботаж через границу): --since 2000-01-01T00:00 помечает ВСЕ файлы,
         --since 2100-01-01T00:00 - ни одного; промежуточная граница обязана давать ровно те
         файлы, что моложе неё. Если мера не меняет ответ на сдвиг границы - она слепая.
Коды:    0 - ни одного файла носителей пинов свежее границы (предпосылка «exe и dll не менялись»
             держится, кандидат отбрасывается);
         1 - есть файлы свежее границы (список напечатан: носитель прогона менялся не только exe);
         2 - МЕРКА НЕ СОСТОЯЛАСЬ: ни один каталог-носитель не найден.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import pathlib
import sys

TREES = {
    "sync1622-build-strata": pathlib.Path(r"F:\tmp\sync1622-build-strata"),
    "sync1622-build-llama": pathlib.Path(r"F:\tmp\sync1622-build-llama"),
    "sync1636-build-strata": pathlib.Path(r"F:\tmp\sync1636-build-strata"),
    "sync1636-build-llama": pathlib.Path(r"F:\tmp\sync1636-build-llama"),
    # 18.11 после откатов compat-порта этих двух деревьев на диске нет: клетки
    # build-head-1811 и build-api-v2 остались в журнале без восстановимого носителя,
    # их sha уже не измерить - имя сохранено ровно ради этой пометки в выводе.
    "build-head-1811": pathlib.Path(r"C:\Projects\Strata-3060Ti\engine\build-head-1811"),
    "build-api-v2": pathlib.Path(r"C:\Projects\Strata-3060Ti\engine\build-api-v2"),
    "build-kit-knob5": pathlib.Path(r"C:\Projects\Strata-3060Ti\engine\build-kit-knob5"),
    "build-kit-portable": pathlib.Path(r"C:\Projects\Strata-3060Ti\engine\build-kit-portable"),
}
SINCE_DEFAULT = "2026-11-18T12:00:00"
PATTERNS = ("*.exe", "*.dll")


def sha256(path: pathlib.Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def scan(tree: pathlib.Path, since: dt.datetime) -> list[dict]:
    out = []
    for pat in PATTERNS:
        for p in sorted(tree.glob(pat)):
            st = p.stat()
            out.append({"name": p.name,
                        "mtime": dt.datetime.fromtimestamp(st.st_mtime),
                        "bytes": st.st_size,
                        "sha": sha256(p),
                        "fresh": dt.datetime.fromtimestamp(st.st_mtime) >= since})
    return sorted(out, key=lambda r: r["name"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--since", default=SINCE_DEFAULT, help="граница штампа (ISO)")
    a = ap.parse_args()
    try:
        since = dt.datetime.fromisoformat(a.since)
    except ValueError:
        print(f"граница не разобрана: {a.since!r}")
        return 2
    found = {k: v for k, v in TREES.items() if v.is_dir()}
    missing = [k for k in TREES if k not in found]
    if not found:
        print("МЕРКА НЕ СОСТОЯЛАСЬ: ни одного каталога-носителя не найдено из "
              f"{len(TREES)}: {', '.join(missing)}")
        return 2
    print(f"граница штампа: {since:%Y-%m-%d %H:%M:%S}")
    if missing:
        print(f"каталоги не найдены - носители уничтожены, sha клеток этой сборки "
              f"не восстановить (в меру не входят): {', '.join(missing)}")
    fresh_total = 0
    n_files = 0
    for name, tree in found.items():
        files = scan(tree, since)
        fresh = [f for f in files if f["fresh"]]
        n_files += len(files)
        fresh_total += len(fresh)
        print(f"\n=== {name}  ({tree})  файлов exe/dll: {len(files)},"
              f" свежее границы: {len(fresh)}")
        for f in files:
            print(f'  {"СВЕЖИЙ" if f["fresh"] else "      "}  {f["mtime"]:%Y-%m-%d %H:%M:%S}'
                  f'  {f["bytes"]:>12} Б  sha {f["sha"]}  {f["name"]}')
    print(f"\nвсего просмотрено файлов: {n_files}, свежее границы: {fresh_total}")
    if fresh_total:
        print("ВЕРДИКТ: предпосылка «носитель прогона не менялся» нарушена - список выше.");
        print("         Сравнивать утренние и вечерние точки этих деревьев как один носитель "
              "нельзя, пока не названо, что именно перезаписано.")
    else:
        print("ВЕРДИКТ: ни один exe/dll носителей не перезаписывался после границы - "
              "кандидат «подмена dll при том же exe» отброшен.")
    return 1 if fresh_total else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
