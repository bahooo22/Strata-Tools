#!/usr/bin/env python3
"""Быстрая проверка ссылок по файлам, уже найденным Grep."""
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import sys
import tempfile
from pathlib import Path, PureWindowsPath
from typing import Any

HELPER_PATH = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/check_temp_cache_references_2026-11-28.py")
DEFAULT_INVENTORY = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-30_session/qoder-log-coverage/reference-review-manifest.json")
DEFAULT_OUT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-30_session/qoder-log-coverage")
ALL_LOGS_OUT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-30_session/qoder-all-logs")
DEFAULT_DELETE = DEFAULT_OUT / "delete-candidates.json"
GLM_ROOT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")
CURRENT_SESSIONS = (
    "443fddf1-c6a1-4de1-a762-0b61e5ca941c",
    "b8bd12b8-6374-404d-a27b-d1937edfbc11",
    "9ba7a8a6-9973-4bce-8a66-93acde030932",
)
INDEX_DOC_PATHS = (
    Path(r"C:/Projects/Strata-3060Ti/docs/meta/qoder-logs.md"),
    Path(r"C:/Projects/Strata-3060Ti/docs/meta/qoder-log-coverage-2026-11-30.md"),
    Path(r"C:/Projects/Strata-3060Ti/docs/meta/qoder-projects-all-2026-11-30.md"),
    Path(r"C:/Projects/Strata-3060Ti/docs/meta/qoder-logs-all-2026-11-30.md"),
)
ACTIVE_PREFIXES = (
    "c:/projects/strata-3060ti/",
    "c:/users/example/.qoder/projects/",
    "c:/users/example/.qoder/tmp/",
    "e:/temp/qoder-cli/",
    "e:/example/documents/source/github/_work_with_llm/glm/scripts/",
)
HISTORY_PREFIXES = (
    "e:/example/documents/source/github/_work_with_llm/glm/",
    "c:/projects/strata-3060ti/docs/archive/",
)


def load_helper():
    spec = importlib.util.spec_from_file_location("qoder_log_reference_helper", HELPER_PATH)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load reference helper")
    helper = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    return helper


def normalized(path: Path) -> str:
    return str(path).replace("\\", "/").casefold()


def is_excluded(path: Path) -> bool:
    value = normalized(path)
    if value.startswith(normalized(DEFAULT_OUT) + "/") or value.startswith(normalized(ALL_LOGS_OUT) + "/"):
        return True
    if value in {normalized(path) for path in INDEX_DOC_PATHS}:
        return True
    if "/.qoder/tmp/" in value and "/tool-outputs/" in value:
        return True
    if any(session in value for session in CURRENT_SESSIONS) and any(marker in value for marker in ("/.qoder/projects/", "/.qoder/tmp/", "/e:/temp/qoder-cli/")):
        return True
    return False


def classify(path: Path) -> str:
    value = normalized(path)
    if "/docs/archive/" in value or value.startswith("c:/projects/strata-3060ti/docs/archive/"):
        return "history"
    if value.startswith(HISTORY_PREFIXES[0]) and not value.startswith("e:/example/documents/source/github/_work_with_llm/glm/scripts/"):
        return "history"
    return "active"


def read_matched_files(list_paths: list[Path], errors: list[str]) -> tuple[list[Path], int]:
    files: list[Path] = []
    seen: set[str] = set()
    excluded = 0
    for list_path in list_paths:
        try:
            lines = list_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            errors.append(str(exc))
            continue
        for line in lines:
            value = line.strip()
            if not value or value.startswith("Found "):
                continue
            path = Path(value)
            if is_excluded(path):
                excluded += 1
                continue
            if classify(path) == "ignore":
                continue
            key = normalized(path)
            if key in seen:
                continue
            seen.add(key)
            if not path.is_file():
                errors.append("matched file unavailable: " + value)
                continue
            files.append(path)
    return files, excluded


def row_needles(helper, row: dict[str, Any]) -> list[bytes]:
    values = helper.needles_for(row)
    return sorted({value.encode("utf-8") for value in values if len(value) >= 6}, key=len, reverse=True)


def identifier_map(rows: list[dict[str, Any]]) -> dict[str, set[str]]:
    result: dict[str, set[str]] = {}
    for row in rows:
        path = PureWindowsPath(str(row["path"]))
        identifier = path.parent.name if path.name == "manifest.json" else path.name
        result.setdefault(identifier.casefold(), set()).add(str(row["path"]))
    return result


def resolve_grep_path(value: str) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    candidate = GLM_ROOT.parent / path
    if candidate.exists():
        return candidate.resolve(strict=False)
    return path.resolve(strict=False)


def scan_grep_matches(list_paths: list[Path], rows: list[dict[str, Any]], errors: list[str]):
    references = {str(row["path"]): [] for row in rows}
    identifiers = identifier_map(rows)
    stats = {"lines": 0, "matched": 0, "excluded": 0, "unknown": 0}
    for list_path in list_paths:
        try:
            lines = list_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as exc:
            errors.append(str(exc))
            continue
        for line in lines:
            stats["lines"] += 1
            if ":" not in line:
                continue
            raw_path, raw_identifier = line.rsplit(":", 1)
            path = resolve_grep_path(raw_path.strip())
            if is_excluded(path):
                stats["excluded"] += 1
                continue
            candidates = identifiers.get(raw_identifier.strip().casefold(), set())
            if not candidates:
                stats["unknown"] += 1
                continue
            stats["matched"] += 1
            for candidate in candidates:
                bucket = references[candidate]
                value = str(path)
                if value not in bucket and len(bucket) < 50:
                    bucket.append(value)
    active: dict[str, list[str]] = {}
    history: dict[str, list[str]] = {}
    for path, refs in references.items():
        active[path] = [ref for ref in refs if classify(Path(ref)) != "history"]
        history[path] = [ref for ref in refs if classify(Path(ref)) == "history"]
    return active, history, stats


def scan_files(files: list[Path], rows: list[dict[str, Any]], helper, errors: list[str]):
    references = {str(row["path"]): [] for row in rows}
    needle_to_paths: dict[bytes, set[str]] = {}
    for row in rows:
        for needle in row_needles(helper, row):
            needle_to_paths.setdefault(needle, set()).add(str(row["path"]))
    if not needle_to_paths:
        return references
    pattern = re.compile(b"|".join(re.escape(value) for value in sorted(needle_to_paths, key=len, reverse=True)))
    overlap = max(map(len, needle_to_paths)) - 1
    for path in files:
        bucket_kind = classify(path)
        if bucket_kind == "ignore":
            continue
        try:
            with path.open("rb") as handle:
                tail = b""
                while True:
                    chunk = handle.read(1024 * 1024)
                    if not chunk:
                        break
                    data = tail + chunk
                    for match in pattern.finditer(data):
                        for candidate in needle_to_paths.get(match.group(0), ()):
                            bucket = references[candidate]
                            value = str(path)
                            if value not in bucket and len(bucket) < 50:
                                bucket.append(value)
                    tail = data[-overlap:] if overlap else b""
        except OSError as exc:
            errors.append(str(exc))
    active: dict[str, list[str]] = {}
    history: dict[str, list[str]] = {}
    for path, refs in references.items():
        living: list[str] = []
        historical: list[str] = []
        for ref in refs:
            if classify(Path(ref)) == "history":
                if ref not in historical:
                    historical.append(ref)
            else:
                living.append(ref)
        active[path] = living
        history[path] = historical
    return active, history


def selftest() -> int:
    helper = load_helper()
    with tempfile.TemporaryDirectory(prefix="qoder-log-refs-fast-") as temporary:
        root = Path(temporary)
        active_root = root / "active"
        history_root = root / "docs" / "archive"
        active_root.mkdir()
        history_root.mkdir(parents=True)
        row = {"path": "C:/logs/unique-log-id", "kind": "qoder-logs", "proposedAction": "review"}
        active_file = active_root / "active.md"
        history_file = history_root / "old.md"
        active_file.write_text("x" * (1024 * 1024 - 5) + "unique-log-id" + "y", encoding="utf-8")
        history_file.write_text("C:/logs/unique-log-id\n", encoding="utf-8")
        matched = root / "matched.txt"
        matched.write_text(str(active_file) + "\n" + str(history_file) + "\n", encoding="utf-8")
        files, excluded = read_matched_files([matched], [])
        assert excluded == 0
        active, history = scan_files(files, [row], helper, [])
        assert active[row["path"]] == [str(active_file)]
        assert history[row["path"]] == [str(history_file)]
        tool_output = root / ".qoder" / "tmp" / "session" / "tool-outputs" / "grep.txt"
        tool_output.parent.mkdir(parents=True)
        tool_output.write_text(str(active_file) + "\n", encoding="utf-8")
        matched_tool_output = root / "matched-tool-output.txt"
        matched_tool_output.write_text(str(tool_output) + "\n", encoding="utf-8")
        files, excluded = read_matched_files([matched_tool_output], [])
        assert files == [] and excluded == 1
        grep_matches = root / "grep-matches.txt"
        grep_matches.write_text(str(active_file) + ":unique-log-id\n" + str(history_file) + ":unique-log-id\n", encoding="utf-8")
        active, history, stats = scan_grep_matches([grep_matches], [row], [])
        assert active[row["path"]] == [str(active_file)]
        assert history[row["path"]] == [str(history_file)]
        assert stats["matched"] == 2
    print("QODER_LOG_REFERENCE_FAST_SELFTEST_PASS")
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--inventory", type=Path, default=DEFAULT_INVENTORY)
    parser.add_argument("--delete-list", type=Path, default=DEFAULT_DELETE)
    parser.add_argument("--matched-files", nargs="+", type=Path)
    parser.add_argument("--grep-matches", nargs="+", type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--md-out", type=Path)
    parser.add_argument("--delete-out", type=Path)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if not args.matched_files and not args.grep_matches:
        parser.error("--matched-files or --grep-matches is required")
    helper = load_helper()
    inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
    rows = inventory["rows"]
    errors: list[str] = []
    grep_stats = None
    if args.grep_matches:
        active, history, grep_stats = scan_grep_matches(args.grep_matches, rows, errors)
        files_count = 0
        excluded = grep_stats["excluded"]
        print(f"REFERENCE_GREP lines={grep_stats['lines']} matched={grep_stats['matched']} excluded={excluded}", flush=True)
    else:
        files, excluded = read_matched_files(args.matched_files, errors)
        files_count = len(files)
        print(f"REFERENCE_FILES matched={len(files)} excluded={excluded}", flush=True)
        active, history = scan_files(files, rows, helper, errors)
    delete_doc = json.loads(args.delete_list.read_text(encoding="utf-8"))
    delete_by_path = {str(row["path"]): row for row in delete_doc["candidates"]}
    output: list[dict[str, Any]] = []
    counts: dict[str, list[int]] = {}
    for row in rows:
        path = str(row["path"])
        item = dict(row)
        item["activeReferences"] = active[path]
        item["historicalReferences"] = history[path]
        if errors:
            item["referenceStatus"] = "scan-incomplete"
            item["proposal"] = "archive-or-review"
        else:
            item["referenceStatus"] = "both" if active[path] and history[path] else "active" if active[path] else "historical" if history[path] else "none"
            item["proposal"] = "archive-or-review" if active[path] else "delete-candidate"
        output.append(item)
        bucket = counts.setdefault(str(item["proposal"]), [0, 0])
        bucket[0] += 1
        size_source = delete_by_path.get(path, row) if item["proposal"] == "delete-candidate" else row
        bucket[1] += int(size_source.get("bytes", 0))
    out_json = args.json_out or DEFAULT_OUT / "references.json"
    out_md = args.md_out or DEFAULT_OUT / "references.md"
    document = {
        "inventory": str(args.inventory),
        "matchedLists": [str(path) for path in (args.grep_matches or args.matched_files)],
        "matchedFiles": files_count,
        "grepStats": grep_stats,
        "excludedFiles": excluded,
        "rows": output,
        "scanErrors": errors,
        "moves": 0,
        "deletes": 0,
    }
    out_json.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Qoder logs — проверка ссылок",
        "",
        "| Предложение | Объектов | Байт |",
        "|---|---:|---:|",
    ]
    for key, value in sorted(counts.items()):
        lines.append(f"| {key} | {value[0]} | {value[1]} |")
    if grep_stats is not None:
        lines.extend(["", f"Проверено совпадений: {grep_stats['matched']}; исключено служебных: {excluded}."])
    else:
        lines.extend(["", f"Проверено файлов: {files_count}; исключено служебных: {excluded}."])
    if errors:
        lines.extend(["", f"Scan неполный: {len(errors)} ошибок; удаление заблокировано."])
    lines.extend(["", "## Объекты с активными или историческими ссылками", "", "| Путь | Байт | Статус |", "|---|---:|---|"])
    for row in sorted((item for item in output if item["proposal"] != "delete-candidate"), key=lambda item: int(item.get("bytes", 0)), reverse=True)[:200]:
        path = str(row["path"]).replace("|", "\\|")
        lines.append(f"| `{path}` | {int(row.get('bytes', 0))} | {row['referenceStatus']} |")
    lines.extend(["", "Полные списки ссылок — в `references.json`. Ничего не удалено и не перемещено."])
    out_md.write_text("\n".join(lines) + "\n", encoding="utf-8")
    approved = [delete_by_path[str(row["path"])] for row in output if row["proposal"] == "delete-candidate" and str(row["path"]) in delete_by_path]
    delete_out = args.delete_out or DEFAULT_OUT / "delete-candidates-after-references.json"
    delete_out.write_text(json.dumps({
        "taskId": "QODER-LOG-CLEANUP",
        "confirmationRequired": True,
        "coverageManifestSha256": delete_doc.get("coverageManifestSha256"),
        "count": len(approved),
        "bytes": sum(int(row["bytes"]) for row in approved),
        "candidates": approved,
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(output), "counts": counts, "scanErrors": len(errors), "deleteCandidates": len(approved)}, ensure_ascii=False))
    return 0 if not errors else 2


if __name__ == "__main__":
    raise SystemExit(main())
