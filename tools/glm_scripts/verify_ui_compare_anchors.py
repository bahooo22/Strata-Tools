#!/usr/bin/env python3
"""Сверка якорей ui-compare.md: каждая ссылка `путь:строка` проверяется по живому дереву.

Печатает: фактическую строку дерева и строку из документа рядом, чтобы руками решить,
что править. Ничего не меняет.
Запуск: python verify_ui_compare_anchors.py [--only <подстрока>]
"""
from __future__ import annotations

import pathlib
import re
import sys

DOC = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\ui-compare.md")
ROOTS = {
    "strata": pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti"),
    "glm": pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm"),
}

# `src/foo.py:123` или `harness/gateway/server.py:178-232`
REF = re.compile(r"`([^`\s]+?\.(?:py|js|css|html|json|md|txt|cu|cpp|hpp|h|bat|sh|svelte|ts)):(\d+)(?:-(\d+))?`")
# то же без backticks, для таблиц
REF2 = re.compile(r"(?<![\w/.-])([\w./-]+\.(?:py|js|css|html|svelte|ts)):(\d+)(?:-(\d+))?(?![\w-])")


def resolve(rel: str) -> pathlib.Path | None:
    rel = rel.replace("\\", "/").lstrip("/")
    # сокращения из шапки документа (строка 13): web/ ui/ gw/
    for pre, real in (("web/", "engine/serve/web/"), ("ui/", "llama-pr/tools/ui/"),
                      ("gw/", "harness/gateway/")):
        if rel.startswith(pre):
            rel = real + rel[len(pre):]
    for root in ROOTS.values():
        p = root / rel
        if p.exists():
            return p
    # относительные пути документа часто живут в glm-дереве или в Strata-дереве глубже
    for root in ROOTS.values():
        hits = [q for q in root.rglob(pathlib.Path(rel).name) if str(q).replace("\\", "/").endswith(rel)]
        if hits:
            return hits[0]
    return None


def main() -> int:
    only = None
    if "--only" in sys.argv:
        only = sys.argv[sys.argv.index("--only") + 1]
    bad_only = "--bad" in sys.argv
    lines = DOC.read_text(encoding="utf-8", errors="replace").splitlines()
    print(f"документ: {DOC.name}, {len(lines)} строк, {DOC.stat().st_size} Б")

    checked: dict[str, list[int]] = {}
    for i, line in enumerate(lines, 1):
        for m in list(REF.finditer(line)) + list(REF2.finditer(line)):
            rel, start = m.group(1), int(m.group(2))
            if only and only not in rel:
                continue
            checked.setdefault(rel, []).append(start)

    missing_files = []
    bad_lines = []
    ok = 0
    for rel, starts in sorted(checked.items()):
        p = resolve(rel)
        if p is None:
            missing_files.append(rel)
            continue
        text = p.read_text(encoding="utf-8", errors="replace").splitlines()
        for s in starts:
            if s > len(text):
                bad_lines.append((rel, s, len(text), ""))
            else:
                ok += 1
                if not bad_only:
                    print(f"  {rel}:{s}  ({len(text)} стр.)  {text[s - 1].strip()[:110]}")
    print(f"\nсверено ссылок: {ok}, файлов в списке: {len(checked)}")
    if missing_files:
        print("ПУТИ НЕ НАЙДЕНЫ:")
        for rel in missing_files:
            print(f"  {rel}")
    if bad_lines:
        print("СТРОКА ВНЕ ДИАПАЗОНА:")
        for rel, s, n, _ in bad_lines:
            print(f"  {rel}:{s}  (в файле только {n} строк)")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
