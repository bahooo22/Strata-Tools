#!/usr/bin/env python3
"""Карта связей: кто кого включает и кто ссылается на пути (CMake, tools, docs).

Вызов:
  python refactor_map.py --repo-root <корень репозитория> --target engine/src/nemotron
                         [--target engine/src/kernels/cuda] [--out <файл отчёта>]
                         [--mode {inventory,graph,both}]

inventory — по каждому файлу цели: строки, кто включает (include), кто ссылается на путь (cmake/tools/docs).
graph     — рёбра включений внутри цели (файл -> файлы, которые он включает) с разрешением по basename.

Код выхода: 0 — отчёт снят; 2 — ошибка входа.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

TEXT_EXTS = {
    ".cu", ".cuh", ".cpp", ".hpp", ".h", ".hh", ".inc", ".cmake", ".txt", ".py",
    ".md", ".json", ".sh", ".bat", ".ps1", ".yml", ".yaml", ".mk",
}
SKIP_DIRS = {".git", "third_party", "node_modules", "__pycache__", ".vs", "build", "out"}
MAX_FILE_BYTES = 3 * 1024 * 1024
INCLUDE_RE = re.compile(r'^\s*#\s*include\s+"([^"]+)"')
INCLUDE_SYS_RE = re.compile(r"^\s*#\s*include\s+<([^>]+)>")


def iter_files(root: Path):
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in TEXT_EXTS:
            continue
        try:
            if path.stat().st_size > MAX_FILE_BYTES:
                continue
        except OSError:
            continue
        yield path


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="replace")
    return raw.decode("utf-8", errors="replace")


def collect_targets(repo_root: Path, targets: list[str]) -> list[Path]:
    files: list[Path] = []
    for target in targets:
        base = (repo_root / target).resolve()
        if not base.exists():
            print(f"ERROR: цель не найдена: {base}")
            sys.exit(2)
        if base.is_file():
            files.append(base)
            continue
        files.extend(sorted(p for p in base.rglob("*") if p.is_file()
                            and p.suffix.lower() in TEXT_EXTS
                            and not any(part in SKIP_DIRS for part in p.parts)))
    seen = set()
    unique = []
    for f in files:
        if f not in seen:
            seen.add(f)
            unique.append(f)
    return unique


def rel(path: Path, repo_root: Path) -> str:
    try:
        return path.resolve().relative_to(repo_root).as_posix()
    except ValueError:
        return path.as_posix()


def line_count(path: Path) -> int:
    return len(read_text(path).splitlines())


def build_inventory(repo_root: Path, targets_files: list[Path]) -> str:
    index = {}
    for path in iter_files(repo_root):
        index[rel(path, repo_root)] = read_text(path)

    out = ["# Карта связей", ""]
    out.append(f"Корень репозитория: `{repo_root}`")
    out.append(f"Файлов в индексе ссылок: {len(index)}")
    out.append("")
    out.append("| файл | строк | включается из | ссылки в cmake | ссылки в tools | прочие ссылки |")
    out.append("|---|---|---|---|---|---|")
    for target in targets_files:
        key = rel(target, repo_root)
        name = target.name
        stem = target.stem
        includers = []
        cmake_refs = []
        tool_refs = []
        other_refs = []
        for other_key, text in index.items():
            if other_key == key:
                continue
            other_path = Path(other_key)
            hit_include = False
            hit_path = False
            for line in text.splitlines():
                m = INCLUDE_RE.match(line)
                if m:
                    inc = m.group(1)
                    if inc == name or inc.endswith("/" + name) or inc.replace("\\", "/") == key:
                        hit_include = True
                        break
                if key in line.replace("\\", "/") or (stem != name and name in line):
                    hit_path = True
            if not hit_include and not hit_path:
                continue
            parts = other_path.parts
            if hit_include:
                includers.append(other_key)
            elif any(p in ("cmake",) or other_key.startswith("cmake/") or other_key == "CMakeLists.txt"
                     for p in parts) or other_key.endswith(".cmake") or other_key == "CMakeLists.txt":
                cmake_refs.append(other_key)
            elif parts and parts[0] == "tools":
                tool_refs.append(other_key)
            else:
                other_refs.append(other_key)
        n_lines = line_count(target)
        out.append(f"| `{key}` | {n_lines} | {', '.join('`%s`' % x for x in includers) or '—'} "
                   f"| {', '.join('`%s`' % x for x in cmake_refs) or '—'} "
                   f"| {', '.join('`%s`' % x for x in tool_refs) or '—'} "
                   f"| {', '.join('`%s`' % x for x in other_refs) or '—'} |")
    out.append("")
    return "\n".join(out)


def build_graph(repo_root: Path, targets_files: list[Path]) -> str:
    by_basename: dict[str, list[Path]] = {}
    for f in targets_files:
        by_basename.setdefault(f.name, []).append(f)

    out = ["# Граф включений внутри цели", ""]
    edges = []
    for target in targets_files:
        text = read_text(target)
        deps = []
        for line in text.splitlines():
            m = INCLUDE_RE.match(line)
            if not m:
                continue
            inc = m.group(1).replace("\\", "/")
            base = inc.split("/")[-1]
            resolved = by_basename.get(base, [])
            if len(resolved) == 1:
                deps.append((inc, rel(resolved[0], repo_root)))
            elif len(resolved) > 1:
                deps.append((inc, "AMBIGUOUS: " + ", ".join(rel(r, repo_root) for r in resolved)))
            else:
                deps.append((inc, "EXTERNAL"))
        out.append(f"## `{rel(target, repo_root)}` ({len(deps)} локальных include)")
        for inc, resolved in deps:
            out.append(f"- `{inc}` → {resolved}")
        out.append("")
        edges.append((rel(target, repo_root), [r for _, r in deps]))
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Карта связей репозитория")
    ap.add_argument("--repo-root", required=True, help="корень репозитория (содержит engine/)")
    ap.add_argument("--target", action="append", required=True,
                    help="каталог или файл внутри repo-root (можно несколько)")
    ap.add_argument("--mode", choices=("inventory", "graph", "both"), default="both")
    ap.add_argument("--out", help="файл отчёта (по умолчаниюstdout)")
    args = ap.parse_args(argv)

    repo_root = Path(args.repo_root).resolve()
    if not repo_root.is_dir():
        print(f"ERROR: корень не найден: {repo_root}")
        return 2
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
    targets_files = collect_targets(repo_root, args.target)
    print(f"Целей: {len(targets_files)} файлов")

    chunks = []
    if args.mode in ("inventory", "both"):
        chunks.append(build_inventory(repo_root, targets_files))
    if args.mode in ("graph", "both"):
        chunks.append(build_graph(repo_root, targets_files))
    report = "\n".join(chunks)

    if args.out:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(report + "\n", encoding="utf-8")
        print(f"ОТЧЁТ записан: {args.out}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    sys.exit(main())