#!/usr/bin/env python3
"""Безопасные per-object summaries для Qoder logs без prompts и tool outputs."""
from __future__ import annotations

import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from typing import Any

DEFAULT_MANIFEST = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-27_session/temp-cache/log-archive-candidates.json")
DEFAULT_OUT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-30_session/qoder-log-coverage")
DEFAULT_DOCS = Path(r"C:/Projects/Strata-3060Ti/docs/meta/qoder-log-coverage-2026-11-30.md")
REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)
SEVERITY = {
    "error": re.compile(rb"\b(error|failed|failure|fatal|exception)\b", re.I),
    "warning": re.compile(rb"\b(warning|warn)\b", re.I),
    "timeout": re.compile(rb"\b(timeout|timed out)\b", re.I),
    "cancelled": re.compile(rb"\b(cancelled|canceled)\b", re.I),
}
ISO_TS = re.compile(rb"(20\d{2}-\d{2}-\d{2}[T ][0-9:.+-]+Z?)")
APP_TS = re.compile(rb"(20\d{6}-\d{6}(?:\.\d+)?)")
EVENT_KEYS = ("type", "event", "event_type", "role", "tool_name", "name", "status")


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def scalar(value: Any) -> str | None:
    if isinstance(value, str):
        return value[:80]
    if isinstance(value, (int, float, bool)):
        return str(value)[:80]
    return None


def json_events(value: Any, counts: Counter) -> None:
    if isinstance(value, dict):
        for key in EVENT_KEYS:
            text = scalar(value.get(key))
            if text:
                counts[f"{key}:{text.lower()}"] += 1
        for child in value.values():
            if isinstance(child, (dict, list)):
                json_events(child, counts)
    elif isinstance(value, list):
        for child in value:
            json_events(child, counts)


def summarize_file(path: Path) -> dict[str, Any]:
    result: dict[str, Any] = {
        "path": path.relative_to(path.anchor).as_posix(),
        "bytes": path.stat().st_size,
        "mtime": dt.datetime.fromtimestamp(path.stat().st_mtime, dt.timezone.utc).isoformat(timespec="seconds"),
        "sha256": file_sha256(path),
        "lines": 0,
        "maxLineBytes": 0,
        "firstTimestamp": None,
        "lastTimestamp": None,
        "severityLines": Counter(),
        "events": Counter(),
        "jsonKeys": [],
        "parseErrors": 0,
    }
    counts: Counter = result["severityLines"]
    events: Counter = result["events"]
    first_ts = None
    last_ts = None
    suffix = path.suffix.lower()
    if suffix == ".jsonl":
        with path.open("rb") as handle:
            for raw in handle:
                result["lines"] += 1
                result["maxLineBytes"] = max(result["maxLineBytes"], len(raw))
                for name, pattern in SEVERITY.items():
                    if pattern.search(raw):
                        counts[name] += 1
                match = ISO_TS.search(raw) or APP_TS.search(raw)
                if match:
                    text = match.group(1).decode("ascii", errors="replace")
                    first_ts = first_ts or text
                    last_ts = text
                try:
                    json_events(json.loads(raw.decode("utf-8", errors="replace")), events)
                except (json.JSONDecodeError, UnicodeError):
                    result["parseErrors"] += 1
    elif suffix == ".log":
        with path.open("rb") as handle:
            for raw in handle:
                result["lines"] += 1
                result["maxLineBytes"] = max(result["maxLineBytes"], len(raw))
                for name, pattern in SEVERITY.items():
                    if pattern.search(raw):
                        counts[name] += 1
                match = ISO_TS.search(raw) or APP_TS.search(raw)
                if match:
                    text = match.group(1).decode("ascii", errors="replace")
                    first_ts = first_ts or text
                    last_ts = text
    elif suffix == ".json":
        try:
            value = json.loads(path.read_text(encoding="utf-8", errors="replace"))
            if isinstance(value, dict):
                result["jsonKeys"] = sorted(value.keys())[:100]
            json_events(value, events)
        except (json.JSONDecodeError, UnicodeError, OSError):
            result["parseErrors"] += 1
    result["firstTimestamp"] = first_ts
    result["lastTimestamp"] = last_ts
    result["severityLines"] = dict(counts)
    result["events"] = dict(events.most_common(30))
    return result


def summarize_object(path: Path) -> dict[str, Any]:
    files = []
    errors = 0
    if path.is_file():
        files.append(summarize_file(path))
    else:
        for current, dirs, names in os.walk(path, topdown=True, followlinks=False):
            here = Path(current)
            kept = []
            for name in sorted(dirs):
                child = here / name
                try:
                    if child.lstat().st_file_attributes & REPARSE:
                        errors += 1
                        continue
                except OSError:
                    errors += 1
                    continue
                kept.append(name)
            dirs[:] = kept
            for name in sorted(names):
                child = here / name
                try:
                    if child.lstat().st_file_attributes & REPARSE:
                        errors += 1
                        continue
                    files.append(summarize_file(child))
                except OSError:
                    errors += 1
    combined = hashlib.sha256("\n".join(item["sha256"] for item in files).encode("ascii")).hexdigest()
    severity: Counter = Counter()
    events: Counter = Counter()
    for item in files:
        severity.update(item["severityLines"])
        events.update(item["events"])
    timestamps = [item[key] for item in files for key in ("firstTimestamp", "lastTimestamp") if item[key]]
    return {
        "fileCount": len(files),
        "bytes": sum(item["bytes"] for item in files),
        "sha256": combined,
        "lines": sum(item["lines"] for item in files),
        "maxLineBytes": max((item["maxLineBytes"] for item in files), default=0),
        "firstTimestamp": min(timestamps) if timestamps else None,
        "lastTimestamp": max(timestamps) if timestamps else None,
        "severityLines": dict(severity),
        "events": dict(events.most_common(30)),
        "parseErrors": sum(item["parseErrors"] for item in files),
        "walkErrors": errors,
        "files": files,
    }


def build_summaries(manifest: dict[str, Any]) -> dict[str, Any]:
    rows = []
    for index, row in enumerate(sorted(manifest["rows"], key=lambda item: item["path"]), 1):
        path = Path(row["path"])
        item: dict[str, Any] = {
            "objectId": f"qoder-log-{index:03d}",
            **row,
            "exists": path.exists(),
        }
        if item["exists"]:
            item["summary"] = summarize_object(path)
            item["coverageStatus"] = "summarized"
        else:
            item["summary"] = None
            item["coverageStatus"] = "missing"
        rows.append(item)
    return {
        "schemaVersion": 1,
        "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "scope": "operational metadata and event/error aggregates only; prompts, message bodies and tool outputs are not stored",
        "counts": {
            "total": len(rows),
            "summarized": sum(row["coverageStatus"] == "summarized" for row in rows),
            "missing": sum(row["coverageStatus"] == "missing" for row in rows),
            "bytes": sum((row.get("summary") or {}).get("bytes", 0) for row in rows),
        },
        "rows": rows,
    }


def render_docs(data: dict[str, Any]) -> str:
    lines = [
        "# Qoder logs — безопасные summaries для coverage",
        "",
        f"- Дата: {data['generatedAt']}.",
        f"- Объектов: {data['counts']['total']}; summaries: {data['counts']['summarized']}; отсутствует: {data['counts']['missing']}.",
        f"- Байт в summaries: {data['counts']['bytes']}.",
        "- Scope: operational metadata, SHA-256, счётчики строк/ошибок и типы событий. Prompts, message bodies, tool outputs и секреты не переносились.",
        "- Полные пути и per-file SHA хранятся в JSON summaries; здесь только object ID.",
        "",
        "| Object ID | Статус | Тип | Файлов | Байт | SHA-256 | Строк | Errors | Warnings | Timeout | Cancel | Parse errors | Первый timestamp | Последний timestamp |",
        "|---|---|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---|---|",
    ]
    for row in data["rows"]:
        summary = row.get("summary") or {}
        severity = summary.get("severityLines", {})
        lines.append(
            f"| {row['objectId']} | {row['coverageStatus']} | {row['kind']} | {summary.get('fileCount', 0)} | {summary.get('bytes', 0)} | "
            f"`{summary.get('sha256', '')}` | {summary.get('lines', 0)} | {severity.get('error', 0)} | "
            f"{severity.get('warning', 0)} | {severity.get('timeout', 0)} | {severity.get('cancelled', 0)} | "
            f"{summary.get('parseErrors', 0)} | {summary.get('firstTimestamp') or ''} | {summary.get('lastTimestamp') or ''} |"
        )
    return "\n".join(lines) + "\n"


def selftest() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        obj = root / "run"
        obj.mkdir()
        (obj / "events.jsonl").write_text(
            '{"type":"tool","role":"assistant","status":"ok"}\n'
            '{"type":"error","status":"failed"}\n', encoding="utf-8")
        (obj / "app.log").write_text("2026-11-30T10:00:00Z warning: test\n", encoding="utf-8")
        manifest = {"rows": [{"path": str(obj), "kind": "qoder-logs", "bytes": 0, "ageDays": 1}]}
        data = build_summaries(manifest)
        row = data["rows"][0]
        assert row["coverageStatus"] == "summarized"
        assert row["summary"]["fileCount"] == 2
        assert row["summary"]["severityLines"]["error"] == 1
        assert row["summary"]["severityLines"]["warning"] == 1
        assert row["summary"]["events"]["type:tool"] == 1
        assert "qoder-log-001" in render_docs(data)
    print("QODER_LOG_SUMMARY_SELFTEST_PASS")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--out-json", type=Path)
    parser.add_argument("--out-docs", type=Path, default=DEFAULT_DOCS)
    parser.add_argument("--render-only", action="store_true")
    parser.add_argument("--from-json", type=Path)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if args.render_only:
        source = args.from_json or DEFAULT_OUT / "summaries.json"
        data = json.loads(source.read_text(encoding="utf-8"))
    else:
        manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
        data = build_summaries(manifest)
    out_json = args.out_json or DEFAULT_OUT / "summaries.json"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    args.out_docs.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    args.out_docs.write_text(render_docs(data), encoding="utf-8")
    print(json.dumps(data["counts"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
