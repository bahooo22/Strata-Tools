"""Проводка `--skip-covered` в `run_series` без GPU: кто реально не снимается.

Функция `cell_is_covered` покрыта контролями носителя, но решение о съёме принимает цикл
`run_series`: опечатка в имени флага, `continue` не из того цикла или снимок артефакта,
взятый после записи собственной точки, стоили бы вечерних часов GPU - ровно тот класс
дефекта, из-за которого написан `ladder_flow_test_2026-11-16.py`.

Три случая съёмки и два мутанта: с флагом закрытая клетка пропущена, а незакрытая (единственная
точка с rc=1) снята; без флага снимаются обе (прежнее поведение не изменилось); при `--reps 2`
клетка с одной меркой добирает ОДИН повтор, а не переснимает оба. Мутанты «в клетке 0 мерок» и
«в клетке 99 мерок» обязан поймать тот же вход с обеих сторон.

    python -X utf8 series_skip_covered_test_2026-11-16.py     # rc=0 - проводка годна

Артефакт пишется в песочницу: боевой `grid16-2026-11-16.jsonl` append-only, и тестовая точка
в нём стала бы фантомной меркой в своде.
"""
from __future__ import annotations

import argparse
import contextlib
import importlib.util
import io
import json
import pathlib
import sys

CARRIER = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"
                       r"\grid16_run_2026-11-16.py")
SCRATCH = pathlib.Path(r"E:\tmp\series_skip_test")
FAM, LEG = "kat-q5km", "llama"
COVERED, FAILED = "96k", "80k"      # закрытая клетка и клетка, где была только осечка

CALLS: list[str] = []


def load():
    spec = importlib.util.spec_from_file_location("grid16_series", CARRIER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"носитель не поднят: {CARRIER}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def seed(g) -> None:
    """Песочница: у COVERED - чистая точка рамки, у FAILED - единственная запись с rc=1."""
    g.SESSION = SCRATCH
    SCRATCH.mkdir(parents=True, exist_ok=True)
    rows = [
        {"leg": LEG, "family": FAM, "window": COVERED, "rc": 0, "pp": 700.0, "tg": 12.0,
         "tag": "", "stamp": "2026-11-16T09:00:00"},
        {"leg": LEG, "family": FAM, "window": FAILED, "rc": 1, "error": "stub-осечка",
         "tag": "retry-llama", "stamp": "2026-11-16T09:10:00"},
    ]
    g.artifact_path().write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows),
                                 encoding="utf-8")
    CALLS.clear()


def run(g, windows: str, reps: int, skip: bool) -> tuple[int, str]:
    seed(g)
    g.preflight_point = lambda fam, win, leg: ""
    g.write_profile = lambda fam, win, *a, **k: pathlib.Path(r"E:\tmp\_stub.json")
    g.llama_point = lambda fam, win: ("30", "2048", "")

    def fake_llama(fam, win, fuse_s=0.0, ncmoe="", suffix=""):
        CALLS.append(win)
        return {"leg": LEG, "family": fam, "window": win, "rc": 0, "pp": 701.0, "tg": 12.1,
                "prefill_ms": 60000.0, "gen_ms": 60000.0}

    def fake_strata(fam, win, profile, fuse_s=0.0, chars=None):
        CALLS.append("strata:" + win)
        return {"leg": "strata", "family": fam, "window": win, "rc": 0, "pp": 800.0, "tg": 13.0,
                "prefill_ms": 60000.0, "gen_ms": 60000.0}

    g.run_llama = fake_llama
    g.run_strata = fake_strata
    ns = argparse.Namespace(families=FAM, legs=LEG, windows=windows, reps=reps,
                            max_minutes=0.0, tag="retry-llama", keep_going=True,
                            skip_covered=skip)
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = g.run_series(ns)
    return rc, buf.getvalue()


def selftest() -> int:
    fails: list[str] = []
    try:
        g = load()
    except Exception as exc:
        print(f"ПРОГОН НЕ СОСТОЯЛСЯ: {exc!r}", file=sys.stderr)
        return 2

    # 1: с флагом - закрытая клетка пропущена и названа, пустая снята.
    rc, out = run(g, f"{COVERED},{FAILED}", 1, True)
    if CALLS != [FAILED]:
        fails.append(f"с --skip-covered снято не то: {CALLS}")
    if f"[SKIP] {LEG} {FAM} {COVERED}" not in out:
        fails.append("пропуск не назван в выводе: " + out.replace("\n", " | ")[:200])
    if rc != 0:
        fails.append(f"rc серии с пропуском = {rc}, ждали 0")

    # 2: без флага - прежнее поведение, обе клетки.
    rc, out = run(g, f"{COVERED},{FAILED}", 1, False)
    if CALLS != [COVERED, FAILED]:
        fails.append(f"без флага снято не то: {CALLS}")
    if "[SKIP]" in out:
        fails.append("без флага появился [SKIP] - гейт включён по умолчанию")

    # 3: добор повторов. Клетка с одной меркой при --reps 2 НЕ закрыта и НЕ переснимается
    # целиком: снимается один недостающий повтор, иначе сводка получила бы три мерки вместо
    # двух и потратила лишнюю точку llama-ноги впустую.
    rc, out = run(g, COVERED, 2, True)
    if CALLS != [COVERED]:
        fails.append(f"при --reps 2 снято не то: {CALLS}")
    if "[TOPUP] llama kat-q5km 96k: в артефакте 1 чистых мерок из 2" not in out:
        fails.append("добор не назван в выводе: " + out.replace("\n", " | ")[:240])
    if '"rep": 2' not in out:
        fails.append("добранная точка не подписана rep=2 - нумерация повторов не продолжена")

    # 4 и 5: саботаж самого гейта в обе стороны. Мутант «в клетке всегда 0 мерок» обязан
    # превратить пропуск в пересъём закрытого, мутант «всегда 99» - остановить съёмку пустой
    # клетки. Если оба ведут себя как настоящий код, случай 1 ничего не проверял.
    saved = g.cell_measures
    g.cell_measures = lambda recs, fam, win, leg: 0
    rc, out = run(g, f"{COVERED},{FAILED}", 1, True)
    mutant_reshoots_covered = (CALLS == [COVERED, FAILED])
    g.cell_measures = lambda recs, fam, win, leg: 99
    rc, out = run(g, f"{COVERED},{FAILED}", 1, True)
    mutant_blocks_empty = (CALLS == [])
    g.cell_measures = saved
    if not mutant_reshoots_covered:
        fails.append(f"мутант «в клетке 0 мерок» не вызвал пересъём закрытого: {CALLS}")
    if not mutant_blocks_empty:
        fails.append(f"мутант «в клетке 99 мерок» не остановил съёмку пустой клетки: {CALLS}")

    print("проводка --skip-covered:", "ok" if not fails else "FAIL",
          f"| случаев 5, последний прогон снял {CALLS}")
    for f in fails:
        print("  -", f)
    return 0 if not fails else 1


if __name__ == "__main__":
    raise SystemExit(selftest())
