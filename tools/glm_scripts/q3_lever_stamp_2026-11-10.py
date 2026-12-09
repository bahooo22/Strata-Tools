r"""Склейка «старт движка -> набор рычагов -> pp» по всем логам ряда.

    python -X utf8 q3_lever_stamp_2026-11-10.py
    python -X utf8 q3_lever_stamp_2026-11-10.py --family ud-iq3s --since 2026-11-10

Зачем: сводка эволюции обязана публиковать ряд, снятый ОДНИМ профилем, иначе ячейки линии
несопоставимы между собой, а «ускорение x18,5» оказывается суммой фикса кода и тюнинга
профиля. Дата съёмки рычаг не различает, различает их командная строка старта в логе.

Мерка читает `harness/logs/<family>-<window>.log` и на каждый `engine started` печатает:
время, путь сборки, флаги-рычаги (`--draft-vocab`, `--att-mb`, `--mtp`, `--vram-reserve-mib`)
и признак включённого super-chunk (строка `super-chunk N x 2048` после старта), а рядом —
ближайшую `prompt`-строку с её pp/tg. Так видно, какие старты относятся к одному профилю.

`events_of` / `events` / `signature` — библиотечная часть: сводка эволюции
(`evolution_data_2026-11-10.py`) берёт из неё подпись профиля для гейта «до/после отличаются
только кодом». `signature` намеренно НЕ включает сборку: сборка — как раз тот рычаг, который
в паре обязан различаться, а рычаги обязаны совпадать.
"""
from __future__ import annotations

import argparse
import pathlib
import re

LOGS = pathlib.Path(r"C:\Projects\Strata-3060Ti\harness\logs")
WINDOWS = ["64k", "80k", "96k", "128k", "160k"]
FAMILIES = ["ud-iq3s", "heretic-q4km", "hauhaucs-iq4xs"]
START = re.compile(r"\[(strata|llama)\] (\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) engine started: (.+)$")
PROMPT = re.compile(r"prompt (\d+) tokens = .*?\(([\d.]+) tok/s\), (\d+) generated in \d+ ms \(([\d.]+) tok/s\)")
PLAIN = re.compile(r"session \d+: prompt (\d+) tokens = .*?\(([\d.]+) tok/s\), (\d+) generated in \d+ ms \(([\d.]+) tok/s\)")
SUPER = re.compile(r"super-chunk (\d+) x (\d+) tokens")
FLAG = re.compile(r"--(draft-vocab|att-mb|mtp|vram-reserve-mib|prefill|kv-type|native)\s+(\S+)")


def flags_of(cmd: str) -> dict[str, str]:
    f: dict[str, str] = {}
    for k, v in FLAG.findall(cmd):
        f[k] = "yes" if k == "native" else v
    return f


def fmt(f: dict[str, str]) -> str:
    order = ["att-mb", "draft-vocab", "mtp", "vram-reserve-mib", "prefill", "kv-type"]
    return " ".join(f"{k}={f[k]}" for k in order if k in f)


def build_tag(cmd: str) -> str:
    """Сборка как последние два сегмента пути к exe: `engine\\build-q3` против
    `engine-all\\build`. Полное имя файла ничего не различает (и там и там `strata-q36.exe`),
    а именно каталог сборки и есть признак «код до фикса / код после»."""
    parts = re.split(r"[\\/]+", cmd.split()[0])
    return "\\".join(parts[-2:-1]) if len(parts) >= 2 else cmd.split()[0]


def signature(e: dict) -> tuple:
    """Подпись ПРОФИЛЯ старта: только рычаги, без сборки. Пара «до/после» считается чистой
    ровно по ней — если подпись разошлась, измеренное отношение есть сумма двух рычагов."""
    return (tuple(sorted(e["flags"].items())), e["super"])


def events_of(lines: list[str], since: str = "") -> list[dict]:
    """Клей «старт -> рычаги -> prompt» без печати: этот же разбор нужен сборщику сводки,
    и второго парсера тех же строк в репозитории быть не должно."""
    events: list[dict] = []
    i = 0
    while i < len(lines):
        m = START.search(lines[i])
        if not m:
            i += 1
            continue
        when, cmd = m.group(2), m.group(3).strip()
        if since and when[:10] < since:
            i += 1
            continue
        # окно «start -> следующий start»: внутри него ищем super-chunk и prompt-строку
        j = i + 1
        super_chunk, ptok, pp, tg = "", None, None, None
        while j < len(lines) and not START.search(lines[j]):
            sm = SUPER.search(lines[j])
            if sm and not super_chunk:
                super_chunk = f"super={sm.group(1)}x{sm.group(2)}"
            pm = PROMPT.search(lines[j]) or PLAIN.search(lines[j])
            if pm and pm.group(3) == "256" and pp is None:
                ptok, pp, tg = int(pm.group(1)), float(pm.group(2)), float(pm.group(4))
            j += 1
        events.append({"when": when, "cmd": cmd, "build": build_tag(cmd), "flags": flags_of(cmd),
                       "super": super_chunk, "ptok": ptok, "pp": pp, "tg": tg})
        i = j
    return events


def events(family: str, window: str, since: str = "") -> list[dict]:
    """Старты одного узла ряда по имени семейства и окна (пути ищутся так же, как в `main`)."""
    eng = "llama" if "llama" in family else "strata"
    p = LOGS / f"{eng}-{family}-{window}.log"
    if not p.exists():
        for cand in sorted(LOGS.glob(f"*{family}-{window}.log")):
            p = cand
            break
    if not p.exists():
        return []
    return events_of(p.read_text(encoding="utf-8", errors="replace").splitlines(), since)


def scan(path: pathlib.Path, since: str) -> None:
    events = events_of(path.read_text(encoding="utf-8", errors="replace").splitlines(), since)
    if not events:
        print("  (нет стартов в окне дат)")
        return
    for e in events:
        print(f"    {e['when']}  {e['build']}")
        print(f"        {fmt(e['flags'])} {e['super']}")
        if e["pp"] is not None:
            print(f"        ptok={e['ptok']} pp={e['pp']} tg={e['tg']}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--family", default=",".join(FAMILIES))
    ap.add_argument("--windows", default=",".join(WINDOWS))
    ap.add_argument("--since", default="", help="отсечь старты раньше даты ГГГГ-ММ-ДД")
    a = ap.parse_args()
    for fam in [x.strip() for x in a.family.split(",") if x.strip()]:
        for w in [x.strip() for x in a.windows.split(",") if x.strip()]:
            eng = "llama" if "llama" in fam else "strata"
            p = LOGS / f"{eng}-{fam}-{w}.log" if (LOGS / f"{eng}-{fam}-{w}.log").exists() else LOGS / f"{fam}-{w}.log"
            if not p.exists():
                for cand in sorted(LOGS.glob(f"*{fam}-{w}.log")):
                    p = cand
                    break
            print(f"\n===== {p.name} =====")
            scan(p, a.since)
    return 0


if __name__ == "__main__":
    main()
