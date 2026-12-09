"""Самые быстрые клетки 160k+ - привязка каждой цифры к коммиту исходников носителя.

    python fastest_160k_commit_2026-11-19.py [--selftest] [--top 12]

Почему не по журналу: во всех 170 записях grid16 поле `sha` пустое (замер 19.11), а `build`
появился только с 16.11 вечером. Лог сессии читать под живым прогоном нельзя - сдвигает tg,
поэтому связка строится по двум дешёвым первичникам:
  1) время линковки `strata-q36.exe` каждого носителя (метка файловой системы);
  2) reflog ветки, из которой шла сборка: голова на момент этой метки = коммит исходников.

Различия причин отказа (иначе вердикт станет догадкой):
  - `носителя нет на диске` - каталог удалён, коммит не восстановить этой меркой;
  - `до первого носителя` - запись раньше самой ранней метки линковки;
  - `ГРЯЗЬ: окно компиляции` - точка снята, пока nvcc/cicc держали ядра (16.11 14:40-15:13 и 15:29-16:42);
    такие цифры в нижнюю таблицу не попадают: это не «медленнее», а «не измерение».
Код возврата: 0 - таблица снята; 2 - нет ни журналов, ни git; 3 - саботаж-контроль красен.
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import pathlib
import re
import subprocess
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
STAND = pathlib.Path(r"C:\Projects\Strata-3060Ti")
TMP = pathlib.Path(r"F:\tmp")
# Грязные окна 16.11 (съёмка под компилятором): первичник - glm/2026-11-16_session/
# build-wait-2026-11-16.md: «съёмка под компилятором в окнах 14:40-15:13 и 15:29-16:42 стоила
# четырёх клеток heretic-q4km - свод отсеял их как ГРЯЗЬ». То есть это не «медленнее», а «не измерение».
DIRTY_WINDOWS = [
    (dt.datetime(2026, 11, 16, 14, 40), dt.datetime(2026, 11, 16, 15, 13), "14:40-15:13"),
    (dt.datetime(2026, 11, 16, 15, 29), dt.datetime(2026, 11, 16, 16, 42), "15:29-16:42"),
]
REPOS = {
    "strata": STAND / "engine",
    "llama": STAND / "llama.cpp",
}


def run_git(repo: pathlib.Path, args: list[str]) -> str:
    if not repo.is_dir():
        return ""
    r = subprocess.run(["git", "-C", str(repo)] + args, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return r.stdout if r.returncode == 0 else ""


def head_timeline(repo: pathlib.Path) -> list[tuple[dt.datetime, str, str]]:
    """Метки reflog (локальное время) -> голова. Последняя запись, не превышающая момент, и есть код сборки."""
    out = run_git(repo, ["reflog", "--date=iso-local", "--format=%gd\x1f%ad\x1f%H\x1f%s", "HEAD"])
    tl: list[tuple[dt.datetime, str, str]] = []
    for line in out.splitlines():
        parts = line.split("\x1f")
        if len(parts) != 4:
            continue
        m = re.match(r"[\{\@]+\D*(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)", parts[1].strip())
        raw = parts[1].strip()
        ts = None
        for fmt in ("%Y-%m-%d %H:%M:%S %z", "%Y-%m-%d %H:%M:%S"):
            try:
                ts = dt.datetime.strptime(raw[:19], "%Y-%m-%d %H:%M:%S")
                break
            except ValueError:
                continue
        if ts is None:
            continue
        tl.append((ts, parts[2][:9], parts[3]))
    tl.sort()
    return tl


def dirty_label(when: dt.datetime) -> str | None:
    for a, b, label in DIRTY_WINDOWS:
        if a <= when <= b:
            return label
    return None


def head_at(tl: list[tuple[dt.datetime, str, str]], when: dt.datetime) -> tuple[str, str] | None:
    best = None
    for ts, sha, subj in tl:
        if ts <= when:
            best = (sha, subj)
        else:
            break
    return best


def carriers(leg: str) -> dict[str, dt.datetime]:
    """Имя каталога -> время линковки exe. Обход только известных корней, без рекурсии по всему диску."""
    exe = "strata-q36.exe" if leg == "strata" else "llama-server.exe"
    roots = [TMP, STAND / "engine", STAND / "engine-v2", STAND / "llama.cpp", STAND / "llama-kit"]
    found: dict[str, dt.datetime] = {}
    for r in roots:
        if not r.is_dir():
            continue
        for p in r.iterdir():
            if not p.is_dir():
                continue
            f = p / exe
            if f.exists():
                found[p.name] = dt.datetime.fromtimestamp(f.stat().st_mtime)
    return found


def records(min_ctx: int) -> tuple[list[dict], dict]:
    meta = {"files": 0, "lines": 0, "bad": 0, "kept": 0}
    rows: list[dict] = []
    for f in sorted(glob.glob(str(GLM / "*/grid16-*.jsonl"))):
        meta["files"] += 1
        for line in pathlib.Path(f).read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            meta["lines"] += 1
            try:
                r = json.loads(line)
            except Exception:
                meta["bad"] += 1
                continue
            if not isinstance(r.get("pp"), (int, float)):
                continue
            ctx = r.get("ctx") if isinstance(r.get("ctx"), int) else None
            win = str(r.get("window") or "")
            if not (ctx and ctx >= min_ctx or win in ("160k", "192k", "224k", "256k")):
                continue
            rows.append(r)
            meta["kept"] += 1
    return rows, meta


def resolve(rows: list[dict], top: int) -> tuple[str, list[dict]]:
    tl = {leg: head_timeline(repo) for leg, repo in REPOS.items()}
    car = {leg: carriers(leg) for leg in REPOS}
    det = []
    for r in rows:
        leg = str(r.get("leg") or "strata")
        if leg not in tl:
            leg = "strata"
        name = str(r.get("build") or "")
        link = car.get(leg, {}).get(name)
        reason = ""
        if link is None:
            if name:
                reason = "носителя нет на диске"
                # время записи - верхняя граница: носитель мог быть собран раньше и удалён
                link = None
            else:
                cands = sorted(((t, n) for n, t in car.get(leg, {}).items()), )
                stamp = None
                try:
                    stamp = dt.datetime.fromisoformat(str(r.get("stamp"))[:19])
                except ValueError:
                    stamp = None
                earlier = [(t, n) for t, n in cands if stamp and t <= stamp]
                if earlier:
                    link, name = earlier[-1][0], earlier[-1][1]
                    reason = "носитель угадан по времени линковки (поле build пустое)"
                else:
                    reason = "до первого носителя"
        sha = subj = ""
        if link is not None:
            h = head_at(tl[leg], link)
            if h:
                sha, subj = h
            else:
                reason += "; reflog не покрывает метку"
        stamp = str(r.get("stamp") or "")
        d_dirty = False
        try:
            label = dirty_label(dt.datetime.fromisoformat(stamp[:19]))
        except ValueError:
            label = None
        if label:
            reason += f"; ГРЯЗЬ: окно компиляции 16.11 {label}"
            d_dirty = True
        det.append({"pp": r["pp"], "tg": r.get("tg"), "leg": leg, "family": r.get("family"),
                    "window": r.get("window"), "combo": r.get("combo") or f"{r.get('att_mb')}|{r.get('super')}",
                    "build": name or "—", "link": link.strftime("%d.%m %H:%M:%S") if link else "—",
                    "sha": sha or "—", "subj": subj[:70], "stamp": stamp, "dirty": d_dirty,
                    "why": reason or "точно"})
    det.sort(key=lambda d: -d["pp"])
    lines = [f"клеток с окном >=160k и цифрой pp: {len(det)}; из них в грязных окнах: "
             f"{sum(1 for d in det if d['dirty'])}"]
    for d in det[:top]:
        # Причина важнее subject: обрезанная причина прятала пометку «окно компиляции» у главной находки.
        lines.append(f"{d['pp']:7.1f} pp / tg {str(d['tg']):>5} {d['family']:13} {d['combo'] or '—':7} "
                     f"носитель {d['build']:22} линковка {d['link']:15} коммит {d['sha']:10} {d['why']}"
                     f" | {d['subj'][:44]}")
    clean = [d for d in det if not d["dirty"] and d["sha"] != "—"]
    lines.append("--- чистые клетки: лучший pp на каждый коммит носителя ---")
    by_sha: dict[str, dict] = {}
    for d in clean:
        if d["sha"] not in by_sha or d["pp"] > by_sha[d["sha"]]["pp"]:
            by_sha[d["sha"]] = d
    for sha, d in sorted(by_sha.items(), key=lambda kv: -kv[1]["pp"]):
        lines.append(f"{d['pp']:7.1f} pp / tg {str(d['tg']):>5} {d['family']:13} {d['combo'] or '—':7} "
                     f"коммит {sha} носитель {d['build']} снято {d['stamp'][:16]}")
    return "\n".join(lines), det


def selftest(tmp: pathlib.Path) -> int:
    fixed = [(dt.datetime(2026, 11, 16, 4, 11), "c930ed15d", "синк 742"),
             (dt.datetime(2026, 11, 16, 6, 37), "c50fb30e1", "гейт MMQ"),
             (dt.datetime(2026, 11, 16, 14, 51), "83ab1c4a3", "гейт TextGate")]
    a = head_at(fixed, dt.datetime(2026, 11, 16, 6, 18, 27))
    print(f"саботаж 1: на 06:18:27 голова {a}")
    if not a or a[0] != "c930ed15d":
        print("ПРОВАЛ: head_at берёт коммит позже метки"); return 3
    b = head_at(fixed, dt.datetime(2026, 11, 15, 1, 1))
    print(f"саботаж 2: до первой метки -> {b}")
    if b is not None:
        print("ПРОВАЛ: head_at выдумал коммит до начала reflog"); return 3
    c = head_at([], dt.datetime(2026, 11, 16, 6, 18))
    print(f"саботаж 3: пустой reflog -> {c}")
    if c is not None:
        print("ПРОВАЛ: пустой reflog дал голову"); return 3
    d1 = dirty_label(dt.datetime(2026, 11, 16, 15, 35))
    d2 = dirty_label(dt.datetime(2026, 11, 18, 8, 30))
    print(f"саботаж 4: 16.11 15:35 -> {d1!r}, 18.11 08:30 -> {d2!r}")
    if d1 != "15:29-16:42" or d2 is not None:
        print("ПРОВАЛ: грязные окна размечены неверно"); return 3
    print("саботаж-контроль: зелёный")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--top", type=int, default=20)
    ap.add_argument("--min-ctx", type=int, default=160000)
    ap.add_argument("--out", default=str(GLM / "2026-11-19_session" / "fastest_160k_commit_2026-11-19.json"))
    a = ap.parse_args()
    sys.stdout.reconfigure(errors="backslashreplace")
    if a.selftest:
        import tempfile
        return selftest(pathlib.Path(tempfile.mkdtemp(prefix="f160-")))
    if not REPOS["strata"].is_dir():
        print(f"ОТКАЗ: нет дерева {REPOS['strata']}")
        return 2
    rows, meta = records(a.min_ctx)
    print(f"журналов {meta['files']}, строк {meta['lines']}, битых {meta['bad']}, клеток 160k+ с pp {meta['kept']}")
    if not rows:
        print("ОТКАЗ: ни одной клетки 160k+ с цифрой - проверка не состоялась")
        return 2
    table, det = resolve(rows, a.top)
    print(table)
    pathlib.Path(a.out).write_text(json.dumps(det, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"детализация: {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
