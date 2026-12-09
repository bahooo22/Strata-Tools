"""Существуют ли файлы, на которые ссылается шапка q36_fa.cuh, и где на самом деле include-директории.

    python check_strata_tree_paths_2026_11_08.py

Зачем. Мера pr-anchor-truth-2026-11-08.md дала: src/qwen35/qsa_prompt_attn.cu -> 404 и
prep2/fa-pilot-design.md -> 404, но первый путь я подставлял сам (ссылка в комментарии без каталога),
а второй мог жить в docs/. Прежде чем требовать от PR "правки ссылок", надо знать фактическое дерево:
  - рекурсивный git/trees pr-fa-mma и main, поиск сегментов qsa, fa, research, prep;
  - в CMakeLists.txt pr-fa-mma - строки, где у strata_qwen35 объявляются include-директории
    (комментарий ядра ссылается на "CMakeLists.txt:917", а там текст про gfx906);
  - содержимое docs/research/ в pr-fa-mma (что реально добавляет PR) против docs/ в main.
Только GET, ничего не отправляет, GPU не трогает.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import subprocess
import sys
import time

API = "https://api.github.com"
SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session")
TMP = pathlib.Path(r"E:\tmp")


def api(url: str, dst: pathlib.Path) -> dict | None:
    last = None
    for wait in (0, 2, 5, 10, 20):
        if wait:
            time.sleep(wait)
        try:
            subprocess.run(["curl", "-fsSL", "--max-time", "180", "-H", "User-Agent: strata-pr-review",
                            "-o", str(dst), url], check=True)
            return json.loads(dst.read_text(encoding="utf-8", errors="replace"))
        except Exception as e:
            last = e
    print(f"МЕРКА НЕ СНИТА: {url} -> {type(last).__name__} {last}", file=sys.stderr)
    return None


def main() -> int:
    lines = [f"# Дерево Strata против ссылок в коде (снимок {dt.datetime.now():%Y-%m-%d %H:%M})", ""]
    fails = 0

    trees = {}
    for ref in ("pr-fa-mma", "main"):
        owner = "bahooo22/Strata" if ref == "pr-fa-mma" else "Niko1221/Strata"
        d = api(f"{API}/repos/{owner}/git/trees/{ref}?recursive=1", TMP / f"tree-{ref}.json")
        if d is None:
            fails += 1
            continue
        paths = [t["path"] for t in d.get("tree", []) if t.get("type") == "blob"]
        trees[ref] = paths
        lines.append(f"- {owner}@{ref}: blob-ов {len(paths)}, обрезано: {d.get('truncated')}")

    for ref, paths in trees.items():
        for pat in (r"qsa", r"fa[-_]", r"_fa", r"research", r"prep2?/"):
            hits = [p for p in paths if re.search(pat, p)]
            lines.append(f"  {ref} /{pat}/: {len(hits)} -> {hits[:12]}")
        lines.append("")

    # CMakeLists: где include-директории strata_qwen35
    dst = TMP / "tree-cmakelists.txt"
    subprocess.run(["curl", "-fsSL", "--max-time", "120", "-H", "User-Agent: strata-pr-review", "-o", str(dst),
                    "https://raw.githubusercontent.com/bahooo22/Strata/pr-fa-mma/CMakeLists.txt"], check=True)
    cs = dst.read_text(encoding="utf-8", errors="replace").splitlines()
    inc = [(i, ln.strip()[:130]) for i, ln in enumerate(cs, 1) if "target_include_directories" in ln]
    lines.append(f"- target_include_directories в CMakeLists pr-fa-mma: {len(inc)}")
    for i, t in inc[:12]:
        lines.append(f"    {i} | {t}")
    q36 = [i for i, ln in enumerate(cs, 1) if re.search(r"strata_qwen35", ln)]
    lines.append(f"- строки со strata_qwen35: {q36[:24]} (всего {len(q36)})")
    lines.append(f"- строка 917 (ею ссылается ядро): {cs[916].strip()[:120]}")
    lines.append("")

    # docs/research что добавляет PR
    dr = sorted(p for p in trees.get("pr-fa-mma", []) if p.startswith("docs/research/"))
    dm = sorted(p for p in trees.get("main", []) if p.startswith("docs/research/"))
    lines.append(f"- docs/research в pr-fa-mma: {dr}")
    lines.append(f"- docs/research в main: {dm}")
    top = sorted(p for p in trees.get("main", []) if p.startswith("docs/") and p.count("/") == 1)
    lines.append(f"- docs/ верхнего уровня в main: {len(top)}, первые 12: {top[:12]}")

    dig = "\n".join(lines) + "\n"
    out = SESS / f"strata-tree-paths-{dt.date.today():%Y-%m-%d}.md"
    out.write_text(dig, encoding="utf-8")
    print(f"дайджест: {out} строк {dig.count(chr(10))} байт {len(dig.encode('utf-8'))} провалов {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
