#!/usr/bin/env python3
"""Metadata-only индекс Qoder project logs и сводки для glm/docs."""
from __future__ import annotations

import argparse
from collections import Counter
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
from typing import Any


SCHEMA_VERSION = 1
PRIORITY_PROJECTS = (
    "Strata-3060Ti",
    "github-desktop-bahooo",
    "xswitcher",
    "Qoder-i18n",
    "BaHooo-ReSharper.LanguagePack.ru",
)
RETENTION_NOTE = "raw logs/cache/backups/superseded/session сохранены; moves/deletes 0"
REPARSE = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)


class IndexErrorWorkflow(RuntimeError):
    """Ошибка metadata input или безопасной записи."""


def utc_iso(timestamp: float) -> str:
    """UTC ISO без дробной части."""
    return dt.datetime.fromtimestamp(timestamp, dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def json_bytes(document: dict[str, Any]) -> bytes:
    """Детерминированный JSON с завершающим переводом строки."""
    return (json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def read_metadata(path: Path) -> tuple[Any, str, int]:
    """Читает только явно переданный JSON metadata input."""
    try:
        raw = path.read_bytes()
        data = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise IndexErrorWorkflow("не читается metadata input %s: %s" % (path.name, exc)) from exc
    return data, hashlib.sha256(raw).hexdigest(), len(raw)


def is_reparse(path: Path) -> bool:
    """Symlink/junction/reparse point без перехода по нему."""
    try:
        return bool(path.lstat().st_file_attributes & REPARSE)
    except (OSError, AttributeError):
        return path.is_symlink()


def is_inside(path: Path, base: Path) -> bool:
    """Проверка resolved path внутри разрешённого проекта."""
    try:
        return path.resolve().is_relative_to(base.resolve())
    except (OSError, ValueError):
        return False


def mtime_max(current: float | None, timestamp: float) -> float:
    """Максимум mtime без потери точности."""
    return timestamp if current is None else max(current, timestamp)


def scan_project(project: Path) -> dict[str, Any]:
    """Собирает metadata одного проекта, не открывая ни одного файла."""
    row: dict[str, Any] = {
        "slug": project.name,
        "jsonlCount": 0,
        "jsonlBytes": 0,
        "sessionSidecarDirs": 0,
        "subagentsDirs": 0,
        "compressionV2Dirs": 0,
        "otherFileCount": 0,
        "otherFileBytes": 0,
        "latestMtime": None,
        "skippedExternalSymlinks": 0,
        "errors": 0,
    }
    latest: float | None = None

    def walk_error(_error: OSError) -> None:
        row["errors"] += 1

    try:
        latest = mtime_max(latest, project.stat().st_mtime)
    except OSError:
        row["errors"] += 1

    for current, dirs, files in os.walk(project, topdown=True, followlinks=False, onerror=walk_error):
        here = Path(current)
        kept_dirs = []
        for name in sorted(dirs):
            path = here / name
            if is_reparse(path):
                if not is_inside(path, project):
                    row["skippedExternalSymlinks"] += 1
                continue
            try:
                latest = mtime_max(latest, path.stat().st_mtime)
            except OSError:
                row["errors"] += 1
            low = name.lower()
            if low == "subagents":
                row["subagentsDirs"] += 1
            elif low == "compression-v2":
                row["compressionV2Dirs"] += 1
            elif here == project:
                row["sessionSidecarDirs"] += 1
            kept_dirs.append(name)
        dirs[:] = kept_dirs

        for name in sorted(files):
            path = here / name
            if is_reparse(path):
                if not is_inside(path, project):
                    row["skippedExternalSymlinks"] += 1
                continue
            try:
                info = path.stat()
            except OSError:
                row["errors"] += 1
                continue
            latest = mtime_max(latest, info.st_mtime)
            if here == project and path.suffix.lower() == ".jsonl":
                row["jsonlCount"] += 1
                row["jsonlBytes"] += info.st_size
            else:
                row["otherFileCount"] += 1
                row["otherFileBytes"] += info.st_size

    row["latestMtime"] = utc_iso(latest) if latest is not None else None
    return row


def project_totals(projects: list[dict[str, Any]]) -> dict[str, int]:
    """Суммарные счётчики project index."""
    fields = (
        "jsonlCount", "jsonlBytes", "sessionSidecarDirs", "subagentsDirs",
        "compressionV2Dirs", "otherFileCount", "otherFileBytes",
        "skippedExternalSymlinks", "errors",
    )
    return {
        "projects": len(projects),
        **{field: sum(integer(project.get(field)) for project in projects) for field in fields},
    }


def build_projects(root: Path) -> dict[str, Any]:
    """Сканирует только непосредственные project dirs."""
    root = root.resolve()
    if not root.is_dir():
        raise IndexErrorWorkflow("каталог projects не найден: %s" % root)
    projects: list[dict[str, Any]] = []
    skipped_external = 0
    errors = 0
    try:
        entries = sorted(root.iterdir(), key=lambda path: path.name)
    except OSError as exc:
        raise IndexErrorWorkflow("не читается каталог projects: %s" % exc) from exc
    for path in entries:
        if is_reparse(path):
            if not is_inside(path, root):
                skipped_external += 1
            continue
        if not path.is_dir():
            continue
        projects.append(scan_project(path))
    projects.sort(key=lambda item: item["slug"])
    totals = project_totals(projects)
    totals["skippedExternalSymlinks"] += skipped_external
    totals["errors"] += errors
    return {
        "schemaVersion": SCHEMA_VERSION,
        "root": root.name,
        "scope": "direct project dirs; metadata only",
        "readContents": False,
        "counts": totals,
        "projects": projects,
    }


def integer(value: Any) -> int:
    """Безопасное неотрицательное целое из metadata input."""
    return value if type(value) is int and value >= 0 else 0


def drive_totals(inventory: dict[str, Any]) -> dict[str, Any]:
    """Агрегаты drive inventory без переноса путей и строк rows."""
    drives = inventory.get("drives")
    rows = inventory.get("rows")
    if not isinstance(drives, list) or not isinstance(rows, list):
        raise IndexErrorWorkflow("drive inventory требует drives и rows")
    normalized = [str(item).upper() for item in drives]
    if "P:" in normalized or any(str(row.get("drive", "")).upper() == "P:" for row in rows if isinstance(row, dict)):
        raise IndexErrorWorkflow("P: исключён из drive inventory")
    by_drive: dict[str, Counter] = {}
    total: Counter = Counter()
    for row in rows:
        if not isinstance(row, dict):
            continue
        drive = str(row.get("drive", "")).upper()
        if not drive:
            continue
        bucket = by_drive.setdefault(drive, Counter())
        for key in ("files", "dirs", "bytes", "errors"):
            value = integer(row.get(key))
            bucket[key] += value
            total[key] += value
        bucket["rows"] += 1
        total["rows"] += 1
    for drive in normalized:
        by_drive.setdefault(drive, Counter())
    return {
        "files": total["files"],
        "dirs": total["dirs"],
        "bytes": total["bytes"],
        "errors": total["errors"],
        "rows": total["rows"],
        "byDrive": [
            {
                "drive": drive,
                "files": by_drive[drive]["files"],
                "dirs": by_drive[drive]["dirs"],
                "bytes": by_drive[drive]["bytes"],
                "errors": by_drive[drive]["errors"],
                "rows": by_drive[drive]["rows"],
            }
            for drive in sorted(by_drive)
        ],
    }


def validate_project_index(data: Any) -> list[dict[str, Any]]:
    """Проверяет форму project index, не читая исходные логи."""
    if not isinstance(data, dict) or not isinstance(data.get("projects"), list):
        raise IndexErrorWorkflow("project index требует projects")
    projects = []
    count_fields = (
        "jsonlCount", "jsonlBytes", "sessionSidecarDirs", "subagentsDirs",
        "compressionV2Dirs", "otherFileCount", "otherFileBytes",
    )
    for item in data["projects"]:
        if not isinstance(item, dict) or not isinstance(item.get("slug"), str):
            raise IndexErrorWorkflow("project index содержит некорректную запись")
        if any(type(item.get(name)) is not int or item[name] < 0 for name in count_fields):
            raise IndexErrorWorkflow("project index содержит некорректные counts")
        projects.append(item)
    projects.sort(key=lambda item: item["slug"])
    return projects


def public_project(item: dict[str, Any]) -> dict[str, Any]:
    """Whitelist metadata-полей проекта для публичного summary."""
    fields = (
        "slug", "jsonlCount", "jsonlBytes", "sessionSidecarDirs", "subagentsDirs",
        "compressionV2Dirs", "otherFileCount", "otherFileBytes", "latestMtime",
    )
    numeric = set(fields) - {"slug", "latestMtime"}
    return {name: (integer(item.get(name)) if name in numeric else item.get(name)) for name in fields}


def priority_key(value: str) -> str:
    """Нормализация separators и регистра для priority matching."""
    return value.replace(".", "-").replace("_", "-").casefold()


def priority_projects(projects: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Нормализованный substring matching в заданном порядке приоритетов."""
    selected = []
    seen = set()
    for priority in PRIORITY_PROJECTS:
        needle = priority_key(priority)
        for item in projects:
            slug = item["slug"]
            if slug in seen or needle not in priority_key(slug):
                continue
            selected.append({"priority": priority, **public_project(item)})
            seen.add(slug)
    return selected


def mib(value: int) -> str:
    """Человекочитаемый MiB с запятой."""
    return f"{value / (1 << 20):,.1f}"


def md_cell(value: object) -> str:
    """Безопасная ячейка Markdown-таблицы."""
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def summary_markdown(document: dict[str, Any]) -> str:
    """Краткая сводка без absolute paths и raw contents."""
    sources = document["sources"]
    drive = document["driveTotals"]
    projects = document["projectTotals"]
    lines = [
        "# Индекс Qoder logs",
        "",
        "- Provenance: `%s` (%d байт, SHA-256 `%s`); `%s` (%d байт, SHA-256 `%s`)." % (
            sources[0]["name"], sources[0]["bytes"], sources[0]["sha256"],
            sources[1]["name"], sources[1]["bytes"], sources[1]["sha256"]),
        "- Область: metadata-only; JSONL, state, prompts, message bodies, tool results и encrypted blobs не читались.",
        "- Диски: %s; `P:` исключён." % ", ".join(item["drive"] for item in drive["byDrive"]),
        "",
        "## Общие totals",
        "",
        "| Источник | Файлов | Каталогов | Байт | МиБ | Ошибки |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
        "| Drive inventory | %d | %d | %d | %s | %d |" % (
            drive["files"], drive["dirs"], drive["bytes"], mib(drive["bytes"]), drive["errors"]),
        "| Project index | %d JSONL + %d other | %d sidecar | %d | %s | %d |" % (
            projects["jsonlCount"], projects["otherFileCount"],
            projects["sessionSidecarDirs"], projects["jsonlBytes"] + projects["otherFileBytes"],
            mib(projects["jsonlBytes"] + projects["otherFileBytes"]), projects["errors"]),
        "",
        "## Приоритетные проекты",
        "",
        "| Приоритет | Проект | JSONL | Session dirs | Subagents | compression-v2 | Other files | Latest UTC |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for item in document["priorityProjects"]:
        lines.append("| %s | %s | %d | %d | %d | %d | %d | %s |" % (
            md_cell(item["priority"]), md_cell(item["slug"]), item["jsonlCount"],
            item["sessionSidecarDirs"], item["subagentsDirs"], item["compressionV2Dirs"],
            item["otherFileCount"], md_cell(item.get("latestMtime") or "—"),
        ))
    if not document["priorityProjects"]:
        lines.append("| — | — | 0 | 0 | 0 | 0 | 0 | — |")
    lines.extend(["", "## Сохранность", "", RETENTION_NOTE + ".", ""])
    return "\n".join(lines)


def build_summaries(inventory_path: Path, projects_path: Path) -> dict[Path, bytes]:
    """Собирает три outputs только из двух metadata JSON."""
    inventory, inventory_sha, inventory_size = read_metadata(inventory_path)
    project_index, projects_sha, projects_size = read_metadata(projects_path)
    if not isinstance(inventory, dict):
        raise IndexErrorWorkflow("drive inventory должен быть объектом")
    projects = validate_project_index(project_index)
    drives = drive_totals(inventory)
    totals = project_totals(projects)
    document = {
        "schemaVersion": SCHEMA_VERSION,
        "scope": "metadata-only",
        "sources": [
            {"role": "driveInventory", "name": inventory_path.name, "bytes": inventory_size, "sha256": inventory_sha},
            {"role": "projectIndex", "name": projects_path.name, "bytes": projects_size, "sha256": projects_sha},
        ],
        "driveTotals": drives,
        "projectTotals": totals,
        "priorityProjects": priority_projects(projects),
        "retentionNote": RETENTION_NOTE,
    }
    markdown = summary_markdown(document).encode("utf-8")
    return {
        Path("qoder-log-index.json"): json_bytes(document),
        Path("QODER_LOG_INDEX.md"): markdown,
        Path("qoder-logs.md"): markdown,
    }


def write_outputs(outputs: dict[Path, bytes], base: Path) -> None:
    """Безопасная запись с отказом от output symlink."""
    for relative, content in outputs.items():
        path = base / relative
        if path.is_symlink():
            raise IndexErrorWorkflow("выходной symlink запрещён: %s" % relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def output_drift(outputs: dict[Path, bytes], base: Path) -> list[Path]:
    """Read-only сравнение точных bytes."""
    drift = []
    for relative, expected in outputs.items():
        path = base / relative
        if path.is_symlink():
            drift.append(path)
            continue
        try:
            actual = path.read_bytes()
        except OSError:
            drift.append(path)
            continue
        if actual != expected:
            drift.append(path)
    return drift


def cmd_projects(args: argparse.Namespace) -> dict[str, Any]:
    """Подкоманда projects."""
    document = build_projects(Path(args.root))
    outputs = {Path(args.out): json_bytes(document)}
    if args.check:
        drift = output_drift(outputs, Path("."))
        if drift:
            print("DRIFT: %s" % args.out, file=sys.stderr)
            return {"result": "blocked", "drift": [str(args.out)]}
        return {"result": "pass", "projects": document["counts"]["projects"]}
    write_outputs(outputs, Path("."))
    return {"result": "pass", "projects": document["counts"]["projects"], "out": str(args.out)}


def cmd_summaries(args: argparse.Namespace) -> dict[str, Any]:
    """Подкоманда summaries."""
    relative = build_summaries(Path(args.inventory), Path(args.projects))
    outputs = {
        Path(args.glm_out) / "qoder-log-index.json": relative[Path("qoder-log-index.json")],
        Path(args.glm_out) / "QODER_LOG_INDEX.md": relative[Path("QODER_LOG_INDEX.md")],
        Path(args.docs_out) / "qoder-logs.md": relative[Path("qoder-logs.md")],
    }
    if args.check:
        drift = output_drift(outputs, Path("."))
        if drift:
            for path in drift:
                print("DRIFT: %s" % path.as_posix(), file=sys.stderr)
            return {"result": "blocked", "drift": [path.as_posix() for path in drift]}
        return {"result": "pass", "files": [path.as_posix() for path in outputs]}
    write_outputs(outputs, Path("."))
    return {"result": "pass", "files": [path.as_posix() for path in outputs]}


def build_parser() -> argparse.ArgumentParser:
    """CLI генератора."""
    parser = argparse.ArgumentParser(description="Metadata-only Qoder log index")
    sub = parser.add_subparsers(dest="command", required=True)
    projects = sub.add_parser("projects")
    projects.add_argument("--root", type=Path, required=True)
    projects.add_argument("--out", type=Path, required=True)
    projects.add_argument("--check", action="store_true")
    projects.set_defaults(func=cmd_projects)
    summaries = sub.add_parser("summaries")
    summaries.add_argument("--inventory", type=Path, required=True)
    summaries.add_argument("--projects", type=Path, required=True)
    summaries.add_argument("--glm-out", type=Path, required=True)
    summaries.add_argument("--docs-out", type=Path, required=True)
    summaries.add_argument("--check", action="store_true")
    summaries.set_defaults(func=cmd_summaries)
    return parser


def main(argv: list[str] | None = None) -> int:
    """Точка входа."""
    try:
        args = build_parser().parse_args(argv)
        result = args.func(args)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 1 if result.get("result") == "blocked" else 0
    except (IndexErrorWorkflow, OSError, UnicodeError, json.JSONDecodeError, TypeError, KeyError) as exc:
        print(json.dumps({"result": "blocked", "error": str(exc)}, ensure_ascii=False))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
