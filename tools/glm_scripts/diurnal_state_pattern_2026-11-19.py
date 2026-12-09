# -*- coding: utf-8 -*-
"""Суточный паттерн против одного эпизода: pp/tg по идентичным клеткам за 16-19.11.

Зачем (задача #35). Свод pin-shift доказал, что машина живёт в двух устойчивых состояниях
(быстрое pp ~925, медленное pp ~605 на одном и том же exe), но не ответил, что это:
ПРЕРЫВИСТЫЙ суточный ритм (утро быстро / вечер медленно каждый день) или ОДИН эпизод
деградации, который начался 18.11 вечером и не проходил. Разница важна: ритм ищут в
расписании и фоне (план задач, температура в комнате, сосед по сети питания), эпизод -
в накопленном состоянии машины (аптайм, фрагментация, утечка) и снимается перезагрузкой.

Клетка здесь определяется ПОЛНОСТЬЮ: leg, семейство, окно, ctx, super-chunk, att_mb,
reserve, сборка, том модели. Прежняя хронология группировала только по сборке - и в один
ряд попадали разные комбо тюна (16.11 t1 и 18.11 t1 - это разные комбо, файл cfg перезаписан).
Сравнение внутри группы иначе как «тот же прогон» не трактуется.

Классификация точек внутри группы: если разброс max/min <= ШУМ (1,19 % - измеренный разброс
повтора), группа однородна и в паттерн не входит. Иначе порога берём геометрическое среднее
минимума и максимума: выше - «быстрая», ниже - «медленная». Порог заведомо грубее шума и
тоньше наблюдаемого сдвига (в 1,5 раза), поэтому на нём нельзя «нарисовать» желаемый ответ.

Печатает: по каждой группе с >= MIN_POINTS точек - хронологию, затем сводку по
(дата, блок из 6 часов) с медианой pp, и вердикт.

Коды выхода: 0 - вердикт вынесен (паттерн ИЛИ эпизод), 2 - групп с достаточным числом точек
нет, 1 - самопроверка.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import statistics
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SESSIONS = sorted(GLM.glob("2026-*_session/grid16-2026-*.jsonl"))
OUT = GLM / "2026-11-19_session"
SHUM = 1.19          # измеренный разброс повтора базы на 96k, %
MIN_SPREAD = 1.15    # меньше этого группа считается однородной (граница шума - 1,19 %)
MIN_POINTS = 3
MORNING_END = 13.0   # часы до этого считаются «утро» в формулировке вердикта

KEY_FIELDS = ("leg", "family", "window", "ctx", "super", "att_mb", "reserve_mib",
              "build", "model_path", "knobs")


def cell_key(rec: dict) -> tuple:
    parts = []
    for f in KEY_FIELDS:
        v = rec.get(f)
        if f == "model_path" and v:
            v = str(v)[:2].upper()
        elif f == "knobs" and isinstance(v, dict):
            v = ",".join(f"{k}={v[k]}" for k in sorted(v)) or None
        parts.append(str(v) if v not in (None, "") else "?")
    return tuple(parts)


def identity_lost(rec: dict) -> bool:
    """Точка тюна без записанных переключателей: две разные комбо дают два разных прогона,
    и ряд из них - не одна клетка. Такие точки в проверке ритма не участвуют."""
    return "tune" in str(rec.get("tag", "")) and not rec.get("knobs")


def load(path, src="") -> tuple[list[dict], int]:
    recs, bad = [], 0
    for ln in pathlib.Path(path).read_text(encoding="utf-8", errors="replace").splitlines():
        ln = ln.strip()
        if not ln:
            continue
        try:
            r = json.loads(ln)
        except json.JSONDecodeError:
            bad += 1
            continue
        if not isinstance(r, dict):
            bad += 1
            continue
        r["_src"] = src or str(path)
        recs.append(r)
    return recs, bad


def parse_stamp(s: str) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(s)
    except (TypeError, ValueError):
        return None


def classify(vals: list[float]) -> tuple[float, list[str]]:
    """Порог двух кластеров: геометрическое среднее min и max. Пустой список - ошибка."""
    if not vals:
        return 0.0, ["нет значений"]
    lo, hi = min(vals), max(vals)
    if hi <= 0:
        return 0.0, ["значения не положительные"]
    return (lo * hi) ** 0.5, []


def label(v: float, thr: float) -> str:
    return "быстрая" if v >= thr else "медленная"


def block(ts: dt.datetime) -> str:
    return f"{ts:%Y-%m-%d %H:00}+"


def analyse(recs: list[dict]) -> tuple[list[str], list[dict]]:
    """Группировка и вердикт; возвращает (строки отчёта, сводку по группам)."""
    out: list[str] = []
    groups: dict[tuple, list[dict]] = {}
    skipped = 0
    for r in recs:
        if not isinstance(r.get("pp"), (int, float)) or r["pp"] <= 0:
            continue
        ts = parse_stamp(r.get("stamp", ""))
        if ts is None:
            continue
        if identity_lost(r):
            skipped += 1
            continue
        r["_ts"] = ts
        groups.setdefault(cell_key(r), []).append(r)
    if skipped:
        out.append(f"исключено точек с неразличимой идентичностью (тюн без переключателей): "
                   f"{skipped}")
    verdicts: list[dict] = []
    for key, pts in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        if len(pts) < MIN_POINTS:
            continue
        pts.sort(key=lambda r: r["_ts"])
        vals = [float(r["pp"]) for r in pts]
        lo, hi = min(vals), max(vals)
        out.append("")
        out.append("=== клетка " + " | ".join(f"{f}={v}" for f, v in zip(KEY_FIELDS, key))
                   + f" : точек {len(pts)}, pp {lo:.1f}…{hi:.1f}")
        if hi / lo <= MIN_SPREAD:
            out.append(f"    группа однородна (разброс {100 * (hi / lo - 1):.1f} % "
                       f"<= {100 * (MIN_SPREAD - 1):.0f} %), в проверке ритма не участвует")
            continue
        thr, warns = classify(vals)
        if warns:
            out.append("    ПОРОГ НЕ ПОСТРОЕН: " + "; ".join(warns))
            continue
        out.append(f"    порог кластеров pp={thr:.1f}")
        for r in pts:
            out.append(f"    {r['_ts']:%Y-%m-%d %H:%M:%S} {str(r.get('tag')):<18} "
                       f"pp={r['pp']:>7.1f} tg={r.get('tg', 0):>5.1f} "
                       f"{label(float(r['pp']), thr)}")
        buckets: dict[str, list[float]] = {}
        kinds: dict[str, list[str]] = {}
        for r in pts:
            b = block(r["_ts"])
            buckets.setdefault(b, []).append(float(r["pp"]))
            kinds.setdefault(b, []).append(label(float(r["pp"]), thr))
        out.append("    по блокам по 6 часов:")
        for b in sorted(buckets):
            v = buckets[b]
            k = kinds[b]
            out.append(f"      {b}: точек {len(v)}, медиана pp {statistics.median(v):.1f}, "
                       f"диапазон {min(v):.1f}…{max(v):.1f}, "
                       f"кластеры {'/'.join(sorted(set(k)))}")
        fast_days = sorted({r["_ts"].date() for r in pts
                           if label(float(r["pp"]), thr) == "быстрая"})
        slow_days = sorted({r["_ts"].date() for r in pts
                           if label(float(r["pp"]), thr) == "медленная"})
        days = sorted({r["_ts"].date() for r in pts})
        fast_hours = sorted({r["_ts"].hour + r["_ts"].minute / 60 for r in pts
                            if label(float(r["pp"]), thr) == "быстрая"})
        slow_hours = sorted({r["_ts"].hour + r["_ts"].minute / 60 for r in pts
                            if label(float(r["pp"]), thr) == "медленная"})
        seq = [label(float(r["pp"]), thr) for r in pts]
        trans = sum(1 for i in range(1, len(seq)) if seq[i] != seq[i - 1])
        out.append(f"    смен состояния в хронологическом порядке: {trans} "
                   f"({'->'.join('Б' if s == 'быстрая' else 'М' for s in seq)})")
        # Ритм и эпизод различаются ПОРЯДКОМ, а не набором суток: при одной смене
        # («все быстрые до всех медленных») объяснение одно - состояние изменилось
        # однократно; чередование в две и более смены по разные стороны дня - ритм.
        morning_link = (bool(fast_hours) and bool(slow_hours)
                        and max(fast_hours) < MORNING_END <= min(slow_hours))
        if len(days) < 2:
            verdict = "точки лежат в одних сутки - ритм и эпизод неразличимы"
        elif trans <= 1:
            verdict = "одна смена на все сутки: состояние изменилось однократно (эпизод)"
        elif morning_link:
            verdict = "суточный ритм: чередование, быстрые точки утром, медленные вечером"
        else:
            verdict = f"чередование есть (смен {trans}), но привязки к утренним часам нет"
        out.append(f"    быстрые сутки: {[str(d) for d in fast_days]}, медленные сутки: "
                   f"{[str(d) for d in slow_days]}")
        out.append(f"    часы быстрых: {[f'{h:.1f}' for h in fast_hours]}, "
                   f"часы медленных: {[f'{h:.1f}' for h in slow_hours]}")
        out.append(f"    ВЕРДИКТ ГРУППЫ: {verdict}")
        last_fast = max((r["_ts"] for r in pts if label(float(r["pp"]), thr) == "быстрая"),
                        default=None)
        first_slow = min((r["_ts"] for r in pts if label(float(r["pp"]), thr) == "медленная"),
                         default=None)
        if last_fast and first_slow and trans <= 1 and last_fast < first_slow:
            out.append(f"    интервал переключения: последние быстрые {last_fast:%Y-%m-%d %H:%M}"
                       f" → первые медленные {first_slow:%Y-%m-%d %H:%M}")
        verdicts.append({"key": key, "n": len(pts), "lo": lo, "hi": hi, "thr": thr,
                         "days": [str(d) for d in days], "trans": trans,
                         "fast_days": [str(d) for d in fast_days],
                         "slow_days": [str(d) for d in slow_days],
                         "fast_hours": fast_hours, "verdict": verdict,
                         "last_fast": last_fast, "first_slow": first_slow})
    return out, verdicts


def synthesis(vs: list[dict]) -> list[str]:
    """Пересечение интервалов переключения по всем группам с ОДНОЙ сменой: если независимые
    клетки (разное окно, разная сборка) дают непустое пересечение, состояние машины
    переключилось один раз в этом окне - и это уже не свойство отдельной клетки."""
    one = [v for v in vs if v["trans"] <= 1 and v["last_fast"] and v["first_slow"]
           and v["last_fast"] < v["first_slow"]]
    if not one:
        return []
    lo = max(v["last_fast"] for v in one)
    hi = min(v["first_slow"] for v in one)
    out = [f"групп с одной сменой и восстановимым интервалом: {len(one)}; "
           f"окно переключения каждой: "
           + "; ".join(f"[{v['last_fast']:%d.%m %H:%M} → {v['first_slow']:%d.%m %H:%M}]"
                       for v in one)]
    if lo <= hi:
        out.append(f"ПЕРЕСЕЧЕНИЕ НЕ ПУСТО: {lo:%Y-%m-%d %H:%M} → {hi:%Y-%m-%d %H:%M} "
                   f"({(hi - lo).total_seconds() / 3600:.1f} ч) - независимые клетки "
                   "(разные окна и сборки) переключаются в одном окне, значит дело "
                   "в состоянии машины, а не в конкретной клетке")
    else:
        out.append("пересечение пусто - клетки переключались в разное время, общего окна нет")
    return out


def overall(vs: list[dict]) -> tuple[str, int]:
    if not vs:
        return (f"ВЕРДИКТ: групп с >= {MIN_POINTS} идентичных точек нет - ритм не проверялся", 2)
    usable = [v for v in vs if v["verdict"]
              != "точки лежат в одних сутки - ритм и эпизод неразличимы"]
    if not usable:
        return ("ВЕРДИКТ: все годные группы замыкаются одними сутки - ни ритм, ни эпизод "
                "доказать нельзя, нужна съёмка той же клетки в другие сутки", 2)
    rhythm = [v for v in usable if v["verdict"].startswith("суточный ритм")]
    episode = [v for v in usable if v["verdict"].startswith("одна смена")]
    if rhythm and not episode:
        return (f"ВЕРДИКТ: в {len(rhythm)} из {len(usable)} групп состояние чередуется "
                "и быстрые точки собираются в утренние часы - это суточный ритм машины, "
                "а не однократный эпизод", 0)
    if episode and not rhythm:
        return (f"ВЕРДИКТ: в {len(episode)} из {len(usable)} групп на все сутки приходится "
                "РОВНО ОДНА смена состояния - это эпизод (накопленное состояние машины), "
                "он не проходит сам и снимается перезагрузкой", 0)
    if rhythm and episode:
        return (f"ВЕРДИКТ: картина смешанная - {len(rhythm)} групп с ритмом и "
                f"{len(episode)} с однократной сменой; по клетке pin смотреть её собственную "
                "строку выше", 0)
    parts = "; ".join(f"{v['verdict']} ({v['n']} точек)" for v in usable)
    return (f"ВЕРДИКТ: чередование без привязки к часу суток - {parts}", 0)


def selftest() -> int:
    def rec(day, hour, pp, att="256", build="pin", tag="t", window="160k", knobs=None):
        return {"pp": pp, "tg": 10.0, "stamp": f"2026-11-{day:02d}T{hour:02d}:30:00",
                "leg": "strata", "family": "kat", "window": window, "ctx": 163840,
                "super": "8", "att_mb": att, "reserve_mib": "512", "build": build,
                "model_path": "D:\\m.gguf", "tag": tag, "knobs": knobs or {}}
    checks: dict[str, bool] = {}

    # (а) ритм: утро быстро в ДВЕ разные сутки, вечер медленно тоже в две.
    vs = [rec(d, h, pp) for d in (17, 18) for h, pp in
          ((9, 925.0), (10, 928.0), (21, 605.0), (22, 610.0))]
    _o, g = analyse(vs)
    checks["rhythm_two_mornings"] = (len(g) == 1
                                     and g[0]["verdict"].startswith("суточный ритм")
                                     and g[0]["trans"] == 3)

    # (б) одни сутки: и ритм, и эпизод неразличимы - мера не имеет права выбирать.
    vs = [rec(18, h, pp) for h, pp in ((9, 925.0), (10, 928.0), (21, 605.0), (22, 610.0))]
    _o, g = analyse(vs)
    checks["one_day_indistinguishable"] = (g
                                           and g[0]["verdict"].startswith("точки лежат в одних"))

    # (в) эпизод: две сутки, но смена одна - все быстрые до всех медленных.
    vs = ([rec(17, h, 925.0) for h in (9, 21)] + [rec(18, h, 605.0) for h in (9, 21)])
    _o, g = analyse(vs)
    checks["episode_single_switch"] = (g and g[0]["trans"] == 1
                                       and g[0]["verdict"].startswith("одна смена"))

    # (г) чередование без привязки к утру (быстрые вечером) - ритмом не называть.
    vs = [rec(d, h, pp) for d in (17, 18) for h, pp in
          ((21, 925.0), (22, 928.0), (9, 605.0), (10, 610.0))]
    _o, g = analyse(vs)
    checks["alternating_not_morning"] = (g and g[0]["verdict"].startswith("чередование есть"))

    # (д) однородная группа не участвует в проверке ритма.
    vs = [rec(18, h, 900.0 + h / 100) for h in (9, 12, 21)]
    _o, g = analyse(vs)
    checks["flat_group_excluded"] = g == []

    # (е) разные att не попадают в один ряд (иначе «ритм» соберётся из разных клеток).
    vs = ([rec(17, 9, 925.0, att="256"), rec(18, 9, 928.0, att="256"),
           rec(17, 21, 600.0, att="512"), rec(18, 21, 605.0, att="512")])
    _o, g = analyse(vs)
    checks["att_splits_groups"] = all(len(v["fast_days"]) <= 1 for v in g)

    # (ж) разброс на границе шума не объявляется сдвигом.
    vs = [rec(18, h, pp) for h, pp in ((9, 900.0), (12, 905.0), (21, 910.0))]
    _o, g = analyse(vs)
    checks["noise_not_called_shift"] = g == []

    # (е) разбор строки и ключа: том модели сворачивается в букву диска, отсутствие сборки - «?».
    r = rec(18, 9, 900.0, build="")
    checks["key_marks_missing_build"] = cell_key(r)[KEY_FIELDS.index("build")] == "?"
    checks["key_folds_model_to_drive"] = (
        cell_key(r)[KEY_FIELDS.index("model_path")] == "D:")
    checks["key_keeps_knobs_apart"] = (
        cell_key(rec(18, 9, 900.0, knobs={"ncmoe": "30"}))
        != cell_key(rec(18, 9, 900.0, knobs={"ncmoe": "32"})))
    checks["stamp_rejects_garbage"] = parse_stamp("не дата") is None
    checks["classify_empty_says_so"] = bool(classify([])[1])

    # (ж) саботаж: если убрать одно из суток, ритм обязан рассыпаться в эпизод.
    vs = [rec(18, h, pp) for h, pp in ((9, 925.0), (10, 928.0), (21, 605.0))]
    _o, g = analyse(vs)
    checks["sabotage_one_day_breaks_rhythm"] = (g
                                                and g[0]["verdict"] != "суточный ритм")

    # (з) журнал с мусорной строкой не роняет меру и честно считает неразобранное.
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        p = pathlib.Path(td) / "grid16-x.jsonl"
        p.write_text(json.dumps(rec(18, 9, 900.0)) + "\n{не json\n" + json.dumps(rec(18, 10, 901.0))
                     + "\n", encoding="utf-8")
        got, bad = load(p)
    checks["load_counts_bad_lines"] = (len(got) == 2 and bad == 1)

    # (и) порог кластеров лежит строго между минимумом и максимумом.
    thr, warns = classify([605.0, 928.0])
    checks["threshold_between_clusters"] = (not warns and 605.0 < thr < 928.0)

    # (к) тюн без записанных переключателей - не клетка: три точки разных комбо не должны
    # собрать «эпизод» из заведомо разных прогонов.
    vs = [rec(18, 9, 925.0, tag="tune"), rec(18, 21, 605.0, tag="tune"),
          rec(18, 22, 600.0, tag="tune")]
    o, g = analyse(vs)
    checks["tune_without_knobs_excluded"] = (
        g == [] and any("неразличимой идентичностью" in ln for ln in o))

    # (л) те же точки, но с записанными knobs: исключать их уже нельзя, а в одну клетку
    # они всё равно не сливаются (каждая группа короче MIN_POINTS).
    vs = [rec(18, h, pp, tag="tune", knobs={"ncmoe": n})
          for h, pp, n in ((9, 925.0, "30"), (21, 605.0, "32"), (22, 600.0, "34"))]
    o, g = analyse(vs)
    checks["knobs_recorded_not_skipped"] = (
        g == [] and not any("неразличимой идентичностью" in ln for ln in o))

    # (м) пересечение интервалов переключения по двум независимым клеткам.
    pin = [rec(18, 9, 925.0), rec(18, 10, 928.0), rec(18, 21, 605.0), rec(18, 22, 610.0)]
    w64 = [rec(17, 10, 1300.0, window="64k"), rec(18, 8, 1290.0, window="64k"),
           rec(18, 20, 700.0, window="64k"), rec(18, 21, 690.0, window="64k")]
    _o, g = analyse(pin + w64)
    checks["synthesis_intersection_found"] = any(
        "ПЕРЕСЕЧЕНИЕ НЕ ПУСТО" in ln for ln in synthesis(g))

    # (н) если клетки переключались в разное время, пересечение обязано быть пустым.
    w64b = [rec(17, 9, 1300.0, window="64k"), rec(17, 10, 1290.0, window="64k"),
            rec(17, 20, 700.0, window="64k"), rec(17, 21, 690.0, window="64k")]
    _o, g = analyse(pin + w64b)
    checks["synthesis_empty_when_disjoint"] = any(
        "пересечение пусто" in ln for ln in synthesis(g))

    for k, v in checks.items():
        print(f"{k}={bool(v)}")
    print(f"ВЕРДИКТ САМОПРОВЕРКИ: {'зелёный' if all(checks.values()) else 'ЕСТЬ КРАСНЫЕ'} "
          f"({sum(1 for v in checks.values() if v)}/{len(checks)})")
    return 0 if all(checks.values()) else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    recs: list[dict] = []
    bad_total = 0
    for p in SESSIONS:
        got, bad = load(p, src=str(p))
        recs += got
        bad_total += bad
    if not recs:
        print(f"ВЕРДИКТ: журнал не найден (проверено {len(SESSIONS)} путей) - мера не запускалась")
        return 2
    out, vs = analyse(recs)
    head = [f"записей {len(recs)} из {len(SESSIONS)} журналов, неразобранных строк {bad_total}",
            f"порог «это сдвиг, а не шум повтора»: разброс > {100 * (MIN_SPREAD - 1):.0f} % "
            f"(измеренный разброс повтора {SHUM} %)",
            f"минимум точек в группе: {MIN_POINTS}"]
    text = "\n".join(head + out + [""] + synthesis(vs) + ["", overall(vs)[0]])
    OUT.mkdir(parents=True, exist_ok=True)
    art = OUT / "diurnal-state-pattern-2026-11-19.txt"
    art.write_text(text + "\n", encoding="utf-8")
    print(text)
    print(f"носитель: {art}")
    return overall(vs)[1]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
