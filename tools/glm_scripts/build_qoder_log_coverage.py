#!/usr/bin/env python3
"""Metadata-only coverage map для Qoder logs: идентификаторы логов ищутся в docs."""
from __future__ import annotations

import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import tempfile
from typing import Any

DEFAULT_MANIFEST = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session/temp-cache/log-archive-candidates.json")
DEFAULT_DOCS = Path(r"C:/Projects/Strata-3060Ti/docs")
DEFAULT_OUT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-30_session/qoder-log-coverage")
MAX_DOC_BYTES = 25 * 1024 * 1024


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_manifest(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("rows"), list):
        raise ValueError("manifest требует rows")
    return data


def identifiers(row: dict[str, Any]) -> list[str]:
    path = Path(str(row.get("path", "")))
    name = path.name
    parts = path.parts
    values: list[str] = []
    if "sessions" in parts:
        index = parts.index("sessions")
        if index + 2 < len(parts):
            session = parts[index + 2]
            if len(session) == 36 and all(session[pos] == "-" for pos in (8, 13, 18, 23)):
                values.extend((session.lower(), session[:8].lower()))
            else:
                values.append(session.lower())
    elif "runs" in parts:
        values.append(name.lower())
        if path.suffix:
            values.append(path.parent.name.lower())
    else:
        values.append(name.lower())
    return sorted({value for value in values if value and value != "."})


def iter_docs_files(root: Path):
    for current, dirs, files in os.walk(root, topdown=True, followlinks=False):
        dirs[:] = sorted(name for name in dirs if name not in {".git", "node_modules", "__pycache__"})
        for name in sorted(files):
            path = Path(current) / name
            if path.suffix.lower() not in {".md", ".json", ".txt"}:
                continue
            try:
                info = path.stat()
            except OSError:
                continue
            if info.st_size > MAX_DOC_BYTES:
                continue
            yield path


def build_coverage(manifest: dict[str, Any], docs: Path) -> dict[str, Any]:
    rows = manifest["rows"]
    ident_to_rows: dict[str, list[int]] = {}
    row_idents: list[list[str]] = []
    for index, row in enumerate(rows):
        values = identifiers(row)
        row_idents.append(values)
        for value in values:
            ident_to_rows.setdefault(value, []).append(index)

    matches: dict[str, list[dict[str, str]]] = {value: [] for value in ident_to_rows}
    scanned = 0
    skipped_large = 0
    skipped_binary = 0
    for path in iter_docs_files(docs):
        try:
            raw = path.read_bytes()
        except OSError:
            continue
        if len(raw) > MAX_DOC_BYTES:
            skipped_large += 1
            continue
        if b"\0" in raw:
            skipped_binary += 1
        scanned += 1
        text = raw.decode("utf-8", errors="replace").replace("\x00", "\n").lower()
        rel = path.relative_to(docs).as_posix()
        for ident, indexes in ident_to_rows.items():
            if ident in text and len(matches[ident]) < 5:
                matches[ident].append({"path": rel, "sha256": hashlib.sha256(raw).hexdigest()})

    output_rows = []
    for index, row in enumerate(rows):
        found: dict[str, dict[str, str]] = {}
        for ident in row_idents[index]:
            for match in matches[ident]:
                found[match["path"]] = match
        output_rows.append({
            **row,
            "identifiers": row_idents[index],
            "coverageStatus": "covered" if found else "uncovered",
            "docsMatches": list(found.values())[:5],
        })

    by_status: Counter = Counter()
    by_kind_status: Counter = Counter()
    for row in output_rows:
        by_status[row["coverageStatus"]] += 1
        by_kind_status[(row["kind"], row["coverageStatus"])] += 1
    return {
        "schemaVersion": 1,
        "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "scope": "metadata-only; raw Qoder log contents not read",
        "manifest": str(manifest.get("manifestPath", "")),
        "docsRoot": str(docs),
        "docsFilesScanned": scanned,
        "docsFilesSkippedLarge": skipped_large,
        "docsFilesWithNulScanned": skipped_binary,
        "counts": {
            "total": len(output_rows),
            "covered": by_status["covered"],
            "uncovered": by_status["uncovered"],
            "bytesTotal": sum(int(row.get("bytes", 0)) for row in output_rows),
            "bytesCovered": sum(int(row.get("bytes", 0)) for row in output_rows if row["coverageStatus"] == "covered"),
            "bytesUncovered": sum(int(row.get("bytes", 0)) for row in output_rows if row["coverageStatus"] == "uncovered"),
        },
        "byKindStatus": [
            {"kind": kind, "status": status, "count": count}
            for (kind, status), count in sorted(by_kind_status.items())
        ],
        "rows": output_rows,
    }


def render_markdown(coverage: dict[str, Any]) -> str:
    counts = coverage["counts"]
    lines = [
        "# Qoder logs — docs coverage map",
        "",
        f"- Всего объектов: {counts['total']}.",
        f"- Покрыто docs-совпадениями: {counts['covered']}.",
        f"- Не покрыто: {counts['uncovered']}.",
        f"- Байт всего: {counts['bytesTotal']}.",
        f"- Байт покрыто: {counts['bytesCovered']}.",
        f"- Байт не покрыто: {counts['bytesUncovered']}.",
        "- Scope: metadata-only; содержимое raw Qoder logs не читалось.",
        "- Совпадение идентификатора в docs не доказывает полноту покрытия; это карта для ручной проверки.",
        "",
        "## Не покрытые объекты",
        "",
        "| Путь | Байт | Возраст дней |",
        "|---|---:|---:|",
    ]
    uncovered = sorted((row for row in coverage["rows"] if row["coverageStatus"] == "uncovered"),
                       key=lambda row: int(row.get("bytes", 0)), reverse=True)
    for row in uncovered[:100]:
        lines.append(f"| `{row['path']}` | {row['bytes']} | {row.get('ageDays', '')} |")
    if len(uncovered) > 100:
        lines.append(f"| ... ещё {len(uncovered) - 100} | | |")
    lines.extend(["", "## Покрытые объекты", "", "| Путь | Docs matches |", "|---|---|"])
    for row in coverage["rows"]:
        if row["coverageStatus"] != "covered":
            continue
        paths = ", ".join(match["path"] for match in row["docsMatches"])
        lines.append(f"| `{row['path']}` | {paths} |")
    return "\n".join(lines) + "\n"


def selftest() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        docs = root / "docs"
        docs.mkdir()
        (docs / "covered.md").write_text("session 11111111-1111-1111-1111-111111111111", encoding="utf-8")
        manifest = {"rows": [
            {"path": r"C:\logs\sessions\proj\11111111-1111-1111-1111-111111111111", "kind": "qoder-logs", "bytes": 10, "ageDays": 10},
            {"path": r"C:\logs\runs\22222222-unknown", "kind": "qoder-logs", "bytes": 20, "ageDays": 20},
        ]}
        result = build_coverage(manifest, docs)
        assert result["counts"]["covered"] == 1
        assert result["counts"]["uncovered"] == 1
        assert result["counts"]["bytesCovered"] == 10
        assert result["counts"]["bytesUncovered"] == 20
    print("QODER_LOG_COVERAGE_SELFTEST_PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--docs", type=Path, default=DEFAULT_DOCS)
    parser.add_argument("--out-json", type=Path)
    parser.add_argument("--out-md", type=Path)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    manifest = load_manifest(args.manifest)
    manifest["manifestPath"] = str(args.manifest)
    coverage = build_coverage(manifest, args.docs)
    out_json = args.out_json or DEFAULT_OUT / "coverage.json"
    out_md = args.out_md or DEFAULT_OUT / "coverage.md"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_md.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(coverage, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    out_md.write_text(render_markdown(coverage), encoding="utf-8")
    print(json.dumps(coverage["counts"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
