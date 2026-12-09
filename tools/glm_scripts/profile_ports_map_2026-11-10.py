"""Карта портов профилей harness: какой порт у какого профиля и свободен ли запрашиваемый.

Зачем: `port` — единственный ключ, по которому serve.server поднимает слот. Два профиля с одним
портом живут спокойно (lazy_load, один слот), но ошибка в новую сторону — профиль, поднятый на порту
уже работающего соседа, — тихо измеряет чужую модель. Перед добавлением профиля это надо мерить,
а не помнить на слово: в дереве 60+ конфигов, порты в них не подряд.

Что печатает:
  карта      — порт -> профили, группы из двух и больше помечены `x2`/`x3`;
  занятые   — плоский список, чтобы глазами не считать;
  --need-free ПОРТ [ПОРТ...] — rc=0 если все свободны, rc=1 если хоть один занят (гейт перед
                созданием профиля; печатает держателя);
  --next N    — N ближайших свободных в диапазоне 8080..8199.

    python -X utf8 profile_ports_map_2026-11-10.py
    python -X utf8 profile_ports_map_2026-11-10.py --need-free 8111 8112
    python -X utf8 profile_ports_map_2026-11-10.py --next 4
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

CONFIG = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\config")
RANGE = range(8080, 8200)


def load():
    out = {}
    for path in sorted(CONFIG.glob("*.json")):
        try:
            cfg = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            print(f"ПОМЕХА {path.name}: {exc}")
            continue
        port = cfg.get("port")
        if not isinstance(port, int):
            continue
        out.setdefault(port, []).append(
            (path.stem, cfg.get("model_name") or "?",
             pathlib.Path(str(cfg.get("exe", ""))).parent.name or "?"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--need-free", type=int, nargs="*")
    ap.add_argument("--next", type=int, metavar="N")
    args = ap.parse_args()

    taken = load()
    for port in sorted(taken):
        holders = taken[port]
        mark = "" if len(holders) == 1 else f"  x{len(holders)}"
        for name, model, build in holders:
            print(f"{port}  {name:<44} {model:<26} {build}{mark}")
    print(f"\nпрофилей с портом: {sum(len(v) for v in taken.values())}, "
          f"портов занято: {len(taken)}")

    rc = 0
    if args.need_free:
        for port in args.need_free:
            if port in taken:
                rc = 1
                print(f"ЗАНЯТ {port}: {', '.join(h[0] for h in taken[port])}")
            else:
                print(f"свободен {port}")
    if args.next:
        free = [p for p in RANGE if p not in taken][: args.next]
        if len(free) < args.next:
            rc = 1
        print("ближайшие свободные:", free)
    return rc


if __name__ == "__main__":
    sys.exit(main())
