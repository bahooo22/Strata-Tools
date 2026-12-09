#!/usr/bin/env python3
"""Контекст ui-compare.md вокруг спорных якорей + соседи строки в дереве, чтобы руками выбрать верную координату.

Запуск: python ui_anchor_context.py [смещение_строк_по_умолчанию=6] [--gw]
--gw: голые имена (app.js, index.html, style.css, server.py, writer.py ...) разрешать в
harness/gateway/, а не в docs/ - в gateway-абзацах документ пишет короткое имя после того,
как одинжды назвал его через `gw/`.
"""
import pathlib
import re
import sys

DOC = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\ui-compare.md")
BAD = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-08_session\ui-compare-anchors-bad-2.log")
TREE = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti")
PRE = {"web/": "engine/serve/web/", "ui/": "llama-pr/tools/ui/", "gw/": "harness/gateway/"}
GW = "--gw" in sys.argv


def resolve(rel):
    rel = rel.replace("\\", "/")
    for p, r in PRE.items():
        if rel.startswith(p):
            rel = r + rel[len(p):]
    if "/" not in rel and GW:
        cands = [TREE / "harness" / "gateway" / "web" / rel, TREE / "harness" / "gateway" / rel,
                 TREE / "harness" / rel, TREE / "docs" / rel]
    else:
        cands = [TREE / rel, TREE / "docs" / rel, TREE / "engine" / rel,
                 TREE / "harness" / rel,
                 TREE / "engine" / "third_party" / "llama.cpp" / rel, TREE / "llama-pr" / rel]
    for cand in cands:
        if cand.is_file():
            return cand
    return None


def main():
    pad = int(sys.argv[1]) if len(sys.argv) > 1 else 6
    dlines = DOC.read_text(encoding="utf-8").splitlines()
    rows = []
    for ln in BAD.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\S+\s+(\S+)\s+md:(\d+)", ln)
        if m:
            rows.append((m.group(1), int(m.group(2))))
    print(f"спорных якорей: {len(rows)}\n")
    for anchor, mdn in rows:
        print("=" * 100)
        print(f"ЯКОРЬ {anchor}  на строке документа {mdn}")
        lo, hi = max(0, mdn - 1 - pad), min(len(dlines), mdn + pad)
        print("--- контекст документа ---")
        for i in range(lo, hi):
            mark = ">>" if i == mdn - 1 else "  "
            print(f"{mark} {i+1:4d}| {dlines[i][:190]}")
        rel = anchor.rsplit(":", 1)[0]
        p = resolve(rel)
        n = int(anchor.rsplit(":", 1)[1])
        print(f"--- дерево: {p} ---" if p else "--- дерево: ФАЙЛ НЕ НАЙДЕН ---")
        if p:
            t = p.read_text(encoding="utf-8", errors="replace").splitlines()
            print(f"    всего строк: {len(t)}")
            for i in range(max(0, n - 1 - 3), min(len(t), n + 3)):
                mark = ">>" if i == n - 1 else "  "
                print(f"{mark} {i+1:5d}| {t[i][:150]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
