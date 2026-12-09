"""Пробел рамки по правилу носителя: что очередь съёмок реально снимет, а что пропустит.

    python grid16_gap_2026-11-16.py            # матрица + список cliff-клеток и дыр
    python grid16_gap_2026-11-16.py --reps 3   # то же при заказе трёх мерок на клетку
    python grid16_gap_2026-11-16.py --selftest # классификация на синтетике, GPU не нужен

Зачем: `--skip-covered` принимает решение о съёмке по счётчику чистых мерок (`cell_measures`),
а свод печатает клетку тем же правилом. Без отдельной меры остаток вечера считался бы на глаз
по таблице, а глаз видит число и не видит, что оно исключено отсевом годности. Различать нужно
два разных остатка: «клетку нечем закрыт, записей нет» (идём снимать) и «запись есть, но это
не скорость модели» (тоже идём, но по другой причине - и пересъём её не сломает).

Классификация - одна функция `classify`, её же печатает матрица: контроль ниже бьёт по ней,
а не по выводам, чтобы перевод предиката (первая версия этой меры врала ровно так) был виден.

Коды: 0 - мера снята, 1 - самопроверка нашла дефект, 2 - артефакта дня нет (мера не состоялась).
GPU не трогает, ничего не пишет.
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import sys

CARRIER = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"
                       r"\grid16_run_2026-11-16.py")
spec = importlib.util.spec_from_file_location("grid16", CARRIER)
g = importlib.util.module_from_spec(spec)
sys.modules["grid16"] = g
spec.loader.exec_module(g)

STAMP = "2026-11-16T09:00:00"


def cell_points(rows, fam: str, win: str, leg: str) -> list[dict]:
    return [r for r in rows if str(r.get("family")) == fam and str(r.get("window")) == win
            and str(r.get("leg")) == leg]


def classify(rows, fam: str, win: str, leg: str, reps: int) -> tuple[str, str, str]:
    """(код, клетка для матрицы, пояснение) по единому правилу носителя.

    closed - мерок достаточно; topup - чистые мерки есть, но меньше заказа; cliff - живые
    записи есть, а чистой меры правило не даёт; empty - записей нет вовсе.
    """
    pts = cell_points(rows, fam, win, leg)
    n = g.cell_measures(rows, fam, win, leg)
    if n >= reps:
        return "closed", f"{n}", ""
    live = [r for r in pts if not r.get("rc") and r.get("pp") is not None]
    if not pts:
        return "empty", "пусто", f"{fam} {win} {leg}: записей нет"
    if n == 0 and live:
        return "cliff", "CLIFF", f"{fam} {win} {leg}: {ratio_note(rows, fam, win, live)}"
    if not live:
        errs = "; ".join(str(r.get("error") or r.get("note") or "без причины")[:60] for r in pts)
        return "topup", "все отказы", f"{fam} {win} {leg}: записей {len(pts)}, все - отказы: {errs}"
    return "topup", f"{n}<{reps}", f"{fam} {win} {leg}: добрать {reps - n} мерок"


def ratio_note(rows, fam: str, win: str, live: list[dict]) -> str:
    """Доля pp каждой исключённой llama-точки против Страты той же клетки."""
    base = g.grid_medians(rows, fam, win, "strata")
    out = []
    for r in live:
        if str(r.get("leg")) != "llama":
            out.append(f"{float(r['pp']):.0f} pp Страты вне рамки (tag {r.get('tag') or 'рамка'})")
        elif not base or not base.get("pp"):
            out.append(f"{float(r['pp']):.0f} pp, опоры Страты нет")
        elif float(r["pp"]) < g.LLAMA_RATIO_MIN * base["pp"]:
            out.append(f"{float(r['pp']):.0f} pp = {float(r['pp']) / base['pp']:.2f} llama "
                       f"против {base['pp']:.0f} Страты (порог {g.LLAMA_RATIO_MIN})")
        else:
            out.append(f"{float(r['pp']):.0f} pp llama, исключено тегом "
                       f"{r.get('tag') or 'рамка'} или сборкой")
    return "; ".join(out) if out else "живых записей нет"


def matrix(rows, reps: int) -> tuple[list[str], list[str]]:
    cliff, holes = [], []
    for leg in ("strata", "llama"):
        print(f"\nнога {leg}: чистых мерок в клетке (заказ {reps})")
        print(f"{'семейство':<14} " + " ".join(f"{w:>12}" for w in g.WINDOWS))
        for fam in g.FAMILIES:
            cells = []
            for w in g.WINDOWS:
                kind, text, note = classify(rows, fam, w, leg, reps)
                cells.append(f"{text:>12}")
                if kind == "cliff":
                    cliff.append(note)
                elif kind in ("empty", "topup"):
                    holes.append(note)
            if cells and any(c.strip() != "0" for c in cells):
                print(f"{fam:<14} " + " ".join(cells))
    return cliff, holes


def selftest() -> int:
    """Классификация обязана различать четыре остатка - контроль и саботаж."""
    fam, win = "f", "160k"
    strata = {"family": fam, "window": win, "leg": "strata", "rc": 0, "pp": 900.0, "tg": 13.0,
              "tag": "", "stamp": STAMP}
    good = {"family": fam, "window": win, "leg": "llama", "rc": 0, "pp": 700.0, "tg": 12.0,
            "tag": "", "stamp": STAMP}
    bad = dict(good, pp=300.0)
    cold = dict(good, pp=100.0)
    tunes = dict(good, pp=700.0, tag="tune")
    failed = {"family": fam, "window": win, "leg": "llama", "rc": 1, "error": "vram gate",
              "stamp": STAMP}
    checks = {}
    rows = [strata, good]
    checks["closed"] = classify(rows, fam, win, "llama", 1)[0] == "closed"
    checks["cliff_thrash"] = classify([strata, bad], fam, win, "llama", 1)[0] == "cliff"
    checks["cliff_two_bad"] = classify([strata, bad, cold], fam, win, "llama", 1)[0] == "cliff"
    checks["cliff_tag_only"] = classify([strata, tunes], fam, win, "llama", 1)[0] == "cliff"
    checks["empty_not_cliff"] = classify([strata], fam, win, "llama", 1)[0] == "empty"
    checks["failed_record_is_hole"] = (classify([strata, failed], fam, win, "llama", 1)[0] == "topup"
                                       and "отказы" in classify([strata, failed], fam, win, "llama", 1)[2])
    checks["topup_when_reps_two"] = classify([strata, good], fam, win, "llama", 2)[0] == "topup"
    checks["cliff_note_has_ratio"] = "0.33" in classify([strata, bad], fam, win, "llama", 1)[2]
    # Саботаж 1: если `cell_measures` всегда 0, здоровая клетка станет cliff - контроль обязан
    # покраснеть (иначе матрица не различает «нет меры» и «мера есть»).
    real = g.cell_measures
    try:
        g.cell_measures = lambda *a, **k: 0
        checks["sabotage_zero_visible"] = classify(rows, fam, win, "llama", 1)[0] != "closed"
        g.cell_measures = lambda *a, **k: 99
        checks["sabotage_big_visible"] = classify([strata, bad], fam, win, "llama", 1)[0] != "cliff"
    finally:
        g.cell_measures = real
    bad_count = [k for k, v in checks.items() if v is not True]
    print("классификация пробела: " + ("ok" if not bad_count else f"находки {bad_count}")
          + f" | контролей {len(checks)}")
    return 0 if not bad_count else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--reps", type=int, default=1, metavar="N",
                    help="сколько чистых мерок считает клетку закрытой (1 - как дефолт носителя)")
    ap.add_argument("--selftest", action="store_true", help="контроль классификации на синтетике")
    ap.add_argument("--artifact", action="append", default=None, metavar="ПУТЬ",
                    help="журнал съёмки, можно несколько раз; без него берётся журнал ДНЯ. "
                         "Замер 17.11 02:16: голый вызов дал 3 записи и 49 ложных дыр, потому "
                         "что 131 клетка лежала во вчерашнем файле. Для остатка вечера нужны "
                         "оба дня, а счётчик записей на файл - как раз тот разделитель.")
    a = ap.parse_args()
    if a.selftest:
        return selftest()

    paths = [pathlib.Path(p) for p in a.artifact] if a.artifact else [g.artifact_path()]
    rows: list[dict] = []
    for path in paths:
        if not path.is_file():
            print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет артефакта {path}")
            return 2
        part = g.read_records(path)
        print(f"  {path.name}: {len(part)} записей")
        rows += part
    print(f"\nартефактов: {len(paths)}; записей вместе: {len(rows)}")
    cliff, holes = matrix(rows, a.reps)
    total = len(g.FAMILIES) * len(g.WINDOWS) * 2
    print(f"\nклеток рамки: {total}, закрыто при заказе {a.reps}: {total - len(holes) - len(cliff)}")
    print(f"cliff (запись есть, чистой меры правило не даёт): {len(cliff)}")
    for line in cliff:
        print(f"  {line}")
    print(f"дыр (пусто или недобор): {len(holes)}")
    for line in holes:
        print(f"  {line}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
