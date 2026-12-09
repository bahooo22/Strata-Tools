"""Закрепление снимка копии docs для числовой приёмки #80.

Снимает ВСЁ дерево копии (docs/ и inputs/) плюс файлы корпуса, лежащие вне docs/, и inputs/.
Нужен потому, что исполнитель правит то же дерево во время моих прогонов, и без пина базовая
точка плывёт между замерами.

Фильтр по расширениям здесь запрещён: скоринг читает тело каждого корпуса-файла с диска
(`read_body`), поэтому пропуск `.bat`/`.ps1`/`.sh`/`.mmd`/`.patch` тихо меняет число тегов на
пине. Первый пин (`docs-tags-pin-A`, whitelist из пяти расширений) недосчитался 150 файлов
корпуса, и снятые на нём 43 пути разошлись с живым деревом. Режим `--verify` меряет это явно:
сколько путей корпуса из data.js не имеют файла в снимке.

Вызов:
    python -X utf8 pin_docs_snapshot_2026-11-30.py SRC DOCS_REL PIN
    python -X utf8 pin_docs_snapshot_2026-11-30.py --verify PIN
где SRC = корень task-копии (содержит docs/ и inputs/), DOCS_REL = "docs",
PIN = каталог снимка. Печатает manifest (mtime/размер/SHA) в PIN/MANIFEST.txt.
"""

import hashlib
import json
import os
import shutil
import sys
import time
from pathlib import Path

SKIP_NAMES = {"node_modules", "__pycache__", ".git", ".pytest_cache", ".mypy_cache"}
SKIP_SUFFIXES = {".pyc", ".pyo"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]


def wanted(rel: Path) -> bool:
    if any(part in SKIP_NAMES for part in rel.parts):
        return False
    return rel.suffix.lower() not in SKIP_SUFFIXES


def corpus_paths(docs_dir: Path):
    """Пути корпуса из window.STRATA_DOCS — именно их тело читает скоринг."""
    text = (docs_dir / "data.js").read_text(encoding="utf-8")
    start = text.find("window.STRATA_DOCS")
    if start < 0:
        raise SystemExit("PIN FAILED: в data.js нет блока window.STRATA_DOCS")
    arr = text.find("[", start)
    recs, _ = json.JSONDecoder().raw_decode(text[arr:])
    return [r["path"] for r in recs if isinstance(r, dict) and r.get("path")]


def verify(pin: Path) -> int:
    """Недоснятым считается только то, что есть в источнике: отсутствие файла в самом корпусе
    (17 путей ../engine в живом дереве) — факт корпуса, а не дефект снимка."""
    docs = pin / "docs"
    if not (docs / "data.js").is_file():
        print("VERIFY FAILED: в снимке нет docs/data.js")
        return 2
    paths = corpus_paths(docs)
    absent_source, not_pinned = [], []
    for p in paths:
        if os.path.isfile(os.path.normpath(os.path.join(docs, p))):
            continue
        marker = (pin / "CORPUS.txt")
        had = ""
        if marker.is_file():
            for line in marker.read_text(encoding="utf-8").splitlines():
                if line.split("\t")[0] == p:
                    had = line.split("\t")[-1]
                    break
        (not_pinned if had == "есть" else absent_source).append(p)
    print("путей корпуса: %d ; в снимке нет файла: %d (из них недоснято: %d, нет и в источнике: %d)"
          % (len(paths), len(not_pinned) + len(absent_source), len(not_pinned), len(absent_source)))
    for p in not_pinned[:10]:
        print("   НЕДОСНЯТО: " + p)
    print("VERIFY %s" % ("OK" if not not_pinned else "PIN НЕВЕРЕН"))
    return 0 if not not_pinned else 1


def main(argv: list[str]) -> int:
    if len(argv) == 3 and argv[1] == "--verify":
        return verify(Path(argv[2]))
    if len(argv) != 4:
        print(__doc__)
        return 2
    src, docs_rel, pin = Path(argv[1]), argv[2], Path(argv[3])
    root, inputs = src / docs_rel, src / "inputs"
    if not root.is_dir():
        print(f"PIN FAILED: нет {root}")
        return 2
    pin.mkdir(parents=True, exist_ok=True)
    rows, copied, skipped = [], 0, 0
    for base, label in ((root, docs_rel), (inputs, "inputs")):
        if not base.is_dir():
            continue
        for path in sorted(base.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(base)
            if not wanted(rel):
                skipped += 1
                continue
            dst = pin / label / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, dst)
            st = path.stat()
            rows.append(
                f"{label}/{rel.as_posix()}\t{st.st_size}\t"
                f"{time.strftime('%H:%M:%S', time.localtime(st.st_mtime))}\t{sha256(path)}"
            )
            copied += 1
    # корпус вне docs/ (например ../engine/docs/research/...): скоринг читает их тело тем же
    # способом, поэтому без них пин неверен, а `--check` на пине расходится с живым деревом.
    outside, outside_missing = 0, []
    for p in corpus_paths(root):
        src_abs = os.path.normpath(os.path.join(root, p))
        dst_abs = os.path.normpath(os.path.join(pin / docs_rel, p))
        if dst_abs.startswith(os.path.normpath(str(pin)) + os.sep) and os.path.isfile(dst_abs):
            continue
        if not os.path.isfile(src_abs):
            outside_missing.append(p)
            continue
        os.makedirs(os.path.dirname(dst_abs), exist_ok=True)
        shutil.copy2(src_abs, dst_abs)
        st = os.stat(src_abs)
        rows.append(
            "docs/%s\t%d\t%s\t%s"
            % (p.replace("\\", "/"), st.st_size,
               time.strftime("%H:%M:%S", time.localtime(st.st_mtime)), sha256(Path(src_abs)))
        )
        outside += 1
    (pin / "MANIFEST.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")
    (pin / "CORPUS.txt").write_text(
        "\n".join("%s\t%s" % (p.replace("\\", "/"),
                              "есть" if os.path.isfile(os.path.normpath(os.path.join(root, p))) else "нет")
                  for p in corpus_paths(root)) + "\n", encoding="utf-8")
    print(f"PIN OK: файлов {copied}, внешних корпуса {outside}, вне дерева нет {len(outside_missing)}, "
          f"пропущено {skipped}, снимок {pin}")
    for p in outside_missing[:5]:
        print("   вне дерева: " + p)
    for row in rows:
        if row.split("\t")[0].split("/")[-1] in {
            "tag_migrate.py",
            "build_manifest.py",
            "tag-catalog.json",
            "article-tags.json",
            "article-tags.review.json",
            "corpus.jsonl",
            "data.js",
            "charts-data.js",
        }:
            print("  " + row)
    return verify(pin)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
