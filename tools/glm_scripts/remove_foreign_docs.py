"""Удаление чужих документов из docs/archive по ярусам A+B аудита 05.11.

Гейты: файл существует; у файла есть twin-копия в хранилище glm или artifacts;
три особых файла вывозятся и не удаляются. manifest.js чистится, data.js
пересобирается отдельной командой.

    python remove_foreign_docs.py            # сухой прогон
    python remove_foreign_docs.py --apply    # удаление
"""
from __future__ import annotations

import json
import pathlib
import shutil
import sys

AUDIT = pathlib.Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-05_session/docs-fixes.json")
DOCS = pathlib.Path("C:/Projects/Strata-3060Ti/docs")
OUT = pathlib.Path("E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-07_session")
SPECIAL = {
    "archive/2026-11-04_session/keys-compromise-report.md",
    "archive/2026-10-17_session/replies-all-f2b0972f.md",
    "archive/2026-10-26_session/dialog-aidemy-3568a3e2.md",
}


def main() -> int:
    apply = "--apply" in sys.argv
    data = json.loads(AUDIT.read_text(encoding="utf-8"))
    rows = [r for r in data["foreign_rows"] if r["tier"] in ("A", "B")]
    remove, skipped, kept = [], [], []
    for r in rows:
        rel = r["file"]
        path = DOCS / rel
        if rel in SPECIAL:
            kept.append(rel)
            continue
        if not path.is_file():
            skipped.append((rel, "файла нет"))
            continue
        if not (r.get("twin_in_store") or r.get("twin_in_artifacts")):
            skipped.append((rel, "нет twin-копии"))
            continue
        remove.append(rel)
    print("к удалению: %d, вывозим: %d, пропущено: %d" % (len(remove), len(kept), len(skipped)))
    for rel, why in skipped:
        print("  skip %s (%s)" % (rel, why))
    if not apply:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "foreign-docs-remove-plan.json").write_text(
            json.dumps({"remove": remove, "kept": kept, "skipped": skipped}, ensure_ascii=False, indent=1),
            encoding="utf-8")
        print("сухой прогон: план в foreign-docs-remove-plan.json")
        return 0

    manifest = DOCS / "manifest.js"
    backup = OUT / "manifest-before-remove.js"
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.copy2(manifest, backup)
    text = manifest.read_text(encoding="utf-8")
    removed_files = 0
    for rel in remove:
        (DOCS / rel).unlink()
        removed_files += 1
        marker = '{ path: "%s",' % rel
        lines = [ln for ln in text.splitlines(keepends=True) if marker not in ln]
        text = "".join(lines)
    manifest.write_text(text, encoding="utf-8")
    (OUT / "foreign-docs-removed.json").write_text(
        json.dumps({"removed": remove, "kept": kept, "skipped": skipped}, ensure_ascii=False, indent=1),
        encoding="utf-8")
    print("удалено файлов: %d; бэкап манифеста: %s" % (removed_files, backup))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
