# -*- coding: utf-8 -*-
"""Чем поля записи журнала различаются между быстрым и медленным состоянием одной клетки.

Зачем (продолжение #33). `journal_state_numbers_2026-11-18.py` сверяла между точками клетки
ТОЛЬКО четыре числа из строки движка и первое число MiB из `note`, и вынесла вердикт «условия
совпадают». Это утверждение про пять полей, а записей в журнале - с десяток: `fill`,
`point.prefill`, `point.usage`, `master_len`, `combo`, `rc`, `seconds`, `markers`, `knobs`.
Ни один из остальных свидетелей сдвига не смотрели. Здесь клетка делится на два кластера по pp
(тот же порог, что в мере ритма), и СРАВНИВАЮТСЯ ВСЕ поля - так список кандидатов перестаёт
зависеть от того, какое поле автор меры счёл «условием».

Поля нарочно разведены на три класса:
  - «результат» (pp/tg/мс/секунды/времена из строки движка) - следствия, кандидатом не становятся;
  - «маркер состояния» - поле одно значение в быстром кластере, другое в медленном: это кандидат;
  - «шум внутри состояния» - в одном кластере больше одного значения: поле не различает состояния,
    оно описывает разницу между прогонами (например, шаг лесёнки тюна).

Коды выхода: 0 - маркеров состояния нет ни в одной группе (сдвиг вообще ничем не отмечен в
журнале); 1 - хотя бы один маркер найден (в тексте - какие и с какими значениями);
      2 - годных групп нет (мало точек или разброс не двухкластерный) - проверка не состоялась.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import pathlib
import re
import sys

HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "dsp", HERE / "diurnal_state_pattern_2026-11-19.py")
if _spec is None or _spec.loader is None:
    raise SystemExit("мера ритма не загружается, а на ней держится деление на кластеры")
dsp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dsp)

MIN_POINTS = 4           # минимум точек в группе, чтобы делить её на два кластера
GEOM = 1.15              # порог двухкластерности (тот же, что в мере ритма)

# Следствия замера: они ОБЯЗАНЫ различаться, иначе мерка неживая. Сравнивать их - значит
# выдать причину за следствие.
RESULT_FIELDS = {"pp", "tg", "prefill_ms", "gen_ms", "seconds", "point.seconds"}
# Что вытаскивается из строки движка как Условие (числа, не времена):
ENGINE_NUM = re.compile(
    r"prompt\s+(?P<tokens>\d+)\s+tokens\s*=\s*(?P<reused>\d+)\s+reused\s*\+\s*"
    r"(?P<read>\d+)\s+read\s+in\s+\d+\s*ms.*?"
    r"(?P<gen_tokens>\d+)\s+generated\s+in\s+\d+\s*ms", re.I)
ENGINE_SESSION = re.compile(r"session\s+(?P<session>\d+)")
DRAFTS = re.compile(r"drafts accepted (?P<ok>\d+) of (?P<try>\d+)")


def flatten(rec: dict) -> dict:
    """Все поля записи в один словарь путь -> строка. Списки склеиваются через '|', словари
    разворачиваются, строка движка заменяется её числами (сама строка всегда различается -
    в ней мс)."""
    out: dict[str, str] = {}

    def put(path: str, val) -> None:
        if isinstance(val, dict):
            for k in sorted(val):
                put(f"{path}.{k}" if path else str(k), val[k])
        elif isinstance(val, (list, tuple)):
            out[path] = "|".join(str(x) for x in val)
        else:
            out[path] = "" if val is None else str(val)

    for k in sorted(rec):
        if k == "_src":
            continue
        put(k, rec[k])
    eng = str(rec.get("engine") or "")
    for rx in (ENGINE_NUM, ENGINE_SESSION, DRAFTS):
        m = rx.search(eng)
        if m:
            for g in rx.groupindex:
                out[f"engine.{g}"] = m.group(g)
    out.pop("engine", None)
    out.pop("point", None)
    return out


def cluster(recs: list[dict]) -> tuple[list[dict], list[dict], str] | None:
    """Деление группы на быстрый и медленный кластеры по pp. None - группа не двухкластерная."""
    vals = [float(r["pp"]) for r in recs]
    if len(recs) < MIN_POINTS:
        return None
    if max(vals) / min(vals) < GEOM:
        return None
    thr, _why = dsp.classify(vals)
    fast = [r for r in recs if float(r["pp"]) >= thr]
    slow = [r for r in recs if float(r["pp"]) < thr]
    if not fast or not slow:
        return None
    return fast, slow, (f"порог pp {thr:.1f}: быстрых {len(fast)}, медленных {len(slow)}")


def fmt_key(key: tuple) -> str:
    return " ".join(f"{f}={v}" for f, v in zip(dsp.KEY_FIELDS, key) if v != "?")


def diff(fast: list[dict], slow: list[dict]) -> tuple[list[str], list[str], list[str]]:
    """(маркеры состояния, шумы внутри состояния, поля-совпадения) по списку плоских записей."""
    fa = [flatten(r) for r in fast]
    sa = [flatten(r) for r in slow]
    keys = sorted(set().union(*[set(x) for x in fa + sa]))
    markers, noise, same = [], [], []
    for k in keys:
        fv = sorted({x.get(k, "<нет поля>") for x in fa})
        sv = sorted({x.get(k, "<нет поля>") for x in sa})
        if k in RESULT_FIELDS:
            continue
        if len(fv) == 1 and len(sv) == 1 and fv[0] != sv[0]:
            markers.append(f"{k}: быстро {fv[0]!r} -> медленно {sv[0]!r}")
        elif len(fv) > 1 or len(sv) > 1:
            noise.append(f"{k}: {len(fv)} знач. в быстром, {len(sv)} в медленном")
        else:
            same.append(k)
    return markers, noise, same


def run(recs_all: list[dict]) -> tuple[list[str], int]:
    lines: list[str] = []
    groups: dict[tuple, list[dict]] = {}
    for r in recs_all:
        if not isinstance(r.get("pp"), (int, float)) or not r.get("stamp"):
            continue
        if dsp.identity_lost(r):
            continue
        groups.setdefault(dsp.cell_key(r), []).append(r)
    usable = 0
    found_any = False
    for key, recs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        if len(recs) < MIN_POINTS:
            continue
        cl = cluster(recs)
        if not cl:
            lines.append(f"клетка {fmt_key(key)}: точек {len(recs)}, разброс pp "
                         f"{min(float(r['pp']) for r in recs):.1f}…"
                         f"{max(float(r['pp']) for r in recs):.1f} - не двухкластерная, "
                         "в сравнении не участвует")
            continue
        fast, slow, why = cl
        usable += 1
        markers, noise, same = diff(fast, slow)
        t0 = min(str(r["stamp"]) for r in recs)
        t1 = max(str(r["stamp"]) for r in recs)
        lines.append(f"\n### клетка {fmt_key(key)}")
        lines.append(f"точек {len(recs)} ({t0} .. {t1}) | {why}")
        if markers:
            found_any = True
            lines.append("МАРКЕРЫ СОСТОЯНИЯ (поле одинаково внутри кластера и различается "
                         "между ними):")
            lines += [f"  - {m}" for m in markers]
        else:
            lines.append("маркеров состояния нет: ни одно поле журнала, кроме результатов "
                         "замера, не различает быстрый и медленный кластеры")
        if noise:
            lines.append("шум внутри состояния (поле различает прогоны, а не состояния): "
                         + "; ".join(noise[:14]))
        lines.append(f"полностью совпадают во всех точках клетки ({len(same)}): "
                     + ", ".join(same[:20]))
    if not usable:
        return ["ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ни одна клетка не дала двухкластерного ряда "
                f"(клеток с >= {MIN_POINTS} точками: "
                f"{sum(1 for g in groups.values() if len(g) >= MIN_POINTS)})"], 2
    head = [f"групп со снятым сравнением: {usable}"]
    if found_any:
        head.append("ВЕРДИКТ: в журнале ЕСТЬ поля, которые переключаются вместе с состоянием "
                    "машины - ниже по каждой клетке список; это кандидаты в объяснение сдвига "
                    "(или в подтверждение, что сдвиг сопровождается другим раскладом)")
        return head + lines, 1
    head.append("ВЕРДИКТ: ни в одной клетке ни одно условное поле журнала не различает "
                "быстрые и медленные точки - сдвиг в журнале никак не отмечен, кроме мс")
    return head + lines, 0


def selftest() -> int:
    checks: dict[str, bool] = {}

    def rec(pp, stamp, **kw) -> dict:
        base = {"leg": "strata", "family": "f", "window": "160k", "ctx": 163840,
                "super": "8", "att_mb": "256", "reserve_mib": "512",
                "build": "b", "model_path": "D:\\m.gguf", "pp": pp, "tg": 13.0,
                "prefill_ms": int(1e6 / pp), "gen_ms": 18000, "seconds": 250.0,
                "stamp": stamp, "tag": "t",
                "engine": ("strata serve: session 0: prompt 139293 tokens = 0 reused + "
                           "139293 read in 150671 ms (900.0 tok/s), 256 generated in "
                           "18413 ms (13.9 tok/s), drafts accepted 0 of 0 (length)")}
        base.update(kw)
        return base

    # Быстрый и медленный кластеры одной клетки: отличаются только результатами замера и
    # полем `fill` (условие, НЕ входящий в идентичность клетки).
    fast = [rec(920 + i, f"2026-11-18T09:4{i}:00", fill=0.85) for i in range(3)]
    slow = [rec(600 + i, f"2026-11-18T2{i}:00:00", fill=0.85) for i in range(3)]
    recs = fast + slow
    cl = cluster(recs)
    checks["two_clusters_split"] = bool(cl) and len(cl[0]) == 3 and len(cl[1]) == 3
    checks["cluster_threshold_is_geom"] = (
        cl is not None and {float(r["pp"]) for r in cl[0]} == {920.0, 921.0, 922.0}
        and "порог pp" in cl[2])
    mk, ns, sm = diff(fast, slow)
    checks["identical_cell_no_marker"] = mk == [] and "fill" in sm
    checks["stamps_are_noise_not_marker"] = mk == [] and any(n.startswith("stamp:") for n in ns)
    # поле, различающее состояния - обязано стать маркером
    for r in slow:
        r["fill"] = 0.945
    mk, ns, sm = diff(fast, slow)
    checks["state_field_becomes_marker"] = any(m.startswith("fill:") for m in mk)
    # саботаж: то же поле во всех точках - маркер обязан исчезнуть
    for r in slow:
        r["fill"] = 0.85
    mk2, _ns2, _sm2 = diff(fast, slow)
    checks["sabotage_marker_disappears_when_equal"] = not any(m.startswith("fill:") for m in mk2)
    # вложенное поле тоже различается состоянием - маркер обязан быть найден по полному пути
    for i, r in enumerate(fast):
        r["point"] = {"usage": {"cached_tokens": 0}, "prefill": "2048"}
    for r in slow:
        r["point"] = {"usage": {"cached_tokens": 1}, "prefill": "2048"}
    mk2b, _n2b, _s2b = diff(fast, slow)
    checks["nested_marker_by_full_path"] = any(
        m.startswith("point.usage.cached_tokens:") for m in mk2b)
    for r in slow:
        r["point"] = {"usage": {"cached_tokens": 0}, "prefill": "2048"}
    # поле, скачущее внутри кластера, - шум, а не маркер
    for i, r in enumerate(fast):
        r["rc"] = str(i % 2)
    mk3, ns3, _sm3 = diff(fast, slow)
    checks["within_state_varies_is_noise"] = not any(m.startswith("rc:") for m in mk3) \
        and any(n.startswith("rc:") for n in ns3)
    # результат замера никогда не становится маркером
    checks["result_fields_excluded"] = not any(m.split(":")[0] in RESULT_FIELDS for m in mk3)
    # плоская запись: строка движка разобрана на числа, а сама выброшена
    fl = flatten(fast[0])
    checks["engine_parsed_not_raw"] = ("engine" not in fl
                                       and fl.get("engine.tokens") == "139293"
                                       and fl.get("engine.session") == "0"
                                       and fl.get("engine.ok") == "0")
    checks["nested_flattened"] = (fl.get("point.usage.cached_tokens") == "0"
                                  and fl.get("point") is None and "engine.read_ms" not in fl)
    # группа без двухкластерности не участвует, и прогон говорит «не состоялась»
    _txt, rc = run([rec(900 + i, f"2026-11-18T09:4{i}:00") for i in range(5)])
    checks["single_state_says_not_measured"] = rc == 2
    # разная идентичность клетки (тюн по `knobs`) - это ДВЕ клетки по три точки, а не ряд:
    # сравнение состояний обязано отказаться, а не сравнить несопоставимое
    _t, rc_b = run([rec(920 + i, f"2026-11-18T09:4{i}:00", knobs={"ncmoe": "30"}) for i in range(3)]
                   + [rec(600 + i, f"2026-11-18T2{i}:00:00", knobs={"ncmoe": "33"})
                      for i in range(3)])
    checks["different_identity_is_not_comparable"] = rc_b == 2
    # живой прогон по клетке с маркером: rc=1, и маркер доходит до текста
    for r in slow:
        r["fill"] = 0.945
    txt2, rc2 = run(recs)
    j2 = "\n".join(txt2)
    checks["marker_group_rc1"] = rc2 == 1 and "fill: быстро '0.85' -> медленно '0.945'" in j2
    checks["run_lists_cell_and_clusters"] = "клетка leg=strata" in j2 and "быстрых 3, медленных 3" in j2
    for r in slow:
        r["fill"] = 0.85
    txt3, rc3 = run(recs)
    checks["clean_cell_rc0"] = rc3 == 0 and "маркеров состояния нет" in "\n".join(txt3)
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
    recs_all: list[dict] = []
    for p in dsp.SESSIONS:
        r, bad = dsp.load(p)
        if bad:
            print(f"ВНИМАНИЕ: {p.name}: неразобранных строк {bad}")
        recs_all += r
    if not recs_all:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: журналов grid16 не найдено")
        return 2
    lines, rc = run(recs_all)
    txt = "\n".join([f"записей всего: {len(recs_all)}, файлов: {len(list(dsp.SESSIONS))}"] + lines)
    print(txt)
    out = dsp.OUT / "journal-field-diff-2026-11-19.txt"
    out.write_text(txt + "\n", encoding="utf-8")
    print(f"носитель: {out}")
    return rc


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
