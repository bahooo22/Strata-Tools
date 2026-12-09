"""Гейт «кодовые меры сняты на отобранных осях»: профиль `-code.json` против `grid16-best-*.json`.

    python -X utf8 code_axes_gate_2026-11-16.py            # сверка по E:/tmp/grid16
    python -X utf8 code_axes_gate_2026-11-16.py --selftest  # контроль и три саботажа

Зачем: шаг 3 плана требует «меры качества - на отобранных лучшем наборе параметров». Носитель
кодовой меры (`code_exec_2026-11-16.py:pick_params`) берёт оси из `grid16-best-<fam>-strata.json`,
а если файла нет - молча подставляет табличные, и в `pick_params` источник живёт только в
dry-печати: в JSONL меры поля «оси из подбора» нет. Порядок очередей (8 ждёт 7 в метках) это
только уменьшает риск, но не доказывает его: подбор трёх семейств может завершиться без best-файла
(rc != 0), и очередь 8 снимет 15 клеток по таблице.

Коды: 0 - расхождений нет (в том числе кодовых профилей ещё нет), 1 - находки, 2 - каталог недоступен.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

PROF_DIR = pathlib.Path("E:/tmp/grid16")
CODER = ("huihui-q5km", "kat-q5km", "kat-iq4xs")
AXES = ("att", "super", "reserve")
FLAGS = {"att": "--att-mb", "reserve": "--vram-reserve-mib"}
ENV_KEYS = {"super": "STRATA_Q36_SUPER_CHUNK"}


def norm(value) -> str:
    return "" if value is None else str(value).strip()


def axes_of_profile(cfg: dict) -> dict:
    """Оси из готового профиля: att/reserve - флаги args, super - переменная окружения."""
    args = [str(a) for a in (cfg.get("args") or [])]
    env = cfg.get("env") or {}
    out = {}
    for axis, flag in FLAGS.items():
        i = args.index(flag) if flag in args else -1
        out[axis] = norm(args[i + 1]) if 0 <= i and i + 1 < len(args) else ""
    for axis, key in ENV_KEYS.items():
        out[axis] = norm(env.get(key, cfg.get(key, "")))
    return out


def compare(best: dict | None, prof: dict, fam: str, name: str) -> list[str]:
    """Находки по одному кодовому профилю: без подбора - красный, чужая ось - красный."""
    if best is None:
        return [f"{name}: {fam} - файла подбора нет, а кодовая мера уже снята (оси таблицы)"]
    got = axes_of_profile(prof)
    bad = [f"{name}: {fam} {axis}={got[axis]!r}, а подобранные {norm(best.get(axis))!r}"
           for axis in AXES if got[axis] != norm(best.get(axis))]
    return bad


def run(prof_dir: pathlib.Path) -> tuple[int, list[str], list[str]]:
    """(число сверенных профилей, находки, замечания)."""
    if not prof_dir.is_dir():
        return -1, [f"каталог профилей недоступен: {prof_dir}"], []
    problems: list[str] = []
    notes: list[str] = []
    checked = 0
    for fam in CODER:
        best_path = prof_dir / f"grid16-best-{fam}-strata.json"
        best = None
        if best_path.is_file():
            try:
                best = json.loads(best_path.read_text(encoding="utf-8-sig"))
            except Exception as exc:
                problems.append(f"grid16-best-{fam}-strata.json не читается: {type(exc).__name__}")
        elif any(prof_dir.glob(f"grid16-{fam}-*-code.json")):
            problems.append(f"{fam}: кодовые профили есть, а подбора нет")
        else:
            notes.append(f"{fam}: ни подбора, ни кодовой меры (съёмка ещё не начиналась)")
        for p in sorted(prof_dir.glob(f"grid16-{fam}-*-code.json")):
            checked += 1
            try:
                cfg = json.loads(p.read_text(encoding="utf-8-sig"))
            except Exception as exc:
                problems.append(f"{p.name} не читается: {type(exc).__name__}")
                continue
            problems += compare(best, cfg, fam, p.name)
    return checked, problems, notes


def selftest() -> int:
    checks: dict[str, bool] = {}
    best = {"att": "256", "super": "8", "reserve": "1024"}
    prof = {"args": ["--att-mb", "256", "--vram-reserve-mib", "1024"],
            "env": {"STRATA_Q36_SUPER_CHUNK": "8"}}
    checks["profile_axes_parsed"] = axes_of_profile(prof) == {"att": "256", "super": "8", "reserve": "1024"}
    checks["match_ok"] = compare(best, prof, "kat-iq4xs", "p.json") == []
    # Саботаж 1: чужой att.
    bad1 = dict(prof, args=["--att-mb", "128", "--vram-reserve-mib", "1024"])
    checks["sabotage_wrong_att"] = bool(compare(best, bad1, "kat-iq4xs", "p.json"))
    # Саботаж 2: super пропущен (env нет) - должен краснеть, а не считаться пустым совпадением.
    checks["sabotage_missing_super"] = bool(compare(best, {"args": prof["args"]}, "kat-iq4xs", "p.json"))
    # Саботаж 3: кодовая мера без подбора.
    checks["sabotage_no_best"] = bool(compare(None, prof, "kat-iq4xs", "p.json"))
    # reserve из подбора null - сверяется как пустая строка, а не как "None".
    checks["null_reserve_matches_empty"] = not compare(
        {"att": "256", "super": "8", "reserve": None},
        {"args": ["--att-mb", "256"], "env": {"STRATA_Q36_SUPER_CHUNK": "8"}}, "x", "p")
    failed = [k for k, v in checks.items() if v is not True]
    print("гейт осей кодовых мер: " + ("ok" if not failed else f"провалено {failed}")
          + f" | контролей {len(checks)}")
    return 0 if not failed else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--dir", default=str(PROF_DIR))
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    checked, problems, notes = run(pathlib.Path(a.dir))
    if checked < 0:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: " + problems[0])
        return 2
    print(f"кодовых профилей сверено: {checked} (coder: {', '.join(CODER)})")
    for line in notes:
        print("  note: " + line)
    for line in problems:
        print("  НАХОДКА: " + line)
    print(f"находок: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
