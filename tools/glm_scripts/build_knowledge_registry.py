#!/usr/bin/env python3
"""Детерминированный реестр текстовых инструментов glm/scripts."""
from __future__ import annotations

import argparse
import ast
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys


SCANNER_REL = "scripts/build_knowledge_registry.py"
SCHEMA_VERSION = 1
SUMMARY_LIMIT = 160
RECENT_LIMIT = 30
DOC_TOP_LIMIT = 10

EXCLUDED_DIRS = {
    "__pycache__",
    "_superseded",
    "private",
    "keys",
    "logs",
    "_archive",
    "backups",
    "backup-56",
}

EXCLUDED_COUNTS = (
    "forbiddenDirs",
    "symlinkDirs",
    "externalSymlinks",
    "unreadableDirs",
    "unreadableFiles",
    "binaryFiles",
)

CATEGORIES = (
    "measure",
    "build",
    "accept",
    "audit",
    "workflow",
    "docs",
    "cleanup",
    "experiment",
    "other",
)

CATEGORY_KEYWORDS = {
    "measure": ("measure", "benchmark", "bench", "performance", "perf", "latency", "throughput", "timing", "profile"),
    "build": ("build", "compile", "cmake", "package", "bundle", "patch", "generate", "generator"),
    "accept": ("accept", "check", "verify", "validate", "gate", "parity", "selftest", "test"),
    "audit": ("audit", "scan", "leakcheck", "inventory", "review", "security"),
    "workflow": ("workflow", "merge", "commit", "handoff", "handover", "owner", "lifecycle", "route"),
    "docs": ("docs", "doc", "registry", "index", "manifest", "readme", "chart", "mermaid", "knowledge"),
    "cleanup": ("cleanup", "clean", "archive", "repair", "prune", "reclaim"),
    "experiment": ("experiment", "canary", "trial", "probe", "diagnostic", "diag"),
}

PROJECTS = ("strata", "qoder", "github", "tezam", "xswitcher", "llama", "docs", "other")

PROJECT_KEYWORDS = {
    "strata": ("strata", "qwen", "q35", "q36", "q18", "mmq", "fdec", "cdi", "iq4", "mtp", "prefill", "expert", "super-chunk", "engine"),
    "qoder": ("qoder", "skill", "plugin", "canvas", "desktop"),
    "github": ("github", "pull request", "pull-request", "issue", "actions"),
    "tezam": ("tezam", "parser"),
    "xswitcher": ("xswitcher",),
    "llama": ("llama", "gguf", "ggml"),
    "docs": ("docs", "registry", "manifest", "mermaid", "chart", "knowledge", "readme"),
}

WORD_KEYWORD = re.compile(r"^[0-9a-z]+$")
SESSION_DATE = re.compile(r"2026[-_]\d{2}[-_]\d{2}")
COMMENT_PREFIXES = ("#", "//", ";", "--", "/*", "*", "::", "rem ")
URL_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*://[^\s<>\"']+", re.I)
QUOTED_PATH_RE = re.compile(r"([\"'])((?:[A-Za-z]:[\\/]|\\\\|/)[^\"']+)\1")
UNC_PATH_RE = re.compile(r"\\\\[^\s<>\"']+")
WINDOWS_DRIVE_PATH_RE = re.compile(r"(?<![A-Za-z0-9_])(?:[A-Za-z]:[\\/])[^\s<>\"']+")
POSIX_PATH_RE = re.compile(r"(?<![A-Za-z0-9_:])/(?!/)[^\s<>\"']+")


class RegistryError(RuntimeError):
    """Ошибка входа или безопасной записи реестра."""


def default_root() -> Path:
    """После установки в glm/scripts возвращает канонический glm."""
    return Path(__file__).resolve().parent.parent


def scanner_sha256() -> str:
    """SHA-256 самого генератора."""
    try:
        return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    except OSError as exc:
        raise RegistryError("не удалось прочитать генератор: %s" % exc) from exc


def keyword_hit(text: str, keyword: str) -> bool:
    """Совпадение keyword по границе слова для буквенно-цифровых ключей."""
    low = keyword.lower()
    if not WORD_KEYWORD.fullmatch(low):
        return low in text
    return re.search(r"(?<![0-9a-z])" + re.escape(low) + r"(?![0-9a-z])", text) is not None


def category_of(path: str, summary: str) -> str:
    """Категория по пути и короткому описанию, без чтения тела инструмента."""
    text = (path + " " + summary).lower()
    for category in CATEGORIES:
        if category == "other":
            continue
        if any(keyword_hit(text, word) for word in CATEGORY_KEYWORDS[category]):
            return category
    return "other"


def projects_of(path: str, summary: str) -> list[str]:
    """Проектные теги в фиксированном порядке."""
    text = (path + " " + summary).lower()
    found = [project for project in PROJECTS if project != "other"
             and any(keyword_hit(text, word) for word in PROJECT_KEYWORDS[project])]
    return found or ["other"]


def first_line(text: str) -> str:
    """Первая непустая строка с нормализованными пробелами."""
    for line in text.splitlines():
        value = " ".join(line.split())
        if value:
            return value
    return ""


def shorten(text: str, limit: int = SUMMARY_LIMIT) -> str:
    """Короткое описание с жёстким пределом длины."""
    value = " ".join(text.split())
    if len(value) <= limit:
        return value
    return value[:limit - 3].rstrip() + "..."


def sanitize_non_url(text: str) -> str:
    """Замена абсолютных путей в тексте вне URL."""
    text = QUOTED_PATH_RE.sub("<path>", text)
    text = UNC_PATH_RE.sub("<path>", text)
    text = WINDOWS_DRIVE_PATH_RE.sub("<path>", text)
    return POSIX_PATH_RE.sub("<path>", text)


def sanitize_summary(text: str) -> str:
    """Privacy-санитизация summary с сохранением URL."""
    parts = []
    start = 0
    for match in URL_RE.finditer(text):
        parts.append(sanitize_non_url(text[start:match.start()]))
        parts.append(match.group(0))
        start = match.end()
    parts.append(sanitize_non_url(text[start:]))
    return "".join(parts)


def python_summary(text: str) -> tuple[str, str]:
    """Первый module docstring или комментарий Python с provenance."""
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        tree = None
    if tree is not None:
        doc = ast.get_docstring(tree, clean=True)
        if doc and first_line(doc):
            return first_line(doc), "docstring"
    for line in text.splitlines():
        value = line.strip()
        if not value or value.startswith("#!") or value.lower().startswith("# -*-"):
            continue
        if value.startswith("#"):
            comment = value.lstrip("#").strip()
            if comment:
                return comment, "comment"
    return "", "none"


def comment_summary(text: str) -> tuple[str, str]:
    """Первый комментарий текстового формата с provenance."""
    for line in text.splitlines():
        value = line.strip()
        if not value or value.startswith("#!"):
            continue
        low = value.lower()
        for prefix in COMMENT_PREFIXES:
            if low.startswith(prefix):
                comment = value[len(prefix):].lstrip("*/;- ").strip()
                if comment:
                    return comment, "comment"
    return "", "none"


def summary_of(text: str, suffix: str) -> tuple[str, str]:
    """Короткое privacy-safe описание и его источник."""
    if suffix == ".py":
        summary, source = python_summary(text)
    else:
        summary, source = comment_summary(text)
    return shorten(sanitize_summary(summary)), source


def is_forbidden_dir(name: str) -> bool:
    """Запрещённое имя каталога или session-каталог."""
    low = name.lower()
    return low in EXCLUDED_DIRS or low.endswith("_session")


def is_inside(path: Path, base: Path) -> bool:
    """Проверка, что resolved path остаётся внутри разрешённого корня."""
    try:
        return path.resolve().is_relative_to(base.resolve())
    except (OSError, ValueError):
        return False


def mtime_iso(timestamp: float) -> str:
    """mtime в UTC без дробной части."""
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def decode_text(raw: bytes) -> str | None:
    """UTF-8 текст без NUL; бинарные и нечитаемые как текст файлы пропускаются."""
    if b"\0" in raw:
        return None
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return None


def lifecycle_of(name: str) -> str:
    """Дата 2026-... в имени означает session-specific инструмент."""
    return "session-specific" if SESSION_DATE.search(name) else "reusable"


def scan_tools(root: Path) -> tuple[list[dict], Counter]:
    """Сканирует только root/scripts и не проходит по symlink-каталогам."""
    scripts = root / "scripts"
    if not scripts.is_dir():
        raise RegistryError("каталог scripts не найден: %s" % scripts)

    tools: list[dict] = []
    excluded: Counter = Counter()

    def walk_error(_error: OSError) -> None:
        excluded["unreadableDirs"] += 1

    for current, dirs, files in os.walk(scripts, topdown=True, followlinks=False, onerror=walk_error):
        dirs.sort()
        files.sort()
        kept_dirs = []
        for name in dirs:
            path = Path(current) / name
            if is_forbidden_dir(name):
                excluded["forbiddenDirs"] += 1
                continue
            if path.is_symlink():
                excluded["symlinkDirs"] += 1
                continue
            kept_dirs.append(name)
        dirs[:] = kept_dirs

        for name in files:
            path = Path(current) / name
            if path.is_symlink() and not is_inside(path, scripts):
                excluded["externalSymlinks"] += 1
                continue
            try:
                raw = path.read_bytes()
                stat = path.stat()
            except OSError:
                excluded["unreadableFiles"] += 1
                continue
            text = decode_text(raw)
            if text is None:
                excluded["binaryFiles"] += 1
                continue

            rel = path.relative_to(root).as_posix()
            suffix = path.suffix.lower()
            summary, summary_source = summary_of(text, suffix)
            tools.append({
                "path": rel,
                "ext": suffix,
                "bytes": len(raw),
                "sha256": hashlib.sha256(raw).hexdigest(),
                "mtime": mtime_iso(stat.st_mtime),
                "category": category_of(rel, summary),
                "projects": projects_of(rel, summary),
                "lifecycle": lifecycle_of(name),
                "summary": summary,
                "summarySource": summary_source,
            })

    tools.sort(key=lambda item: item["path"])
    return tools, excluded


def count_tools(tools: list[dict], excluded: Counter) -> dict:
    """Сводные счётчики с фиксированным порядком ключей."""
    categories = Counter(item["category"] for item in tools)
    projects = Counter(project for item in tools for project in item["projects"])
    lifecycle = Counter(item["lifecycle"] for item in tools)
    return {
        "tools": len(tools),
        "bytes": sum(item["bytes"] for item in tools),
        "categories": {name: categories[name] for name in CATEGORIES},
        "projects": {name: projects[name] for name in PROJECTS},
        "lifecycle": {
            "reusable": lifecycle["reusable"],
            "sessionSpecific": lifecycle["session-specific"],
        },
        "excluded": {name: excluded[name] for name in EXCLUDED_COUNTS},
    }


def registry_document(root: Path, tools: list[dict], counts: dict) -> dict:
    """Публичный JSON без абсолютных путей и содержимого файлов."""
    return {
        "schemaVersion": SCHEMA_VERSION,
        "source": {
            "root": root.name,
            "scope": "scripts/**",
            "scanner": SCANNER_REL,
            "scannerSha256": scanner_sha256(),
            "excludedRules": [
                "scripts/__pycache__/**",
                "scripts/_superseded/**",
                "scripts/private/**",
                "scripts/keys/**",
                "scripts/logs/**",
                "scripts/*_session/**",
                "scripts/_archive/**",
                "scripts/backups/**",
                "scripts/backup-56/**",
                "external symlinks",
                "binary or non-UTF-8 files",
                "unreadable files",
            ],
        },
        "counts": counts,
        "tools": tools,
    }


def recent_reusable(tools: list[dict], limit: int) -> list[dict]:
    """Недавние reusable инструменты; tie разрешается путём."""
    reusable = sorted((item for item in tools if item["lifecycle"] == "reusable"),
                      key=lambda item: item["path"])
    return sorted(reusable, key=lambda item: item["mtime"], reverse=True)[:limit]


def md_cell(value: object) -> str:
    """Безопасная ячейка Markdown-таблицы."""
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\n", " ")


def tool_table(tools: list[dict]) -> list[str]:
    """Строки общей таблицы инструментов."""
    lines = [
        "| Путь | Категория | Проекты | mtime UTC | Описание |",
        "| --- | --- | --- | --- | --- |",
    ]
    for item in tools:
        lines.append("| %s | %s | %s | %s | %s |" % (
            md_cell(item["path"]),
            md_cell(item["category"]),
            md_cell(", ".join(item["projects"])),
            md_cell(item["mtime"]),
            md_cell(item["summary"]),
        ))
    return lines


def registry_markdown(root: Path, tools: list[dict], counts: dict) -> str:
    """Короткий Markdown-реестр; полный список остаётся в JSON."""
    lines = [
        "# Реестр инструментов glm",
        "",
        "- Provenance root: `%s`." % md_cell(root.name),
        "- Область сканирования: `scripts/**`; полный список инструментов — только в `registry.json`.",
        "- Scanner: `%s`; SHA-256: `%s`." % (SCANNER_REL, scanner_sha256()),
        "- Инструментов: **%d**; reusable: **%d**; session-specific: **%d**; байт: **%d**." % (
            counts["tools"], counts["lifecycle"]["reusable"],
            counts["lifecycle"]["sessionSpecific"], counts["bytes"]),
        "- raw sessions/private не сканируются; `keys`, `logs`, backups, `__pycache__` и `_superseded` исключены.",
        "- Category, project tags и lifecycle — эвристики навигации, не строгая типизация.",
        "- Внешние symlink, бинарные, не-UTF-8 и нечитаемые файлы не попадают в реестр.",
        "",
        "## Категории",
        "",
        "| Категория | Количество |",
        "| --- | ---: |",
    ]
    for name in CATEGORIES:
        lines.append("| %s | %d |" % (name, counts["categories"][name]))
    lines.extend(["", "## Проектные теги", "", "| Тег | Количество |", "| --- | ---: |"])
    for name in PROJECTS:
        lines.append("| %s | %d |" % (name, counts["projects"][name]))
    lines.extend(["", "## Недавние reusable tools", ""])
    lines.extend(tool_table(recent_reusable(tools, RECENT_LIMIT)))
    lines.append("")
    return "\n".join(lines)


def docs_summary(root: Path, tools: list[dict], counts: dict) -> str:
    """Краткая сводка для docs/meta с provenance и ограничениями."""
    lines = [
        "# Реестр glm",
        "",
        "- Provenance root: `%s`." % md_cell(root.resolve().as_posix()),
        "- Scanner: `%s`; SHA-256: `%s`." % (SCANNER_REL, scanner_sha256()),
        "- Область: `scripts/**`; инструментов: **%d**; reusable: **%d**; session-specific: **%d**; байт: **%d**." % (
            counts["tools"], counts["lifecycle"]["reusable"],
            counts["lifecycle"]["sessionSpecific"], counts["bytes"]),
        "- raw sessions/private не сканируются; `keys`, `logs`, backups, `__pycache__` и `_superseded` исключены.",
        "- Category, project tags и lifecycle — эвристики навигации, не строгая типизация.",
        "- Полный машинный список: `glm/registry.json`; краткий человеческий список: `glm/REGISTRY.md`.",
        "",
        "## Недавние reusable tools",
        "",
    ]
    lines.extend(tool_table(recent_reusable(tools, DOC_TOP_LIMIT)))
    lines.append("")
    return "\n".join(lines)


def json_bytes(document: dict) -> bytes:
    """Детерминированный JSON с завершающим переводом строки."""
    return (json.dumps(document, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")


def build_outputs(root: Path, out_dir: Path | None = None, docs_out: Path | None = None) -> dict[Path, bytes]:
    """Собирает все выходные bytes, не выполняя запись."""
    root = root.resolve()
    out_dir = (out_dir or root).resolve()
    tools, excluded = scan_tools(root)
    counts = count_tools(tools, excluded)
    outputs = {
        out_dir / "registry.json": json_bytes(registry_document(root, tools, counts)),
        out_dir / "REGISTRY.md": registry_markdown(root, tools, counts).encode("utf-8"),
    }
    if docs_out is not None:
        outputs[docs_out.resolve() / "glm-registry.md"] = docs_summary(root, tools, counts).encode("utf-8")
    return outputs


def write_outputs(outputs: dict[Path, bytes]) -> None:
    """Записывает выходы, отказываясь перезаписывать symlink."""
    for path, content in outputs.items():
        if path.is_symlink():
            raise RegistryError("выходной symlink запрещён: %s" % path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


def output_drift(outputs: dict[Path, bytes]) -> list[Path]:
    """Возвращает отсутствующие или побайтно отличающиеся выходы."""
    drift = []
    for path, expected in outputs.items():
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


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """CLI генератора."""
    parser = argparse.ArgumentParser(description="Построение детерминированного glm knowledge registry")
    parser.add_argument("--root", type=Path, default=default_root(), help="корень glm (по умолчанию каталог на уровнем выше scripts)")
    parser.add_argument("--out-dir", type=Path, default=None, help="каталог registry.json и REGISTRY.md (по умолчанию --root)")
    parser.add_argument("--docs-out", type=Path, default=None, help="optional каталог docs/meta для glm-registry.md")
    parser.add_argument("--check", action="store_true", help="только сравнить точные bytes; rc=1 при drift")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Точка входа: запись или read-only проверка."""
    args = parse_args(argv)
    try:
        outputs = build_outputs(args.root, args.out_dir, args.docs_out)
        if args.check:
            drift = output_drift(outputs)
            if drift:
                for path in drift:
                    print("DRIFT: %s" % path, file=sys.stderr)
                return 1
            print("CHECK PASS: %d файлов совпадают побайтно" % len(outputs))
            return 0
        write_outputs(outputs)
        print("Записано файлов: %d" % len(outputs))
        return 0
    except (RegistryError, OSError) as exc:
        print("Ошибка: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
