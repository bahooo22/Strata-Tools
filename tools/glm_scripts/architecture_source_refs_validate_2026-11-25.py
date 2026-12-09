#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib
import re

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
ROOT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca/architecture")
INDEX = ROOT / "symbol-index.json"


def check_ref(ref: str, expected: str | None = None) -> dict[str, object]:
    match = re.fullmatch(r"(.+):(\d+)", ref)
    if not match:
        return {"ref": ref, "ok": False, "reason": "format"}
    rel, line_text = match.groups()
    path = REPO / rel
    if not path.is_file():
        return {"ref": ref, "ok": False, "reason": "missing-file"}
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    line = int(line_text)
    if line < 1 or line > len(lines):
        return {"ref": ref, "ok": False, "reason": "line-range"}
    text = lines[line - 1]
    return {"ref": ref, "ok": expected is None or expected in text, "reason": "" if expected is None or expected in text else "symbol-not-on-line", "text": text.strip()}


def main() -> int:
    data = json.loads(INDEX.read_text(encoding="utf-8"))
    checks = []
    for item in data["classes"]:
        checks.append(check_ref(str(item["sourceRef"]), str(item["name"])))
    for item in data["symbols"]:
        checks.append(check_ref(str(item["sourceRef"]), str(item["name"])))
    for item in data["calls"]:
        checks.append(check_ref(str(item["sourceRef"])))
    for path in sorted(ROOT.glob("*.mmd")):
        for ref in re.findall(r"[A-Za-z0-9_./-]+\.(?:cu|cpp|cuh|hpp):\d+", path.read_text(encoding="utf-8")):
            checks.append(check_ref(ref))
    failures = [item for item in checks if not item["ok"]]
    report = {"ok": not failures, "total": len(checks), "failed": len(failures), "failures": failures}
    (ROOT / "source-ref-validation.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "total": report["total"], "failed": report["failed"]}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
