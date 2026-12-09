"""Почему базовая ступень лесенки на 160k дала tg 9,2 против 14,4 сетки: сравнение
всех heretic-q4km Страта-точек окна 160k по осям, длине промпта, заполнению и ноге.

Вопрос, на который отвечает: порог `tg >= 10` в шагe 4 сравнивает несравнимое (сетка меряет
при chars=430080, лесенка - при 475000, заполнение 0,953 против 0,86) или же tg просел из-за
среды (свободно 0,3 ГиБ RAM, рядом nvcc -j 4 сборки заказчика). Первый случай - правка
порога, второй - ожидание.

Запуск:  python -X utf8 glm/scripts/tg_gate_evidence_2026-11-16.py
Коды:    0 - таблица собрана, 2 - артефакт не читается (проверка не состоялась).
"""
from __future__ import annotations

import json
import pathlib
import statistics
import sys

ART = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session"
                   r"\grid16-2026-11-16.jsonl")
FAM = "heretic-q4km"


def rows_of(path: pathlib.Path) -> tuple[list[dict], int]:
    rows, bad = [], 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            bad += 1
            continue
        if isinstance(rec, dict):
            rows.append(rec)
    return rows, bad


def main() -> int:
    if not ART.is_file():
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: нет артефакта {ART}")
        return 2
    rows, bad = rows_of(ART)
    if not rows:
        print(f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: артефакт пуст ({ART})")
        return 2
    sel = [r for r in rows if str(r.get("family")) == FAM and str(r.get("leg")) == "strata"
           and str(r.get("window")) == "160k"]
    print(f"записей артефакта {len(rows)}, неразобранных строк {bad}, "
          f"{FAM} strata 160k: {len(sel)}")
    print()
    print("| stamp | tag | rep | rc | chars | fill | att | super | res | pp | tg | горячая с |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in sorted(sel, key=lambda x: str(x.get("stamp") or "")):
        p = r.get("point") or {}
        print("| {stamp} | {tag} | {rep} | {rc} | {chars} | {fill} | {att} | {super} | {res} | "
              "{pp} | {tg} | {hot} |".format(
                  stamp=r.get("stamp") or "-", tag=r.get("tag") or "-", rep=r.get("rep") or "-",
                  rc=r.get("rc") if r.get("rc") is not None else "нет",
                  chars=p.get("chars") or r.get("chars") or "-",
                  fill=r.get("fill") if r.get("fill") is not None else "-",
                  att=r.get("att_mb") or p.get("att_mb") or "-",
                  super=r.get("super") or "-", res=r.get("reserve_mib") or "-",
                  pp=r.get("pp") if r.get("pp") is not None else "нет меры",
                  tg=r.get("tg") if r.get("tg") is not None else "нет меры",
                  hot=round(r["seconds"], 1) if r.get("seconds") else "-"))

    def med(key: str, pred) -> tuple[str, int]:
        vals = [float(r[key]) for r in sel if pred(r) and r.get(key) is not None]
        return (f"{statistics.median(vals):.1f}" if vals else "нет меры"), len(vals)

    print()
    for label, pred in (
        ("сетка/повторы (без метки, repeat, retry-tokfix)",
         lambda r: (r.get("tag") or "") in ("", "repeat", "retry-tokfix")),
        ("подбор (tag=tune)", lambda r: (r.get("tag") or "") == "tune"),
        ("лесенка (tag=ladder)", lambda r: (r.get("tag") or "") == "ladder")):
        pp, n1 = med("pp", pred)
        tg, n2 = med("tg", pred)
        chars = sorted({str((r.get("point") or {}).get("chars") or r.get("chars") or "-")
                        for r in sel if (r.get("tag") or "") == label.split()[0] or True})
        print(f"{label}: медиана pp {pp} (x{n1}), tg {tg} (x{n2})")
    # Длины промпта по меткам - главный кандидат на объяснение просадки tg.
    print()
    for tag in ("", "repeat", "retry-tokfix", "tune", "ladder"):
        cs = sorted({str((r.get("point") or {}).get("chars") or r.get("chars") or "-")
                     for r in sel if (r.get("tag") or "") == tag})
        fs = sorted({str(r.get("fill")) for r in sel if (r.get("tag") or "") == tag
                     and r.get("fill") is not None})
        print(f"метка {tag or '(без метки)':<14} chars {cs or '-'} fill {fs or '-'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
