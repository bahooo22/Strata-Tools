"""Разбор уже снятой пары `ssd-cw-1` / `ssd-cw-2` без нового прогона (задача 19, runbook 3 (в)).

Сводку пары и гейт носителя снимает НЕ своя копия, а `report()` из проверенного раннера
`piece8_ssd_coldwarm_2026-11-18.py` (внутри - `series_report.py --need-carrier`).
Живость - `processes()` из проверенного наблюдателя `piece8b_watch_2026-11-18.py`.

Коды выхода: 0 - разбор снят (оба журнала непустые, сводка напечатана);
1 - пара ещё идёт (хотя бы один журнал пуст);
2 - носители не читаются или сборка строк не состоялась.
"""
from __future__ import annotations

import datetime as dt
import importlib.util
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent


def load(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


runner = load("pw_runner", HERE / "piece8_ssd_coldwarm_2026-11-18.py")
watch = load("pw_watch", HERE / "piece8b_watch_2026-11-18.py")

TMP = runner.TMP
TAGS = ("ssd-cw-1", "ssd-cw-2")
FIELDS = runner.CARRIER_FIELDS


def rows_of(tag: str) -> tuple[list[dict], str]:
    p = TMP / f"{tag}.jsonl"
    if not p.is_file():
        return [], f"нет файла {p}"
    out, bad = [], 0
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            bad += 1
    note = f"{p} ({p.stat().st_size} Б)"
    if bad:
        note += f", неразобранно строк: {bad}"
    return out, note


def carriers() -> None:
    print("== носители пары ==")
    for tag in TAGS:
        for suffix in (".jsonl", ".err.txt"):
            p = TMP / f"{tag}{suffix}"
            if p.is_file():
                m = dt.datetime.fromtimestamp(p.stat().st_mtime).strftime("%H:%M:%S")
                print(f"  {p.name}: {p.stat().st_size} Б, изменён {m}")
            else:
                print(f"  {p.name}: НЕТ")
    log = TMP / "master.txt"
    print(f"  master.txt: {'есть' if log.is_file() else 'НЕТ'} "
          f"({log.stat().st_size if log.is_file() else 0} Б)")


def liveness() -> None:
    print("\n== живость (processes() из наблюдателя) ==")
    lines = watch.processes()
    if lines and lines[0].startswith("wmic и tasklist"):
        print(f"  ДЕТЕКЦИЯ НЕ УДАЛАСЬ: {lines[0]}")
        return
    marks = ("piece8_ssd_coldwarm", "bench_dialog.py", "llama-server.exe",
             "strata-q36.exe", "cl.exe", "link.exe", "nvcc.exe", "ninja.exe")
    for m in marks:
        n = sum(1 for l in lines if m in l)
        print(f"  {m}: {n}")
    print(f"  всего живых процессов из списка наблюдателя: {len(lines)}")


def main() -> int:
    carriers()
    liveness()
    runs, empty = [], []
    for tag in TAGS:
        rows, note = rows_of(tag)
        print(f"\n== разбор {tag}: строк замера {len(rows)}; носитель {note}")
        if rows:
            miss = sorted({f for r in rows for f in FIELDS if f not in r})
            print(f"  полей носителя пропущено: {len(miss)}" + (f" {miss}" if miss else ""))
            for r in rows:
                d = r.get("disk") or {}
                print(f"  ход {r.get('turn')}: sha={r.get('sha')} pp={r.get('pp')} "
                      f"tg={r.get('tg')} prompt_n={r.get('prompt_n')} "
                      f"disk={d.get('drive')}/{d.get('media')} "
                      f"engine={r.get('engine_commit')} llama={r.get('llama_commit')}")
        else:
            empty.append(tag)
        runs.append({"tag": tag, "rc": 0, "seconds": 0.0,
                     "journal": str(TMP / f"{tag}.jsonl"), "rows": rows})
    if empty:
        print(f"\nПАРА ЕЩЁ ИДЁТ: пустые журналы {empty} - разбора нет, дельты не выносятся")
        return 1
    if any(not r["rows"] for r in runs) or len(runs) != len(TAGS):
        print("\nСБОРКА СТРОК НЕ СОСТОЯЛАСЬ - сводка не печатается")
        return 2
    print("\n== сводка пары меркой раннера ==")
    runner.report(runs)
    print(f"\nграница шума повтора базы (замер 17.11): +1,19 % - дельты ниже ускорением не объявлять")
    return 0


if __name__ == "__main__":
    sys.exit(main())
