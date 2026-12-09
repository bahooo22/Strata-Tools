"""Мутационный контроль случая 8: что держит грязную базовую ступень из артефакта.

Случай 8 в `ladder_flow_test_2026-11-16.py` зелёный, но зелёный снимок ничего не доказывает, пока
не показан посадочный след: если отсев грязных записей убрать, лесенка обязана вернуть 879,8/9,2
как базу сравнения. Здесь тот же вход меряется ДВАЖДЫ - с настоящим `is_dirty` и с мутантом
(`is_dirty` тождественно `False`, что эквивалентно правке фильтра в `read_records` и
`ladder_basis_medians` сразу).

    python -X utf8 ladder_dirty_basis_mutation_2026-11-16.py    # rc=0 - мутация ловится

Коды: 0 - держатель найден (с фильтром базы нет, без фильтра - есть);
      1 - контроль пустой: база не вернулась и под мутантом (значит, случай 8 ничего не проверяет);
      2 - прогон не состоялся (носитель не поднят, артефакт песочницы не записан).
"""
from __future__ import annotations

import importlib.util
import json
import pathlib
import sys

CARRIER = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts"
                       r"\grid16_run_2026-11-16.py")
SCRATCH = pathlib.Path(r"E:\tmp\ladder_dirty_mutation")
DIRTY_STAMP = "2026-11-16T14:58:00"   # внутри базового окна компиляции 14:40-15:13 (константа носителя)
FAM, WIN, PP, TG = "kat-iq4xs", "160k", 879.8, 9.2


def load():
    spec = importlib.util.spec_from_file_location("grid16_mut", CARRIER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"носитель не поднят: {CARRIER}")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def seed(g) -> int:
    """Артефакт песочницы - одна базовая ступень лесенки, снятая в грязном окне."""
    g.SESSION = SCRATCH
    SCRATCH.mkdir(parents=True, exist_ok=True)
    chars = g.ladder_chars(WIN)
    row = {"leg": "strata", "family": FAM, "window": WIN, "rc": 0, "tag": "ladder",
           "chars": chars, "pp": PP, "tg": TG, "fill": 0.86,
           "prefill_ms": 60000.0, "gen_ms": 60000.0, "stamp": DIRTY_STAMP}
    g.artifact_path().write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    return chars


def query(g, chars) -> tuple:
    med = g.ladder_basis_from_artifact(FAM, WIN, chars)
    return (None if med is None else (med["pp"], med["tg"]))


def main() -> int:
    try:
        g = load()
        chars = seed(g)
    except Exception as exc:
        print(f"ПРОГОН НЕ СОСТОЯЛСЯ: {exc!r}", file=sys.stderr)
        return 2

    dirty_flag = g.is_dirty({"stamp": DIRTY_STAMP, "prefill_ms": 60000.0, "gen_ms": 60000.0})
    print(f"окна компиляции носителя: {g.windows_str()} | запись @{DIRTY_STAMP} "
          f"грязная: {dirty_flag}")
    if not dirty_flag:
        print("НАХОДКА: момент съёмки внутри окна не помечен грязным - контроль теряет смысл")
        return 2

    real = query(g, chars)
    saved = g.is_dirty
    try:
        g.is_dirty = lambda rec: False          # мутант: отсека по окну нет
        mutant = query(g, chars)
    finally:
        g.is_dirty = saved
        SCRATCH.joinpath("result.json").write_text(
            json.dumps({"real": real, "mutant": mutant, "chars": chars,
                        "windows": g.windows_str()}, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"  с настоящим фильтром   -> база: {real}")
    print(f"  с мутантом (фильтр снят) -> база: {mutant}")

    holds = real is None
    bites = mutant is not None and abs(mutant[0] - PP) < 0.01 and abs(mutant[1] - TG) < 0.01
    if holds and bites:
        print(f"МУТАЦИЯ ЛОВИТСЯ: случай 8 опирается на отсев {FAM} {WIN} @{DIRTY_STAMP}"
              f" ({PP} pp / {TG} tg), а не на пустоту входа")
        return 0
    if not holds:
        print(f"КОНТРОЛЬ ПУСТОЙ: грязная база вернулась даже с фильтром ({real}) - "
              f"случай 8 зелёный по другой причине")
        return 1
    print(f"КОНТРОЛЬ ПУСТОЙ: под мутантом база всё равно не вернулась ({mutant}) - "
          f"случай 8 проходит не из-за отсека окна")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
