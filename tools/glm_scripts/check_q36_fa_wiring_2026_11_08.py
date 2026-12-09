"""Предикат включения FA-пути в pr-fa-mma: по умолчанию включён или выключен.

    python check_q36_fa_wiring_2026_11_08.py

Зачем. Мера q36-fa-symbols-2026-11-08.md дала: в Niko1221/Strata@main ноль совпадений по /fa_/
и /q36_fa/, а в bahooo22/Strata@pr-fa-mma - 18 и 3. Значит FA - не ускорение существующего ядра,
а новый путь, и черновик #5467 надо формулировать как опцию с явным предикатом. Здесь снимаем:
  - где именно k_fa_prefill запускается (<<<>>> в движке);
  - какой предикат его окружает (ifdef / env / поле конфига) и каков дефолт;
  - что обещает заголовок q36_fa.cuh в комментарии про STRATA_Q36_FA_LAYER;
  - печатаем контекст строк 1150-1170, 1355-1375, 1965-2025 - там вся ветка.

Только GET. Ничего не собирает, GPU не трогает.
"""
from __future__ import annotations

import datetime as dt
import pathlib
import re
import subprocess
import sys
import time

RAW = "https://raw.githubusercontent.com"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
TMP = pathlib.Path(r"E:\tmp")

RANGES = [(1150, 1175), (1355, 1380), (1960, 2030)]


def fetch(repo: str, ref: str, path: str) -> str | None:
    url = f"{RAW}/{repo}/{ref}/{path}"
    dst = TMP / f"wire-{repo.replace('/', '_')}-{ref}-{path.replace('/', '_')}"
    last = None
    for wait in (0, 2, 5, 10):
        if wait:
            time.sleep(wait)
        try:
            subprocess.run(["curl", "-fsSL", "--max-time", "120", "-o", str(dst), url], check=True)
            return dst.read_text(encoding="utf-8", errors="replace")
        except subprocess.CalledProcessError as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: {url} -> curl rc {last.returncode if last else '?'}", file=sys.stderr)
    return None


def dump(src: list, lo: int, hi: int, lines: list, label: str) -> None:
    lines.append(f"#### {label}: строки {lo}-{hi}")
    for i in range(lo, min(hi, len(src)) + 1):
        t = src[i - 1].rstrip()
        if t.strip():
            lines.append(f"  {i:5d} | {t[:170]}")
    lines.append("")


def main() -> int:
    lines = [f"# Разводка FA-пути в pr-fa-mma (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0

    eng = fetch("bahooo22/Strata", "pr-fa-mma", "src/qwen35/q36_engine.cu")
    hdr = fetch("bahooo22/Strata", "pr-fa-mma", "src/qwen35/q36_fa.cuh")
    if eng is None or hdr is None:
        fails += 2
    else:
        es, hs = eng.splitlines(), hdr.splitlines()
        lines.append(f"движок {len(es)} строк, заголовок {len(hs)} строк\n")

        # 1. где запускается ядро
        for pat in (r"k_fa_prefill\s*<<<", r"STRATA_Q36_FA", r"getenv", r"fa_layer", r"fa_on", r"use_fa"):
            found = [i for i, ln in enumerate(es, 1) if re.search(pat, ln)]
            lines.append(f"- движок /{pat}/: {len(found)}" + (f", строки {found[:20]}" if found else ""))
        lines.append("")
        for pat in (r"k_fa_prefill", r"STRATA_Q36_FA", r"#if", r"#ifdef", r"getenv", r"constexpr bool", r"struct Args"):
            found = [i for i, ln in enumerate(hs, 1) if re.search(pat, ln)]
            lines.append(f"- заголовок /{pat}/: {len(found)}" + (f", строки {found[:20]}" if found else ""))
        lines.append("")

        # 2. предикат: строки с getenv/ifdef в движке, которые рядом с fa-строками
        fa_rows = {1158, 1160, 1162, 1163, 1360, 1362, 1363, 1369, 1970, 1971, 1972, 1973, 1974, 1982, 2016, 2019}
        for lo, hi in RANGES:
            dump(es, lo, hi, lines, "движок")
        lines.append(f"- строки движка с fa-маркером: {sorted(fa_rows)}\n")

        # 3. заголовок: первые 60 строк (шапка и договорённости) + область предиката
        dump(hs, 1, 60, lines, "заголовок шапка")
        dump(hs, 120, 145, lines, "заголовок ядро")

    dig = "\n".join(lines) + "\n"
    dst = SESS / f"q36-fa-wiring-{dt.date.today():%Y-%m-%d}.md"
    dst.write_text(dig, encoding="utf-8")
    print(f"дайджест: {dst} строк {dig.count(chr(10))} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
