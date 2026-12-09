"""Переносит скрипты и сеансовые документы в docs/.

    python import_all_to_docs.py [--dry-run]

Скрипты:
  harness/scripts/*            -> docs/scripts/harness/
  glm/scripts/* (py/bat/ps1/sh/js/mjs, без __pycache__/_superseded) -> docs/scripts/research/
Документы:
  glm/<дата>_session/**/*.md   -> docs/archive/<дата>_session/<путь>
  пропускаются чужие клоны (strata/, 108c/) и файлы, чья копия уже есть в docs/
  (сравнение по sha1 содержимого).
"""
from __future__ import annotations

import hashlib
import pathlib
import shutil
import sys

GLM = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm")
HARNESS_SCRIPTS = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\harness\scripts")
DOCS = pathlib.Path(r"E:\eXample\Documents\Source\Github\Strata-3060Ti\docs")

SCRIPT_EXT = {".py", ".bat", ".cmd", ".ps1", ".sh", ".js", ".mjs"}
SKIP_DIRS = {"__pycache__", "_superseded", ".git"}
ARCHIVE_SKIP_ROOT = {"strata", "108c"}


def sha1(path: pathlib.Path) -> str:
    h = hashlib.sha1()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def copy_file(src: pathlib.Path, dst: pathlib.Path, dry: bool) -> bool:
    if dst.exists():
        return False
    if dry:
        return True
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return True


def main() -> int:
    dry = "--dry-run" in sys.argv
    known = {sha1(p) for p in DOCS.rglob("*") if p.is_file()}

    n_scripts = 0
    for sub, src_dir in (("harness", HARNESS_SCRIPTS), ("research", GLM / "scripts")):
        for p in sorted(src_dir.rglob("*")):
            if not p.is_file() or p.suffix.lower() not in SCRIPT_EXT:
                continue
            if any(part in SKIP_DIRS for part in p.parts):
                continue
            if copy_file(p, DOCS / "scripts" / sub / p.name, dry):
                n_scripts += 1
                known.add(sha1(p))

    n_docs = 0
    for session in sorted(GLM.glob("2026-*_session")):
        for p in sorted(session.rglob("*.md")):
            rel = p.relative_to(session)
            if rel.parts and rel.parts[0] in ARCHIVE_SKIP_ROOT:
                continue
            digest = sha1(p)
            if digest in known:
                continue
            dst = DOCS / "archive" / session.name / rel
            if copy_file(p, dst, dry):
                n_docs += 1
                known.add(digest)

    print(("было бы " if dry else "") + "скриптов: %d, документов: %d" % (n_scripts, n_docs))
    return 0


if __name__ == "__main__":
    sys.exit(main())
