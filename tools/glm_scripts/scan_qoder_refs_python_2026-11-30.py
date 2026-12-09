#!/usr/bin/env python3
"""Потоковый exact-scan ссылок Qoder logs по префиксному Trie."""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-30_session/qoder-all-logs")
MANIFEST = ROOT / "all-qoder-logs-manifest.json"
DEFAULT_OUT = ROOT / "python-scan-matches.txt"
ROOTS = (
    Path(r"C:/Projects/Strata-3060Ti"),
    Path(r"C:/Users/eXample/.qoder/projects"),
    Path(r"C:/Users/eXample/.qoder/tmp"),
    Path(r"E:/Temp/qoder-cli"),
    Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm"),
    Path(r"Z:/Users/eXample/.qoder/projects"),
    Path(r"Z:/Users/eXample/.qoder/tmp"),
)
SUFFIXES = {".md", ".txt", ".py", ".ps1", ".sh", ".bat", ".json", ".jsonl", ".yaml", ".yml", ".mmd", ".js", ".cmake", ".log"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", "tool-outputs", "qoder-all-logs", "qoder-log-coverage"}
CURRENT_SESSIONS = (
    "443fddf1-c6a1-4de1-a762-0b61e5ca941c",
    "b8bd12b8-6374-404d-a27b-d1937edfbc11",
    "9ba7a8a6-9973-4bce-8a66-93acde030932",
)
PREFIX_RE = re.compile(rb"2026|qoder-context|sdk-daemon|[a-z]--", re.IGNORECASE)


def normalized(path: Path) -> str:
    return str(path).replace("\\", "/").lower()


def identifiers(rows: list[dict]) -> dict[bytes, bytes]:
    result: dict[bytes, bytes] = {}
    for row in rows:
        path = Path(str(row["path"]))
        name = path.parent.name if path.name == "manifest.json" else path.name
        result[name.lower().encode("utf-8")] = name.encode("utf-8")
    return result


def build_trie(values: dict[bytes, bytes]):
    root = {"children": {}, "terminal": None}
    for key, original in values.items():
        node = root
        for byte in key:
            node = node["children"].setdefault(byte, {"children": {}, "terminal": None})
        node["terminal"] = original
    return root


def trie_matches(data: bytes, start: int, trie) -> list[bytes]:
    node = trie
    matches: list[bytes] = []
    index = start
    while index < len(data):
        node = node["children"].get(data[index])
        if node is None:
            break
        if node["terminal"] is not None:
            matches.append(node["terminal"])
        index += 1
    return matches


def iter_files(root: Path, errors: list[str]):
    if not root.exists():
        return
    for current, dirs, files in os.walk(root, topdown=True, followlinks=False):
        here = Path(current)
        dirs[:] = sorted(name for name in dirs if name.lower() not in SKIP_DIRS and not (here / name).is_symlink())
        for name in sorted(files):
            path = here / name
            if path.suffix.lower() not in SUFFIXES or path.is_symlink():
                continue
            value = normalized(path)
            if any(session in value for session in CURRENT_SESSIONS):
                continue
            yield path


def scan(rows: list[dict], out_path: Path) -> dict:
    values = identifiers(rows)
    trie = build_trie(values)
    overlap = max(map(len, values)) - 1
    stats = {"files": 0, "bytes": 0, "matches": 0, "errors": 0}
    with out_path.open("w", encoding="utf-8", newline="\n") as output:
        for root in ROOTS:
            print("SCAN_ROOT " + str(root), flush=True)
            for path in iter_files(root, []):
                try:
                    found: set[bytes] = set()
                    with path.open("rb") as handle:
                        tail = b""
                        while True:
                            chunk = handle.read(1024 * 1024)
                            if not chunk:
                                break
                            stats["bytes"] += len(chunk)
                            data = (tail + chunk).lower()
                            for match in PREFIX_RE.finditer(data):
                                found.update(trie_matches(data, match.start(), trie))
                            tail = data[-overlap:] if overlap else b""
                    stats["files"] += 1
                    for identifier in sorted(found):
                        output.write(str(path) + ":" + identifier.decode("utf-8") + "\n")
                        stats["matches"] += 1
                except OSError as exc:
                    stats["errors"] += 1
                    print("FILE_ERROR " + str(path) + " " + repr(exc), flush=True)
    return stats


def selftest() -> int:
    with tempfile.TemporaryDirectory(prefix="qoder-ref-trie-") as temporary:
        root = Path(temporary)
        rows = [{"path": r"C:/logs/2026-11-07T14-29-40-596-08-00-bz40q0-p1640"}]
        values = identifiers(rows)
        trie = build_trie(values)
        data = b"x" * (1024 * 1024 - 10) + b"2026-11-07T14-29-40-596-08-00-bz40q0-p1640"
        found: set[bytes] = set()
        overlap = max(map(len, values)) - 1
        tail = b""
        for start in range(0, len(data), 1024 * 1024):
            chunk = data[start:start + 1024 * 1024]
            window = (tail + chunk).lower()
            for match in PREFIX_RE.finditer(window):
                found.update(trie_matches(window, match.start(), trie))
            tail = window[-overlap:]
        assert {value.lower() for value in found} == set(values)
    print("QODER_REF_TRIE_SELFTEST_PASS")
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--selftest", action="store_true")
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    rows = json.loads(args.manifest.read_text(encoding="utf-8"))["rows"]
    stats = scan(rows, args.out)
    print(json.dumps(stats, ensure_ascii=False))
    return 0 if not stats["errors"] else 2


if __name__ == "__main__":
    raise SystemExit(main())
