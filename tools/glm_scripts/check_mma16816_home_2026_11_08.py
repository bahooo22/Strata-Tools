"""Откуда скопирован mma16816 и в какой цели сборки на самом деле лежит q36_fa.cuh.

    python check_mma16816_home_2026_11_08.py

Зачем. Шапка q36_fa.cuh:9 утверждает, что "that file's mma16816 (qsa_prompt_attn.cu:57-72) is copied
verbatim", но src/qwen35/qsa_prompt_attn.cu отдаёт 404, а по дереву pr-fa-mma с "qsa" в имени есть
только bench/qsa_prompt_attn_sm70_bench.cpp и bench/gfx906_qsa_query_swizzle_probe.cpp. Если mma16816
живёт в bench-файле, то ссылку надо перевести на него - иначе ревьюер не найдёт "verbatim"-источник.
Второе: строки 41-42 шапки говорят, что файл "NOT IN ANY BUILD TARGET" и его никто не включает, хотя
q36_engine.cu:31 его включает. Печатаем блок CMakeLists со strata_qwen35 (921-932) и проверяем,
упомянут ли q36_fa.cuh в каком-либо CMakeLists репозитория.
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

FILES = {
    "bench/qsa_prompt_attn_sm70_bench.cpp": "bahooo22/Strata/pr-fa-mma",
    "bench/gfx906_qsa_query_swizzle_probe.cpp": "bahooo22/Strata/pr-fa-mma",
    "CMakeLists.txt": "bahooo22/Strata/pr-fa-mma",
    "src/qwen35/CMakeLists.txt": "bahooo22/Strata/pr-fa-mma",
    "docs/AMD_HIP.md": "Niko1221/Strata/main",
}


def fetch(url: str, dst: pathlib.Path) -> str | None:
    last = None
    for wait in (0, 2, 5, 10):
        if wait:
            time.sleep(wait)
        try:
            subprocess.run(["curl", "-fsSL", "--max-time", "120", "-H", "User-Agent: strata-pr-review",
                            "-o", str(dst), url], check=True)
            return dst.read_text(encoding="utf-8", errors="replace")
        except subprocess.CalledProcessError as e:
            last = e
    print(f"нет файла: {url} (curl rc {last.returncode if last else '?'})", file=sys.stderr)
    return None


def main() -> int:
    lines = [f"# mma16816 и цель сборки q36_fa (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    missing = 0
    for p, ref in FILES.items():
        txt = fetch(f"{RAW}/{ref}/{p}", TMP / f"home-{p.replace('/', '_')}")
        if txt is None:
            missing += 1
            lines.append(f"- {p} @ {ref}: файла нет (404)")
            continue
        src = txt.splitlines()
        lines.append(f"- {p} @ {ref}: {len(src)} строк, {len(txt.encode('utf-8'))} байт")
        for pat in (r"mma16816", r"__hfma2|mma\.sync", r"q36_fa"):
            hits = [i for i, ln in enumerate(src, 1) if re.search(pat, ln)]
            if hits:
                lines.append(f"    /{pat}/: {len(hits)} стрки {hits[:10]}")
        # блок с определением mma16816
        d = [i for i, ln in enumerate(src, 1) if re.search(r"\bmma16816\b\s*\(", ln)]
        if d:
            lo, hi = max(1, d[0] - 3), min(len(src), d[0] + 18)
            lines.append(f"    определение/использование mma16816 начинается с {d[0]}:")
            for i in range(lo, hi + 1):
                lines.append(f"      {i:5d} | {src[i-1].rstrip()[:150]}")
        lines.append("")

    cm = TMP / "home-CMakeLists.txt"
    if cm.exists():
        cs = cm.read_text(encoding="utf-8", errors="replace").splitlines()
        lines.append("#### CMakeLists.txt pr-fa-mma, строки 910-945")
        for i in range(910, min(945, len(cs)) + 1):
            if cs[i - 1].strip():
                lines.append(f"  {i:5d} | {cs[i-1].rstrip()[:160]}")
    dig = "\n".join(lines) + "\n"
    out = SESS / f"mma16816-home-{dt.date.today():%Y-%m-%d}.md"
    out.write_text(dig, encoding="utf-8")
    print(f"дайджест: {out} строк {dig.count(chr(10))} байт {len(dig.encode('utf-8'))} отсутствующих {missing}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
