r"""Где лежит «обновлённый движок»: файлы стенда за окно сборки + на что смотрят чужие прогоны.

    python -X utf8 engine_freshness_probe_2026-11-17.py

Основание мерить: в 22:1x пользователем было сказано «сейчас собирается ллама обновление», сетка
встала на паузу, а подъём очередей в 23:01 мог снять меры уже новым exe. При этом `F:\tmp` за окно
22:00-23:15 не изменился НИ ОДНИМ файлом (мера `grid_build_coverage_2026-11-17.py`, раздел 4),
значит либо обновление легло в дерево стенда `C:\Projects\Strata-3060Ti`, либо собираемого
артефакта нет и «обновление» было прогонами/мержами.

Отвечает на три вопроса, ничего не правит:
1. Какие exe/dll/журналы в дереве стенда и в F:\tmp помечены временем 22:00-23:20.
2. На какой путь движка смотрят самые свежие чужие прогоны (имена `live1640-*`) - по шапке лога.
3. Есть ли вообще в harness/config и в командных файлах ссылка на сборку с именем 1640.
"""
from __future__ import annotations

import datetime as dt
import os
import pathlib
import re
import sys

ROOTS = [pathlib.Path(r"C:\Projects\Strata-3060Ti"), pathlib.Path(r"F:\tmp")]
PRUNE = {".git", "node_modules", ".venv", "__pycache__", ".cache", "build-x64", "out"}
SINCE = dt.datetime(2026, 11, 16, 22, 0).timestamp()
UNTIL = dt.datetime(2026, 11, 16, 23, 20).timestamp()
INTEREST = (".dll", ".exe", ".log", ".json", ".txt", ".md")


def walk_fresh(root: pathlib.Path, cap: int) -> list[tuple[float, str]]:
    hits = []
    if not root.is_dir():
        return hits
    base = str(root).count(os.sep)
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in PRUNE]
        if str(dp).count(os.sep) - base > 4:
            dn[:] = []
            continue
        for f in fn:
            if not f.lower().endswith(INTEREST):
                continue
            q = pathlib.Path(dp, f)
            try:
                m = q.stat().st_mtime
            except OSError:
                continue
            if SINCE <= m <= UNTIL:
                hits.append((m, str(q)))
    hits.sort(reverse=True)
    return hits[:cap]


def log_server_hint(p: pathlib.Path) -> str:
    """Первые строки лога прогона, где обычно печатается путь exe/порта."""
    try:
        raw = p.read_bytes()[:200_000]
    except OSError as exc:
        return "не читается: %s" % exc
    txt = raw.decode("utf-8", "replace") if raw[:2] not in (b"\xff\xfe", b"\xfe\xff") else raw.decode("utf-16", "replace")
    rx = re.compile(r"([A-Z]:\\[^\s\"'|<>]*?(?:strata-q36|strata|llama-server)\.exe)", re.I)
    seen = []
    for m in rx.finditer(txt):
        v = m.group(1)
        if v not in seen:
            seen.append(v)
    if not seen:
        ports = sorted({m.group(0) for m in re.finditer(r"\b81\d\d\b", txt)})
        return "пути exe нет; порты: %s" % (", ".join(ports[:6]) or "-")
    return " | ".join(seen[:3])


def main() -> int:
    print("== 1. свежие файлы за окно 22:00-23:20 ==")
    total = 0
    for root in ROOTS:
        hits = walk_fresh(root, 40)
        print("\n  %s: %d свежих (из них показаны самые новые)" % (root, len(hits)))
        for m, path in hits:
            print("    %s  %s" % (dt.datetime.fromtimestamp(m).strftime("%H:%M:%S"), path[:150]))
        total += len(hits)
    print("\n  всего свежих: %d" % total)

    print("\n== 2. на какой движок смотрят чужие прогоны вечера ==")
    logs_dir = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\logs")
    cands = sorted(logs_dir.glob("live16*.log"), key=lambda p: p.stat().st_mtime, reverse=True)[:8]
    if not cands:
        print("  логов live16* нет")
    for p in cands:
        print("   %s  %s" % (dt.datetime.fromtimestamp(p.stat().st_mtime).strftime("%m-%d %H:%M:%S"), p.name))
        print("        %s" % log_server_hint(p)[:220])

    print("\n== 3. где вообще встречается имя сборки 1640 ==")
    places = [pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\config"),
              pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\scripts"),
              pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\scripts")]
    for d in places:
        n = 0
        for f in sorted(d.glob("*")):
            if not f.is_file() or f.suffix.lower() not in (".json", ".bat", ".ps1", ".py", ".md"):
                continue
            try:
                txt = f.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if "1640" in txt:
                lines = [ln.strip()[:130] for ln in txt.splitlines() if "1640" in ln][:3]
                print("   %s:" % f.name)
                for ln in lines:
                    print("      %s" % ln)
                n += 1
        if n == 0:
            print("   %s: упоминаний 1640 нет" % d)
    return 0


if __name__ == "__main__":
    sys.exit(main())
