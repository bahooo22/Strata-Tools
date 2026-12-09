#!/usr/bin/env python3
from __future__ import annotations

import json
import pathlib
import re
import subprocess

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
CANDIDATE = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca-candidate")
SOURCE = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca/setup-upstream.diff")
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca/patches")


def classify(hunk: str) -> str:
    if "#7012" in hunk or "path.parent.mkdir" in hunk or "home().mkdir" in hunk:
        return "C2"
    if "RAM_TIER_SLACK" in hunk or "ram_free_gib" in hunk or "ram_slack" in hunk:
        return "C3"
    if "inkling_plan_kv" in hunk:
        return "C4"
    raise RuntimeError(f"unclassified hunk: {hunk[:200]}")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    lines = SOURCE.read_text(encoding="utf-8").splitlines(keepends=True)
    header = []
    hunks = []
    current = None
    for line in lines:
        if line.startswith("@@ "):
            if current is not None:
                hunks.append(current)
            current = [line]
        elif current is None:
            header.append(line)
        else:
            current.append(line)
    if current is not None:
        hunks.append(current)
    groups = {"C2": [], "C3": [], "C4": []}
    rows = []
    for index, hunk in enumerate(hunks, 1):
        text = "".join(hunk)
        group = classify(text)
        groups[group].append(text)
        rows.append({"hunk": index, "group": group, "header": hunk[0].strip()})
    for group, parts in groups.items():
        patch = OUT / f"{group}-setup.patch"
        patch.write_text("".join(header + parts), encoding="utf-8")
        check = subprocess.run(["git", "apply", "--check", str(patch)], cwd=CANDIDATE, text=True, encoding="utf-8", errors="replace", capture_output=True)
        if check.returncode != 0:
            raise RuntimeError(f"{group} apply-check failed: {check.stdout}{check.stderr}")
    report = {"ok": True, "hunks": len(hunks), "counts": {key: len(value) for key, value in groups.items()}, "rows": rows}
    (OUT / "setup-split.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
