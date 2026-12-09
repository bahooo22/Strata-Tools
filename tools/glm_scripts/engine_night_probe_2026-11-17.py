"""Что реально снималось ночью и на каком движке: первичник перед любым решением о пересъёме.

    python -X utf8 engine_night_probe_2026-11-17.py

Вопросы, на которые отвечает скрипт (ничего не правит, только читает):

1. Когда переключён носитель: mtime `build-dir.txt` и что в нём записано.
2. Живость и время сборки четырёх exe (sync1622/sync1636 x strata/llama) + BUILD.json версии:
   если exe новее времени подъёма очередей, ночные меры сняты НЕ на том движке.
3. Профиль одной ночной записи JSONL: какие поля вообще есть (есть ли след движка в записи).
4. Покрытие: сколько записей по (семейство, окно, нога, tag) за 16-е и за 17-е, и хвост журнала.
5. Шапки двух чужих скриптов вечера/ночи, чтобы не принять чужой сторож за свой.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import pathlib
import re

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
SCRIPTS = GLM / "scripts"
SESSION16 = GLM / "2026-11-16_session"
SESSION17 = GLM / "2026-11-17_session"
PROF = pathlib.Path(r"E:\tmp\grid16")
BDF = PROF / "build-dir.txt"

EXES = [
    pathlib.Path(r"F:\tmp\sync1622-build-strata\strata-q36.exe"),
    pathlib.Path(r"F:\tmp\sync1636-build-strata\strata-q36.exe"),
    pathlib.Path(r"F:\tmp\sync1622-build-llama\bin\llama-server.exe"),
    pathlib.Path(r"F:\tmp\sync1636-build-llama\bin\llama-server.exe"),
]


def when(p: pathlib.Path) -> str:
    if not p.is_file():
        return "НЕТ ФАЙЛА"
    st = p.stat()
    return "%10d Б  %s" % (st.st_size, dt.datetime.fromtimestamp(st.st_mtime).strftime("%m-%d %H:%M:%S"))


def main() -> int:
    print("== 1. чем мерим (носитель пути) ==")
    if BDF.is_file():
        print("  mtime build-dir.txt: %s" % dt.datetime.fromtimestamp(BDF.stat().st_mtime).strftime("%m-%d %H:%M:%S"))
        for raw in BDF.read_text(encoding="utf-8", errors="replace").splitlines():
            if raw.strip():
                print("  " + raw.strip())
    else:
        print("  build-dir.txt НЕТ - носитель берёт значения по умолчанию (sync1622)")

    print("\n== 2. время и размер четырёх сборок ==")
    for p in EXES:
        print("  %-58s %s" % (str(p).replace("F:\\tmp\\", ""), when(p)))
    for d in (pathlib.Path(r"F:\tmp\sync1622-build-strata"), pathlib.Path(r"F:\tmp\sync1636-build-strata"),
              pathlib.Path(r"F:\tmp\sync1622-build-llama"), pathlib.Path(r"F:\tmp\sync1636-build-llama")):
        bj = d / "BUILD.json"
        if not bj.is_file():
            bj = d / "bin" / "BUILD.json"
        if bj.is_file():
            try:
                j = json.loads(bj.read_text(encoding="utf-8", errors="replace"))
                keys = {k: j[k] for k in ("version", "commit", "built_at", "head_sha") if k in j}
                print("  %s: %s" % (d.name, keys or list(j)[:8]))
            except json.JSONDecodeError as exc:
                print("  %s: BUILD.json неразбираем (%s)" % (d.name, exc))

    print("\n== 3-4. журнал съёмки ==")
    files = sorted(SESSION16.glob("grid16-2026-11-16.jsonl")) + sorted(SESSION17.glob("grid16-2026-11-17.jsonl"))
    if not files:
        print("  файлов журнала нет")
        return 1
    recs: list[dict] = []
    for f in files:
        n0 = len(recs)
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                r = json.loads(line)
            except json.JSONDecodeError:
                continue
            r["_file"] = f.name
            recs.append(r)
        print("  %s: записей %d" % (f.name, len(recs) - n0))
    keys = sorted({k for r in recs[-40:] for k in r})
    print("  поля последних записей: %s" % ", ".join(keys))
    eng = [k for k in keys if "eng" in k or "build" in k or "exe" in k]
    print("  поля со следом движка: %s" % (", ".join(eng) if eng else "НЕТ - запись не различает сборки"))

    def stamp(r: dict) -> str:
        return str(r.get("ts") or r.get("time") or r.get("started") or r.get("_file"))

    print("\n  сводка по (семейство, окно, нога) - сколько мерок и последние метки времени:")
    grid: dict[tuple, list[dict]] = collections.defaultdict(list)
    for r in recs:
        fam = r.get("fam") or r.get("family") or "-"
        win = r.get("win") or r.get("window") or "-"
        leg = r.get("leg") or ("strata" if r.get("engine") == "strata" else "-")
        grid[(fam, win, leg)].append(r)
    for key in sorted(grid):
        rs = grid[key]
        rcs = collections.Counter(str(r.get("rc")) for r in rs)
        tags = collections.Counter(str(r.get("tag")) for r in rs)
        pp = [r.get("pp") for r in rs if isinstance(r.get("pp"), (int, float))]
        print("   %-34s %2d mk rc=%s tag=%s pp=%s" % (
            "x".join(key) if False else "%s %s %s" % key, len(rs),
            dict(rcs), dict(tags),
            ("%.0f..%.0f" % (min(pp), max(pp))) if pp else "-"))

    print("\n  последних 14 записей:")
    for r in recs[-14:]:
        keep = {k: r.get(k) for k in ("ts", "fam", "win", "leg", "tag", "rc", "pp", "tg", "model_path")
                if k in r}
        print("    %s | %s" % (r["_file"][:17], json.dumps(keep, ensure_ascii=False, default=str)[:230]))

    ladders = sorted(PROF.glob("grid16-*-maxwin.json"))
    print("\n  профили новых максимумов (шаг 4): %d" % len(ladders))
    for p in ladders:
        print("    %s  %s" % (p.name, when(p)[:52]))
    bests = sorted(PROF.glob("grid16-best-*-strata.json")) + sorted(PROF.glob("grid16-best-*-llama.json"))
    print("  профили подбора (шаг 3): %d" % len(bests))
    for p in bests:
        print("    %s  %s" % (p.name, when(p)[:52]))

    print("\n== 5. чужие носители ночи (первые строки шапки) ==")
    for name in ("wait_captures_drain_2026-11-17.ps1", "stop_stuck_guard_2026-11-17.ps1"):
        p = SCRIPTS / name
        if not p.is_file():
            print("  %s: файла нет" % name)
            continue
        txt = p.read_text(encoding="utf-8", errors="replace").splitlines()
        print("  --- %s (%d строк, mtime %s) ---" % (name, len(txt),
              dt.datetime.fromtimestamp(p.stat().st_mtime).strftime("%m-%d %H:%M")))
        for line in txt[:16]:
            if re.search(r"[А-Яа-я]", line) or line.strip().startswith(("param", "#")):
                print("     " + line.strip()[:150])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
