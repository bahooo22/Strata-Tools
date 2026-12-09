# -*- coding: utf-8 -*-
"""Свод coder-выборки 18.11: тег head-coder (build-head-1811) против базы 16.11.

Вход: grid16-2026-11-18.jsonl (серия head-coder) и grid16-2026-11-16.jsonl
(база 16.11 на sync1622-build-strata, включая heretic-q4km - носилью соседки 5b52012a).
Выбирает только записи с числовым pp (мусорные отказы append-only JSONL пропускает),
группирует по family+window, печатает точки, средние и дельты head против базы.
Абсолютные междудневные дельты неинтерпретируемы (RAM-давление 18.11, свободно
0.3 GiB из 31.9 - см. вердикт); валиден только внутрисерийный выбор между семьями.
"""
import json
import re
import statistics
import sys

NEW = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-18_session\grid16-2026-11-18.jsonl"
OLD = r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-16_session\grid16-2026-11-16.jsonl"
TAG = "head-coder"
WIN_ORDER = ["64k", "80k", "96k", "128k", "160k"]


def load(path, tag=None):
    out = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                print(f"БИТЫЙ JSON пропущен в {path}: {line[:80]}")
                continue
            if tag is not None and rec.get("tag") != tag:
                continue
            if not isinstance(rec.get("pp"), (int, float)) or not isinstance(rec.get("tg"), (int, float)):
                continue
            out.append(rec)
    return out


def group(recs):
    g = {}
    for r in recs:
        key = (r.get("family"), r.get("window"))
        g.setdefault(key, []).append(r)
    return g


def main():
    new = load(NEW, TAG)
    all_old = load(OLD)
    # база обязана быть по той же НОГЕ: в 16.11 на (kat-iq4xs, 64k) лежат и strata 1351,5/19,9,
    # и llama 417,7/24,2 - их среднее давало ложные "884,6 / 22,1" и дельту -42,9 % по tg
    old = [r for r in all_old if r.get("leg") == "strata"]
    if not old:
        print("ОТКАЗ: в базе 16.11 нет ни одной strata-записи")
        return 1
    print(f"База 16.11: зелёных всего {len(all_old)}, из них нога strata {len(old)}, "
          f"отброшено чужих ног {len(all_old) - len(old)}")
    if not new:
        print(f"СВОД ПУСТ: в {NEW} нет зелёных записей с тегом {TAG}")
        return 1

    gnew, gold = group(new), group(old)
    families = sorted({k[0] for k in gnew})
    print(f"Записей head-coder зелёных: {len(new)} (отказы append-only без pp не учитаны)")
    print(f"База 16.11 зелёных записей: {len(old)}")
    print()
    print(f"{'семья':14} {'окно':6} {'head pp':>9} {'head tg':>8} {'база pp':>9} {'база tg':>8} {'d pp %':>8} {'d tg %':>8}  оси head / оси база")
    for fam in families:
        for win in WIN_ORDER:
            key = (fam, win)
            rn, ro = gnew.get(key), gold.get(key)
            if not rn:
                continue
            pp_n = statistics.mean(r["pp"] for r in rn)
            tg_n = statistics.mean(r["tg"] for r in rn)
            axes_n = f"sup{rn[0].get('super')}/att{rn[0].get('att_mb')}/res{rn[0].get('reserve_mib')} n={len(rn)}"
            if ro:
                pp_o = statistics.mean(r["pp"] for r in ro)
                tg_o = statistics.mean(r["tg"] for r in ro)
                axes_o = f"sup{ro[0].get('super')}/att{ro[0].get('att_mb')}/res{ro[0].get('reserve_mib')} n={len(ro)}"
                print(f"{fam:14} {win:6} {pp_n:9.1f} {tg_n:8.1f} {pp_o:9.1f} {tg_o:8.1f} "
                      f"{(pp_n/pp_o-1)*100:7.1f}% {(tg_n/tg_o-1)*100:7.1f}%  {axes_n} / {axes_o}")
            else:
                print(f"{fam:14} {win:6} {pp_n:9.1f} {tg_n:8.1f} {'-':>9} {'-':>8} {'-':>8} {'-':>8}  {axes_n} / базы нет")
    print()
    print("Средние по семье (по всем окнам, оси внутри семьи различаются - см. выше):")
    for fam in families:
        rn = [r for k, rs in gnew.items() if k[0] == fam for r in rs]
        pp_n = statistics.mean(r["pp"] for r in rn)
        tg_n = statistics.mean(r["tg"] for r in rn)
        ro = [r for k, rs in gold.items() if k[0] == fam for r in rs]
        if ro:
            pp_o = statistics.mean(r["pp"] for r in ro)
            tg_o = statistics.mean(r["tg"] for r in ro)
            print(f"  {fam:14} head pp {pp_n:7.1f} tg {tg_n:5.1f} | база pp {pp_o:7.1f} tg {tg_o:5.1f} "
                  f"| d pp {(pp_n/pp_o-1)*100:+6.1f}% d tg {(tg_n/tg_o-1)*100:+6.1f}% (n={len(rn)}/{len(ro)})")
        else:
            print(f"  {fam:14} head pp {pp_n:7.1f} tg {tg_n:5.1f} | базы нет (n={len(rn)})")
    print()
    print("heretic-q4km (база 16.11, журнал соседки 5b52012a) по осям, совпадающим со штатными")
    print("осями q5km-семей head-серии (att256, sup4; reserve: 768 для 64k-96k, 1024 для 128k/160k):")
    q4 = {}
    for (fam, win), rs in gold.items():
        if fam != "heretic-q4km":
            continue
        res = "1024" if win in ("128k", "160k") else "768"
        pick = [r for r in rs if str(r.get("att_mb")) == "256" and str(r.get("super")) == "4"
                and str(r.get("reserve_mib")) == res]
        if pick:
            q4[win] = (statistics.mean(r["pp"] for r in pick),
                       statistics.mean(r["tg"] for r in pick), len(pick), res)
    for win in WIN_ORDER:
        if win in q4:
            pp_o, tg_o, n, res = q4[win]
            print(f"  {win:6} pp {pp_o:7.1f} tg {tg_o:5.1f} (n={n}, оси att256/sup4/res{res})")
        else:
            print(f"  {win:6} точек с этими осями нет")
    print()
    print("Помета: междудневные дельты по-прежнему неинтерпретируемы, но НЕ из-за RAM. 18.11 в 20:20")
    print("замер стенда дал CPU 0 % и 27,61 ГиБ свободных из 31,87, компиляторов нет; при этом тот же")
    print("exe (mtime 16.11 15:46, sha без изменений, носитель 397 файлов 0 правок) даёт на 64k 13,5 tg")
    print("против 19,1 на 17.11. Валиден только внутрисерийный выбор между семьями.")
    print("База 16.11 взята СТРОГО по ноге strata (чужие ноги отброшены, см. счётчик выше);")
    print("heretic-q4km в базе - прогоны соседки 5b52012a (покрытие grid16_gap закрыто).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
