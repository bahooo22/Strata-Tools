#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess

ROOT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca/architecture")
SCRIPTS = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts")
PYTHON = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/terminal/.venv/Scripts/python.exe")
LEAKCHECK = pathlib.Path(r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")
TARGET = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine/docs/architecture/qwen35-core")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sha", required=True)
    args = parser.parse_args()
    if len(args.sha) != 40:
        raise RuntimeError("--sha должен быть полным commit SHA")

    readme_path = ROOT / "README-draft.md"
    readme = readme_path.read_text(encoding="utf-8")
    readme = readme.replace("# qwen35 core architecture — черновик", "# qwen35 core architecture", 1)
    lines = readme.splitlines()
    lines[2] = f"База кода: `{args.sha}` (post-merge main). Исходники qwen35 идентичны ours `996eb9195b1790f954dd48f50be27893cae93937` и code merge `cc5f3e668ed66cba6cc862ab10e1b6ebc569c2b1`."
    readme_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    evidence_path = ROOT / "evidence-draft.md"
    evidence = evidence_path.read_text(encoding="utf-8")
    evidence = evidence.replace("# qwen35 core evidence — черновик", "# qwen35 core evidence", 1)
    lines = evidence.splitlines()
    lines[2] = f"База кода: `{args.sha}` (post-merge main). SourceRefs проверены на этом SHA."
    evidence_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    understanding_path = ROOT / "architecture-understanding.md"
    understanding = understanding_path.read_text(encoding="utf-8")
    if "База кода:" not in understanding:
        understanding = understanding.replace("# qwen35 core — архитектурное понимание\n", f"# qwen35 core — архитектурное понимание\n\nБаза кода: `{args.sha}` (post-merge main).\n", 1)
    understanding_path.write_text(understanding, encoding="utf-8")

    improvements_path = ROOT / "five-improvements-ranked.md"
    improvements = improvements_path.read_text(encoding="utf-8").replace("# Пять улучшений qwen35 — ranked shortlist", "# Пять улучшений qwen35 — ranked shortlist", 1)
    improvements = improvements.replace("Дата: 2026-11-25.", f"Дата: 2026-11-25. База кода: `{args.sha}` (post-merge main).", 1)
    improvements_path.write_text(improvements, encoding="utf-8")

    index_path = ROOT / "symbol-index.json"
    index = json.loads(index_path.read_text(encoding="utf-8"))
    index["baseSha"] = args.sha
    index["sourceRefsVerifiedAgainst"] = args.sha
    index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    subprocess.run([str(PYTHON), "-X", "utf8", str(SCRIPTS / "package_architecture_docs_2026-11-25.py")], check=True)
    subprocess.run([str(PYTHON), "-X", "utf8", str(SCRIPTS / "install_architecture_docs_2026-11-25.py")], check=True)
    prose = [str(path) for path in sorted(TARGET.iterdir()) if path.is_file() and path.suffix != ".json"]
    leak = subprocess.run([str(PYTHON), "-X", "utf8", str(LEAKCHECK), "--prose", *prose], text=True, encoding="utf-8", errors="replace", capture_output=True)
    (ROOT / "installed-leakcheck.log").write_text(leak.stdout + leak.stderr, encoding="utf-8")
    print(json.dumps({"ok": leak.returncode == 0, "sha": args.sha, "target": str(TARGET), "leakcheckRc": leak.returncode}, ensure_ascii=False))
    return 0 if leak.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
