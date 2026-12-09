# -*- coding: utf-8 -*-
"""Хронология клеток pin / head / v2 с явным указанием носителя лога.

Зачем: мерка pin_log_state_diff сравнивала логи точек, но все точки клетки
ссылаются на ОДИН файл (cfg перезаписывается между прогонами, а поле `log` в
нём неизменно). Мера печатала «профиль одинаков» на само-сравнении. Здесь то же
самое сравнение сопровождается носителем: если у двух точек путь лога совпал,
это помечается как СОВПАЛ НОСИТЕЛЬ и сравнение по такому логу не считается.

Печатает для трёх клеток (pin = sync1622-build-strata, head = build-head-1811,
v2 = build-api-v2; семейство kat-iq4xs, окно 160k):
  метку, время, pp, tg, секунды, prefill_ms, gen_ms, пути cfg и лога.

Коды выхода: 0 - хронология собрана хотя бы по одной точке, 2 - журнала нет.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

CELLS = (("pin", "sync1622-build-strata"),
         ("head", "build-head-1811"),
         ("v2", "build-api-v2"))
FIELDS = ("stamp", "tag", "pp", "tg", "seconds", "prefill_ms", "gen_ms")


def load_probe():
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "pts", HERE / "pp_time_shift_probe_2026-11-18.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def carriers(rec: dict) -> tuple[str, str]:
    point = rec.get("point") if isinstance(rec.get("point"), dict) else {}
    cfg = point.get("cfg") or rec.get("cfg") or ""
    log = rec.get("log") or ""
    if cfg and Path(str(cfg)).exists():
        try:
            data = json.loads(Path(str(cfg)).read_text(encoding="utf-8",
                                                       errors="replace"))
            log = log or data.get("log") or ""
        except (OSError, ValueError):
            pass
    return str(cfg), str(log)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", default="kat-iq4xs")
    ap.add_argument("--window", default="160k")
    a = ap.parse_args()
    pts = load_probe()
    summary = pts.load_summary()
    rows, bad, arts = summary.load_days(summary.GLM)
    if not rows:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: журнал не читается ({summary.GLM})")
        return 2
    clean, _d, _s = summary.split_dirty(rows)
    print(f"записей {len(rows)}, неразобранных строк {bad}")
    for name, build in CELLS:
        recs = [r for r in clean if r.get("build") == build
                and r.get("family") == a.family and r.get("window") == a.window
                and isinstance(r.get("pp"), (int, float))]
        recs.sort(key=lambda r: str(r.get("stamp")))
        print(f"\n=== клетка {name} (build={build}) : точек {len(recs)}")
        if not recs:
            print("    точек нет - клетка не снималась или отфильтрована")
            continue
        seen_log: dict[str, list[str]] = {}
        for r in recs:
            cfg, log = carriers(r)
            seen_log.setdefault(log, []).append(str(r.get("tag")))
            vals = " ".join(f"{k}={r.get(k)}" for k in FIELDS)
            print(f"    {vals}\n      cfg={cfg}\n      log={log}")
        shared = {k: v for k, v in seen_log.items() if len(v) > 1}
        if shared:
            print(f"    СОВПАЛ НОСИТЕЛЬ: {len(shared)} файл(ов) лога обслуживают "
                  f"несколько точек - сравнение профилей по такому логу "
                  f"недействительно:")
            for k, v in shared.items():
                print(f"      {k} -> {', '.join(v)}")
        else:
            print("    носители лога уникальны - сравнивать можно")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
