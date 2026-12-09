#!/usr/bin/env python3
"""Сводка Qoder-проектов всех томов и их упоминаний в docs."""
from __future__ import annotations

import json
import os
import re
import runpy
import sys
import time
from collections import defaultdict
from pathlib import Path

HELPERS = runpy.run_path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts/inventory_temp_cache_2026-11-28.py")
tree_size_exact = HELPERS["tree_size_exact"]
is_reparse = HELPERS["is_reparse"]
ROOT = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-30_session/qoder-log-coverage")
INVENTORY = ROOT / "all-drives-inventory-2026-11-30.json"
DOCS = Path(r"C:/Projects/Strata-3060Ti/docs")
OUT_JSON = ROOT / "qoder-project-docs-coverage-2026-11-30.json"
OUT_MD = ROOT / "qoder-project-docs-coverage-2026-11-30.md"
INDEX_DOCS = {"meta/qoder-logs.md", "meta/qoder-log-coverage-2026-11-30.md", "meta/qoder-projects-all-2026-11-30.md"}
GENERIC_SLUGS = {"e--example-documents", "c--users-example"}
UUID_RE = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.IGNORECASE)
TEXT_SUFFIXES = {".md", ".json", ".txt", ".js", ".yaml", ".yml"}


def normalize(path: Path) -> str:
    return str(path).replace("\\", "/").casefold().rstrip("/")


def measure(path: Path) -> dict:
    if path.is_file():
        info = path.stat()
        return {"files": 1, "dirs": 0, "bytes": info.st_size, "latestMtime": info.st_mtime}
    return tree_size_exact(path)


def project_name(slug: str) -> str:
    for marker in ("github-", "projects-"):
        if marker in slug.casefold():
            return slug[slug.casefold().index(marker) + len(marker):]
    return slug


def add_project(projects: dict[str, dict], slug: str, path: Path, kind: str, drive: str) -> int:
    key = slug.casefold()
    item = projects.setdefault(key, {
        "slug": slug,
        "name": project_name(slug),
        "roots": [],
        "drives": set(),
        "bytes": 0,
        "files": 0,
        "dirs": 0,
        "sessions": 0,
        "kinds": set(),
    })
    measured = tree_size_exact(path)
    item["roots"].append(str(path))
    item["drives"].add(drive)
    item["bytes"] += int(measured["bytes"])
    item["files"] += int(measured["files"])
    item["dirs"] += int(measured["dirs"])
    item["kinds"].add(kind)
    if kind == "qoder-transcripts":
        for child in path.iterdir():
            if child.is_file() and child.suffix.lower() == ".jsonl":
                item["sessions"] += 1
            elif child.is_dir() and (child / "state.json").is_file():
                item["sessions"] += 1
    elif kind in {"qoder-runtime-sessions", "qoder-cli-temp", "qoder-tmp"}:
        item["sessions"] += sum(1 for child in path.iterdir() if child.is_dir())
    return int(measured["bytes"])


def collect_projects(inventory: dict, run_bytes_by_root: dict[str, int]) -> tuple[dict[str, dict], list[dict], int]:
    projects: dict[str, dict] = {}
    service: list[dict] = []
    source_bytes = 0
    for drive in inventory["drives"]:
        for root_row in drive["roots"]:
            path = Path(root_row["path"])
            kind = root_row["kind"]
            if kind == "qoder-transcripts" and path.is_dir():
                for child in sorted(path.iterdir(), key=lambda item: item.name.casefold()):
                    if is_reparse(child):
                        continue
                    if child.is_dir():
                        source_bytes += add_project(projects, child.name, child, kind, drive["drive"])
                    else:
                        measured = measure(child)
                        service.append({"drive": drive["drive"], "path": str(child), "kind": "qoder-transcript-other", "bytes": measured["bytes"]})
                        source_bytes += int(measured["bytes"])
            elif kind == "qoder-runtime-logs" and path.is_dir():
                sessions = path / "sessions"
                if sessions.is_dir():
                    for child in sorted(sessions.iterdir(), key=lambda item: item.name.casefold()):
                        if child.is_dir() and not is_reparse(child):
                            source_bytes += add_project(projects, child.name, child, "qoder-runtime-sessions", drive["drive"])
                        elif not is_reparse(child):
                            measured = measure(child)
                            service.append({"drive": drive["drive"], "path": str(child), "kind": "qoder-runtime-session-other", "bytes": measured["bytes"]})
                            source_bytes += int(measured["bytes"])
                for child in sorted(path.iterdir(), key=lambda item: item.name.casefold()):
                    if child.name.casefold() == "sessions" or is_reparse(child):
                        continue
                    measured = measure(child)
                    if child.name.casefold() == "runs":
                        measured["bytes"] = run_bytes_by_root.get(normalize(child), int(measured["bytes"]))
                    child_kind = "qoder-runtime-runs" if child.name.casefold() == "runs" else "qoder-runtime-memory" if child.name.casefold() == "memory" else "qoder-runtime-file" if child.is_file() else "qoder-runtime-other"
                    service.append({"drive": drive["drive"], "path": str(child), "kind": child_kind, "bytes": measured["bytes"]})
                    source_bytes += int(measured["bytes"])
            elif kind == "qoder-cli-temp" and path.is_dir():
                for child in sorted(path.iterdir(), key=lambda item: item.name.casefold()):
                    if is_reparse(child):
                        continue
                    if child.is_dir():
                        source_bytes += add_project(projects, child.name, child, kind, drive["drive"])
                    else:
                        measured = measure(child)
                        service.append({"drive": drive["drive"], "path": str(child), "kind": "qoder-cli-other", "bytes": measured["bytes"]})
                        source_bytes += int(measured["bytes"])
            elif kind == "qoder-tmp" and path.is_dir():
                for child in sorted(path.iterdir(), key=lambda item: item.name.casefold()):
                    if is_reparse(child):
                        continue
                    if child.is_dir() and "--" in child.name:
                        source_bytes += add_project(projects, child.name, child, kind, drive["drive"])
                    else:
                        measured = measure(child)
                        service.append({"drive": drive["drive"], "path": str(child), "kind": "qoder-tmp-other", "bytes": measured["bytes"]})
                        source_bytes += int(measured["bytes"])
            else:
                measured = measure(path)
                service.append({"drive": drive["drive"], "path": str(path), "kind": kind, "bytes": measured["bytes"]})
                source_bytes += int(measured["bytes"])
    return projects, service, source_bytes


def collect_runtime_runs(inventory: dict) -> dict:
    approved_doc = json.loads((ROOT / "delete-candidates-after-references.json").read_text(encoding="utf-8"))
    original_doc = json.loads((ROOT / "delete-candidates.json").read_text(encoding="utf-8"))
    references_doc = json.loads((ROOT / "references.json").read_text(encoding="utf-8"))
    approved = {normalize(Path(str(row["path"]))) for row in approved_doc["candidates"]}
    original = {normalize(Path(str(row["path"]))) for row in original_doc["candidates"]}
    blocked = {normalize(Path(str(row["path"]))) for row in references_doc["rows"] if row["proposal"] != "delete-candidate"}
    now = time.time()
    rows = []
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    age_counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for drive in inventory["drives"]:
        for root_row in drive["roots"]:
            if root_row["kind"] != "qoder-runtime-logs":
                continue
            runs = Path(root_row["path"]) / "runs"
            if not runs.is_dir():
                continue
            for child in sorted(runs.iterdir(), key=lambda item: item.name.casefold()):
                if is_reparse(child):
                    continue
                measured = measure(child)
                key = normalize(child)
                status = "approved" if key in approved else "blocked" if key in blocked else "in-manifest" if key in original else "not-in-manifest"
                latest = measured.get("latestMtime") or child.stat().st_mtime
                age = max(0, int((now - latest) // 86400))
                bucket = "0-7" if age <= 7 else "8-30" if age <= 30 else "31-90" if age <= 90 else "90+"
                row = {"drive": drive["drive"], "path": str(child), "bytes": measured["bytes"], "files": measured["files"], "ageDays": age, "ageBucket": bucket, "status": status}
                rows.append(row)
                counts[status][0] += 1
                counts[status][1] += int(measured["bytes"])
                age_counts[bucket][0] += 1
                age_counts[bucket][1] += int(measured["bytes"])
    return {"rows": rows, "counts": counts, "ageCounts": age_counts}


def scan_docs(projects: dict[str, dict]) -> tuple[dict[str, list[str]], dict[str, list[str]], dict]:
    slug_matches: dict[str, list[str]] = defaultdict(list)
    session_matches: dict[str, list[str]] = defaultdict(list)
    stats = {"files": 0, "skippedLarge": 0, "errors": 0}
    slugs = {slug.casefold(): slug for slug in projects}
    for current, dirs, files in os.walk(DOCS, topdown=True, followlinks=False):
        dirs[:] = sorted(name for name in dirs if name not in {".git", "node_modules", "__pycache__"})
        for name in sorted(files):
            path = Path(current) / name
            if path.suffix.lower() not in TEXT_SUFFIXES:
                continue
            try:
                if path.stat().st_size > 25 * 1024 * 1024:
                    stats["skippedLarge"] += 1
                    continue
                text = path.read_text(encoding="utf-8", errors="replace").lower()
            except OSError:
                stats["errors"] += 1
                continue
            stats["files"] += 1
            rel = path.relative_to(DOCS).as_posix()
            for slug_lower, slug in slugs.items():
                if slug_lower in text and len(slug_matches[slug]) < 10:
                    slug_matches[slug].append(rel)
            for match in UUID_RE.finditer(text):
                value = match.group(0).lower()
                if len(session_matches[value]) < 10:
                    session_matches[value].append(rel)
    return slug_matches, session_matches, stats


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    runtime_runs = collect_runtime_runs(inventory)
    run_bytes_by_root: dict[str, int] = defaultdict(int)
    for row in runtime_runs["rows"]:
        run_bytes_by_root[normalize(Path(row["path"]).parent)] += int(row["bytes"])
    projects, service, source_bytes = collect_projects(inventory, run_bytes_by_root)
    slug_matches, session_matches, docs_stats = scan_docs(projects)
    rows = []
    counts: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for slug, item in sorted(projects.items(), key=lambda pair: pair[1]["bytes"], reverse=True):
        session_ids = set()
        for root in item["roots"]:
            root_path = Path(root)
            if root_path.is_file():
                session_ids.add(root_path.stem.lower())
            elif root_path.is_dir():
                for child in root_path.iterdir():
                    if child.is_file() and child.suffix.lower() == ".jsonl":
                        session_ids.add(child.stem.lower())
                    elif child.is_dir() and UUID_RE.fullmatch(child.name):
                        session_ids.add(child.name.lower())
        covered_sessions = sorted(value for value in session_ids if session_matches.get(value))
        slug_docs = slug_matches.get(slug, [])
        slug_outside = [path for path in slug_docs if path not in INDEX_DOCS]
        session_outside = sorted({path for value in covered_sessions for path in session_matches[value] if path not in INDEX_DOCS})
        if slug in GENERIC_SLUGS:
            status = "generic-workspace"
        elif slug_outside:
            status = "covered"
        elif session_outside:
            status = "partial"
        elif slug_docs:
            status = "index-only"
        else:
            status = "uncovered"
        row = {
            **item,
            "drives": sorted(item["drives"]),
            "kinds": sorted(item["kinds"]),
            "docsStatus": status,
            "slugDocsMatches": slug_docs,
            "sessionDocsMatchCount": len(covered_sessions),
            "sessionDocsMatches": covered_sessions[:20],
            "sessionDocsFiles": session_outside[:20],
        }
        rows.append(row)
        counts[status][0] += 1
        counts[status][1] += int(item["bytes"])
    document = {
        "date": "2026-11-30",
        "docsRoot": str(DOCS),
        "docsStats": docs_stats,
        "counts": counts,
        "sourceBytes": source_bytes,
        "projects": rows,
        "serviceAreas": service,
        "runtimeRuns": runtime_runs,
        "deletes": 0,
    }
    OUT_JSON.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# Qoder — проекты и покрытие docs",
        "",
        "`covered` — есть упоминание проекта вне индексных файлов docs; `partial` — найдены только отдельные session ID; `index-only` — проект есть только в индексном файле; `uncovered` — упоминаний нет. Это карта упоминаний, а не доказательство полноты summaries.",
        "",
        "| Статус | Проектов | Байт |",
        "|---|---:|---:|",
    ]
    for status in ("covered", "partial", "index-only", "uncovered", "generic-workspace"):
        if status in counts:
            lines.append(f"| {status} | {counts[status][0]} | {counts[status][1]} |")
    lines.extend(["", "## Проекты без содержательного упоминания в docs", "", "| Проект | Slug | Тома | Байт | Сессий | Статус | Docs matches |", "|---|---|---|---:|---:|---|---|"])
    for row in rows:
        if row["docsStatus"] in {"covered", "generic-workspace"}:
            continue
        matches = ", ".join(row["slugDocsMatches"] or row["sessionDocsFiles"][:3])
        lines.append(f"| {row['name']} | `{row['slug']}` | {', '.join(row['drives'])} | {row['bytes']} | {row['sessions']} | {row['docsStatus']} | {matches} |")
    lines.extend(["", "## Все проекты", "", "| Проект | Slug | Тома | Байт | Сессий | Статус |", "|---|---|---|---:|---:|---|"])
    for row in rows:
        lines.append(f"| {row['name']} | `{row['slug']}` | {', '.join(row['drives'])} | {row['bytes']} | {row['sessions']} | {row['docsStatus']} |")
    lines.extend(["", "## Общие workspace-каталоги", "", "| Slug | Тома | Байт |", "|---|---|---:|"])
    for row in rows:
        if row["docsStatus"] == "generic-workspace":
            lines.append(f"| `{row['slug']}` | {', '.join(row['drives'])} | {row['bytes']} |")
    lines.extend(["", "## Runtime runs", "", "| Статус | Объектов | Байт |", "|---|---:|---:|"])
    for status in ("approved", "blocked", "in-manifest", "not-in-manifest"):
        if status in runtime_runs["counts"]:
            lines.append(f"| {status} | {runtime_runs['counts'][status][0]} | {runtime_runs['counts'][status][1]} |")
    lines.extend(["", "### Возраст runtime runs", "", "| Дней | Объектов | Байт |", "|---|---:|---:|"])
    for bucket in ("0-7", "8-30", "31-90", "90+"):
        if bucket in runtime_runs["ageCounts"]:
            lines.append(f"| {bucket} | {runtime_runs['ageCounts'][bucket][0]} | {runtime_runs['ageCounts'][bucket][1]} |")
    lines.extend(["", "### Крупнейшие runs вне manifest #66", "", "| Путь | Байт | Возраст дней |", "|---|---:|---:|"])
    for row in sorted((item for item in runtime_runs["rows"] if item["status"] == "not-in-manifest"), key=lambda item: int(item["bytes"]), reverse=True)[:50]:
        lines.append(f"| `{row['path']}` | {row['bytes']} | {row['ageDays']} |")
    lines.extend(["", "## Служебные области вне проектов", "", "| Том | Путь | Тип | Байт |", "|---|---|---|---:|"])
    for row in sorted(service, key=lambda item: int(item["bytes"]), reverse=True):
        lines.append(f"| {row['drive']} | `{row['path']}` | {row['kind']} | {row['bytes']} |")
    lines.extend(["", "Полные данные — в JSON. Ничего не удалено и не перемещено."])
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"projects": len(rows), "counts": counts, "docsStats": docs_stats}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
