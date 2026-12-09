#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess

ROOT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca/architecture")
PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
VALIDATORS = [
    pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/mermaid_inventory_validate_2026-11-25.py"),
    pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/architecture_source_refs_validate_2026-11-25.py"),
]


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    checks = []
    for validator in VALIDATORS:
        result = subprocess.run([str(PYTHON), "-X", "utf8", str(validator)], text=True, encoding="utf-8", errors="replace", capture_output=True)
        checks.append({"validator": validator.name, "rc": result.returncode, "output": result.stdout + result.stderr})
    names = ["README-draft.md", "architecture-understanding.md", "evidence-draft.md", "symbol-index.json", "core-classes.mmd", "core-interactions.mmd", "prefill-flow.mmd", "decode-mtp-flow.mmd", "session-kv-flow.mmd", "external-research.md", "five-improvements-ranked.md"]
    files = [{"name": name, "bytes": (ROOT / name).stat().st_size, "sha256": sha(ROOT / name)} for name in names]
    report = {"ok": all(item["rc"] == 0 for item in checks), "checks": checks, "files": files}
    (ROOT / "architecture-package.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "files": len(files)}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
