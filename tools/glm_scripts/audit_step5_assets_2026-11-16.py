#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Инвентарь шага 5 (правильность ответа и точность кода) без GPU, 16.11.

План ocean-cave-trout требует для шага 5 НОВЫЙ носитель pass/fail-меры; он лежит как
`code_exec_2026-11-16.py` (план подписывает его `code_exec_grid_2026-11-16.py`), рядом узкая
мера `code_probe.py` на 15 клетках трёх coder-моделей. Очередь `queue_step5_code_2026-11-16.ps1`
может ссылаться на отсутствующий файл: отказ возник бы в боевом окне, когда стенд освободится.
Поэтому сначала сухой список: что есть, чего нет, на что ссылаются очереди, и чем заполнена рамка.

Запуск:  python -X utf8 glm/scripts/audit_step5_assets_2026-11-16.py [--selftest]
Коды:    0 - инвентарь снят (находки печатаются отдельной секцией), 1 - инвентарь не состоялся.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import re
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SCRIPTS = GLM / "scripts"
SESS = GLM / "2026-11-16_session"
STAND = pathlib.Path(r"C:\Projects\Strata-3060Ti")
GRID_JSONL = SESS / "grid16-2026-11-16.jsonl"
GRID_CARRIER = "grid16_run_2026-11-16.py"
CODER_FAMS = ["huihui-q5km", "kat-q5km", "kat-iq4xs"]
ALL_FAMS = ["heretic-q4km", "heretic-q5km", "huihui-q5km", "kat-q5km", "kat-iq4xs"]
WINS = ["64k", "80k", "96k", "128k", "160k"]

# Файлы, без которых шаг 5 физически не запускается. Имена сверены с очередью 3: она вызывает
# code_exec_2026-11-16.py, а носитель в плане подписан как code_exec_grid - ждать надо файл,
# который реально стоит в вызове, иначе инвентарь нарисовал бы отсутствующий носитель.
REQUIRED = [
    SCRIPTS / "code_exec_2026-11-16.py",
    SCRIPTS / "code_probe.py",
    SCRIPTS / "needle_run.py",
    SCRIPTS / "needle_160k_256k.py",
    SCRIPTS / "queue_step5_code_2026-11-16.ps1",
]


def selftest() -> int:
    checks = {}
    # Разбор ссылки на путь обязан находить имя файла с дефисами: прежний греп по `\w+` резал
    # имя на части и молча выдавал «ссылка не найдена» на существующем носителе.
    line = 'python -X utf8 "E:\\x\\code_exec_grid_2026-11-16.py" --run kat'
    got = re.findall(r"([A-Za-z0-9_][A-Za-z0-9_.-]*\.py)", line)
    checks["ref_regex_keeps_dashes"] = got == ["code_exec_grid_2026-11-16.py"]
    checks["ref_regex_ignores_python"] = "utf8" not in got
    cells = fill_from_rows([{"family": "kat-iq4xs", "leg": "strata", "window": "96k", "rc": 0, "pp": 900},
                            {"family": "kat-iq4xs", "leg": "strata", "window": "96k", "rc": 0, "pp": 910},
                            {"family": "kat-iq4xs", "leg": "llama", "window": "96k", "rc": 1, "pp": None}])
    checks["fill_counts_cells_not_rows"] = cells[("kat-iq4xs", "strata", "96k")] == 2
    checks["fill_excludes_rc1"] = ("kat-iq4xs", "llama", "96k") not in cells
    # Точка подбора/лесенки НЕ закрывает клетку рамки: иначе инвентарь обещал бы покрытую
    # клетку там, где `--report` носителя её не видит (замер 16.11: 4 точки heretic-q4km 160k
    # из грязного окна были именно tune/ladder).
    mix = [{"family": "a", "leg": "strata", "window": "160k", "rc": 0, "pp": 900, "tag": "tune"},
           {"family": "b", "leg": "strata", "window": "160k", "rc": 0, "pp": 900, "tag": ""}]
    checks["fill_frame_needs_grid_tag"] = fill_from_rows(mix, ("", "repeat")) == {
        ("b", "strata", "160k"): 1}
    checks["fill_without_tags_keeps_all"] = len(fill_from_rows(mix)) == 2
    checks["carrier_rule_is_single_source"] = GRID_CARRIER == "grid16_run_2026-11-16.py"
    fails = [k for k, v in checks.items() if not v]
    if fails:
        print("selftest FAIL: " + ", ".join(fails))
        return 1
    print("selftest: ok |", " ".join(f"{k}={v}" for k, v in checks.items()))
    return 0


def fill_from_rows(rows: list[dict],
                   grid_tags: tuple[str, ...] | None = None) -> dict[tuple[str, str, str], int]:
    out: dict[tuple[str, str, str], int] = {}
    for r in rows:
        if r.get("rc"):
            continue
        if not r.get("pp"):
            continue
        # Клеткой рамки считается только точка самой рамки: tune/ladder дают pp на других осях
        # и другой плотности промпта, а инвентарь отвечает на «чем закрыта рамка».
        if grid_tags is not None and (r.get("tag") or "") not in tuple(grid_tags):
            continue
        key = (str(r.get("family")), str(r.get("leg")), str(r.get("window")))
        out[key] = out.get(key, 0) + 1
    return out


def carrier():
    """Носитель сетки: правило «что такое запись с меркой» берём у него, а не заводим своё.

    Свой разбор JSONL уже разошёлся бы с `--report` ровно там, где решение дорогое: носитель
    исключает точки из окна компиляции и точки чужой сборки (замер 16.11: строк в файле 88,
    записей у носителя 84 - четыре точки heretic-q4km 160k из грязного окна).
    """
    spec = importlib.util.spec_from_file_location("grid16_for_audit", SCRIPTS / GRID_CARRIER)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def read_rows(path: pathlib.Path, g16) -> tuple[list[dict], int]:
    """(записи по правилу носителя, сколько непустых строк в файле)."""
    raw_total = sum(1 for line in path.read_text(encoding="utf-8", errors="replace").splitlines()
                    if line.strip())
    return list(g16.read_records(path)), raw_total


def queue_refs() -> list[tuple[str, str, bool]]:
    """(очередь, путь из ссылки, существует ли) по всем очередям 16.11, упоминающим шаг 5."""
    out = []
    for p in sorted(SCRIPTS.glob("queue*2026-11-16*")):
        text = p.read_text(encoding="utf-8", errors="replace")
        if "code" not in text.lower() and "needle" not in text.lower():
            continue
        for ref in sorted(set(re.findall(r"([A-Za-z0-9_][A-Za-z0-9_.-]*\.py)", text))):
            if ref in {"utf8"}:
                continue
            cand = list(SCRIPTS.glob(ref)) + list(STAND.glob(f"**/{ref}"))
            out.append((p.name, ref, bool(cand)))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()

    print("=== 1. обязательные файлы шага 5 ===")
    missing = []
    for p in REQUIRED:
        ok = p.is_file()
        print(f"  {'есть' if ok else 'НЕТ'}  {p}")
        if not ok:
            missing.append(str(p))

    print("\n=== 2. чем реально заполнена рамка (grid16-2026-11-16.jsonl) ===")
    if not GRID_JSONL.is_file():
        print(f"  артефакт не читается: {GRID_JSONL} - инвентарь не состоялся")
        return 1
    try:
        g16 = carrier()
        rows, raw_total = read_rows(GRID_JSONL, g16)
    except Exception as exc:
        print(f"  правило носителя не поднят ({exc!r}) - инвентарь не состоялся, "
              f"свою фильтрацию точек рамки не заводим")
        return 1
    fill = fill_from_rows(rows, g16.GRID_TAGS)
    all_rows = fill_from_rows(rows)
    extra = sorted(set(all_rows) - set(fill))
    print(f"  строк в файле: {raw_total}, записей по правилу носителя: {len(rows)} "
          f"(исключены грязные окна и чужая сборка), правило меток рамки: {tuple(g16.GRID_TAGS)}")
    print(f"  клеток рамки с мерой: {len(fill)} из {len(ALL_FAMS) * 2 * len(WINS)}"
          + (f" | ещё клеток с pp только из подбора/лесенки: {len(extra)} {extra}" if extra else ""))
    for fam in ALL_FAMS:
        for leg in ("strata", "llama"):
            have = [w for w in WINS if (fam, leg, w) in fill]
            print(f"  {fam:14} {leg:6} {len(have)}/5  окна: {','.join(have) or '-'}")

    print("\n=== 3. ссылки очередей 16.11 на файлы меры ===")
    refs = queue_refs()
    broken = [(q, r) for q, r, ok in refs if not ok]
    for q, r, ok in refs:
        mark = "есть" if ok else "НЕТ"
        print(f"  {mark}  {q} -> {r}")
    print(f"  ссылок: {len(refs)}, битых: {len(broken)}")
    for q, r in broken:
        print(f"  НАХОДКА: {q} ссылается на отсутствующий {r}")

    print("\n=== 4. живость движка/съёмки (префлайт той же меры, что у сравнения сборок) ===")
    # Занятость берём у engine_compare: своя фильтрация строк уже расходилась бы с ней в тот
    # момент, когда по обеим принимается решение поднимать GPU или нет.
    try:
        spec = importlib.util.spec_from_file_location(
            "engine_cmp_for_audit", SCRIPTS / "engine_compare_2026-11-16.py")
        cmp_mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = cmp_mod
        spec.loader.exec_module(cmp_mod)
        busy, live = cmp_mod.stand_busy()
    except Exception as exc:
        print(f"  префлайт не отработал: {exc!r} - живость не доказана")
        return 1
    print(f"  {'стенд занят' if busy else 'стенд свободен'} | строк {len(live)}")
    for ln in live:
        print(f"    {ln}")
    if busy:
        print(f"  компиляция жива: {cmp_mod.build_is_toolchain_busy(live)}")

    print("\n=== ВЕРДИКТ ===")
    print(f"  обязательных файлов отсутствует: {len(missing)}")
    for m in missing:
        print(f"    - {m}")
    print(f"  битых ссылок в очередях: {len(broken)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
