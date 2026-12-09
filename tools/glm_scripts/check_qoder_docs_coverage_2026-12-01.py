#!/usr/bin/env python3
"""Проверка, что сведения о Qoder logs корректно доведены до docs.

Меряет четыре слоя связи:
  1. диск сейчас против записей summaries.json (существование, байты, SHA-256 файла);
  2. новые файлы под теми же корнями, которых нет ни в одной записи (дрейф после снимка);
  3. записи summaries.json против таблицы docs (object ID и SHA присутствуют в каноне);
  4. согласованность чисел внутри самой таблицы docs (байты, файлов, строк, ошибок).

Запуск:
  python check_qoder_docs_coverage_2026-12-01.py --selftest
  python check_qoder_docs_coverage_2026-12-01.py --hash --out-dir <каталог сеанса>
Без -- hashes не считаются (только размеры и присутствие идентификаторов в docs).
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import os
import pathlib
import re
import sys
import time

GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")
SUMMARIES = GLM / "2026-11-30_session/qoder-all-logs/summaries.json"
DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
DOCS_MD = DOCS / "meta/qoder-logs-all-2026-11-30.md"
DOCS_JS = DOCS / "data.js"
ROOT_MIN_DEPTH = 4


def file_sha256(path: pathlib.Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    total = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(4 * 1024 * 1024), b""):
            total += len(chunk)
            digest.update(chunk)
    return total, digest.hexdigest()


def recorded_roots(rows: list[dict], override: set[str] | None = None) -> set[str]:
    """Корни для свежего обхода: drive + первые три сегмента относительного пути файла."""
    if override:
        return set(override)
    roots: set[str] = set()
    for row in rows:
        drive = str(row.get("drive", "C:")).rstrip("/")
        for entry in (row.get("summary") or {}).get("files", []):
            parts = entry["path"].split("/")
            if len(parts[0]) == 2 and parts[0][1] == ":":
                roots.add("/".join(parts[:ROOT_MIN_DEPTH + 1]))
            else:
                roots.add(drive + "/" + "/".join(parts[:3]))
    return roots


def file_disk_path(drive: str, rel: str) -> pathlib.Path:
    """Записанный путь файла относительный без буквы диска: склеиваем с полем drive."""
    cleaned = rel.replace("\\", "/")
    if len(cleaned) > 1 and cleaned[1] == ":":
        return pathlib.Path(cleaned.replace("/", os.sep))
    cleaned = cleaned.lstrip("/")
    base = str(drive).rstrip("/") or "C:"
    return pathlib.Path(f"{base}/{cleaned}".replace("/", os.sep))


def resolve(root: str) -> pathlib.Path:
    return pathlib.Path(root.replace("/", os.sep))


def object_sha_candidates(files: list[dict], contents: bytes | None) -> dict[str, str]:
    hexes = "\n".join(f["sha256"] for f in files).encode()
    out = {"join-hex": hashlib.sha256(hexes).hexdigest()}
    if contents is not None:
        out["stream"] = hashlib.sha256(contents).hexdigest()
    return out


def load_docs_table(md_text: str) -> dict[str, dict[str, str]]:
    table: dict[str, dict[str, str]] = {}
    for line in md_text.splitlines():
        if not line.startswith("| qoder-all-log-"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 14:
            table[cells[0]] = {
                "status": cells[1], "kind": cells[2], "files": cells[3], "bytes": cells[4],
                "sha256": cells[5].strip("`"), "lines": cells[6], "errors": cells[7],
                "warnings": cells[8], "timeout": cells[9], "cancel": cells[10],
                "parseErrors": cells[11],
            }
    return table


def check(rows: list[dict], docs_md: str, docs_js: str, do_hash: bool, roots: set[str] | None = None) -> dict:
    table = load_docs_table(docs_md)
    result: dict = {"objects": len(rows), "tableRows": len(table)}
    missing_id: list[str] = []
    mismatch: list[dict] = []
    absent_files: list[dict] = []
    size_drift: list[dict] = []
    sha_drift: list[dict] = []
    sha_rules = collections.Counter()
    recorded_paths: set[str] = set()
    recorded_bytes = 0

    for row in rows:
        oid = row["objectId"]
        drive = str(row.get("drive", "C:"))
        summary = row.get("summary") or {}
        files = summary.get("files", [])
        for entry in files:
            recorded_paths.add(str(file_disk_path(drive, entry["path"])).lower())
            recorded_bytes += int(entry.get("bytes", 0))
        if oid not in table:
            missing_id.append(oid)
        trow = table.get(oid)
        if trow is None:
            checks: dict = {}
        else:
            checks = {
            "bytes": (int(trow["bytes"] or 0), int(summary.get("bytes", 0))),
            "files": (int(trow["files"] or 0), int(summary.get("fileCount", 0))),
            "lines": (int(trow["lines"] or 0), int(summary.get("lines", 0))),
            "parseErrors": (int(trow["parseErrors"] or 0), int(summary.get("parseErrors", 0))),
        }
        bad = {k: v for k, v in checks.items() if v[0] != v[1]}
        if trow is not None and trow["sha256"] != summary.get("sha256"):
            bad["sha256"] = (trow["sha256"], summary.get("sha256"))
        if bad:
            mismatch.append({"objectId": oid, "поля": bad})
        if summary.get("sha256") and summary["sha256"] not in docs_js:
            mismatch.append({"objectId": oid, "поля": {"sha-в-data.js": (False, True)}})

        for entry in files:
            disk = file_disk_path(drive, entry["path"])
            if not disk.exists():
                absent_files.append({"objectId": oid, "path": entry["path"], "bytes": entry.get("bytes")})
                continue
            if do_hash:
                now_bytes, now_sha = file_sha256(disk)
            else:
                now_bytes, now_sha = disk.stat().st_size, None
            if now_bytes != int(entry.get("bytes", 0)):
                size_drift.append({"objectId": oid, "path": entry["path"],
                                   "снимок": int(entry["bytes"]), "сейчас": now_bytes,
                                   "дельта": now_bytes - int(entry["bytes"])})
            if now_sha is not None:
                if now_sha != entry["sha256"]:
                    sha_drift.append({"objectId": oid, "path": entry["path"]})
                if len(files) == 1 and now_sha == summary.get("sha256"):
                    sha_rules["содержимое файла целиком"] += 1
                elif len(files) == 1:
                    sha_rules["отличается от sha файла"] += 1

    new_files: list[dict] = []
    new_bytes = 0
    for root in sorted(recorded_roots(rows, roots)):
        base = resolve(root)
        if not base.exists():
            continue
        for current, dirs, names in os.walk(base, topdown=True, followlinks=False):
            dirs[:] = [d for d in dirs if d not in {".git", "node_modules", "__pycache__"}]
            for name in names:
                full = os.path.join(current, name)
                key = full.lower()
                if any(key.endswith(p.lower()) for p in (".jsonl", ".log", ".txt", ".json", ".gz")):
                    if key not in recorded_paths:
                        try:
                            size = os.stat(full).st_size
                        except OSError:
                            size = 0
                        new_files.append({"path": full, "bytes": size})
                        new_bytes += size

    return {
        "objects": len(rows),
        "tableRows": len(table),
        "idsОтсутствуютВТаблице": missing_id,
        "расхожденияЧисел": mismatch[:40],
        "расхожденийЧисел": len(mismatch),
        "файловНетНаДиске": absent_files[:20],
        "файловНетНаДискеВсего": len(absent_files),
        "файловСИзменённымРазмером": len(size_drift),
        "изменениеРазмераБайт": sum(abs(item["дельта"]) for item in size_drift),
        "примерыИзмененийРазмера": sorted(size_drift, key=lambda x: -abs(x["дельта"]))[:12],
        "файловСИзменённымSHA": len(sha_drift) if do_hash else None,
        "правилоSHAОбъекта": dict(sha_rules),
        "записанныхФайлов": len(recorded_paths),
        "записанныхБайт": recorded_bytes,
        "новыхФайловПодКорнями": len(new_files),
        "новыхБайт": new_bytes,
        "примерыНовыхФайлов": sorted(new_files, key=lambda x: -x["bytes"])[:12],
        "корниПроверки": sorted(recorded_roots(rows)),
    }


def selftest() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        (root / "Users/p/.qoder/logs").mkdir(parents=True)
        good = root / "Users/p/.qoder/logs/a.log"
        good.write_bytes(b"line1\nline2\n")
        bad = root / "Users/p/.qoder/logs/b.log"
        bad.write_bytes(b"changed content\n")
        ghost = root / "Users/p/.qoder/logs/c.log"  # не создан -> отсутствующий файл
        drift = root / "Users/p/.qoder/logs/d.log"  # создан, но не записан -> слой дрейфа
        drift.write_bytes(b"appeared after the snapshot\n")
        clean_root = root / "clean"
        (clean_root / "logs").mkdir(parents=True)
        recorded = clean_root / "logs/e.log"
        recorded.write_bytes(b"recorded and unchanged\n")
        digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        rows = [
            {"objectId": "qoder-all-log-001", "summary": {"fileCount": 1, "bytes": good.stat().st_size,
             "sha256": digest(good), "lines": 2, "parseErrors": 0,
             "files": [{"path": f"{root.as_posix()}/Users/p/.qoder/logs/a.log",
                        "bytes": good.stat().st_size, "sha256": digest(good)}]}},
            {"objectId": "qoder-all-log-002", "summary": {"fileCount": 1, "bytes": 999,
             "sha256": "0" * 64, "lines": 1, "parseErrors": 0,
             "files": [{"path": f"{root.as_posix()}/Users/p/.qoder/logs/b.log",
                        "bytes": 999, "sha256": "1" * 64}]}},
            {"objectId": "qoder-all-log-003", "summary": {"fileCount": 1, "bytes": 5,
             "sha256": "2" * 64, "lines": 1, "parseErrors": 0,
             "files": [{"path": f"{root.as_posix()}/Users/p/.qoder/logs/c.log",
                        "bytes": 5, "sha256": "3" * 64}]}},
        ]
        # Подтверждённая порча входа тремя способами: строка первого объекта удалена из таблицы,
        # у второго числа байт подменены, sha третьего отсутствует в data.js.
        def line(oid: str, nbytes: int, sha: str) -> str:
            return (f"| {oid} | summarized | k | 1 | {nbytes} | `{sha}` | 1 | 0 | 0 | 0 | 0 | 0 |  |  |")

        md = "\n".join([line("qoder-all-log-002", 1, "0" * 64),
                        line("qoder-all-log-003", 5, "2" * 64)])
        out = check(rows, md, digest(good) + "0" * 64, True, roots={f"{root}/Users/p/.qoder/logs"})
        assert out["idsОтсутствуютВТаблице"] == ["qoder-all-log-001"], out["idsОтсутствуютВТаблице"]
        assert out["файловНетНаДискеВсего"] == 1, out["файловНетНаДискеВсего"]
        assert out["файловСИзменённымРазмером"] == 1, out["файловСИзменённымРазмером"]
        assert out["файловСИзменённымSHA"] == 1, out["файловСИзменённымSHA"]
        assert out["расхожденийЧисел"] == 2, out["расхожденийЧисел"]
        assert out["новыхФайловПодКорнями"] == 1, out["новыхФайловПодКорнями"]
        assert out["новыхБайт"] == drift.stat().st_size, out["новыхБайт"]
        assert out["примерыНовыхФайлов"][0]["path"].lower().endswith("d.log"), out["примерыНовыхФайлов"]
        # Зелёный прогон: чистый вход в отдельном дереве без порчи и без дрейфа не даёт находок.
        clean_rows = [{"objectId": "qoder-all-log-001",
                       "summary": {"fileCount": 1, "bytes": recorded.stat().st_size,
                                   "sha256": digest(recorded), "lines": 1, "parseErrors": 0,
                                   "files": [{"path": f"{clean_root.as_posix()}/logs/e.log",
                                              "bytes": recorded.stat().st_size,
                                              "sha256": digest(recorded)}]}}]
        md_clean = "\n".join(
            f"| {r['objectId']} | summarized | k | 1 | {r['summary']['bytes']} | `{r['summary']['sha256']}` "
            f"| {r['summary']['lines']} | 0 | 0 | 0 | 0 | 0 |  |  |"
            for r in clean_rows
        )
        clean = check(clean_rows, md_clean, digest(recorded), True, roots={f"{clean_root}/logs"})
        assert not clean["idsОтсутствуютВТаблице"] and not clean["расхожденийЧисел"], clean
        assert clean["файловНетНаДискеВсего"] == 0 and clean["файловСИзменённымSHA"] == 0, clean
        assert clean["новыхФайловПодКорнями"] == 0 and clean["новыхБайт"] == 0, clean
    print("QODER_DOCS_COVERAGE_SELFTEST_PASS: мерка ловит отсутствие id, удалённый файл, смену размера, "
          "смену sha и незаписанный файл под корнем; чистый вход даёт нули по всем четырём слоям")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--summaries", type=pathlib.Path, default=SUMMARIES)
    ap.add_argument("--docs-md", type=pathlib.Path, default=DOCS_MD)
    ap.add_argument("--docs-js", type=pathlib.Path, default=DOCS_JS)
    ap.add_argument("--hash", action="store_true", help="пересчитать SHA-256 всех записанных файлов")
    ap.add_argument("--out-dir", type=pathlib.Path)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    rows = json.loads(args.summaries.read_text(encoding="utf-8"))["rows"]
    started = time.time()
    out = check(rows, args.docs_md.read_text(encoding="utf-8", errors="replace"),
                args.docs_js.read_text(encoding="utf-8", errors="replace"), args.hash)
    out["длительностьСек"] = round(time.time() - started, 1)
    out["хэши"] = args.hash
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        (args.out_dir / "coverage-recheck.json").write_text(
            json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if not isinstance(v, list)}, ensure_ascii=False, indent=2))
    for key in ("idsОтсутствуютВТаблице", "примерыИзмененийРазмера", "примерыНовыхФайлов", "файловНетНаДиске"):
        if out.get(key):
            print(f"\n{key}:")
            for item in out[key] if isinstance(out[key][0], dict) else out[key]:
                print("  ", json.dumps(item, ensure_ascii=False)[:220])
    return 0


if __name__ == "__main__":
    sys.exit(main())
