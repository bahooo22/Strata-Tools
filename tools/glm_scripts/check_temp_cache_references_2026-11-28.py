from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections import deque
from pathlib import Path


ACTIVE_ROOTS = (
    "C:/Projects/Strata-3060Ti/docs",
    "C:/Projects/Strata-3060Ti/engine/docs",
    "C:/Projects/Strata-3060Ti/engine/tools",
    "C:/Projects/Strata-3060Ti/engine/tests",
    "E:/eXample/Documents/Source/Github/_work_with_llm/glm/scripts",
)
HISTORY_ROOTS = (
    "E:/eXample/Documents/Source/Github/_work_with_llm/glm",
    "C:/Projects/Strata-3060Ti/docs/archive",
)
HISTORICAL_DOC_PREFIXES = (
    "c:/projects/strata-3060ti/docs/inbox/",
    "c:/projects/strata-3060ti/docs/archive/",
    "c:/projects/strata-3060ti/docs/imported/",
)
SKIP_DIRS = {".git", "node_modules", "__pycache__", "assets", "private", "logs", "tmp", "cache", "temp-cache"}
TEXT_SUFFIXES = {".md", ".txt", ".py", ".ps1", ".sh", ".bat", ".json", ".jsonl", ".yaml", ".yml", ".mmd", ".js", ".cmake", ".txt"}
GENERIC_NAMES = {
    "cache", "code cache", "gpucache", "logs", "tmp", "temp", "tasks", "crashpad",
    "file-history", "shell-snapshots", "updates", "blob_storage", "blob-storage",
    "session-env", "index", "sites", "main.sqlite.pre-migration-backup",
}


def needles_for(row: dict[str, object]) -> list[str]:
    path = str(row["path"])
    normalized = path.replace("\\", "/").lower()
    variants = {normalized, normalized.replace("/", "\\")}
    parts = [part for part in normalized.split("/") if part]
    name = parts[-1] if parts else ""
    if len(name) >= 6 and name not in GENERIC_NAMES:
        variants.add(name)
    if len(parts) >= 2 and any(part in GENERIC_NAMES for part in parts[-2:]):
        tail2 = "/".join(parts[-2:])
        variants.update({tail2, tail2.replace("/", "\\")})
    return sorted(value for value in variants if value)


def build_automaton(needles: list[str]):
    transitions: list[dict[str, int]] = [{}]
    failures = [0]
    outputs: list[list[str]] = [[]]
    for needle in needles:
        state = 0
        for char in needle:
            next_state = transitions[state].get(char)
            if next_state is None:
                next_state = len(transitions)
                transitions[state][char] = next_state
                transitions.append({})
                failures.append(0)
                outputs.append([])
            state = next_state
        outputs[state].append(needle)
    queue = deque(transitions[0].values())
    while queue:
        state = queue.popleft()
        for char, next_state in transitions[state].items():
            queue.append(next_state)
            fallback = failures[state]
            while fallback and char not in transitions[fallback]:
                fallback = failures[fallback]
            failures[next_state] = transitions[fallback].get(char, 0)
            outputs[next_state].extend(outputs[failures[next_state]])
    return transitions, failures, outputs


def iter_matches(text: str, automaton) -> list[str]:
    transitions, failures, outputs = automaton
    state = 0
    matches = set()
    for char in text.lower():
        while state and char not in transitions[state]:
            state = failures[state]
        state = transitions[state].get(char, 0)
        matches.update(outputs[state])
    return list(matches)


def iter_text_files(root_text: str, scan_errors: list[str]):
    root = Path(root_text)
    if root.is_file():
        yield root
        return
    if not root.exists():
        scan_errors.append("root unavailable: " + root_text)
        return

    def onerror(exc: OSError) -> None:
        scan_errors.append(str(exc))

    for current, dirs, files in os.walk(root, topdown=True, followlinks=False, onerror=onerror):
        here = Path(current)
        dirs[:] = sorted(name for name in dirs if name.lower() not in SKIP_DIRS and not (here / name).is_symlink())
        for name in sorted(files):
            path = here / name
            if path.suffix.lower() not in TEXT_SUFFIXES or path.is_symlink():
                continue
            try:
                if path.stat().st_size > 64 * 1024 * 1024:
                    scan_errors.append("file too large: " + str(path))
                    continue
            except OSError as exc:
                scan_errors.append(str(exc))
                continue
            yield path


def scan_scope(rows: list[dict[str, object]], roots: tuple[str, ...]) -> tuple[dict[str, list[str]], list[str]]:
    references = {str(row["path"]): [] for row in rows}
    scan_errors: list[str] = []
    needle_to_paths: dict[str, set[str]] = {}
    for row in rows:
        for needle in needles_for(row):
            needle_to_paths.setdefault(needle, set()).add(str(row["path"]))
    if not needle_to_paths:
        return references, scan_errors
    automaton = build_automaton(sorted(needle_to_paths, key=len, reverse=True))
    for root in roots:
        print("REFERENCE_ROOT " + root, flush=True)
        for path in iter_text_files(root, scan_errors):
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError as exc:
                scan_errors.append(str(exc))
                continue
            for match in iter_matches(text, automaton):
                for candidate in needle_to_paths.get(match, ()):
                    bucket = references[candidate]
                    value = str(path)
                    if value not in bucket and len(bucket) < 8:
                        bucket.append(value)
    return references, scan_errors


def select_rows(rows: list[dict[str, object]]) -> list[dict[str, object]]:
    selected = [row for row in rows if row.get("proposedAction") == "delete"]
    for action in ("archive", "review"):
        selected.extend(sorted(
            (row for row in rows if row.get("proposedAction") == action),
            key=lambda row: int(row.get("bytes", 0)), reverse=True,
        )[:300])
    return selected


def proposal(row: dict[str, object], active: list[str], history: list[str],
             scan_errors: list[str] | None = None) -> str:
    if scan_errors:
        return "archive-or-review"
    if row.get("proposedAction") == "delete" and not active and not history:
        return "delete-candidate"
    if row.get("proposedAction") in {"archive", "delete"} or active or history:
        return "archive-or-review"
    return "keep"


def move_imported_references(active: list[str], history: list[str]) -> tuple[list[str], list[str]]:
    """Переносит imported-doc ссылки в historical с dedup."""
    living = []
    merged = list(history)
    for path in active:
        normalized = path.replace("\\", "/").casefold()
        if any(normalized.startswith(prefix) for prefix in HISTORICAL_DOC_PREFIXES):
            if path not in merged:
                merged.append(path)
        else:
            living.append(path)
    return living, merged


def selftest() -> int:
    automaton = build_automaton(["he", "she", "hers", "ers"])
    assert set(iter_matches("ushers", automaton)) == {"he", "she", "hers", "ers"}
    generic = {"path": "C:/App/updates/package.bin", "kind": "app-cache", "proposedAction": "delete"}
    assert "updates/package.bin" in needles_for(generic)
    unique = {"path": "C:/App/Cache/UniqueTool", "kind": "app-cache", "proposedAction": "delete"}
    assert "uniquetool" in needles_for(unique)
    living = "C:/Projects/Strata-3060Ti/docs/guides/live.md"
    inbox = "C:/Projects/Strata-3060Ti/docs/inbox/imported.md"
    archive = "C:/Projects/Strata-3060Ti/docs/archive/old.md"
    imported = "C:/Projects/Strata-3060Ti/docs/imported/old.md"
    active_refs, history_refs = move_imported_references([living, inbox, archive, imported], [inbox])
    assert active_refs == [living]
    assert history_refs == [inbox, archive, imported]
    with tempfile.TemporaryDirectory(prefix="temp-cache-refs-") as temporary:
        root = Path(temporary)
        docs = root / "docs"
        docs.mkdir()
        (docs / "active.md").write_text("E:/tmp/kit-verify-43388763285\n", encoding="utf-8")
        row = {"path": "E:/tmp/kit-verify-43388763285", "kind": "top-level", "proposedAction": "review"}
        refs, errors = scan_scope([row], (str(docs),))
        assert not errors
        assert refs[row["path"]] == [str(docs / "active.md")]
        assert proposal(row, refs[row["path"]], []) == "archive-or-review"

        history = root / "history"
        history.mkdir()
        (history / "old.md").write_text(row["path"] + "\n", encoding="utf-8")
        hrefs, history_errors = scan_scope([row], (str(history),))
        assert not history_errors
        assert hrefs[row["path"]] == [str(history / "old.md")]
        assert proposal(row, [], hrefs[row["path"]]) == "archive-or-review"

        incomplete, scan_errors = scan_scope([row], (str(root / "missing"),))
        assert scan_errors
        assert proposal(row, incomplete[row["path"]], [], scan_errors) == "archive-or-review"
    print("SELFTEST PASS")
    return 0


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--inventory", type=Path)
    parser.add_argument("--json-out", type=Path)
    parser.add_argument("--md-out", type=Path)
    args = parser.parse_args()
    if args.selftest:
        return selftest()
    if args.inventory is None or args.json_out is None or args.md_out is None:
        parser.error("--inventory, --json-out and --md-out are required")
    inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
    rows = select_rows(inventory["rows"])
    print(f"REFERENCE_SCAN rows={len(rows)}", flush=True)
    active, active_errors = scan_scope(rows, ACTIVE_ROOTS)
    history, history_errors = scan_scope(rows, HISTORY_ROOTS)
    for path in active:
        active[path], history[path] = move_imported_references(active[path], history[path])
    scan_errors = active_errors + history_errors
    output_rows = []
    for row in rows:
        path = str(row["path"])
        item = dict(row)
        item["activeReferences"] = active[path]
        item["historicalReferences"] = history[path]
        if scan_errors:
            item["referenceStatus"] = "scan-incomplete"
            item["proposal"] = "archive-or-review"
        else:
            item["referenceStatus"] = "both" if active[path] and history[path] else "active" if active[path] else "historical" if history[path] else "none"
            item["proposal"] = proposal(row, active[path], history[path])
        output_rows.append(item)
    document = {"inventory": str(args.inventory), "rows": output_rows, "scanErrors": scan_errors,
                "moves": 0, "deletes": 0}
    args.json_out.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    counts: dict[str, list[int]] = {}
    for row in output_rows:
        bucket = counts.setdefault(str(row["proposal"]), [0, 0])
        bucket[0] += 1
        bucket[1] += int(row.get("bytes", 0))
    lines = [
        "# Проверка ссылок temp/cache",
        "",
        "| Предложение | Объектов | МиБ |",
        "|---|---:|---:|",
    ]
    for key in ("delete-candidate", "archive-or-review", "keep"):
        if key in counts:
            lines.append(f"| {key} | {counts[key][0]:,} | {counts[key][1] / (1 << 20):,.1f} |")
    if scan_errors:
        lines.extend(["", f"Scan неполный: {len(scan_errors)} ошибок; все строки переведены в archive-or-review."])
    lines.extend(["", "## Крупнейшие архивные/проверяемые объекты", "", "| Путь | МиБ | Ссылки | Предложение |", "|---|---:|---|---|"])
    for row in sorted(output_rows, key=lambda item: int(item.get("bytes", 0)), reverse=True)[:200]:
        if row["proposal"] == "delete-candidate":
            continue
        path = str(row["path"]).replace("|", "\\|")
        lines.append(f"| `{path}` | {int(row.get('bytes', 0)) / (1 << 20):,.1f} | {row['referenceStatus']} | {row['proposal']} |")
    lines.extend(["", "Полные списки файлов-ссылок — в JSON. Ничего не удалено и не перемещено."])
    args.md_out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({"rows": len(output_rows), **{key: value for key, value in counts.items()}}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
