#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Инвентарь git-деревьев для файлов, изменённых правкой вердикта super-chunk N=8.

Корень проекта (E:\...\Fork\gpu-unlock) .git не содержит, а рабочее дерево Страты разложено
несколькими репами: `docs/` принадлежит одному дереву, `engine/`, `engine-kit-kitall/` и
`llama.cpp/` — своим. Мера для каждого файла находит ближайший родитель с `.git`, печатает
корень репы, relative-путь и `git status --porcelain` по этому пути, чтобы коммит собирался
по именам файлов, а не `git add -A` в общее дерево.
"""
from __future__ import annotations

import pathlib
import subprocess

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti")
GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")

FILES = [REPO / "docs" / "measurements" / "grid-2026-11-11.md",
         REPO / "docs" / "measurements" / "grid-2026-11-11.en.md"]
for pair in ("full-measurement-report", "llama-fork-report", "strata-fork-report"):
    for lang in ("", ".ru"):
        name = f"{pair}{lang}.md"
        FILES.append(REPO / "docs" / "reports" / f"2026-11-11-{name}")
        FILES += [REPO / "engine" / "docs" / "research" / name,
                  REPO / "engine-kit-kitall" / "docs" / "research" / name,
                  REPO / "llama.cpp" / "bench-3060ti" / name]
FILES += [GLM / "2026-11-11_session" / "rejects.json",
          GLM / "2026-11-11_session" / "super-chunk-decision-2026-11-11.md",
          GLM / "scripts" / "rejects_row_apply_2026-11-11.py",
          GLM / "scripts" / "super_chunk_prose_apply_2026-11-11.py",
          GLM / "scripts" / "super_chunk_prose_leakcheck_2026-11-11.sh",
          GLM / "scripts" / "kitall_stamp_2026-11-11.py",
          GLM / "scripts" / "coder_grid_log_stamps_2026-11-11.py",
          GLM / "scripts" / "coder_grid_finish_2026-11-11.py"]


def git_root(p: pathlib.Path):
    d = p.parent
    while d != d.parent:
        if (d / ".git").exists():
            return d
        d = d.parent
    return None


def main() -> int:
    missing = [str(p) for p in FILES if not p.is_file()]
    if missing:
        print("[ПРОБЛЕМА] нет файлов: " + ", ".join(missing))
        return 2
    by_root: dict[str, list[pathlib.Path]] = {}
    no_root = []
    for p in FILES:
        r = git_root(p)
        if r is None:
            no_root.append(str(p))
            continue
        by_root.setdefault(str(r), []).append(p)
    for root, ps in sorted(by_root.items()):
        print(f"\n=== репа {root} ({len(ps)} файлов) ===")
        out = subprocess.run(["git", "-C", root, "status", "--porcelain", "--"] +
                             [str(p) for p in ps], capture_output=True, text=True,
                             encoding="utf-8", errors="replace")
        lines = out.stdout.splitlines()
        for line in lines:
            print("  " + line)
        print(f"  строк статуса: {len(lines)} rc={out.returncode}")
    if no_root:
        print(f"\nвне git-деревьев ({len(no_root)}):")
        for p in no_root:
            print("  " + p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
