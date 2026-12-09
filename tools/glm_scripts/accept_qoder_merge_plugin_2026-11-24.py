#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any


def run_python(args: list[str], cwd: Path) -> dict[str, Any]:
    env = os.environ.copy()
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    try:
        result = subprocess.run(
            [sys.executable, *args],
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            shell=False,
            check=False,
            timeout=180,
        )
        return {
            "ok": result.returncode == 0,
            "returncode": result.returncode,
            "stdout": result.stdout[-20000:],
            "stderr": result.stderr[-20000:],
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "returncode": None, "stdout": "", "stderr": str(exc)}


def main() -> int:
    parser = argparse.ArgumentParser(description="Приёмка Qoder Plugin strata-merge-policy")
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    root = args.source.resolve()
    skill_root = root / "skills" / "merge-with-evidence"
    scripts = skill_root / "scripts"
    references = skill_root / "references"
    checks: list[dict[str, Any]] = []

    def record(name: str, ok: bool, detail: Any = "") -> None:
        checks.append({"name": name, "ok": ok, "detail": detail})

    manifest_path = root / ".qoder-plugin" / "plugin.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        record("manifest", manifest.get("name") == "strata-merge-policy", manifest.get("name"))
    except Exception as exc:
        record("manifest", False, str(exc))

    try:
        skill = (skill_root / "SKILL.md").read_text(encoding="utf-8")
        frontmatter = skill.split("---", 2)[1]
        record("skill-frontmatter", bool(re.search(r"^name: merge-with-evidence$", frontmatter, re.M)))
        record("skill-lines", len(skill.splitlines()) < 500, len(skill.splitlines()))
        record("skill-resources", "merge-plan.schema.json" in skill and "test-merge-gate-edge-cases.py" in skill)
    except Exception as exc:
        record("skill", False, str(exc))

    for name in ("merge-plan.example.json", "merge-plan.schema.json"):
        try:
            json.loads((references / name).read_text(encoding="utf-8"))
            record(name, True)
        except Exception as exc:
            record(name, False, str(exc))

    module_dir = scripts / "merge_gate"
    modules = sorted(module_dir.glob("*.py")) if module_dir.is_dir() else []
    record("module-split", len(modules) >= 5, [p.name for p in modules])
    try:
        entry = (scripts / "merge-gate.py").read_text(encoding="utf-8")
        record("entrypoint-thin", len(entry.encode("utf-8")) < 12000, len(entry.encode("utf-8")))
    except Exception as exc:
        record("entrypoint-thin", False, str(exc))

    py_files = [scripts / "merge-gate.py", scripts / "test-merge-gate-edge-cases.py", *modules]
    syntax_ok = True
    syntax_errors = []
    for path in py_files:
        try:
            ast.parse(path.read_text(encoding="utf-8"))
        except Exception as exc:
            syntax_ok = False
            syntax_errors.append(f"{path.name}: {exc}")
    record("ast", syntax_ok, syntax_errors)

    import_code = (
        "import importlib,sys; "
        "from pathlib import Path; "
        "root=Path(sys.argv[1]); sys.path.insert(0,str(root)); "
        "mods=sorted(p.stem for p in (root/'merge_gate').glob('*.py') if p.stem!='__init__'); "
        "[importlib.import_module('merge_gate.'+m) for m in mods]; "
        "print('module imports ok:',','.join(mods))"
    )
    imports = run_python(["-c", import_code, str(scripts)], root)
    record("module-imports", imports["ok"], imports)

    selftest = run_python([str(scripts / "merge-gate.py"), "selftest"], root)
    record("selftest", selftest["ok"], selftest)
    edge = run_python([str(scripts / "test-merge-gate-edge-cases.py")], root)
    record("edge-cases", edge["ok"], edge)

    validate_code = (
        "import json,sys; "
        "from pathlib import Path; "
        "root=Path(sys.argv[1]); sys.path.insert(0,str(root/'scripts')); "
        "from merge_gate.plan import validate_plan; "
        "p=json.loads((root/'references/merge-plan.example.json').read_text(encoding='utf-8')); "
        "validate_plan(p); print('validate_plan ok')"
    )
    example = run_python(["-c", validate_code, str(skill_root)], root)
    record("example-validate", example["ok"], example)

    caches = [str(p.relative_to(root)) for p in root.rglob("__pycache__") if p.is_dir()]
    caches += [str(p.relative_to(root)) for p in root.rglob("*.pyc") if p.is_file()]
    record("no-cache", not caches, caches)

    report = {
        "source": str(root),
        "ok": all(item["ok"] for item in checks),
        "checks": checks,
    }
    text = json.dumps(report, ensure_ascii=False, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    sys.stdout.write(text)
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
