#!/usr/bin/env python3
"""Машинная проверка инвариантов раскладки (каталог — фича, файл — часть).

Вызов:
  python refactor_lint.py --config <карта.json> [--repo-root <корень>] [--strict-headers]
  python refactor_lint.py            # встроенный конфиг для engine/src/nemotron

Правила:
  R1 каталог = фича: у каждого каталога-фичи есть публичный вход из конфига.
  R2 зависимости вниз: рёбра include между каталогами только из белого списка;
     внутренности каталога (`internal.hpp`, `*.cuh`, `*.inc`) не покидают каталог.
  R3 роли файлов: `.hpp`/`.cuh`/`internal.hpp` имеют `#pragma once`; `*.cuh`/`*.inc`
     включаются ровно одним `.cu` своей фичи (или из allowlist общего файла).
  R4 нет циклов в графе каталогов.
  R5 шапка файла `// <фича>: <часть>` (первая строка).
  R6 каждый файл каталога перечислен в LAYOUT.md.
  R7 в корне каталога нет файлов вне списка entries.
  R8 informational: части > 600 строк (порог дробления).

Код выхода: 0 — LINT OK; 1 — есть нарушения; 2 — ошибка входа.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

INCLUDE_RE = re.compile(r'^\s*#\s*include\s+"([^"]+)"')
PRAGMA_RE = re.compile(r"^\s*#\s*pragma\s+once\b", re.MULTILINE)
HEADER_RE_TMPL = r"^//\s*{feature}\s*:"
LAYOUT_MENTION_RE = re.compile(r"[A-Za-z0-9_./-]+\.[A-Za-z0-9]+")

DEFAULT_CONFIG = {
    "root": "engine/src/nemotron",
    "entries": ["nemotron_engine.hpp", "LAYOUT.md"],
    "features": {
        "geometry": {"entry": "geometry.hpp"},
        "tensor": {"entry": "tensor.hpp"},
        "weights": {"entry": "weights.hpp"},
        "forward": {"entry": "forward.hpp"},
        "tokenizer": {"entry": "tokenizer.hpp"},
        "serve": {"entry": "serve.hpp"},
        "cli": {"entry": "main.cpp"},
        "http": {"entry": "http.hpp"},
        "gpu": {"entry": "gpu.hpp"},
    },
    "edges": [
        ["cli", "<root>"],
        ["cli", "serve"], ["cli", "http"], ["cli", "gpu"], ["cli", "forward"],
        ["cli", "tokenizer"], ["cli", "geometry"], ["cli", "weights"],
        ["http", "gpu"], ["http", "tokenizer"], ["http", "geometry"], ["http", "weights"],
        ["gpu", "geometry"], ["gpu", "weights"], ["gpu", "tensor"],
        ["forward", "geometry"], ["forward", "weights"], ["forward", "tensor"],
        ["serve", "gpu"], ["serve", "tokenizer"], ["serve", "geometry"], ["serve", "weights"],
        ["tokenizer", "geometry"],
        ["weights", "geometry"],
    ],
    "shared_include_allowlist": [],
    "cuh_single_includer_allowlist": [],
    "layout": "engine/src/nemotron/LAYOUT.md",
    "line_threshold": 600,
}


def read_text(path: Path) -> str:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="replace")
    return raw.decode("utf-8", errors="replace")


def includes_of(path: Path) -> list[str]:
    return [m.group(1).replace("\\", "/") for m in
            (INCLUDE_RE.match(line) for line in read_text(path).splitlines()) if m]


class Linter:
    def __init__(self, config: dict, repo_root: Path):
        self.config = config
        self.repo_root = repo_root
        self.root = (repo_root / config["root"]).resolve()
        self.problems: list[tuple[str, str]] = []
        self.notes: list[str] = []

    def problem(self, rule: str, msg: str) -> None:
        self.problems.append((rule, msg))

    def note(self, msg: str) -> None:
        self.notes.append(msg)

    def files(self) -> list[Path]:
        return sorted(p for p in self.root.rglob("*") if p.is_file())

    def rel(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.repo_root).as_posix()
        except ValueError:
            return path.as_posix()

    def feature_of(self, path: Path) -> str | None:
        parts = path.resolve().relative_to(self.root).parts
        if len(parts) <= 1:
            return None
        return parts[0]

    # R1 каталог = фича с публичным входом
    def check_features(self) -> None:
        dirs = sorted(p for p in self.root.iterdir() if p.is_dir())
        known = set(self.config["features"])
        for d in dirs:
            if d.name not in known:
                self.problem("R1", f"каталог `{d.name}` не описан в конфиге (нет фичи)")
                continue
            entry = self.config["features"][d.name].get("entry")
            if not entry or not (d / entry).is_file():
                self.problem("R1", f"фича `{d.name}`: публичный вход `{entry}` отсутствует")
        for name in self.config["features"]:
            if not (self.root / name).is_dir():
                self.problem("R1", f"в конфиге есть фича `{name}`, но каталога нет")

    # R7 файлы в корне вне entries
    def check_root_files(self) -> None:
        allow = set(self.config["entries"])
        for p in self.root.iterdir():
            if p.is_file() and p.name not in allow:
                self.problem("R7", f"файл `{p.name}` в корне вне списка entries")

    # R2/R3/R4: рёбра, внутренности, циклы
    def check_edges(self) -> None:
        by_basename: dict[str, list[Path]] = defaultdict(list)
        for f in self.files():
            by_basename[f.name].append(f)

        catalog_edges: set[tuple[str, str]] = set()
        allowed = {tuple(e) for e in self.config["edges"]}
        for f in self.files():
            feat = self.feature_of(f) or "<root>"
            for inc in includes_of(f):
                base = inc.split("/")[-1]
                resolved = by_basename.get(base, [])
                if len(resolved) > 1:
                    self.problem("R3", f"`{self.rel(f)}`: include `{inc}` неоднозначен "
                                       f"({', '.join(self.rel(r) for r in resolved)})")
                    continue
                if not resolved:
                    if inc.startswith("../") and inc not in self.config["shared_include_allowlist"]:
                        self.problem("R2", f"`{self.rel(f)}`: внешний include `{inc}` не в allowlist")
                    continue
                target = resolved[0]
                tfeat = self.feature_of(target) or "<root>"
                if feat != tfeat and (feat, tfeat) not in allowed:
                    self.problem("R2", f"ребро `{feat}` -> `{tfeat}` "
                                       f"(`{inc}` в `{self.rel(f)}`) не в белом списке")
                if feat != tfeat:
                    catalog_edges.add((feat, tfeat))

                # внутренности не покидают каталог
                if target.name in ("internal.hpp",) or target.suffix in (".cuh", ".inc"):
                    if feat != tfeat:
                        self.problem("R2", f"внутренность `{target.name}` каталога `{tfeat}` "
                                           f"включена из `{self.rel(f)}` (каталог `{feat}`)")

        # R3: .cuh/.inc включаются ровно одним .cu
        includers: dict[Path, list[Path]] = defaultdict(list)
        for f in self.files():
            for inc in includes_of(f):
                base = inc.split("/")[-1]
                for cand in by_basename.get(base, []):
                    if cand.suffix in (".cuh", ".inc"):
                        includers[cand].append(f)
        for cand, incs in includers.items():
            if cand.name in self.config["cuh_single_includer_allowlist"]:
                continue
            if len(incs) != 1:
                self.problem("R3", f"`{cand.name}` включён {len(incs)} раз: "
                                   f"{', '.join(self.rel(i) for i in incs)} (нужен ровно один .cu)")
            elif incs[0].suffix != ".cu":
                self.problem("R3", f"`{cand.name}` включён из `{self.rel(incs[0])}`, а не из .cu")

        # R3: pragma once
        for f in self.files():
            if f.suffix in (".hpp", ".cuh") or f.name == "internal.hpp":
                if not PRAGMA_RE.search(read_text(f)):
                    self.problem("R3", f"`{self.rel(f)}`: нет `#pragma once`")

        # R4 циклы
        graph: dict[str, set[str]] = defaultdict(set)
        for a, b in catalog_edges:
            graph[a].add(b)
        color: dict[str, int] = {}

        def dfs(node: str) -> list[str] | None:
            color[node] = 1
            for nxt in sorted(graph[node]):
                if color.get(nxt, 0) == 1:
                    return [node, nxt]
                if color.get(nxt, 0) == 0:
                    found = dfs(nxt)
                    if found:
                        return found
            color[node] = 2
            return None

        for node in sorted(graph):
            if color.get(node, 0) == 0:
                cycle = dfs(node)
                if cycle:
                    self.problem("R4", f"цикл в графе каталогов: {' → '.join(cycle)}")

    # R5 шапка файла
    def check_headers(self, strict: bool) -> None:
        for f in self.files():
            feat = self.feature_of(f)
            if feat is None:
                continue
            first = read_text(f).splitlines()
            if not first:
                self.problem("R5", f"`{self.rel(f)}`: пустой файл")
                continue
            pattern = HEADER_RE_TMPL.format(feature=re.escape(feat))
            if not re.match(pattern, first[0]):
                msg = (f"`{self.rel(f)}`: шапка `{first[0][:60]}` не соответствует "
                       f"`// {feat}: <часть>`")
                if strict:
                    self.problem("R5", msg)
                else:
                    self.note(msg)

    # R6 LAYOUT.md
    def check_layout(self) -> None:
        layout_rel = self.config.get("layout")
        if not layout_rel:
            return
        layout_path = (self.repo_root / layout_rel).resolve()
        if not layout_path.is_file():
            self.problem("R6", f"LAYOUT.md не найден: {layout_rel}")
            return
        text = read_text(layout_path)
        mentioned = set(LAYOUT_MENTION_RE.findall(text))
        for f in self.files():
            if f.suffix.lower() == ".md":
                continue
            name = f.name
            path_str = self.rel(f)
            if name in mentioned or path_str in mentioned:
                continue
            self.problem("R6", f"`{path_str}` не перечислен в LAYOUT.md")

    # R8 порог дробления
    def check_threshold(self) -> None:
        limit = int(self.config.get("line_threshold", 600))
        for f in self.files():
            if f.suffix not in (".cu", ".cuh", ".cpp"):
                continue
            n = len(read_text(f).splitlines())
            if n > limit:
                self.note(f"`{self.rel(f)}`: {n} строк > порога {limit} (кандидат на резку)")

    def run(self, strict_headers: bool) -> int:
        if not self.root.is_dir():
            print(f"ERROR: каталог не найден: {self.root}")
            return 2
        print(f"КАРТА: {self.root} ({len(self.files())} файлов)")
        self.check_features()
        self.check_root_files()
        self.check_edges()
        self.check_headers(strict_headers)
        self.check_layout()
        self.check_threshold()
        for rule, msg in self.problems:
            print(f"LINT {rule}: {msg}")
        for msg in self.notes:
            print(f"NOTE: {msg}")
        if self.problems:
            print(f"LINT FAIL ({len(self.problems)} нарушений, {len(self.notes)} заметок)")
            return 1
        print(f"LINT OK (0 нарушений, {len(self.notes)} заметок)")
        return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Инварианты раскладки кода")
    ap.add_argument("--config", help="JSON-карта раскладки")
    ap.add_argument("--repo-root", default=None, help="корень репозитория (по умолчанию: вывод --config вверх)")
    ap.add_argument("--strict-headers", action="store_true", help="шапка файла — ошибка, а не заметка")
    args = ap.parse_args(argv)

    if args.config:
        config = json.loads(Path(args.config).read_text(encoding="utf-8"))
        repo_root = Path(args.repo_root) if args.repo_root else Path(args.config).resolve().parent
    else:
        config = DEFAULT_CONFIG
        repo_root = Path(args.repo_root) if args.repo_root else None
        if repo_root is None:
            print("ERROR: без --config нужен --repo-root")
            return 2

    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    return Linter(config, repo_root.resolve()).run(args.strict_headers)


if __name__ == "__main__":
    sys.exit(main())