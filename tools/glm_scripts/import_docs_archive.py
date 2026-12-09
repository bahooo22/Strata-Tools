"""Переносит исторические отчёты из glm/ в docs/ с шапкой-источником.

    python import_docs_archive.py [--check]

Копирует только перечисленные пары (источник в glm/, цель в docs/), не перезаписывая
существующий файл без --force. --check печатает список и ничего не пишет.
"""
from __future__ import annotations

import pathlib
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
DOCS = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\docs")

# (источник относительно glm/, цель относительно docs/, дата)
PAIRS = [
    ("2026-10-28_session/strata-source-analysis.md", "research/strata-source-analysis-2026-10-28.md", "2026-10-28"),
    ("2026-10-28_session/long-context.md", "research/long-context-2026-10-28.md", "2026-10-28"),
    ("2026-10-31_session/strata-window-ladder.md", "measurements/window-ladder-2026-10-31.md", "2026-10-31"),
    ("2026-10-31_session/matrix-qwen35moe.md", "research/matrix-qwen35moe-2026-10-31.md", "2026-10-31"),
    ("2026-10-31_session/upstream-v028-rebase.md", "research/upstream-v028-rebase-2026-10-31.md", "2026-10-31"),
    ("2026-11-01_session/kv-types-q36.md", "measurements/kv-types-q36-2026-11-01.md", "2026-11-01"),
    ("2026-11-01_session/strata-mtp-16k.md", "measurements/mtp-16k-2026-11-01.md", "2026-11-01"),
    ("2026-11-01_session/llama-mtp-q5.md", "measurements/llama-mtp-q5-2026-11-01.md", "2026-11-01"),
    ("2026-11-02_session/temp0-determinism.md", "measurements/temp0-determinism-2026-11-02.md", "2026-11-02"),
    ("2026-11-02_session/pr2-optimizations.md", "reports/pr2-optimizations-2026-11-02.md", "2026-11-02"),
    ("2026-11-04_session/control-runs-04.11.md", "reports/control-runs-2026-11-04.md", "2026-11-04"),
    ("2026-11-04_session/master-validation-04.11.md", "reports/master-validation-2026-11-04.md", "2026-11-04"),
    ("2026-11-04_session/upstream-highlights-measurements.md", "reports/upstream-highlights-measurements-2026-11-04.md", "2026-11-04"),
    ("2026-11-04_session/wave3-decision.md", "reports/wave3-decision-2026-11-04.md", "2026-11-04"),
    ("2026-11-04_session/live-context-window-053.md", "measurements/live-context-window-053-2026-11-04.md", "2026-11-04"),
]

HEADER = ("<!-- Архивный перенос: glm/{src} ({date}). Документ оставлен как есть;\n"
          "     актуальные выводы — в report-документах и measurements/grid-2026-11-07. -->\n\n")


def main() -> int:
    check = "--check" in sys.argv
    force = "--force" in sys.argv
    missing = 0
    for src, dst, date in PAIRS:
        sp = GLM / src
        dp = DOCS / dst
        if not sp.exists():
            print("НЕТ ИСТОЧНИКА: %s" % sp)
            missing += 1
            continue
        if dp.exists() and not force:
            print("уже есть: %s" % dp.relative_to(DOCS))
            continue
        text = HEADER.format(src=src, date=date) + sp.read_text(encoding="utf-8", errors="replace")
        if check:
            print("скопировал бы: %s -> %s" % (src, dst))
            continue
        dp.parent.mkdir(parents=True, exist_ok=True)
        dp.write_text(text, encoding="utf-8", newline="\n")
        print("скопировано: %s -> %s" % (src, dst))
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
