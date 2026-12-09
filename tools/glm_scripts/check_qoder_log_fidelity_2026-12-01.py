# -*- coding: utf-8 -*-
"""Достоверность переноса логов Qoder в docs: кто держит данные и что реально потеряно.

Мерка отвечает на четыре вопроса отдельно:
  1) согласованы ли числа таблицы docs с манифестом (объекты, файлы, байты, sha);
  2) живы ли файлы-источники, на которые ссылается манифест, и если нет — пропал весь
     каталог объекта или отдельный файл;
  3) есть ли под теми же корнями файлы, не попавшие ни в одну запись (неинвентаризованные);
  4) переживает ли содержание объекта удаление источников: у объекта есть статья-summary
     в носителе витрины и её объём.

Самопроверка портит вход намеренно и обязана дать красные слои; без порчи — нули.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import re
import sys
import time
from collections import Counter, defaultdict

GLM = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")
SUMMARIES = GLM / "2026-11-30_session/qoder-all-logs/summaries.json"
DOCS = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs")
DOCS_MD = DOCS / "meta/qoder-logs-all-2026-11-30.md"
DATA_JS = DOCS / "data.js"
SKIP_DIRS = {".git", "node_modules", "__pycache__"}
LOG_EXT = {".jsonl", ".log", ".txt", ".json", ".gz", ".zip", ".md", ".jsonl.gz"}


def norm(p: str) -> str:
    return str(p).replace("\\", "/").lower().rstrip("/")


def disk_path(drive: str, rel: str) -> pathlib.Path:
    cleaned = str(rel).replace("\\", "/")
    if len(cleaned) > 1 and cleaned[1] == ":":
        return pathlib.Path(cleaned.replace("/", os.sep))
    base = str(drive or "C:").rstrip("/")
    return pathlib.Path(f"{base}/{cleaned.lstrip('/')}".replace("/", os.sep))


def object_dir(rows: list[dict]) -> dict[str, str]:
    """Каталог объекта: общий префикс его файлов (обычно runs/<id> или sessions/<...>/<id>)."""
    out: dict[str, str] = {}
    for row in rows:
        drive = str(row.get("drive", "C:"))
        files = (row.get("summary") or {}).get("files", []) or [{}]
        paths = [disk_path(drive, f.get("path", "")) for f in files if f.get("path")]
        if not paths:
            continue
        parts = [list(p.parent.parts) for p in paths]
        common: list[str] = []
        for tup in zip(*parts):
            if len(set(tup)) == 1:
                common.append(tup[0])
            else:
                break
        out[row["objectId"]] = str(pathlib.Path(*common)) if common else str(paths[0].parent)
    return out


def walk_roots(roots: set[str]) -> dict[str, tuple[int, int]]:
    found: dict[str, tuple[int, int]] = {}
    for root in sorted(roots):
        base = pathlib.Path(root.replace("/", os.sep))
        if not base.exists():
            continue
        for current, dirs, names in os.walk(base, topdown=True, followlinks=False):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for name in names:
                full = os.path.join(current, name)
                try:
                    st = os.stat(full)
                    size, mtime = st.st_size, int(st.st_mtime)
                except OSError:
                    size, mtime = 0, 0
                found[norm(full)] = (size, mtime)
    return found


def docs_articles(doc_paths: list[str]) -> set[str]:
    return {norm(p) for p in doc_paths}


def measure(rows: list[dict], md_text: str, articles: list[str], roots: set[str] | None,
            snapshot_ts: float = 0.0) -> dict:
    dirs = object_dir(rows)
    recorded: dict[str, dict] = {}
    per_object: dict[str, dict] = {}
    for row in rows:
        drive = str(row.get("drive", "C:"))
        files = (row.get("summary") or {}).get("files", []) or []
        rec = {"files": 0, "bytes": 0, "present": 0, "missing": 0,
               "presentBytes": 0, "missingBytes": 0}
        for entry in files:
            dp = disk_path(drive, entry["path"])
            key = norm(str(dp))
            recorded[key] = {"objectId": row["objectId"], "bytes": int(entry.get("bytes", 0))}
            rec["files"] += 1
            rec["bytes"] += int(entry.get("bytes", 0))
            if dp.exists():
                rec["present"] += 1
                rec["presentBytes"] += dp.stat().st_size
            else:
                rec["missing"] += 1
                rec["missingBytes"] += int(entry.get("bytes", 0))
        per_object[row["objectId"]] = rec

    # Категория исчезновения: весь каталог объекта пропал или только файл внутри живого каталога.
    gone_dirs = 0
    gone_files_in_live_dir = 0
    sample_gone_dir: list[str] = []
    sample_gone_file: list[str] = []
    for row in rows:
        drive = str(row.get("drive", "C:"))
        d = dirs.get(row["objectId"], "")
        ddir = pathlib.Path(d.replace("/", os.sep)) if d else None
        for entry in (row.get("summary") or {}).get("files", []) or []:
            dp = disk_path(drive, entry["path"])
            if dp.exists():
                continue
            parent_live = bool(ddir and ddir.exists())
            if parent_live:
                gone_files_in_live_dir += 1
                if len(sample_gone_file) < 6:
                    sample_gone_file.append(str(dp))
            else:
                gone_dirs += 1
                if len(sample_gone_dir) < 6:
                    sample_gone_dir.append(str(dp))

    tree = walk_roots(roots or set(dirs.values()))
    unrecorded = {k: v for k, v in tree.items() if k not in recorded}
    by_bucket: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    older = newer = 0
    older_bytes = newer_bytes = 0
    sample_older: list[str] = []
    for path, (size, mtime) in unrecorded.items():
        bucket = path.split("/logs/", 1)[1].split("/", 1)[0] if "/logs/" in path else "иное"
        by_bucket[bucket][0] += 1
        by_bucket[bucket][1] += size
        # Файл старше момента снимка и не в списке = пропуск манифеста; младше = данные появились позже.
        if snapshot_ts and mtime <= snapshot_ts:
            older += 1
            older_bytes += size
            if len(sample_older) < 8:
                sample_older.append(path)
        else:
            newer += 1
            newer_bytes += size
    in_recorded_dir = [k for k in unrecorded
                       if any(k.startswith(norm(v) + "/") for v in dirs.values())]
    ext = Counter(pathlib.PurePosixPath(k).suffix.lower() or "без расширения" for k in unrecorded)

    # Согласованность таблицы docs с манифестом (числа объекта).
    table = {}
    for line in md_text.splitlines():
        if line.startswith("| qoder-all-log-"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) >= 14:
                table[cells[0]] = cells
    ids_no_row = [r["objectId"] for r in rows if r["objectId"] not in table]
    numbers_mismatch = 0
    for r in rows:
        cells = table.get(r["objectId"])
        s = r.get("summary") or {}
        if not cells:
            continue
        if (int(cells[3] or 0) != int(s.get("fileCount", 0))
                or int(cells[4] or 0) != int(s.get("bytes", 0))
                or int(cells[6] or 0) != int(s.get("lines", 0))
                or cells[5].strip("`") != s.get("sha256")):
            numbers_mismatch += 1

    art = docs_articles(articles)
    with_article = sum(1 for r in rows if r["objectId"].lower() in art
                       or f"{r['objectId'].lower()}-" in art)
    return {
        "объектов": len(rows),
        "объектовБезСтрокиТаблицы": len(ids_no_row),
        "примерыБезСтроки": ids_no_row[:8],
        "объектовСРасхождениемЧисел": numbers_mismatch,
        "файловЗаписано": len(recorded),
        "байтЗаписано": sum(v["bytes"] for v in recorded.values()),
        "файловЖивых": sum(1 for k in recorded if pathlib.Path(k.replace("/", os.sep)).exists()),
        "файловНетНаДиске": len(recorded) - sum(1 for k in recorded
                                                if pathlib.Path(k.replace("/", os.sep)).exists()),
        "исчезлиВСеМКаталогом": gone_dirs,
        "исчезлиПоодномуВЖивомКаталоге": gone_files_in_live_dir,
        "примерыИсчезлиКаталогом": sample_gone_dir,
        "примерыИсчезлиФайлом": sample_gone_file,
        "байтИсчезшихФайлов": sum(v["missingBytes"] for v in per_object.values()),
        "байтЖивыхФайлов": sum(v["presentBytes"] for v in per_object.values()),
        "объектовПолностьюБезИсточников": sum(1 for v in per_object.values()
                                              if v["files"] and v["present"] == 0),
        "объектовЧастичноБезИсточников": sum(1 for v in per_object.values()
                                             if v["present"] and v["missing"]),
        "файловВДеревеКорней": len(tree),
        "байтВДеревеКорней": sum(v[0] for v in tree.values()),
        "незаписанныхФайлов": len(unrecorded),
        "незаписанныхБайт": sum(v[0] for v in unrecorded.values()),
        "незаписанныхСтаршеСнимка": older,
        "байтСтаршеСнимка": older_bytes,
        "примерыСтаршеСнимка": sample_older,
        "незаписанныхМоложеСнимка": newer,
        "байтМоложеСнимка": newer_bytes,
        "незаписанныхВКаталогахЗаписанныхОбъектов": len(in_recorded_dir),
        "примерыНезаписанныхВЖивомКаталоге": in_recorded_dir[:8],
        "незаписанныхПоСегменту": {k: {"файлов": v[0], "байт": v[1]}
                                   for k, v in sorted(by_bucket.items(), key=lambda x: -x[1][1])[:10]},
        "незаписанныхПоРасширению": dict(ext.most_common(10)),
        "объектовСоСтатьейВНосителе": with_article,
        "статейВНосителе": len(articles),
    }


def selftest() -> int:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp)
        live = root / "logs/runs/obj-1"
        dead = root / "logs/runs/obj-2"
        live.mkdir(parents=True)
        (live / "a.log").write_bytes(b"12345\n")          # записан и жив
        (live / "extra.log").write_bytes(b"never listed\n")  # в дереве, но не в записях
        rows = [
            {"objectId": "qoder-all-log-001", "drive": str(root.drive) + ":",
             "summary": {"fileCount": 1, "bytes": 6, "lines": 1, "sha256": "a" * 64,
                         "files": [{"path": f"{live.as_posix()}/a.log", "bytes": 6,
                                    "sha256": hashlib.sha256(b"12345\n").hexdigest()}]}},
            {"objectId": "qoder-all-log-002", "drive": str(root.drive) + ":",
             "summary": {"fileCount": 1, "bytes": 77, "lines": 9, "sha256": "b" * 64,
                         "files": [{"path": f"{dead.as_posix()}/z.log", "bytes": 77,
                                    "sha256": "c" * 64}]}},
        ]
        md = ("| objectId | status | kind | files | bytes | sha256 | lines | e | w | t | c | p | x | y |\n"
              "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |\n"
              "| qoder-all-log-002 | summarized | k | 1 | 77 | `" + "b" * 64 + "` | 9 | 0 | 0 | 0 | 0 | 0 |  |  |\n")
        out = measure(rows, md, articles=["meta/qoder-all-log-001.md"], roots={str(root / "logs")})
        assert out["объектов"] == 2, out
        assert out["объектовБезСтрокиТаблицы"] == 1, out["объектовБезСтрокиТаблицы"]
        assert out["объектовСРасхождениемЧисел"] == 0, out["объектовСРасхождениемЧисел"]
        assert out["файловЖивых"] == 1 and out["файловНетНаДиске"] == 1, out
        assert out["исчезлиВСеМКаталогом"] == 1, out["исчезлиВСеМКаталогом"]
        assert out["исчезлиПоодномуВЖивомКаталоге"] == 0, out["исчезлиПоодномуВЖивомКаталоге"]
        assert out["незаписанныхФайлов"] >= 1, out["незаписанныхФайлов"]
        assert out["незаписанныхВКаталогахЗаписанныхОбъектов"] == 1, out
        assert out["объектовПолностьюБезИсточников"] == 1, out
        later = measure(rows, md, articles=["meta/qoder-all-log-001.md"],
                        roots={str(root / "logs")}, snapshot_ts=time.time() + 3600)
        assert later["незаписанныхСтаршеСнимка"] == 1, later["незаписанныхСтаршеСнимка"]
        assert later["незаписанныхМоложеСнимка"] == 0, later["незаписанныхМоложеСнимка"]
        assert later["байтСтаршеСнимка"] == len(b"never listed\n"), later["байтСтаршеСнимка"]
        print("QODER_LOG_FIDELITY_SELFTEST_PASS: мерка разделяет исчезновение каталога и файла, ловит "
              "объект без строки таблицы и незаписанный файл в живом каталоге")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--summaries", type=pathlib.Path, default=SUMMARIES)
    ap.add_argument("--docs-md", type=pathlib.Path, default=DOCS_MD)
    ap.add_argument("--data-js", type=pathlib.Path, default=DATA_JS)
    ap.add_argument("--root", action="append", help="корень обхода; по умолчанию каталоги объектов")
    ap.add_argument("--out-dir", type=pathlib.Path)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    rows = json.loads(args.summaries.read_text(encoding="utf-8"))["rows"]
    md = args.docs_md.read_text(encoding="utf-8", errors="replace")
    js = args.data_js.read_text(encoding="utf-8", errors="replace")
    paths = re.findall(r'"path"\s*:\s*"((?:[^"\\]|\\.)*)"', js)
    stamp = re.search(r"Дата:\s*([0-9T:.+-]+)", md)
    snap = 0.0
    if stamp:
        import datetime
        try:
            snap = datetime.datetime.fromisoformat(stamp.group(1)).timestamp()
        except ValueError:
            snap = 0.0
    started = time.time()
    out = measure(rows, md, paths, set(args.root) if args.root else None, snap)
    out["моментСнимкаISO"] = stamp.group(1) if stamp else None
    out["длительностьСек"] = round(time.time() - started, 1)
    text = json.dumps(out, ensure_ascii=False, indent=1)
    print(text)
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        (args.out_dir / "qoder-log-fidelity.json").write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
