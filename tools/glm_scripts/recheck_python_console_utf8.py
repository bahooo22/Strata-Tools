#!/usr/bin/env python3
"""Повтор статических проверок Python console UTF-8 по точному списку файлов."""
from __future__ import annotations

import argparse
import ast
import importlib.util
import json
import py_compile
import sys
import tempfile
from pathlib import Path


for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(encoding="utf-8")


STORE = Path(__file__).resolve().parents[1]
SESSION = STORE / "2026-11-24_session"


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Повтор статических проверок Python console UTF-8")
    parser.add_argument("--targets", type=Path, default=SESSION / "utf8-targets-before.json")
    parser.add_argument("--changed", type=Path, default=SESSION / "utf8-edits-applied.json")
    parser.add_argument("--scanner", type=Path, default=STORE / "scripts" / "scan_python_console_utf8.py")
    parser.add_argument("--out", type=Path, default=SESSION / "utf8-static-check-final.json")
    parser.add_argument("--compile-dir", type=Path, default=Path(r"E:\tmp"))
    args = parser.parse_args()

    spec = importlib.util.spec_from_file_location("utf8_scanner", args.scanner)
    scanner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(scanner)

    targets = load_json(args.targets)
    changed = {Path(item["path"]).resolve(): item for item in load_json(args.changed)}
    records = []
    args.compile_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="strata-utf8-compile-", dir=args.compile_dir) as tmp:
        for index, item in enumerate(targets):
            path = Path(item["path"]).resolve()
            raw = path.read_bytes()
            source = raw.decode("utf-8-sig")
            syntax_error = None
            try:
                ast.parse(source, filename=str(path))
                syntax = "ok"
            except Exception as exc:
                syntax = "fail"
                syntax_error = f"{type(exc).__name__}: {exc}"
            compile_error = None
            try:
                py_compile.compile(str(path), cfile=str(Path(tmp) / f"{index}.pyc"), doraise=True)
                compiled = "ok"
            except Exception as exc:
                compiled = "fail"
                compile_error = f"{type(exc).__name__}: {exc}"
            scan = scanner.scan_file(path, path.parent)
            lines = source.splitlines()
            block_line = next((number for number, line in enumerate(lines, 1)
                               if line.strip() == "for stream in (sys.stdout, sys.stderr):"), None)
            output_lines = scan["outputLines"] if scan else []
            early_lines = list(output_lines)
            for entry in list(item.get("argparse", [])) + list(item.get("logging", [])):
                early_lines.append(entry[0] if isinstance(entry, (list, tuple)) else entry)
            expected = path in changed
            expected_crlf = changed[path]["newline"] == "CRLF" if expected else None
            records.append({
                "path": str(path),
                "expectedChanged": expected,
                "syntax": syntax,
                "syntaxError": syntax_error,
                "pyCompile": compiled,
                "pyCompileError": compile_error,
                "bom": raw.startswith(b"\xef\xbb\xbf"),
                "crlf": raw.count(b"\r\n") > 0 and raw.count(b"\n") == raw.count(b"\r\n"),
                "blockLine": block_line,
                "beforeFirstOutput": block_line < min(output_lines) if block_line and output_lines else None,
                "beforeArgparseLogging": block_line < min(early_lines) if block_line and early_lines else None,
                "scanner": scan,
                "scannerUtf8": bool(scan and scan["utf8Configured"]),
            })

    violations = []
    for record in records:
        path = Path(record["path"])
        if record["syntax"] != "ok":
            violations.append(f"syntax: {path}")
        if record["pyCompile"] != "ok":
            violations.append(f"py_compile: {path}")
        if record["scannerUtf8"] != record["expectedChanged"]:
            violations.append(f"scanner: {path}")
        if record["expectedChanged"]:
            if record["blockLine"] is None:
                violations.append(f"block missing: {path}")
            if record["beforeFirstOutput"] is False:
                violations.append(f"block after output: {path}")
            if record["beforeArgparseLogging"] is False:
                violations.append(f"block after argparse/logging: {path}")
            if record["crlf"] != (changed[path]["newline"] == "CRLF"):
                violations.append(f"newline drift: {path}")

    summary = {
        "files": len(records),
        "syntaxFail": sum(record["syntax"] != "ok" for record in records),
        "pyCompileFail": sum(record["pyCompile"] != "ok" for record in records),
        "expectedChanged": sum(record["expectedChanged"] for record in records),
        "expectedSkipped": sum(not record["expectedChanged"] for record in records),
        "scannerUtf8": sum(record["scannerUtf8"] for record in records),
        "scannerWithoutUtf8": sum(not record["scannerUtf8"] for record in records),
        "changedDetectedByScanner": sum(record["expectedChanged"] and record["scannerUtf8"] for record in records),
        "skippedStillUnconfigured": sum((not record["expectedChanged"]) and (not record["scannerUtf8"]) for record in records),
        "changedNewlineDrift": sum(record["expectedChanged"] and record["crlf"] != (changed[Path(record["path"])]["newline"] == "CRLF") for record in records),
    }
    result = {"summary": summary, "violations": violations, "files": records}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({"summary": summary, "violations": violations}, ensure_ascii=False, indent=2))
    return 1 if violations else 0


if __name__ == "__main__":
    raise SystemExit(main())
