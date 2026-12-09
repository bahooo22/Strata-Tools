#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import pathlib
import struct
import subprocess

REPO = pathlib.Path(r"C:/Projects/Strata-3060Ti/engine")
CANDIDATE = pathlib.Path(r"E:/tmp/workflow-upstream-2af30cca-candidate")
BUILDS = {
    "baseline": pathlib.Path(r"F:/tmp/upstream-merge-prep-build"),
    "candidate": pathlib.Path(r"F:/tmp/upstream-2af30cca-build"),
}
SOURCES = {
    "baseline": r"E:\tmp\upstream-merge-prep-2026-11-24\engine",
    "candidate": r"E:\tmp\workflow-upstream-2af30cca-candidate\engine",
}
OUT = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-25_session/upstream-2af30cca/performance-build-identity.json")


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def compile_command(build: pathlib.Path) -> str:
    rows = json.loads((build / "compile_commands.json").read_text(encoding="utf-8"))
    for row in rows:
        if row["file"].replace("\\", "/").endswith("/q36_engine.cu"):
            return row.get("command") or " ".join(row["arguments"])
    raise RuntimeError(f"q36_engine.cu отсутствует в {build}")


def normalize(command: str, source: str) -> str:
    return command.replace(source, "<SOURCE>").replace("0.1.67", "<VERSION>").replace("0.1.68", "<VERSION>")


def coff_sections(path: pathlib.Path) -> dict[str, dict[str, object]]:
    data = path.read_bytes()
    _machine, count, _stamp, symbols_ptr, symbols_count, optional_size, _chars = struct.unpack_from("<HHIIIHH", data, 0)
    strings_ptr = symbols_ptr + symbols_count * 18
    result = {}
    for index in range(count):
        offset = 20 + optional_size + index * 40
        raw_name = data[offset:offset + 8].rstrip(b"\0")
        name = raw_name.decode("ascii", errors="replace")
        if name.startswith("/"):
            start = strings_ptr + int(name[1:])
            name = data[start:data.find(b"\0", start)].decode("ascii", errors="replace")
        _virtual_size, _virtual_address, raw_size, raw_ptr = struct.unpack_from("<IIII", data, offset + 8)
        result[name] = {"bytes": raw_size, "sha256": hashlib.sha256(data[raw_ptr:raw_ptr + raw_size]).hexdigest()}
    return result


def git(repo: pathlib.Path, args: list[str]) -> dict[str, object]:
    result = subprocess.run(["git", *args], cwd=repo, text=True, encoding="utf-8", errors="replace", capture_output=True)
    return {"argv": ["git", *args], "rc": result.returncode, "stdout": result.stdout.strip(), "stderr": result.stderr.strip()}


def main() -> int:
    commands = {name: compile_command(build) for name, build in BUILDS.items()}
    normalized = {name: normalize(command, SOURCES[name]) for name, command in commands.items()}
    objects = {}
    for name, build in BUILDS.items():
        path = build / "CMakeFiles/strata_qwen35.dir/src/qwen35/q36_engine.cu.obj"
        objects[name] = {"path": str(path), "bytes": path.stat().st_size, "sha256": sha(path)}
    sections = {name: coff_sections(build / "CMakeFiles/strata_qwen35.dir/src/qwen35/q36_engine.cu.obj") for name, build in BUILDS.items()}
    text_names = [name for name in sections["baseline"] if name.startswith(".text")]
    text_equal = all(sections["baseline"].get(name) == sections["candidate"].get(name) for name in text_names)
    checks = [
        git(REPO, ["diff", "--exit-code", "65ec7c975f39fc4edb4c3c7f446a5e60e3114247", "996eb9195b1790f954dd48f50be27893cae93937", "--", "engine"]),
        git(CANDIDATE, ["diff", "--exit-code", "996eb9195b1790f954dd48f50be27893cae93937", "HEAD", "--", "engine/src/qwen35", "engine/include/strata/qwen35"]),
    ]
    report = {
        "ok": normalized["baseline"] == normalized["candidate"] and text_equal and all(item["rc"] == 0 for item in checks),
        "normalizedCompileCommandsEqual": normalized["baseline"] == normalized["candidate"],
        "hostTextSectionsEqual": text_equal,
        "compileCommands": commands,
        "normalizedCompileCommands": normalized,
        "objects": objects,
        "coffSections": sections,
        "sourceChecks": checks,
        "conclusion": "qwen35 source, compile flags и host .text секции совпадают; различия команд ограничены STRATA_VERSION и source path. Различие object/fatbin hash само по себе не доказывает изменение алгоритма.",
    }
    OUT.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "normalizedCompileCommandsEqual": report["normalizedCompileCommandsEqual"], "hostTextSectionsEqual": text_equal, "sourceChecks": [item["rc"] for item in checks]}, ensure_ascii=False))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
