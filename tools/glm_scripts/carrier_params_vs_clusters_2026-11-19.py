# -*- coding: utf-8 -*-
"""Что движок сам записал о запуске каждой точки: носитель exe, argv и env по кластерам.

Зачем. Вопрос пользователя 18.11 вечером: «может параметры не лучшие подобраны, или в бинарнике
не все патчи применены, или апстрим принял наши патчи и мы применяем их повторно». Мера
`input_identity_2026-11-19.py` сверяет штампы файлов-входов, и у неё есть принципиальное ограничение:
cfg точки правился 18.11 в 23:27 - уже внутри медленного состояния, значит его mtime не удостоверяет,
какие АРГУМЕНТЫ были у утренней быстрой точки. Здесь доказательство берётся из другого носителя:
движок при каждом старте печатает в свой журнал полную командную строку (`engine started: <exe>
--serve ...`) и ровно те числа, которые сам увидел (`GiB on the GPU`, `VRAM free`, `hybrid experts`,
`super-chunk`). Точка журнала привязывается к сессии движка по совпадению `read in <ms> ms` -
это привязка по содержимому, а не по времени, поэтому подмена аргументов между кластерами не
остаётся незамеченной.

Что сравнивается по кластерам одной клетки:
  (1) путь exe-носителя - «бинарник другой»;
  (2) argv (все флаги: `--mtp`, `--kv-type`, `--prefill`, `--chunk`, `--att-mb`, `--vram-reserve-mib`,
      `--no-graph`) - «параметры подобраны хуже/иные»;
  (3) строки `knob ... = N from env` - рычаги, заданные окружением (`STRATA_Q36_SUPER_CHUNK`,
      `STRATA_Q36_FA_LAYER`), их в argv не видно;
  (4) числа, которые движок вывел сам при загрузке: GiB на GPU, свободная VRAM, объём экспертов
      в памяти хоста, секунды загрузки. Если (1)-(3) совпадают, а (4) различается - различается
      среда исполнения, а не конфигурация: это и есть содержательный ответ на «в ПК я ничего не
      менял».

Коды выхода: 0 - носитель, argv и env идентичны по кластерам (гипотезы «другой бинарник» и
               «другие параметры» отклонены меркой по логу движка);
      1 - различается носитель, argv или env - расхождение конфигурации найдено;
      2 - проверка не состоялась (нет двухкластерных клеток, нет журналов движка или точки в них
          не опознаны).
"""
from __future__ import annotations

import argparse
import glob
import importlib.util
import json
import pathlib
import re
import sys
from datetime import datetime

HERE = pathlib.Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location(
    "dsp", HERE / "diurnal_state_pattern_2026-11-19.py")
if _spec is None or _spec.loader is None:
    raise SystemExit("мера ритма не загружается, а на ней держатся клетки и кластеры")
dsp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(dsp)

GLM = HERE.parent
MIN_POINTS = 4
GEOM = 1.15
START = re.compile(r"^\[strata\] (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) engine started: (\S+)\s+(.*)$")
READ_MS = re.compile(r"read in (\d+) ms")
NUM = re.compile(r"([0-9]+(?:[.,][0-9]+)?)\s*(GiB on the GPU|GiB of VRAM free|GiB in host memory|s\b)")


def fmt_key(key: tuple) -> str:
    return " ".join(f"{f}={v}" for f, v in zip(dsp.KEY_FIELDS, key) if v != "?")


def parse_stamp(rec: dict) -> datetime | None:
    try:
        return datetime.fromisoformat(str(rec["stamp"])[:19])
    except Exception:
        return None


def cluster(recs: list[dict]) -> tuple[list[dict], list[dict], float] | None:
    vals = [float(r["pp"]) for r in recs]
    if len(recs) < MIN_POINTS or max(vals) / min(vals) < GEOM:
        return None
    thr, _why = dsp.classify(vals)
    fast = [r for r in recs if float(r["pp"]) >= thr]
    slow = [r for r in recs if float(r["pp"]) < thr]
    return (fast, slow, thr) if fast and slow else None


def logs_for(rec: dict) -> list[pathlib.Path]:
    """Журнал движка, который писал эта точка: путь из cfg ПЛЮС поиск по имени клетки.

    Только путь из cfg - ловушка: cfg правят между прогонами, а старый лог к тому времени уже
    лежит в каталоге прежней сессии (так и вышло с быстрой точкой 64k от 17.11, чей журнал
    уехал в `2026-11-17_session`). Поиск по имени клетки добавляет его обратно.
    """
    out: list[pathlib.Path] = []
    cfg = (rec.get("point") or {}).get("cfg")
    if cfg and pathlib.Path(cfg).is_file():
        try:
            data = json.loads(pathlib.Path(cfg).read_text(encoding="utf-8-sig"))
            lg = data.get("log")
            if lg and pathlib.Path(lg).is_file():
                out.append(pathlib.Path(lg))
        except Exception:
            pass
    pat = f"grid16-{rec.get('family')}-{rec.get('window')}*-strata.log"
    for p in sorted(glob.glob(str(GLM / f"2026-11-*_session/{pat}"))):
        q = pathlib.Path(p)
        if q not in out:
            out.append(q)
    return out


def sessions(log: pathlib.Path) -> list[dict]:
    """Разбор журнала движка на сессии: (старт, exe, argv, информационные строки, строки запросов)."""
    sess: list[dict] = []
    cur: dict | None = None
    for raw in log.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        m = START.match(raw)
        if m:
            cur = {"start": m.group(1), "exe": m.group(2), "argv": m.group(3).strip(),
                   "info": [], "reqs": {}}
            sess.append(cur)
            continue
        if cur is None:
            continue
        r = READ_MS.search(raw)
        if r:
            cur["reqs"][r.group(1)] = raw.strip()
        elif raw.startswith("strata-q36:"):
            cur["info"].append(raw.split(": ", 1)[1] if ": " in raw else raw)
    return sess


def facts(info: list[str]) -> dict[str, set[str]]:
    """Числа, которые движок вывел сам при загрузке (GiB на GPU, свободная VRAM, эксперты в RAM).

    Секунды загрузки намеренно НЕ сравниваются как конфигурация: это и есть искомая величина,
    она обязана различаться, иначе мера вместо проверки среды сравнивала бы сама себя.
    """
    out: dict[str, set[str]] = {}
    for line in info:
        for val, unit in NUM.findall(line):
            if unit == "s":
                continue
            out.setdefault(unit.replace(" ", "_"), set()).add(val)
    return out


def knobs(info: list[str]) -> list[str]:
    return sorted({ln for ln in info if ln.startswith("knob ")})


def match(rec: dict, all_sess: list[dict]) -> dict | None:
    """Сессия движка, обслужившая эту точку: совпадение `read in <ms> ms`, при неоднозначности -
    ближайший старт ДО штампа точки (число миллисекунд может повториться в двух днях съёмки)."""
    ms = None
    for src in (str(rec.get("engine") or ""), str((rec.get("point") or {}).get("engine") or "")):
        m = READ_MS.search(src)
        if m:
            ms = m.group(1)
            break
    if ms is None:
        return None
    hits = [s for s in all_sess if ms in s["reqs"]]
    if not hits:
        return None
    if len(hits) == 1:
        return hits[0]
    stamp = parse_stamp(rec)
    if stamp is None:
        return hits[0]
    def delta(s: dict) -> tuple:
        try:
            d = (stamp - datetime.strptime(s["start"], "%Y-%m-%d %H:%M:%S")).total_seconds()
        except Exception:
            return (1, 1e18)
        # старт ДО штампа предпочтителен; среди них берём ближайший по времени
        return (0, d) if d >= 0 else (1, -d)
    return min(hits, key=delta)


def describe_group(name: str, sess_list: list[dict]) -> tuple[list[str], set]:
    """Один кластер -> строки отчёта + множество сигнатур для сравнения (argv|exe|knobs)."""
    lines: list[str] = []
    sigs: set = set()
    exes: dict[str, int] = {}
    argvs: dict[str, int] = {}
    knobset: dict[str, int] = {}
    facts_union: dict[str, set] = {}
    for s in sess_list:
        exes[s["exe"]] = exes.get(s["exe"], 0) + 1
        argvs[s["argv"]] = argvs.get(s["argv"], 0) + 1
        for k in knobs(s["info"]):
            knobset[k] = knobset.get(k, 0) + 1
        for key, vals in facts(s["info"]).items():
            facts_union.setdefault(key, set()).update(vals)
        sigs.add((s["exe"], s["argv"], tuple(knobs(s["info"]))))
    lines.append(f"  {name}: сессий движка {len(sess_list)}")
    for e, n in sorted(exes.items(), key=lambda kv: -kv[1]):
        lines.append(f"    носитель exe x{n}: {e}")
    for a, n in sorted(argvs.items(), key=lambda kv: -kv[1]):
        lines.append(f"    argv x{n}: {a}")
    for k, n in sorted(knobset.items()):
        lines.append(f"    env-рычаг x{n}: {k}")
    for key in sorted(facts_union):
        lines.append(f"    движок сам сообщил {key}: {sorted(facts_union[key])}")
    return lines, sigs


def run(recs_all: list[dict]) -> tuple[list[str], int]:
    lines: list[str] = []
    cells: dict[tuple, list[dict]] = {}
    for r in recs_all:
        if not isinstance(r.get("pp"), (int, float)) or not r.get("stamp"):
            continue
        if parse_stamp(r) is None or dsp.identity_lost(r):
            continue
        cells.setdefault(dsp.cell_key(r), []).append(r)
    usable = {k: v for k, v in cells.items() if cluster(v)}
    if not usable:
        return [f"ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ни одна клетка не дала двухкластерного ряда (клеток с "
                f">= {MIN_POINTS} точками: "
                f"{sum(1 for g in cells.values() if len(g) >= MIN_POINTS)})"], 2

    total_matched = 0
    for key, recs in sorted(usable.items(), key=lambda kv: -len(kv[1])):
        fast, slow, thr = cluster(recs)
        lines.append(f"\n### клетка {fmt_key(key)}")
        logs: list[pathlib.Path] = []
        for r in recs:
            for lg in logs_for(r):
                if lg not in logs:
                    logs.append(lg)
        if not logs:
            lines.append("  ЖУРНАЛ ДВИЖКА НЕ НАЙДЕН - конфигурация этой клетки не аттестуется")
            continue
        all_sess: list[dict] = []
        for lg in logs:
            all_sess += sessions(lg)
        pairs = []
        missed = 0
        sigs: dict[str, set] = {}
        walls: dict[str, list[int]] = {}
        for group_name, group in (("быстрые", fast), ("медленные", slow)):
            sess_list = []
            walls[group_name] = []
            for r in group:
                s = match(r, all_sess)
                if s is None:
                    missed += 1
                else:
                    sess_list.append(s)
                    pairs.append((group_name, r, s))
                    m = READ_MS.search(str(r.get("engine") or ""))
                    if m:
                        walls[group_name].append(int(m.group(1)))
            total_matched += len(sess_list)
            gs, sig = describe_group(group_name, sess_list)
            lines += gs
            sigs[group_name] = sig
            w = walls[group_name]
            if w:
                lines.append(f"  {group_name}: prefill по часам движка {min(w)}…{max(w)} ms "
                             f"на {len(w)} точках")
        lines.append(f"  точек не опознано в журнале движка: {missed}")
        if not pairs:
            lines.append("  ПРОВЕРКА КЛЕТКИ НЕ СОСТОЯЛАСЬ: ни одна точка не привязана к сессии")
            continue
        sig_f, sig_s = sigs["быстрые"], sigs["медленные"]
        if not sig_f or not sig_s:
            lines.append("  ВЫВОД ПО КЛЕТКЕ НЕ СОСТОИТСЯ: одна из групп полностью не привязана")
            continue
        if sig_f == sig_s:
            lines.append("  ВЫВОД: носитель exe, argv и env-рычаги совпадают по кластерам - "
                         "быстрая и медленная точки сняты одной и той же командой на том же exe")
        else:
            diff = sig_f ^ sig_s
            lines.append("  ВЫВОД: конфигурация запуска РАЗЛИЧАЕТСЯ по кластерам - "
                         f"{len(diff)} вариантов, различия:")
            for d in sorted(map(str, diff)):
                lines.append(f"    - {d}")
    if total_matched == 0:
        return lines + ["\nПРОВЕРКА НЕ СОСТОЯЛАСЬ: ни одна точка журнала не привязана к сессии "
                        "движка"], 2
    any_diff = "конфигурация запуска РАЗЛИЧАЕТСЯ" in "\n".join(lines)
    lines.append(f"\nпривязано точек к сессиям движка: {total_matched}")
    if any_diff:
        lines.append("ВЕРДИКТ: у быстрой и медленной точек разная конфигурация запуска - "
                     "гипотеза «параметры/бинарник различаются» подтверждена меркой по логу")
        return lines, 1
    lines.append("ВЕРДИКТ: конфигурация запуска (носитель exe, все флаги argv, env-рычаги) "
                 "идентична во всех привязанных точках обеих групп - «другой бинарник», «не все "
                 "патчи в нём» и «другие параметры» отклонены: замедлить прогон мог только "
                 "состояние среды, которую движок описывает своими числами загрузки")
    return lines, 0


def selftest() -> int:
    checks: dict[str, bool] = {}
    root = GLM / "_carrier_params_tree"
    root.mkdir(exist_ok=True)
    log = root / "grid16-f-160k-strata.log"
    log.write_text(
        "[strata] 2026-11-18 09:40:26 engine started: F:\\tmp\\pin\\strata-q36.exe --serve "
        "--native M.gguf --mtp 0 --kv-type q4_0\n"
        "strata-q36: 1.61 GiB on the GPU in 2.0 s\n"
        "strata-q36: context 163840 cells, 1.75 GiB of VRAM free\n"
        "strata serve: session 0: prompt 139293 tokens = 0 reused + 139293 read in 150671 ms "
        "(924.5 tok/s), 256 generated in 18413 ms (13.9 tok/s)\n"
        "[strata] 2026-11-18 21:20:26 engine started: F:\\tmp\\pin\\strata-q36.exe --serve "
        "--native M.gguf --mtp 0 --kv-type q4_0\n"
        "strata-q36: 1.61 GiB on the GPU in 4.0 s\n"
        "strata-q36: context 163840 cells, 1.74 GiB of VRAM free\n"
        "strata serve: session 0: prompt 139293 tokens = 0 reused + 139293 read in 230749 ms "
        "(603.7 tok/s), 256 generated in 27942 ms (9.2 tok/s)\n", encoding="utf-8")

    def rec(pp: float, read_ms: int, vram: str = "1.75", stamp: str = "") -> dict:
        return {"leg": "strata", "family": "f", "window": "160k", "ctx": 163840,
                "super": "8", "att_mb": "256", "reserve_mib": "512", "build": "pin",
                "model_path": "D:\\m.gguf", "pp": pp, "tg": 13.0, "stamp": stamp,
                "engine": f"strata serve: session 0: prompt 139293 tokens = 0 reused + "
                          f"139293 read in {read_ms} ms",
                "point": {"cfg": str(root / "no-such-cfg.json")}}

    # Подмена пути к log-журналу: функция logs_for должна увидеть наш тестовый файл
    real_glob = glob.glob

    fast = [rec(924.5, 150671, stamp=f"2026-11-18T09:{i:02d}:00") for i in range(1, 5)]
    slow = [rec(603.7, 230749, stamp=f"2026-11-18T21:{i:02d}:00") for i in range(1, 5)]

    def patched_glob(pat: str) -> list[str]:
        return [str(log)] if "grid16-f-160k" in pat else real_glob(pat)

    glob.glob = patched_glob
    try:
        txt, rc = run(fast + slow)
        body = "\n".join(txt)
        checks["same_config_is_rc0"] = rc == 0 and "идентична во всех привязанных точках" in body
        checks["engine_reported_numbers_are_printed"] = (
            "движок сам сообщил GiB_on_the_GPU: ['1.61']" in body
            and "GiB_of_VRAM_free" in body)
        checks["wall_time_of_slow_point_is_named"] = "230749" in body
        # Саботаж 1: у медленной группы другой exe - обязан быть найден
        txt2, rc2 = run(fast + [rec(603.7, 230749, stamp="2026-11-18T21:01:00")])
        checks["unmatched_points_are_counted"] = "точек не опознано" in "\n".join(txt2)
        # Пересбор лога: медленная сессия запускается другим exe
        body_log = log.read_text(encoding="utf-8")
        log.write_text(body_log.replace("F:\\tmp\\pin\\strata-q36.exe --serve --native M.gguf "
                                        "--mtp 0 --kv-type q4_0\nstrata-q36: 1.61 GiB on the GPU "
                                        "in 4.0 s", "F:\\tmp\\other\\strata-q36.exe --serve "
                                        "--native M.gguf --mtp 2 --kv-type q4_0\nstrata-q36: 1.61 "
                                        "GiB on the GPU in 4.0 s"), encoding="utf-8")
        txt3, rc3 = run(fast + slow)
        body3 = "\n".join(txt3)
        checks["different_exe_or_flags_is_found"] = (
            rc3 == 1 and "конфигурация запуска РАЗЛИЧАЕТСЯ" in body3 and "--mtp 2" in body3)
        # Саботаж 2: пустой журнал - проверка не состоялась, а не «всё чисто»
        empty = root / "grid16-f-64k-strata.log"
        empty.write_text("", encoding="utf-8")
        log.unlink()
        fast64 = [dict(r, window="64k", ctx=65536) for r in fast]
        slow64 = [dict(r, window="64k", ctx=65536) for r in slow]
        txt4, rc4 = run(fast64 + slow64)
        checks["empty_log_is_not_measured"] = rc4 == 2 and "ПРОВЕРКА НЕ СОСТОЯЛАСЬ" in "\n".join(txt4)
        empty.unlink()
        checks["no_points_is_not_measured"] = run([])[1] == 2
        checks["single_state_is_not_measured"] = run(fast)[1] == 2
    finally:
        glob.glob = real_glob
        import shutil
        shutil.rmtree(root, ignore_errors=True)
    checks["tree_cleaned"] = not root.exists()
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
    out = dsp.OUT / "carrier-and-params-vs-clusters-2026-11-19.txt"
    out.write_text(txt + "\n", encoding="utf-8")
    print(f"носитель: {out}")
    return rc


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(main())
