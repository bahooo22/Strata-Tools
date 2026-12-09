"""Покрытие сетки по следу движка: сколько клеток закрыто НА НОВОЙ сборке, а не на прежней.

    python -X utf8 grid_build_coverage_2026-11-17.py            # сводка + вердикт
    python -X utf8 grid_build_coverage_2026-11-17.py --dump-one # одна запись целиком (поля)

Зачем: `build-dir.txt` переключают файлом, и очередь, поднятая после переключения, мерит новым
exe, а записи, снятые до него, остаются в том же журнале. «Сетка снята» по числу строк JSONL
ничего не говорит о движке; носитель пишет в каждую запись поле `build`, поэтому покрытие
мерится именно по нему. Плюс контроль грязных окон: запись внутри окна компиляции не считается
мерой (правило вечера: окно 14:40-15:13 стоило четырёх клеток).

Ничего не правит: читает журналы, профили и каталоги сборок.
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import pathlib
import re
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
PROF = pathlib.Path(r"E:\tmp\grid16")
WINDOWS_FILE = PROF / "build-windows.txt"
BDF = PROF / "build-dir.txt"

FAMS = ["heretic-q4km", "heretic-q5km", "huihui-q5km", "kat-q5km", "kat-iq4xs"]
WINS = ["64k", "80k", "96k", "128k", "160k"]
LEGS = ["strata", "llama"]

# Где искать результат сборки: только верхние уровни, глубина 2, иначе обход встанет.
BUILD_ROOTS = [pathlib.Path(r"F:\tmp"), pathlib.Path(r"C:\Projects\Strata-3060Ti"),
               pathlib.Path(r"E:\tmp")]
BUILD_GLOBS = ["*build*", "*/build*", "*/build-*", "*-stage", "*-dist"]


def parse_stamp(r: dict) -> dt.datetime | None:
    for key in ("stamp", "ts", "time", "started", "t0"):
        v = r.get(key)
        if not isinstance(v, str):
            continue
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S", "%H:%M:%S"):
            try:
                d = dt.datetime.strptime(v[:len(dt.datetime.now().strftime(fmt))], fmt)
                if fmt == "%H:%M:%S":
                    d = d.replace(year=2026, month=11, day=17)
                return d
            except ValueError:
                continue
    return None


def windows() -> list[tuple[dt.datetime, dt.datetime, str]]:
    out = []
    if not WINDOWS_FILE.is_file():
        return out
    for raw in WINDOWS_FILE.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.split("#", 1)
        note = (line[1] or "").strip()
        m = re.match(r"\s*([\d\-T:]+)\s*\.\.\s*([\d\-T:]+)", line[0])
        if not m:
            continue
        pair = []
        for s in m.groups():
            s = s.strip()
            for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%dT%H:%M", "%H:%M:%S", "%H:%M"):
                try:
                    d = dt.datetime.strptime(s, fmt)
                    pair.append(d.replace(year=2026, month=11, day=16) if fmt.startswith("%H") else d)
                    break
                except ValueError:
                    continue
        if len(pair) == 2:
            out.append((pair[0], pair[1], note))
    return out


def load_recs() -> list[dict]:
    recs = []
    for f in sorted(GLM.glob("*_session/grid16-2026-11-1*.jsonl")):
        for line in f.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line.startswith("{"):
                try:
                    r = json.loads(line)
                except json.JSONDecodeError:
                    continue
                r["_file"] = f.name
                recs.append(r)
    return recs


def in_dirty(ts, wins) -> bool:
    if ts is None:
        return False
    return any(a <= ts <= b for a, b, _ in wins)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump-one", action="store_true")
    a = ap.parse_args()
    recs = load_recs()
    if not recs:
        print("журналов нет - мерка не состоялась")
        return 2
    if a.dump_one:
        print(json.dumps(recs[-1], ensure_ascii=False, indent=1, default=str)[:3000])
        return 0

    wins = windows()
    print("окна компиляции (%d):" % len(wins))
    for w in wins:
        print("   %s .. %s   %s" % (w[0], w[1], w[2][:90]))
    print("\nноситель путей (%s):" % BDF.name)
    if BDF.is_file():
        for raw in BDF.read_text(encoding="utf-8", errors="replace").splitlines():
            if raw.strip():
                print("   " + raw.strip())

    print("\n== 1. след движка во всём журнале (%d записей) ==" % len(recs))
    by_build = collections.Counter(str(r.get("build")) for r in recs)
    for b, n in by_build.most_common():
        good = sum(1 for r in recs if str(r.get("build")) == b and r.get("rc") == 0)
        print("   build=%-42s %3d записей, из них rc=0: %3d" % (b, n, good))
    no_build = [r for r in recs if not r.get("build")]
    print("   записей без поля build: %d (носитель пишет поле с редакции 16.11)" % len(no_build))

    print("\n== 2. клетки рамки 5x5x2: мера на каждом движке, отдельно грязь ==")
    def fam_of(r):
        return str(r.get("family") or r.get("fam") or "-")

    def win_of(r):
        return str(r.get("window") or r.get("win") or "-")

    head = "%-13s %-6s %-7s" % ("семейство", "окно", "нога")
    builds = sorted({str(r.get("build")) for r in recs if r.get("build")})
    for b in builds:
        head += " %14s" % b.replace("F:\\tmp\\", "").replace("-build", "")
    head += "   грязь"
    print(head)
    cur_build = {}
    if BDF.is_file():
        for raw in BDF.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" not in raw:
                continue
            key, val = raw.split("=", 1)
            key = key.strip().lower()
            p = pathlib.Path(val.strip())
            tag = p.parent.name if p.name.lower() == "bin" else p.name
            if key in ("strata", "llama") and tag:
                cur_build[key] = tag
    need_new = []
    for fam in FAMS:
        for win in WINS:
            for leg in LEGS:
                row = "%-13s %-6s %-7s" % (fam, win, leg)
                dirty = 0
                cells = {}
                for b in builds:
                    n = 0
                    for r in recs:
                        if fam_of(r) != fam or win_of(r) != win or str(r.get("leg")) != leg:
                            continue
                        if str(r.get("build")) != b:
                            continue
                        if r.get("rc") != 0:
                            continue
                        if in_dirty(parse_stamp(r), wins):
                            dirty += 1
                            continue
                        n += 1
                    cells[b] = n
                for b in builds:
                    row += " %14d" % cells[b]
                row += "   %3d" % dirty
                print(row)
                cb = cur_build.get(leg)
                if cb and cells.get(cb, 0) == 0:
                    need_new.append((fam, win, leg))
    per_leg = {leg: sum(1 for c in need_new if c[2] == leg) for leg in LEGS}
    print("\n  клеток без чистой меры на текущей сборке своей ноги:")
    for leg in LEGS:
        print("     %-7s %-28s %d" % (leg, cur_build.get(leg, "?"), per_leg[leg]))
    print("     всего: %d" % len(need_new))

    print("\n== 3. профили подбора и максимумов (фактические имена) ==")
    for pat in ("grid16-best-*.json", "grid16-*-maxwin.json"):
        rows = sorted(PROF.glob(pat))
        print("   %s: %d" % (pat, len(rows)))
        for p in rows:
            try:
                j = json.loads(p.read_text(encoding="utf-8", errors="replace"))
                brief = {k: j.get(k) for k in ("build", "att", "super", "reserve", "max_win", "tag", "axes") if k in j}
            except json.JSONDecodeError:
                brief = {"неразбираем": True}
            print("      %s  %s  %s" % (p.name,
                  dt.datetime.fromtimestamp(p.stat().st_mtime).strftime("%m-%d %H:%M"),
                  json.dumps(brief, ensure_ascii=False)[:150]))

    print("\n== 4. куда легла сборка 22:19-23:01 (mtime >= 16.11 22:00) ==")
    since = dt.datetime(2026, 11, 16, 22, 0)
    hits = []
    for root in BUILD_ROOTS:
        if not root.is_dir():
            continue
        for g in BUILD_GLOBS:
            for p in root.glob(g):
                if not p.is_dir():
                    continue
                exe = None
                for cand in ("strata-q36.exe", "bin/llama-server.exe", "llama-server.exe"):
                    q = p / cand
                    if q.is_file():
                        exe = q
                        break
                if exe is None:
                    continue
                if dt.datetime.fromtimestamp(exe.stat().st_mtime) >= since:
                    hits.append((p, exe))
    if not hits:
        print("   ни одного exe с временем позже 22:00: сборка обновления НЕ легла в знакомые "
              "каталоги - новый движок отсутствует, меры идут на прежнем")
    for p, exe in hits:
        print("   %s -> %s  %s" % (p, exe.name,
              dt.datetime.fromtimestamp(exe.stat().st_mtime).strftime("%m-%d %H:%M:%S")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
