#!/usr/bin/env python3
"""Читается ли мера рамки для относительного порога лесенки - на БОЕВОМ артефакте, без GPU.

    python -X utf8 ladder_baseline_check_2026-11-16.py            # пять семейств на 160k
    python -X utf8 ladder_baseline_check_2026-11-16.py --selftest # контроли разбора вердикта

Зачем: `run_ladder` берёт относительный порог годности из `frame_baseline` (медиана точек самой
рамки на базовом окне). Если медиана не читается - лесенка встаёт на первой же строке с
«относительный порог годности неоткуда взять», и очередь теряет часы GPU на пустом прогоне.
Причин у пустого ответа три, и мерка обязана их различать: нет записей вовсе, записи есть, но
их отсекает правило меток (`GRID_TAGS`), и записи есть, но их отсекает правило сборки
(`keep_current_build`). Офлайн-тест потока (`ladder_flow_test_2026-11-16.py`) этого не проверяет:
он подменяет каталог сессии песочницей, и боевой артефакт туда не попадает.
"""
from __future__ import annotations

import argparse
import importlib.util
import pathlib
import sys

CARRIER = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm"
                       r"\scripts\grid16_run_2026-11-16.py")
FAMILIES = ("heretic-q4km", "heretic-q5km", "huihui-q5km", "kat-iq4xs", "kat-q5km")


def carrier():
    spec = importlib.util.spec_from_file_location("grid16_carrier", CARRIER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"носитель не загружается: {CARRIER}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["grid16_carrier"] = mod
    spec.loader.exec_module(mod)
    return mod


def diagnose(g, fam: str, win: str, leg: str = "strata") -> dict:
    """Слои фильтрации между «запись есть в файле» и «медиана вернулась» - по каждому из них."""
    rows = g.read_records(g.artifact_path())
    same = [r for r in rows if str(r.get("family")) == fam and str(r.get("window")) == win
            and str(r.get("leg")) == leg]
    ok = [r for r in same if not r.get("rc")]
    clean = [r for r in ok if not g.is_dirty(r)]
    tagged = [r for r in clean if (r.get("tag") or "") in tuple(g.GRID_TAGS)]
    med = g.frame_baseline(fam, win, leg)
    return {"all": len(same), "rc0": len(ok), "clean": len(clean), "tagged": len(tagged),
            "median": med,
            "tags": sorted({(r.get("tag") or "") for r in ok}),
            "builds": sorted({str(r.get("build") or "без поля") for r in tagged}),
            "current_build": g.build_tag(leg)}


def verdict(d: dict) -> str:
    if d["median"]:
        return "читается"
    if not d["all"]:
        return "нет НИ ОДНОЙ записи этого семейства/окна"
    if not d["rc0"]:
        return f"записи есть ({d['all']}), но все с ненулевым rc"
    if not d["clean"]:
        return f"rc=0 есть ({d['rc0']}), но все точки попали в окно компиляции (грязные)"
    if not d["tagged"]:
        return (f"чистых rc=0 есть ({d['clean']}), но ни одна не в правиле меток GRID_TAGS"
                f" (метки: {d['tags']})")
    return (f"под правило меток подходит {d['tagged']}, но медиана пустая - отсеяно правилом"
            f" сборки (сборки записей: {d['builds']}, текущая: {d['current_build']})")


def run(a: argparse.Namespace) -> int:
    g = carrier()
    print(f"артефакт: {g.artifact_path()} (записей {len(g.read_records(g.artifact_path()))})")
    print(f"правило меток: {tuple(g.GRID_TAGS)}")
    missing = 0
    for fam in FAMILIES:
        d = diagnose(g, fam, a.window)
        floors = g.rung_floors(d["median"]["pp"], d["median"]["tg"], a.min_pp) if d["median"] else None
        basis = g.ladder_basis_from_artifact(fam, a.window, g.ladder_chars(a.window))
        line = (f"  {fam:<14} {a.window}: {verdict(d)}"
                + (f" | pp {d['median']['pp']} tg {d['median']['tg']}"
                   f" -> пороги pp>={floors[0]} tg>={floors[1]}" if d["median"] else ""))
        line += (f" | базовая ступень лесенки из артефакта: {basis['n']} точ."
                 if basis else " | базовая ступень лесенки из артефакта: нет")
        print(line, flush=True)
        missing += 0 if d["median"] else 1
    print(f"итог: семейств без читаемой базы {missing} из {len(FAMILIES)}")
    return 1 if missing else 0


def selftest() -> int:
    fails: list[str] = []
    cases = [
        ({"all": 0, "rc0": 0, "clean": 0, "tagged": 0, "median": None, "tags": [], "builds": [],
          "current_build": "b"}, "нет НИ ОДНОЙ записи"),
        ({"all": 3, "rc0": 0, "clean": 0, "tagged": 0, "median": None, "tags": ["rc=1"],
          "builds": [], "current_build": "b"}, "все с ненулевым rc"),
        ({"all": 3, "rc0": 3, "clean": 0, "tagged": 0, "median": None, "tags": [""],
          "builds": [], "current_build": "b"}, "окно компиляции"),
        ({"all": 2, "rc0": 2, "clean": 2, "tagged": 0, "median": None, "tags": ["tune"],
          "builds": [], "current_build": "b"}, "ни одна не в правиле меток"),
        ({"all": 2, "rc0": 2, "clean": 2, "tagged": 2, "median": None, "tags": [""],
          "builds": ["старая"], "current_build": "новая"}, "отсеяно правилом сборки"),
    ]
    for d, needle in cases:
        text = verdict(d)
        if needle not in text:
            fails.append(f"вердикт {d} не говорит про «{needle}»: {text}")
    good = {"all": 2, "rc0": 2, "clean": 2, "tagged": 2, "median": {"pp": 900.0, "tg": 14.0},
            "tags": [""], "builds": ["b"], "current_build": "b"}
    if verdict(good) != "читается":
        fails.append(f"читаемая база не названа читаемой: {verdict(good)}")
    print("разбор вердикта:", "ok" if not fails else "FAIL", f"| случаев {len(cases) + 1}")
    for f in fails:
        print("  -", f)
    return 0 if not fails else 1


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", default="160k", help="базовое окно лесенки")
    ap.add_argument("--min-pp", type=float, default=200.0, help="санитарный порог pp")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    raise SystemExit(selftest() if args.selftest else run(args))
