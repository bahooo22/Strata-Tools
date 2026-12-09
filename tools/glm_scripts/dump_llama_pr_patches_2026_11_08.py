"""Полные диффы восьми файлов llama.cpp #31850 - сырьё для патчей.

    python dump_llama_pr_patches_2026_11_08.py

Зачем. Правки в PR (удаление GGML_MOE_TRACE, честный тест, common.cuh/vendors) надо отдавать
едиными .patch-файлами, а значит нужен точный контекст строк именно того коммита, на котором
ветка сейчас: f68a2d3375932561bc5a4fee25682fb329510948 (мера pr-code-targets-2026-11-08.md).
API pulls/31850/files отдаёт по каждому файлу его hunk-и с корректными номерами - сохраняем их
дословно в артефакт, чтобы патчи собирались по фактическому тексту, а не по памяти.

Только GET.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import subprocess
import sys
import time

API = "https://api.github.com"
RAW = "https://raw.githubusercontent.com"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
TMP = pathlib.Path(r"E:\tmp")
HDR = "User-Agent: strata-pr-review"
HEAD_SHA = "f68a2d3375932561bc5a4fee25682fb329510948"
OWNER = "bahooo22/llama.cpp"


def curl(url: str, dst: pathlib.Path) -> str | None:
    last = None
    for wait in (0, 2, 5, 10, 20):
        if wait:
            time.sleep(wait)
        try:
            subprocess.run(["curl", "-fsSL", "--max-time", "150", "-H", HDR, "-o", str(dst), url], check=True)
            return dst.read_text(encoding="utf-8", errors="replace")
        except subprocess.CalledProcessError as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: {url} -> curl rc {last.returncode if last else '?'}", file=sys.stderr)
    return None


def main() -> int:
    fails = 0
    files_t = curl(f"{API}/repos/ggml-org/llama.cpp/pulls/31850/files?per_page=100", TMP / "dump-31850-files.json")
    if files_t is None:
        return 2
    files = json.loads(files_t)

    lines = [f"# Диффы #31850 по файлам (head {HEAD_SHA[:12]}, снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    for f in files:
        lines.append(f"===== {f['filename']} +{f['additions']} -{f['deletions']} ({f['status']}) =====")
        lines.append(f.get("patch") or "(патча нет - слишком большой?)")
        lines.append("")
        # полный файл на head-ше - чтобы патчи собирались по дословному контексту
        body = curl(f"{RAW}/{OWNER}/{HEAD_SHA}/{f['filename']}", TMP / f"dump-{f['filename'].replace('/', '_')}")
        if body is None:
            fails += 1

    dig = "\n".join(lines) + "\n"
    out = SESS / f"llama-pr31850-diffs-{dt.date.today():%Y-%m-%d}.md"
    out.write_text(dig, encoding="utf-8")
    print(f"дайджест: {out} строк {dig.count(chr(10))} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
