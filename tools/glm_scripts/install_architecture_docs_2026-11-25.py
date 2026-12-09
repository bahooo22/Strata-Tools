#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
SOURCE = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca/architecture")
TARGET = REPO / "docs/architecture/qwen35-core"
FILES = {
    "README-draft.md": "README.md",
    "architecture-understanding.md": "architecture-understanding.md",
    "evidence-draft.md": "evidence.md",
    "symbol-index.json": "symbol-index.json",
    "core-classes.mmd": "core-classes.mmd",
    "core-interactions.mmd": "core-interactions.mmd",
    "prefill-flow.mmd": "prefill-flow.mmd",
    "decode-mtp-flow.mmd": "decode-mtp-flow.mmd",
    "session-kv-flow.mmd": "session-kv-flow.mmd",
    "external-research.md": "external-research.md",
    "five-improvements-ranked.md": "improvements.md",
    "architecture-package.json": "architecture-package.json",
}


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    TARGET.mkdir(parents=True, exist_ok=True)
    rows = []
    for source_name, target_name in FILES.items():
        source = SOURCE / source_name
        target = TARGET / target_name
        shutil.copyfile(source, target)
        rows.append({"source": str(source), "target": str(target), "sha256": sha(target), "ok": sha(source) == sha(target)})
    report = {"ok": all(row["ok"] for row in rows), "files": rows}
    (TARGET / "install-manifest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "files": len(rows)}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
