"""Гейт покрытия: какие клетки очередь llama-добора правда заказывает, против меры пробела.

    python queue4_coverage_gate_2026-11-16.py            # сверка с артефактом дня
    python queue4_coverage_gate_2026-11-16.py --selftest # контроль на синтетике и саботаже

Зачем: очередь 4 перечисляет стадии словами `--run`, `--legs`, `--windows`, `--reps`, а решение
«клетка уже закрыта» принимает носитель по `--skip-covered`. В первой редакции очереди список
окон был шире одних дыр и уже других: четыре cliff-клетки (huihui 80k, heretic-q5km 128k и 160k,
kat-iq4xs 64k) в стадиях отсутствовали, и очередь честно доехала бы до финала с незакрытой
сеткой - молча, потому что каждая её стадия отдаёт rc=0.

Гейт читает стадии из текста очереди, раскрывает их в множество клеток и сверяет с
классификацией `grid16_gap`: заказ = дыры (`empty` / `topup` / `cliff`); закрытая клетка в
заказе без `--skip-covered` означает пересъём, прямо запрещённый планом.

Коды: 0 - покрытие совпало, 1 - находка, 2 - очередь или артефакт не читаются.
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).parent
QUEUE = HERE / "queue_llama_backfill_2026-11-16.ps1"
spec = importlib.util.spec_from_file_location("grid16", HERE / "grid16_run_2026-11-16.py")
g = importlib.util.module_from_spec(spec)
sys.modules["grid16"] = g
spec.loader.exec_module(g)
gspec = importlib.util.spec_from_file_location("gap", HERE / "grid16_gap_2026-11-16.py")
gap = importlib.util.module_from_spec(gspec)
sys.modules["gap"] = gap
gspec.loader.exec_module(gap)

HOLE_KINDS = ("empty", "topup", "cliff")
TAIL_RE = re.compile(r"-Tail\s*@\((.*?)\)\s*\n", re.DOTALL)
FOREACH_RE = re.compile(r'foreach\s*\(\$fam\s*in\s*@\(([^)]*)\)\)')


def stages(text: str) -> list[dict]:
    """Стадии носителя из текста очереди, включая те, что внутри `foreach ($fam in @(...))`.

    Без раскрытия `$fam` первая же стадия цикла осталась бы невидимой для сверки - то есть
    гейт показал бы «покрытие совпало» ровно там, где его нет.
    """
    out = []
    for m in re.finditer(r"Invoke-Stage", text):
        block = text[m.start():m.start() + 900]
        tail = TAIL_RE.search(block)
        if not tail or '"--run"' not in tail.group(1):
            continue
        args = tail.group(1)
        run = re.search(r'"--run",\s*(\$fam|"[^"]+")', args)
        families = []
        if run.group(1) == "$fam":
            prior = [fm for fm in FOREACH_RE.finditer(text) if fm.start() < m.start()]
            if not prior:
                continue
            families = [x.strip().strip('"') for x in prior[-1].group(1).split(",")]
        else:
            families = [run.group(1).strip('"')]
        legs = re.findall(r'"--legs",\s*"([^"]+)"', args)
        wins = re.findall(r'"--windows",\s*"([^"]+)"', args)
        reps = re.findall(r'"--reps",\s*"(\d+)"', args)
        out.append({"families": families,
                    "legs": legs[0].split(",") if legs else ["strata", "llama"],
                    "windows": wins[0].split(",") if wins else list(g.WINDOWS),
                    "reps": int(reps[0]) if reps else 1,
                    "skip_covered": "--skip-covered" in args})
    return out


def order_buckets(rows, st: list[dict]) -> dict:
    """Что стадии реально заказывают, разложенное по правилу носителя.

    Четыре корзины, потому что «клетка в тексте стадии» означает разное:

    `need`    - базовая дыра рамки (по одной мерке), снимать обязательно;
    `topup`   - по рамке закрыта, но чистых мерок меньше, чем просит стадия с `--reps`.
                Это легальный добор до нечётного числа (медиана по чистым), не пересъём;
    `skipped` - клетка уже закрыта, и стадия с `--skip-covered` сама её пропустит -
                расход нулевой, находки нет;
    `reshoot` - то же, но со стадии БЕЗ `--skip-covered`: носитель честно переснимет
                закрытую клетку и сожрёт часы GPU, прямо запрещённые планом.
    """
    baseline = measured_holes(rows)
    out = {k: set() for k in ("need", "topup", "skipped", "reshoot")}
    for s in st:
        for fam in s["families"]:
            for win in s["windows"]:
                for leg in s["legs"]:
                    cell = (fam, win, leg)
                    if cell in baseline:
                        out["need"].add(cell)
                        continue
                    kind = gap.classify(rows, fam, win, leg, s["reps"])[0]
                    if kind == "topup":
                        out["topup"].add(cell)
                    else:
                        out["skipped" if s["skip_covered"] else "reshoot"].add(cell)
    out["baseline"] = baseline
    return out


def measured_holes(rows) -> set:
    """Дыры рамки по классификации меры пробела при заказе по одной мерке."""
    return {(fam, win, leg)
            for leg in ("strata", "llama") for fam in g.FAMILIES for win in g.WINDOWS
            if gap.classify(rows, fam, win, leg, 1)[0] in HOLE_KINDS}


def gate(rows, st: list[dict]) -> int:
    b = order_buckets(rows, st)
    print(f"стадий носителя: {len(st)}, дыр по мерке (по одной мерке): {len(b['baseline'])}, "
          f"заказано: {len(b['need'])}, добор сверх рамки: {len(b['topup'])}, "
          f"пропущено закрытых: {len(b['skipped'])}")
    bad = 0
    for cell in sorted(b["baseline"] - b["need"]):
        print(f"  НЕ ПОКРЫТА стадиями: {cell[0]} {cell[1]} {cell[2]}")
        bad += 1
    for cell in sorted(b["need"] - b["baseline"]):
        print(f"  ЛИШНЯЯ в заказе (по мерке это не дыра): {cell[0]} {cell[1]} {cell[2]}")
        bad += 1
    for cell in sorted(b["reshoot"]):
        print(f"  ПЕРЕСЪЁМ закрытой клетки (стадия без --skip-covered): "
              f"{cell[0]} {cell[1]} {cell[2]}")
        bad += 1
    for cell in sorted(b["topup"]):
        print(f"  добор до нечётного числа мерок: {cell[0]} {cell[1]} {cell[2]}")
    return 1 if bad else 0


SAMPLE = '''foreach ($fam in @("kat-q5km", "huihui-q5km")) {
    $rc = Invoke-Stage -Name "x" -LogName "y" -Tail @(
        $carrier, "--run", $fam, "--legs", "llama", "--tag", "retry-llama",
        "--skip-covered", "--keep-going")
}
$rc = Invoke-Stage -Name "z" -LogName "w" -Tail @(
    $carrier, "--run", "kat-q5km", "--legs", "llama", "--windows", "64k", "--reps", "3")
'''


STAMP = "2026-11-16T09:00:00"


def grid_rows(missing=()) -> list[dict]:
    """Синтетика всей рамки: закрыта каждая клетка, кроме перечисленных `missing`.

    Дыра обязана быть одной из рамки, а не половины её: на двух записях из 50 клеток
    `measured_holes` даёт 48 дыр, и контроль «покрытие совпало» краснел бы на собственном
    пустом входе, а не на дефекте разбора.
    """
    rows = []
    for fam in g.FAMILIES:
        for win in g.WINDOWS:
            if (fam, win, "strata") not in missing:
                rows.append({"family": fam, "window": win, "leg": "strata", "rc": 0,
                             "pp": 900.0, "tg": 13.0, "tag": "", "stamp": STAMP})
            if (fam, win, "llama") not in missing:
                rows.append({"family": fam, "window": win, "leg": "llama", "rc": 0,
                             "pp": 700.0, "tg": 12.0, "tag": "", "stamp": STAMP})
    return rows


def selftest() -> int:
    """Гейт обязан ловить непокрытую дыру и пересъём, но не ловить легальный добор."""
    hole = ("kat-q5km", "80k", "llama")
    rows = grid_rows(missing=[hole])
    st = stages(SAMPLE)
    checks = {}
    checks["foreach_expanded"] = ([s["families"] for s in st][0]
                                  == ["kat-q5km", "huihui-q5km"])
    checks["reps_and_skip"] = (st[0]["skip_covered"] and st[1]["reps"] == 3
                               and not st[1]["skip_covered"])
    b = order_buckets(rows, st)
    checks["one_hole_one_order"] = (b["baseline"] == {hole} and b["need"] == {hole})
    # Добор (стадия с `--reps 3` по закрытой по рамке клетке) - не находка, но и не `need`.
    checks["topup_not_finding"] = (gate(rows, st) == 0
                                   and b["topup"] == {("kat-q5km", "64k", "llama")}
                                   and not b["reshoot"])
    # Саботаж 1: стадии заказывают другие окна - текущая дыра остаётся непокрытой.
    wrong = [dict(s, windows=["64k"]) for s in st]
    checks["sabotage_missing_hole"] = gate(rows, wrong) == 1
    # Саботаж 2: `--skip-covered` снят во всех стадиях - закрытая клетка уходит в пересъём.
    noskip = [dict(s, skip_covered=False) for s in st]
    checks["sabotage_reshoot"] = gate(rows, noskip) == 1
    # Саботаж 3: цикл без раскрытия `$fam` не должен притворяться покрытым.
    checks["sabotage_unexpanded_fam"] = gate(rows, [{"families": [], "legs": ["llama"],
                                                     "windows": [hole[1]], "reps": 1,
                                                     "skip_covered": True}]) == 1
    # Саботаж 4: та же стадия, но заказана одна мерка - добор превращается в пересъём
    # закрытой клетки. Без этого контроля гейт не различал бы «3 меры» и «1 мера» в тексте.
    one = [dict(s, reps=1) for s in st]
    checks["sabotage_reps_matters"] = gate(rows, one) == 1
    bad = [k for k, v in checks.items() if v is not True]
    print("гейт покрытия: " + ("ok" if not bad else f"находки {bad}")
          + f" | контролей {len(checks)}")
    return 0 if not bad else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--queue", default=str(QUEUE))
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    qpath = pathlib.Path(a.queue)
    if not qpath.is_file():
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет очереди {qpath}")
        return 2
    st = stages(qpath.read_text(encoding="utf-8-sig", errors="replace"))
    if not st:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: в {qpath.name} не разобрана ни одна стадия носителя")
        return 2
    path = g.artifact_path()
    if not path.is_file():
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет артефакта {path}")
        return 2
    return gate(g.read_records(path), st)


if __name__ == "__main__":
    sys.exit(main())
