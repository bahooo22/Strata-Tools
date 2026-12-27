"""W25: снимает PATCH.diff из рабочего дерева (git diff по коду + целые новые файлы).

Вызов:  python -X utf8 F:/tmp/w25_patch.py <WORKTREE> <OUT_DIFF>
"""
import subprocess
import sys

WORKTREE, OUT = sys.argv[1], sys.argv[2]
MOD = [
    "engine/cmake/strata_gpu_engine.cmake",
    "engine/src/qwen35/q36_engine.cu",
    "engine/src/program/generate.cpp",
    "engine/src/nemotron/gpu/init.cu",
    "engine/src/nemotron/gpu/internal.hpp",
    "engine/src/nemotron/serve/serve.cpp",
    "engine/src/nemotron/http/server.cpp",
    "docs/TERMINAL.md",
]
NEW = [
    "engine/include/strata/core/feature_ledger.hpp",
    "engine/src/core/feature_ledger.cpp",
    "engine/tests/core/feature_ledger_test.cpp",
    "docs/FEATURE-MAP.md",
    "docs/FEATURE-MAP.auto.md",
]

parts = [subprocess.run(["git", "diff", "--"] + MOD, cwd=WORKTREE, capture_output=True, text=True).stdout]
for f in NEW:
    r = subprocess.run(["git", "diff", "--no-index", "--", "/dev/null", f], cwd=WORKTREE,
                       capture_output=True, text=True)
    parts.append(r.stdout)
open(OUT, "w", encoding="utf-8", newline="\n").write("".join(parts))
n = sum(1 for _ in open(OUT, encoding="utf-8"))
files = sum(1 for line in open(OUT, encoding="utf-8") if line.startswith("diff --git "))
print("PATCH.diff: files=%d lines=%d" % (files, n))
