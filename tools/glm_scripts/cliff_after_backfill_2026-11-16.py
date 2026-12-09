"""Cliff-клетки llama-ноги после старта добора: пересъём закрывает клетку или бесполезен.

    python cliff_after_backfill_2026-11-16.py                 # граница = старт очереди 4 (17:34)
    python cliff_after_backfill_2026-11-16.py --since 17:34   # граница коротким временем того же дня
    python cliff_after_backfill_2026-11-16.py --selftest      # контроль и саботажи

Зачем: очередь 4 переснимает шесть cliff-клеток с уверенностью, что низкое отношение pp llama к
pp Страты - следствие вытеснения страниц во время компиляции. Уверенность обязана быть измерена:
если точка, снятая ПОСЛЕ границы, даёт то же отношение, пересъём жрёт часы GPU без шанса закрыть
сетку, и клетки нужно признавать несъёмными, а не ждать. На глаз случаи не различимы: носитель
при `--skip-covered` одинаково доволен и клеткой, закрытой свежей мерой, и клеткой, где свежая
мера только добавила второе исключение.

Отношение считается по СЫРЫМ точкам против медианы Страты той же клетки - не по `grid_medians`
ноги llama: та уже пропускает записи через `llama_sane_rows`, то есть отношение было бы >= 0,5 по
построению и мера никогда не увидела бы cliff.

Коды: 0 - каждая cliff-клетка либо закрыта свежей мерой, либо ещё не переснята (ждать);
1 - есть клетка, где cliff держится на свежей мере; 2 - артефакт не читается.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import pathlib
import sys

HERE = pathlib.Path(__file__).parent


def _load(name: str, fname: str):
    spec = importlib.util.spec_from_file_location(name, HERE / fname)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


g16 = _load("grid16", "grid16_run_2026-11-16.py")
gap = _load("gap", "grid16_gap_2026-11-16.py")

SINCE_DEFAULT = "2026-11-16T17:34:00"


def live_points(rows, fam: str, win: str, leg: str = "llama") -> list[dict]:
    """Живые записи клетки: без отказа и с числовым pp - то же условие, что у `classify`."""
    return [r for r in gap.cell_points(rows, fam, win, leg)
            if not r.get("rc") and r.get("pp") is not None]


def ratios(rows, fam: str, win: str, leg: str = "llama"):
    """(медиана pp Страты, [(stamp, pp, доля), ...] живых точек ноги) против этой опоры."""
    base = g16.grid_medians(rows, fam, win, "strata")
    ref = base["pp"] if base else None
    pts = [(str(r.get("stamp")), float(r["pp"]),
            (float(r["pp"]) / ref if ref else None)) for r in live_points(rows, fam, win, leg)]
    return ref, pts


def report(rows, since: str) -> int:
    closed, hold, waiting = 0, [], []
    for fam in g16.FAMILIES:
        for win in g16.WINDOWS:
            kind, _, note = gap.classify(rows, fam, win, "llama", 1)
            _, pts = ratios(rows, fam, win)
            fresh = [p for p in pts if p[0] >= since]
            if kind == "cliff":
                if not fresh:
                    waiting.append((fam, win))
                    print(f"  {fam:<14} {win:<6} cliff, свежей точки ещё нет :: {note}")
                elif max(f[2] or 0.0 for f in fresh) < g16.LLAMA_RATIO_MIN:
                    hold.append((fam, win))
                    st = ", ".join(f"{f[0][11:16]} {f[1]:.0f} pp = {f[2]:.2f}" for f in fresh)
                    print(f"  {fam:<14} {win:<6} cliff ДЕРЖИТСЯ НА СВЕЖЕЙ МЕРЕ (порог "
                          f"{g16.LLAMA_RATIO_MIN}): {st}")
                else:
                    # Классификация говорит cliff, а свежая точка выше порога: значит свежая
                    # мера не попала в чистые (тег, сборка или грязное окно) - это дефект
                    # предположения, а не победа добора.
                    hold.append((fam, win))
                    print(f"  {fam:<14} {win:<6} свежая мера ВЫШЕ порога, но клетка всё равно "
                          f"cliff :: {note}")
            elif kind == "closed" and any((f[2] or 0.0) >= g16.LLAMA_RATIO_MIN for f in fresh):
                closed += 1
                print(f"  {fam:<14} {win:<6} закрыт добором: доля "
                      f"{max(f[2] for f in fresh if f[2] is not None):.2f} против Страты")
    print(f"\nзакрыто свежими мерами: {closed} | cliff держится: {len(hold)} | "
          f"ещё не переснято: {len(waiting)}")
    if hold:
        print("вывод: повторная съёмка НЕ закрывает эти клетки: "
              + "; ".join(f"{f} {w}" for f, w in hold))
        return 1
    print("вывод: находок нет - добор либо закрыл клетку, либо до неё ещё не дошёл")
    return 0


def rec(fam, win, leg, pp, stamp, tag="", rc=0):
    return {"family": fam, "window": win, "leg": leg, "rc": rc, "pp": pp, "tg": 12.0,
            "tag": tag, "stamp": stamp, "error": None if rc == 0 else "vram gate"}


def synth(fresh_pp=None):
    """Клетка 64k: опора Страты 1000 pp, точка llama 300 pp в 10:00 и опциональная свежая
    точка `fresh_pp` в 18:00 - то есть после границы по умолчанию."""
    rows = [rec("kat-iq4xs", "64k", "strata", 1000.0, "2026-11-16T09:00:00"),
            rec("kat-iq4xs", "64k", "llama", 300.0, "2026-11-16T10:00:00", "retry-llama")]
    if fresh_pp is not None:
        rows.append(rec("kat-iq4xs", "64k", "llama", fresh_pp, "2026-11-16T18:00:00",
                        "retry-llama"))
    return rows


def selftest() -> int:
    """Мера обязана ловить cliff на свежей мере и не выдумывать его до пересъёма."""
    checks = {}
    ref, pts = ratios(synth(), "kat-iq4xs", "64k")
    checks["otnoshenie_po_syrom"] = (ref == 1000.0 and len(pts) == 1 and pts[0][2] == 0.30)
    checks["cliff_do_peresema"] = (gap.classify(synth(), "kat-iq4xs", "64k", "llama", 1)[0]
                                   == "cliff")
    # Случай 1: свежая точка того же порядка -> находка, пересъём бесполезен.
    checks["fresh_still_cliff"] = (report(synth(310.0), SINCE_DEFAULT) == 1)
    # Случай 2: свежая точка выше порога -> клетка закрыта, находки нет.
    checks["fresh_closes_cell"] = (report(synth(800.0), SINCE_DEFAULT) == 0)
    # Саботаж границы: та же точка, но граница ПОСЛЕ неё -> «ещё не переснято», rc=0.
    checks["granitsa_reshaet"] = (report(synth(310.0), "2026-11-16T19:00:00") == 0)
    # Саботаж: свежая точка выше порога, но тег вне рамки -> клетка осталась cliff, и мера
    # обязана посчитать это находкой, а не рапортовать «закрыт добором».
    tagged = synth() + [rec("kat-iq4xs", "64k", "llama", 900.0, "2026-11-16T18:00:00", "tune")]
    checks["sabotage_tag_out_of_grid"] = (report(tagged, SINCE_DEFAULT) == 1)
    bad = [k for k, v in checks.items() if v is not True]
    print("контроль cliff-добора: " + ("ok" if not bad else f"провалено {bad}")
          + f" | контролей {len(checks)}")
    return 0 if not bad else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--since", default=SINCE_DEFAULT)
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    path = g16.artifact_path()
    if not path.is_file():
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет артефакта {path}")
        return 2
    rows = g16.read_records(path)
    if not rows:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: артефакт {path.name} пуст или не разобран")
        return 2
    if len(a.since) <= 6:
        d = dt.date.fromisoformat(str(rows[-1].get("stamp", ""))[:10])
        hh, mm = (int(x) for x in a.since.split(":"))
        a.since = f"{d.isoformat()}T{hh:02d}:{mm:02d}:00"
    print(f"граница: {a.since} | записей в артефакте: {len(rows)}")
    return report(rows, a.since)


if __name__ == "__main__":
    sys.exit(main())
