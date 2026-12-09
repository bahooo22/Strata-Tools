#!/usr/bin/env python3
"""Перепроверка docs coverage перед подтверждением удаления логов Qoder.

Отвечает на один вопрос: каждый записанный байт снимка представлен в docs, и не
изменился ли источник с момента снимка. Слои считаются раздельно и печатаются числами:

  префлайт - тома снимка проверяются ДО слоёв; недоступный том даёт ABORT (rc=2),
             выводы не пишутся;
  слой 1 - диск сейчас против записей снимка: отсутствие (удалён или том офлайн),
           рост и сжатие по объекту и в агрегате, sha при равном размере, дрейф
           внутри снимка (поле bytes строки против суммы файлов summary);
  слой 2 - новые файлы под записанными объектными путями;
  слой 2b - файлы под родителями этих путей, невидимые мере из-за выбора корней;
           отдельно - каталоги, созданные до generatedAt снимка (пробел выбора);
  слой 3 - каждый objectId и каждый объектный sha есть в таблице канона и в data.js;
  слой 4 - числа строки таблицы равны полям снимка.

Правило агрегации объектного sha выведено из билдера снимка (summarize_qoder_logs.py:156):
sha256 от соединения переносом строк sha всех файлов объекта; подтверждается перебором.

Коды выхода: 0 - GO, 1 - NO-GO, 2 - ABORT_DRIVE_UNAVAILABLE.

Запуск:
  python qoder_docs_coverage_check_2026-12-01.py --selftest
  python qoder_docs_coverage_check_2026-12-01.py --hash --out-dir <каталог сеанса>
  python qoder_docs_coverage_check_2026-12-01.py --report-from <json> --out <md>
  python qoder_docs_coverage_check_2026-12-01.py --doc-impl-from <json> --out <DOC_IMPL.md>
"""
from __future__ import annotations

import argparse
import datetime as dt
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
REPARSE = 0x400
TABLE_PREFIX = "| qoder-all-log-"
CELLS_MIN = 14
CHUNK = 4 * 1024 * 1024
MIB = 1024 * 1024
RC_GO, RC_NOGO, RC_ABORT = 0, 1, 2
DIRNAME_TS = re.compile(r"^(\d{8})-(\d{6})")
# Вне области меры: к этим томам нет ни одного обращения (ни isdir, ни stat, ни обход).
# Z: - сетевой диск, P: - криптоконтейнер (вход только по прямой команде), L: - съёмный носитель.
OUT_OF_SCOPE_DRIVES = {
    "Z:": "сетевой диск",
    "P:": "криптоконтейнер",
    "L:": "съёмный носитель",
}


def file_sha256(path: pathlib.Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    total = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(CHUNK), b""):
            total += len(chunk)
            digest.update(chunk)
    return total, digest.hexdigest()


def aggregate_sha(file_hexes: list[str]) -> str:
    return hashlib.sha256("\n".join(file_hexes).encode("ascii")).hexdigest()


def disk_path(drive: str, rel: str) -> pathlib.Path:
    cleaned = str(rel).replace("\\", "/").lstrip("/")
    if len(cleaned) > 1 and cleaned[1] == ":":
        return pathlib.Path(cleaned.replace("/", os.sep))
    base = str(drive).rstrip("/") or "C:"
    return pathlib.Path(f"{base}/{cleaned}".replace("/", os.sep))


def key_of(path: pathlib.Path) -> str:
    return str(path).replace("\\", "/").lower()


def is_under(path: str, root: str) -> bool:
    p = path.replace("\\", "/").lower().rstrip("/")
    r = root.replace("\\", "/").lower().rstrip("/")
    return p == r or p.startswith(r + "/")


def walk_files(root: pathlib.Path) -> tuple[list[pathlib.Path], int]:
    """Обход как в билдере снимка: без перехода по ссылкам, reparse-узлы пропускаются."""
    found: list[pathlib.Path] = []
    skipped = 0
    if root.is_file():
        return [root], 0
    for current, dirs, names in os.walk(root, topdown=True, followlinks=False):
        here = pathlib.Path(current)
        kept = []
        for name in sorted(dirs):
            child = here / name
            try:
                if child.lstat().st_file_attributes & REPARSE:
                    skipped += 1
                    continue
            except OSError:
                skipped += 1
                continue
            kept.append(name)
        dirs[:] = kept
        for name in sorted(names):
            child = here / name
            try:
                if child.lstat().st_file_attributes & REPARSE:
                    skipped += 1
                    continue
            except OSError:
                skipped += 1
                continue
            found.append(child)
    return found, skipped


def load_table(md_text: str) -> dict[str, dict[str, str]]:
    table: dict[str, dict[str, str]] = {}
    for line in md_text.splitlines():
        if not line.startswith(TABLE_PREFIX):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < CELLS_MIN:
            continue
        table[cells[0]] = {
            "status": cells[1], "kind": cells[2], "files": cells[3], "bytes": cells[4],
            "sha256": cells[5].strip("`"), "lines": cells[6], "errors": cells[7],
            "warnings": cells[8], "timeout": cells[9], "cancel": cells[10], "parseErrors": cells[11],
        }
    return table


def num(text: str) -> int:
    try:
        return int(str(text).strip() or 0)
    except ValueError:
        return -1


def volumes_of(rows: list[dict]) -> dict[str, dict]:
    volumes: dict[str, dict] = {}
    for row in rows:
        drive = str(row.get("drive", "C:"))
        info = volumes.setdefault(drive, {"объектов": 0, "файлов": 0, "байт": 0,
                                          "доступен": None, "вОбласти": drive not in OUT_OF_SCOPE_DRIVES})
        info["объектов"] += 1
        for entry in (row.get("summary") or {}).get("files", []):
            info["файлов"] += 1
            info["байт"] += int(entry.get("bytes", 0))
    for drive, info in volumes.items():
        if not info["вОбласти"]:
            continue
        probe = drive if drive.endswith((":/", ":\\")) else drive + "/"
        info["доступен"] = os.path.isdir(probe)
    return volumes


def preflight(volumes: dict[str, dict]) -> list[str]:
    return sorted(drive for drive, info in volumes.items()
                  if info["вОбласти"] and not info["доступен"])


def scope_stats(rows: list[dict]) -> dict:
    """Корзины области по снимку: без единого обращения к дискам."""
    in_scope: dict[str, dict] = {}
    out_scope: dict[str, dict] = {}
    for row in rows:
        drive = str(row.get("drive", "C:"))
        summary = row.get("summary") or {}
        files = summary.get("files", [])
        nbytes = sum(int(f.get("bytes", 0)) for f in files)
        bucket = out_scope if drive in OUT_OF_SCOPE_DRIVES else in_scope
        info = bucket.setdefault(drive, {"объектов": 0, "файлов": 0, "байт": 0})
        info["объектов"] += 1
        info["файлов"] += len(files)
        info["байт"] += nbytes
    return {
        "объектовВОбласти": sum(v["объектов"] for v in in_scope.values()),
        "файловВОбласти": sum(v["файлов"] for v in in_scope.values()),
        "байтВОбласти": sum(v["байт"] for v in in_scope.values()),
        "томаВОбласти": in_scope,
        "объектовВнеОбласти": sum(v["объектов"] for v in out_scope.values()),
        "файловВнеОбласти": sum(v["файлов"] for v in out_scope.values()),
        "байтВнеОбласти": sum(v["байт"] for v in out_scope.values()),
        "томаВнеОбласти": {d: dict(v, причина=OUT_OF_SCOPE_DRIVES[d]) for d, v in sorted(out_scope.items())},
        "исключённыеТома": {d: {"причина": why, "объектов": out_scope.get(d, {}).get("объектов", 0)}
                            for d, why in sorted(OUT_OF_SCOPE_DRIVES.items())},
    }


def compute_exit(out: dict) -> int:
    return RC_GO if out["итоги"]["вердикт"] == "GO" else RC_NOGO


def rate_mib_per_sec(hashed_bytes: int, seconds: float) -> float:
    return round(hashed_bytes / MIB / seconds, 1) if seconds else 0.0


def layer1_object_sums(size_drift: list[dict]) -> list[dict]:
    per: dict[str, dict] = {}
    for item in size_drift:
        acc = per.setdefault(item["objectId"], {"objectId": item["objectId"], "выросло": 0, "сжалось": 0})
        if item["дельта"] > 0:
            acc["выросло"] += item["дельта"]
        else:
            acc["сжалось"] += -item["дельта"]
    for acc in per.values():
        acc["нетто"] = acc["выросло"] - acc["сжалось"]
    return sorted(per.values(), key=lambda x: x["objectId"])


def dir_before_snapshot(directory: pathlib.Path, generated_ts: float | None,
                        local_tz: dt.tzinfo) -> bool | None:
    """Каталог существовал до снимка: по имени-метке (локальное время) или по ctime."""
    match = DIRNAME_TS.match(directory.name)
    if match and generated_ts is not None:
        try:
            stamp = dt.datetime.strptime(match.group(1) + match.group(2), "%Y%m%d%H%M%S")
            made = stamp.replace(tzinfo=local_tz).timestamp()
            return made < generated_ts
        except ValueError:
            pass
    try:
        st = directory.stat()
    except OSError:
        return None
    made = getattr(st, "st_birthtime", None)
    if made is None:
        made = st.st_ctime
    return made < generated_ts if generated_ts is not None else None


def check(rows: list[dict], docs_md: str, docs_js: str, do_hash: bool,
          volumes: dict[str, dict], generated_at: str | None = None,
          roots: set[str] | None = None, progress: bool = False) -> dict:
    table = load_table(docs_md)
    absent_deleted: list[dict] = []
    absent_offline: list[dict] = []
    size_drift: list[dict] = []
    sha_drift: list[dict] = []
    number_mismatch: list[dict] = []
    missing_id: list[str] = []
    missing_sha_in_table: list[str] = []
    missing_in_js_id: list[str] = []
    missing_in_js_sha: list[str] = []
    recorded: dict[str, dict] = {}
    recorded_bytes = 0
    snapshot_internal = 0
    snapshot_internal_bytes = 0
    grows: list[dict] = []
    shrinks: list[dict] = []
    rule_hits = 0
    rule_miss = 0
    hashed_bytes = 0
    per_object_files: dict[str, dict] = {}
    rows_in_scope = [row for row in rows if str(row.get("drive", "C:")) not in OUT_OF_SCOPE_DRIVES]
    rows_out = len(rows) - len(rows_in_scope)

    for row in rows_in_scope:
        oid = row["objectId"]
        drive = str(row.get("drive", "C:"))
        drive_ok = bool((volumes.get(drive) or {}).get("доступен"))
        summary = row.get("summary") or {}
        files = summary.get("files", [])
        if files and aggregate_sha([f["sha256"] for f in files]) == summary.get("sha256"):
            rule_hits += 1
        elif files:
            rule_miss += 1
        if int(summary.get("bytes", 0)) != int(row.get("bytes", 0)):
            snapshot_internal += 1
            snapshot_internal_bytes += abs(int(summary.get("bytes", 0)) - int(row.get("bytes", 0)))
        slot = per_object_files.setdefault(oid, {"всего": 0, "отсутствует": 0, "байт": 0})
        for entry in files:
            slot["всего"] += 1
            slot["байт"] += int(entry.get("bytes", 0))
            disk = disk_path(drive, entry["path"])
            recorded[key_of(disk)] = {"objectId": oid, "bytes": int(entry.get("bytes", 0))}
            recorded_bytes += int(entry.get("bytes", 0))
            if not disk.exists():
                slot["отсутствует"] += 1
                item = {"objectId": oid, "path": entry["path"], "bytes": int(entry.get("bytes", 0)),
                        "drive": drive}
                (absent_deleted if drive_ok else absent_offline).append(item)
                continue
            if do_hash:
                now_bytes, now_sha = file_sha256(disk)
                hashed_bytes += now_bytes
            else:
                now_bytes, now_sha = disk.stat().st_size, None
            if now_bytes != int(entry.get("bytes", 0)):
                size_drift.append({"objectId": oid, "path": entry["path"],
                                   "снимок": int(entry["bytes"]), "сейчас": now_bytes,
                                   "дельта": now_bytes - int(entry["bytes"])})
            elif now_sha is not None and now_sha != entry["sha256"]:
                sha_drift.append({"objectId": oid, "path": entry["path"], "байт": now_bytes})

        if oid not in table:
            missing_id.append(oid)
        if summary.get("sha256") and summary["sha256"] not in docs_md:
            missing_sha_in_table.append(oid)
        if oid not in docs_js:
            missing_in_js_id.append(oid)
        if summary.get("sha256") and summary["sha256"] not in docs_js:
            missing_in_js_sha.append(oid)

        trow = table.get(oid)
        if trow is None:
            continue
        pairs = {
            "bytes": (num(trow["bytes"]), int(summary.get("bytes", 0))),
            "files": (num(trow["files"]), int(summary.get("fileCount", 0))),
            "lines": (num(trow["lines"]), int(summary.get("lines", 0))),
            "parseErrors": (num(trow["parseErrors"]), int(summary.get("parseErrors", 0))),
            "sha256": (trow["sha256"], str(summary.get("sha256"))),
        }
        bad = {k: v for k, v in pairs.items() if v[0] != v[1]}
        if bad:
            number_mismatch.append({"objectId": oid, "поля": bad})

    walk_roots = roots or {str(row["path"]) for row in rows_in_scope}
    new_files: list[dict] = []
    new_bytes = 0
    roots_missing: list[str] = []
    reparse_skipped = 0
    walked_files = 0
    for index, root in enumerate(sorted(walk_roots), 1):
        base = pathlib.Path(root)
        if not base.exists():
            roots_missing.append(root)
            continue
        found, skipped = walk_files(base)
        reparse_skipped += skipped
        for disk in found:
            walked_files += 1
            if key_of(disk) in recorded:
                continue
            try:
                size = disk.stat().st_size
            except OSError:
                size = 0
            new_files.append({"path": str(disk), "bytes": size})
            new_bytes += size
        if progress and index % 25 == 0:
            print("обход: объектов %d/%d, файлов увидели %d, новых %d" % (
                index, len(walk_roots), walked_files, len(new_files)), flush=True)

    parents = sorted({str(pathlib.Path(root).parent) for root in walk_roots})
    root_keys = [key_of(pathlib.Path(root)) for root in walk_roots]
    generated_ts = None
    if generated_at:
        try:
            generated_ts = dt.datetime.fromisoformat(generated_at.replace("Z", "+00:00")).timestamp()
        except ValueError:
            generated_ts = None
    local_tz = dt.datetime.now().astimezone().tzinfo
    invisible_files: list[dict] = []
    invisible_bytes = 0
    before_files = 0
    before_bytes = 0
    before_dirs: set[str] = set()
    parents_seen = 0
    parents_missing: list[str] = []
    for parent in parents:
        base = pathlib.Path(parent)
        if not base.is_dir():
            parents_missing.append(parent)
            continue
        parents_seen += 1
        found, _ = walk_files(base)
        for disk in found:
            key = key_of(disk)
            if key in recorded:
                continue
            if any(is_under(key, rk) for rk in root_keys):
                continue
            try:
                size = disk.stat().st_size
            except OSError:
                size = 0
            rel = disk.relative_to(base)
            top = base / rel.parts[0] if len(rel.parts) > 1 else disk.parent
            old = dir_before_snapshot(top, generated_ts, local_tz) if top != base else None
            invisible_files.append({"path": str(disk), "bytes": size, "до_снимка": bool(old)})
            invisible_bytes += size
            if old:
                before_files += 1
                before_bytes += size
                before_dirs.add(str(top))
        if progress and parents_seen % 50 == 0:
            print("родители: %d/%d, невидимых файлов %d" % (parents_seen, len(parents), len(invisible_files)),
                  flush=True)

    rescan: dict[str, list[str]] = {"вырос": [], "сжат": [], "изменён не по размеру": [],
                                    "исчез целиком": [], "исчез частично": [],
                                    "отсутствует в docs": []}
    for item in size_drift:
        bucket = "вырос" if item["дельта"] > 0 else "сжат"
        if item["objectId"] not in rescan[bucket]:
            rescan[bucket].append(item["objectId"])
    for item in sha_drift:
        if item["objectId"] not in rescan["изменён не по размеру"]:
            rescan["изменён не по размеру"].append(item["objectId"])
    for oid, slot in per_object_files.items():
        if not slot["отсутствует"]:
            continue
        bucket = "исчез целиком" if slot["отсутствует"] == slot["всего"] else "исчез частично"
        rescan[bucket].append(oid)
    for oid in missing_id + missing_sha_in_table + missing_in_js_id + missing_in_js_sha:
        if oid not in rescan["отсутствует в docs"]:
            rescan["отсутствует в docs"].append(oid)
    sum_buckets = sum(len(v) for v in rescan.values())
    rescan_objects = sorted({oid for ids in rescan.values() for oid in ids})
    overlap = sorted(oid for oid in rescan_objects
                     if sum(1 for ids in rescan.values() if oid in ids) > 1)
    for key in rescan:
        rescan[key] = sorted(rescan[key])

    per_object = layer1_object_sums(size_drift)
    rescan_set = set(rescan_objects)
    covered_ids = [oid for oid in sorted(per_object_files) if oid not in rescan_set]
    covered = {"объектов": len(covered_ids),
               "файлов": sum(per_object_files[oid]["всего"] for oid in covered_ids),
               "байт": sum(per_object_files[oid]["байт"] for oid in covered_ids),
               "список": covered_ids}
    not_covered = {"объектов": len(per_object_files) - len(covered_ids)}
    blocking = bool(absent_deleted or absent_offline or size_drift or sha_drift or number_mismatch
                    or missing_id or missing_sha_in_table or missing_in_js_id or missing_in_js_sha
                    or new_files or rule_miss)
    scope = scope_stats(rows)
    return {
        "объектовСнимка": len(rows),
        "объектовВОбласти": len(rows_in_scope),
        "внеОбласти": {
            "объектов": rows_out,
            "файлов": scope["файловВнеОбласти"],
            "байт": scope["байтВнеОбласти"],
            "тома": scope["томаВнеОбласти"],
            "исключённыеТома": scope["исключённыеТома"],
        },
        "строкТаблицы": len(table),
        "тома": volumes,
        "агрегатСнимкаВнутриСебя": {
            "формула": 'sha256("\\n".join(sha файла))',
            "совпало": rule_hits, "не_совпало": rule_miss,
            "доказывает": "внутренняя согласованность снимка: пересчёт агрегата из записанных sha,"
                          " к диску не относится"},
        "слой1": {
            "записанныхФайлов": len(recorded),
            "записанныхБайт": recorded_bytes,
            "файловОтсутствует": len(absent_deleted) + len(absent_offline),
            "байтОтсутствует": sum(i["bytes"] for i in absent_deleted + absent_offline),
            "отсутствуетУдалено": len(absent_deleted),
            "отсутствуетТомОфлайн": len(absent_offline),
            "байтУдалено": sum(i["bytes"] for i in absent_deleted),
            "байтТомОфлайн": sum(i["bytes"] for i in absent_offline),
            "файловСИзменённымРазмером": len(size_drift),
            "байтРасхожденияРазмера": sum(abs(i["дельта"]) for i in size_drift),
            "выросло": sum(max(i["дельта"], 0) for i in size_drift),
            "сжалось": sum(max(-i["дельта"], 0) for i in size_drift),
            "нетто": sum(i["дельта"] for i in size_drift),
            "пообъектно": per_object,
            "files_sha_changed": len(sha_drift) if do_hash else None,
            "байтПрочитано": hashed_bytes if do_hash else 0,
            "примерыОтсутствующих": (absent_deleted + absent_offline)[:20],
            "примерыИзмененийРазмера": sorted(size_drift, key=lambda x: -abs(x["дельта"]))[:20],
            "sha_change_examples": sha_drift[:20],
            "дрейфВнутриСнимкаОбъектов": snapshot_internal,
            "дрейфВнутриСнимкаБайт": snapshot_internal_bytes,
        },
        "слой2": {
            "объектовПроверено": len(walk_roots),
            "корнейНетНаДиске": len(roots_missing),
            "примерыОтсутствующихКорней": roots_missing[:20],
            "файловУвидено": walked_files,
            "новыхФайлов": len(new_files),
            "новыхБайт": new_bytes,
            "примерыНовыхФайлов": sorted(new_files, key=lambda x: -x["bytes"])[:20],
            "reparse_skipped": reparse_skipped,
        },
        "layer2b": {
            "родителейОбойдено": parents_seen,
            "родителейНет": len(parents_missing),
            "примерыОтсутствующихРодителей": parents_missing[:20],
            "невидимоПодРодителями": {
                "файлов": len(invisible_files),
                "байт": invisible_bytes,
                "до_снимка": {
                    "файлов": before_files,
                    "байт": before_bytes,
                    "каталогов": sorted(before_dirs)[:40],
                    "каталоговВсего": len(before_dirs),
                },
                "примеры": sorted(invisible_files, key=lambda x: -x["bytes"])[:20],
            },
        },
        "слой3": {
            "id_missing_table": missing_id,
            "sha_missing_table": missing_sha_in_table,
            "id_missing_datajs": missing_in_js_id,
            "sha_missing_datajs": missing_in_js_sha,
        },
        "слой4": {"расхожденийЧисел": len(number_mismatch), "примеры": number_mismatch[:20]},
        "итоги": {
            "вердикт": "NO-GO" if blocking else "GO",
            "покрытоДиском": covered,
            "неПокрытоДиском": not_covered,
            "объектовНаПересъёмку": len(rescan_objects),
            "списокНаПересъёмку": rescan_objects[:60],
            "поПричине": rescan,
            "пересечениеКорзин": {"суммаКорзин": sum_buckets, "объектов": len(rescan_objects),
                                 "вНескольких": overlap},
        },
    }


def selftest() -> int:
    import tempfile

    def digest(path: pathlib.Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def row(oid: str, root: pathlib.Path, name: str, recorded_bytes: int, recorded_sha: str,
            drive: str | None = None) -> dict:
        return {"objectId": oid, "drive": drive or str(root), "path": str(root / "logs"),
                "bytes": recorded_bytes,
                "summary": {"fileCount": 1, "bytes": recorded_bytes,
                            "sha256": aggregate_sha([recorded_sha]), "lines": 2, "parseErrors": 0,
                            "files": [{"path": "logs/" + name, "bytes": recorded_bytes,
                                       "sha256": recorded_sha}]}}

    def table_line(oid: str, nbytes: int, sha: str, lines: int = 2) -> str:
        return (f"| {oid} | summarized | k | 1 | {nbytes} | `{sha}` | {lines} "
                "| 0 | 0 | 0 | 0 | 0 |  |  |")

    with tempfile.TemporaryDirectory() as tmp:
        root = pathlib.Path(tmp) / "main"
        (root / "logs").mkdir(parents=True)
        (root / "logs/a.log").write_bytes(b"one\ntwo\n")
        (root / "logs/b.log").write_bytes(b"one\ntwo\nextra\n")
        (root / "logs/c.log").write_bytes(b"xxxx\nyyyy\n")
        (root / "logs/d.log").write_bytes(b"brand new file\n")
        good = row("qoder-all-log-001", root, "a.log", (root / "logs/a.log").stat().st_size,
                   digest(root / "logs/a.log"))
        grown = row("qoder-all-log-002", root, "b.log", 6,
                    hashlib.sha256(b"older snapshot\n").hexdigest())
        same_size = row("qoder-all-log-003", root, "c.log", (root / "logs/c.log").stat().st_size,
                        "0" * 64)
        gone = row("qoder-all-log-004", root, "e.log", 5, "1" * 64)
        shrink = row("qoder-all-log-005", root, "a.log", 20,
                     hashlib.sha256(b"older big\n").hexdigest())
        broken = row("qoder-all-log-006", root, "a.log",
                     (root / "logs/a.log").stat().st_size, digest(root / "logs/a.log"))
        broken["summary"]["sha256"] = "f" * 64

        rows = [good, grown, same_size, gone, shrink]
        md = "\n".join([
            table_line("qoder-all-log-002", 999, grown["summary"]["sha256"]),
            table_line("qoder-all-log-003", same_size["summary"]["bytes"], same_size["summary"]["sha256"]),
            table_line("qoder-all-log-004", gone["summary"]["bytes"], gone["summary"]["sha256"]),
            table_line("qoder-all-log-005", 20, shrink["summary"]["sha256"]),
        ])
        js = "\n".join([r_["objectId"] for r_ in rows]
                       + [good["summary"]["sha256"], same_size["summary"]["sha256"]])
        vols = volumes_of(rows)
        assert not preflight(vols), preflight(vols)
        out = check(rows, md, js, True, vols)
        s1 = out["слой1"]
        assert s1["файловОтсутствует"] == 1, s1
        assert s1["байтОтсутствует"] == 5, s1
        assert s1["файловСИзменённымРазмером"] == 2, s1
        assert s1["выросло"] == (root / "logs/b.log").stat().st_size - 6, s1
        assert s1["сжалось"] == 20 - (root / "logs/a.log").stat().st_size, s1
        assert s1["нетто"] == s1["выросло"] - s1["сжалось"], s1
        assert s1["files_sha_changed"] == 1, s1
        per = {x["objectId"]: x for x in s1["пообъектно"]}
        assert per["qoder-all-log-002"]["выросло"] > 0 and per["qoder-all-log-005"]["сжалось"] > 0, per
        assert out["агрегатСнимкаВнутриСебя"]["совпало"] == 5, out["агрегатСнимкаВнутриСебя"]
        assert out["слой2"]["новыхФайлов"] == 1, out["слой2"]
        assert out["layer2b"]["родителейОбойдено"] == 1, out["layer2b"]
        assert out["layer2b"]["невидимоПодРодителями"]["файлов"] == 0, out["layer2b"]
        s3 = out["слой3"]
        assert s3["id_missing_table"] == ["qoder-all-log-001"], s3
        assert s3["sha_missing_datajs"] == ["qoder-all-log-002", "qoder-all-log-004",
                                            "qoder-all-log-005"], s3
        assert out["слой4"]["расхожденийЧисел"] == 1, out["слой4"]
        assert out["итоги"]["вердикт"] == "NO-GO", out["итоги"]
        causes = out["итоги"]["поПричине"]
        assert causes["вырос"] == ["qoder-all-log-002"], causes
        assert causes["сжат"] == ["qoder-all-log-005"], causes
        assert causes["изменён не по размеру"] == ["qoder-all-log-003"], causes
        assert causes["исчез целиком"] == ["qoder-all-log-004"], causes
        assert "qoder-all-log-001" in causes["отсутствует в docs"], causes
        assert out["итоги"]["объектовНаПересъёмку"] == 5, out["итоги"]
        assert compute_exit(out) == RC_NOGO, compute_exit(out)
        assert out["итоги"]["покрытоДиском"]["объектов"] == 0, out["итоги"]["покрытоДиском"]
        assert out["итоги"]["неПокрытоДиском"]["объектов"] == 5, out["итоги"]["неПокрытоДиском"]
        assert out["итоги"]["покрытоДиском"]["объектов"] + out["итоги"]["неПокрытоДиском"]["объектов"] == 5
        assert not set(out["итоги"]["покрытоДиском"]["список"]) & {x["objectId"] for x in []}
        assert not set(out["итоги"]["покрытоДиском"]["список"]) & set(out["итоги"]["списокНаПересъёмку"])
        assert "гибаитВСек" not in out
        rate = rate_mib_per_sec(11123771781, 29.4)
        assert abs(rate - 360.8) < 0.5 and rate < 1024, rate

        broken_rows = [broken, good]
        broken_md = "\n".join([table_line(broken["objectId"], broken["summary"]["bytes"],
                                          broken["summary"]["sha256"]),
                               table_line(good["objectId"], good["summary"]["bytes"],
                                          good["summary"]["sha256"])])
        broken_js = broken["objectId"] + good["objectId"] + good["summary"]["sha256"]
        broken_out = check(broken_rows, broken_md, broken_js, False, volumes_of(broken_rows))
        assert broken_out["агрегатСнимкаВнутриСебя"]["не_совпало"] == 1, broken_out["агрегатСнимкаВнутриСебя"]
        assert broken_out["итоги"]["вердикт"] == "NO-GO", broken_out["итоги"]
        assert compute_exit(broken_out) == RC_NOGO

        partial_root = pathlib.Path(tmp) / "partial"
        (partial_root / "logs").mkdir(parents=True)
        (partial_root / "logs/x.log").write_bytes(b"aaa\nbbb\n")
        part = {"objectId": "qoder-all-log-007", "drive": str(partial_root),
                "path": str(partial_root / "logs"), "bytes": 8,
                "summary": {"fileCount": 2, "bytes": 8, "sha256": "e" * 64, "lines": 2,
                            "parseErrors": 0,
                            "files": [{"path": "logs/x.log", "bytes": 8,
                                       "sha256": digest(partial_root / "logs/x.log")},
                                      {"path": "logs/y.log", "bytes": 5, "sha256": "d" * 64}]}}
        part_md = table_line("qoder-all-log-007", 8, "e" * 64)
        part_out = check([part], part_md, "qoder-all-log-007" + "e" * 64, True,
                         volumes_of([part]))
        assert part_out["итоги"]["поПричине"]["исчез частично"] == ["qoder-all-log-007"], part_out["итоги"]
        assert compute_exit(part_out) == RC_NOGO

        clean_root = pathlib.Path(tmp) / "clean"
        (clean_root / "logs").mkdir(parents=True)
        (clean_root / "logs/a.log").write_bytes(b"one\ntwo\n")
        clean = row("qoder-all-log-001", clean_root, "a.log",
                    (clean_root / "logs/a.log").stat().st_size, digest(clean_root / "logs/a.log"))
        clean_md = table_line("qoder-all-log-001", clean["summary"]["bytes"], clean["summary"]["sha256"])
        clean_vols = volumes_of([clean])
        green = check([clean], clean_md,
                      clean["objectId"] + "\n" + clean["summary"]["sha256"], True, clean_vols)
        assert green["итоги"]["вердикт"] == "GO", green
        assert green["слой1"]["файловОтсутствует"] == 0
        assert green["слой2"]["новыхФайлов"] == 0, green["слой2"]
        assert not green["слой3"]["id_missing_table"] and not green["слой3"]["sha_missing_datajs"]
        assert green["слой4"]["расхожденийЧисел"] == 0
        assert green["итоги"]["объектовНаПересъёмку"] == 0
        assert green["итоги"]["покрытоДиском"]["объектов"] == 1, green["итоги"]["покрытоДиском"]
        assert green["итоги"]["покрытоДиском"]["файлов"] == 1
        assert green["итоги"]["покрытоДиском"]["байт"] == 8
        assert green["итоги"]["неПокрытоДиском"]["объектов"] == 0
        assert green["итоги"]["покрытоДиском"]["объектов"] + green["итоги"]["неПокрытоДиском"]["объектов"] \
            == green["объектовВОбласти"]
        assert green["итоги"]["пересечениеКорзин"]["суммаКорзин"] == 0
        assert compute_exit(green) == RC_GO
        assert preflight(clean_vols) == []

        ghost = row("qoder-all-log-009", root, "a.log", 8, digest(root / "logs/a.log"),
                    drive=str(root / "selftest-volume-does-not-exist"))
        ghost_vols = volumes_of([ghost])
        missing = preflight(ghost_vols)
        assert missing == [str(root / "selftest-volume-does-not-exist")], missing
        assert (RC_ABORT if missing else RC_GO) == RC_ABORT

        out_row = row("qoder-all-log-010", clean_root, "a.log",
                      (clean_root / "logs/a.log").stat().st_size,
                      digest(clean_root / "logs/a.log"), drive="Z:")
        calls: list[str] = []
        orig_isdir = os.path.isdir
        os.path.isdir = lambda path: (calls.append(str(path)), orig_isdir(path))[1]
        try:
            mixed_vols = volumes_of([clean, out_row])
            assert not preflight(mixed_vols), preflight(mixed_vols)
            mixed = check([clean, out_row], clean_md,
                          clean["objectId"] + "\n" + out_row["objectId"] + "\n"
                          + clean["summary"]["sha256"], True, mixed_vols)
        finally:
            os.path.isdir = orig_isdir
        assert all(not str(path).upper().startswith(("Z:", "P:", "L:")) for path in calls), calls
        assert mixed["внеОбласти"]["объектов"] == 1, mixed["внеОбласти"]
        assert mixed["внеОбласти"]["файлов"] == 1 and mixed["внеОбласти"]["байт"] == 8, mixed["внеОбласти"]
        assert "Z:" in mixed["внеОбласти"]["тома"], mixed["внеОбласти"]
        assert mixed["объектовВОбласти"] == 1, mixed["объектовВОбласти"]
        assert mixed["итоги"]["вердикт"] == "GO", mixed["итоги"]
        assert mixed["итоги"]["объектовНаПересъёмку"] == 0, mixed["итоги"]
        assert compute_exit(mixed) == RC_GO
    print("case=GO rc=%d" % RC_GO)
    print("case=NO-GO rc=%d" % RC_NOGO)
    print("case=ABORT_DRIVE_UNAVAILABLE rc=%d тома=%s" % (
        RC_ABORT, "selftest-volume-does-not-exist"))
    print("QODER_DOCS_COVERAGE_SELFTEST_PASS: четыре слоя, корзины причин, пересечение, три исхода")
    return 0


def make_report(doc: dict) -> str:
    s1, s2, s2b, s3, s4, it = (doc["слой1"], doc["слой2"], doc["layer2b"],
                               doc["слой3"], doc["слой4"], doc["итоги"])
    run = doc.get("прогон") or {}
    lines = ["# S29: перепроверка docs coverage Qoder logs (ход H, 01.12)", "",
             "Вопрос меры: каждый записанный байт снимка представлен в docs, и не изменился ли",
             "источник с момента снимка. Вердикт: **%s**. Артефакт: `%s`." % (
                 it["вердикт"], run.get("файл", "не указан")), "",
             "## Числа по слоям", "", "| Слой | Что мерялось | Число |", "| --- | --- | --- |",
             "| тома | доступность | %s |" % ", ".join(
                 "%s=%s" % (d, "да" if i["доступен"] else "НЕТ") for d, i in doc["тома"].items()),
             "| правило | sha объекта = sha256(join(sha файлов, перенос строки)) | %d/%d |" % (
                 doc["sha_rule"]["совпало"], doc["объектовСнимка"]),
             "| 1 | записанных файлов / байт | %d / %d |" % (s1["записанныхФайлов"], s1["записанныхБайт"]),
             "| 1 | отсутствует всего (удалено / том офлайн) | %d (%d / %d) |" % (
                 s1["файловОтсутствует"], s1["отсутствуетУдалено"], s1["отсутствуетТомОфлайн"]),
             "| 1 | байт отсутствует (удалено / офлайн) | %d (%d / %d) |" % (
                 s1["байтОтсутствует"], s1["байтУдалено"], s1["байтТомОфлайн"]),
             "| 1 | выросло / сжалось / нетто | %d / %d / %d |" % (
                 s1["выросло"], s1["сжалось"], s1["нетто"]),
             "| 1 | файлов с иным sha при равном размере | %s |" % (
                 s1["files_sha_changed"] if s1["files_sha_changed"] is not None else "не мерялось"),
             "| 1 | дрейф внутри снимка | %d объектов / %d B |" % (
                 s1["дрейфВнутриСнимкаОбъектов"], s1["дрейфВнутриСнимкаБайт"]),
             "| 2 | корней / нет на диске / новых файлов / байт | %d / %d / %d / %d |" % (
                 s2["объектовПроверено"], s2["корнейНетНаДиске"], s2["новыхФайлов"], s2["новыхБайт"]),
             "| 2b | невидимо под родителями: файлов / байт | %d / %d |" % (
                 s2b["невидимоПодРодителями"]["файлов"], s2b["невидимоПодРодителями"]["байт"]),
             "| 2b | из них в каталогах до снимка: файлов / байт / каталогов | %d / %d / %d |" % (
                 s2b["невидимоПодРодителями"]["до_снимка"]["файлов"],
                 s2b["невидимоПодРодителями"]["до_снимка"]["байт"],
                 s2b["невидимоПодРодителями"]["до_снимка"]["каталоговВсего"]),
             "| 3 | id / sha нет в таблице | %d / %d |" % (
                 len(s3["id_missing_table"]), len(s3["sha_missing_table"])),
             "| 3 | id / sha нет в data.js | %d / %d |" % (
                 len(s3["id_missing_datajs"]), len(s3["sha_missing_datajs"])),
             "| 4 | расхождений чисел строки таблицы | %d |" % s4["расхожденийЧисел"],
             "", "## Объекты на пересъёмку: %d (сумма корзин %d)" % (
                 it["объектовНаПересъёмку"], it["пересечениеКорзин"]["суммаКорзин"]), ""]
    for key in ("вырос", "сжат", "изменён не по размеру", "исчез целиком", "исчез частично",
                "отсутствует в docs"):
        ids = it["поПричине"].get(key) or []
        lines.append("- **%s** (%d): %s" % (key, len(ids), ", ".join(ids) if ids else "нет"))
    if it["пересечениеКорзин"]["вНескольких"]:
        lines.append("")
        lines.append("В нескольких корзинах: %s - поэтому сумма корзин больше числа объектов." %
                     ", ".join(it["пересечениеКорзин"]["вНескольких"]))
    lines += ["", "Сырой замер и все числа: этот JSON рядом; DOC_IMPL собирается из него же."]
    return "\n".join(lines) + "\n"


def make_doc_impl(doc: dict, source: pathlib.Path, scope: dict | None = None) -> str:
    raw = source.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    s1, s2, s3, s4 = doc["слой1"], doc["слой2"], doc["слой3"], doc["слой4"]
    s2b = doc.get("layer2b")
    kept = []
    kept.append("# DOC_IMPL QODER-LOGS-DOCS-COVERAGE")
    kept.append("")
    kept.append("Автор: H (`b8bd12b8-6374-404d-a27b-d1937edfbc11`). Числа этого файла собраны")
    kept.append("генератором `--doc-impl-from` из сохранённого артефакта мерки, ручных цифр нет.")
    kept.append("")
    kept.append("- источник чисел: `%s`, sha256 `%s`, %d B, режим хэшей: %s" % (
        source.name, sha, len(raw), doc.get("прогон", {}).get("хэши")))
    kept.append("- правило объектного sha: sha256 от соединения sha файлов переносом строки, совпало %d из %d" % (
        doc.get("агрегатСнимкаВнутриСебя", {}).get("совпало", "нет в артефакте"), doc["объектовСнимка"]))
    def opt(mapping, key):
        return mapping[key] if key in mapping else "нет в артефакте"
    kept.append("- слой 1: записанных файлов %d, байт %d; отсутствует %d (удалено %s, том офлайн %s);" %
                (s1["записанныхФайлов"], s1["записанныхБайт"], s1["файловОтсутствует"],
                 opt(s1, "отсутствуетУдалено"), opt(s1, "отсутствуетТомОфлайн")))
    kept.append("  изменение размера: выросло %s, сжалось %s, нетто %s; sha при равном размере: %s" % (
        opt(s1, "выросло"), opt(s1, "сжалось"), opt(s1, "нетто"), s1.get("files_sha_changed")))
    kept.append("- слой 2: корней %d, нет на диске %d, новых файлов %d, байт %d" % (
        s2["объектовПроверено"], s2["корнейНетНаДиске"], s2["новыхФайлов"], s2["новыхБайт"]))
    if s2b and "невидимоПодРодителями" in s2b:
        inv = s2b["невидимоПодРодителями"]
        kept.append("- слой 2b: родителей обойдено %d, невидимых файлов %d, байт %d; до снимка: файлов %d," %
                    (s2b["родителейОбойдено"], inv["файлов"], inv["байт"], inv["до_снимка"]["файлов"]))
        kept.append("  байт %d, каталогов %d" % (inv["до_снимка"]["байт"], inv["до_снимка"]["каталоговВсего"]))
    kept.append("- слой 3: нет в таблице id %d, sha %d; нет в data.js id %d, sha %d" % (
        len(s3["id_missing_table"]), len(s3["sha_missing_table"]),
        len(s3["id_missing_datajs"]), len(s3["sha_missing_datajs"])))
    kept.append("- слой 4: расхождений чисел таблицы %d" % s4["расхожденийЧисел"])
    if scope:
        kept.append("- область меры: объектов %d (файлов %d, байт %d); вне области объектов %d"
                    " (файлов %d, байт %d)" % (
                        scope["объектовВОбласти"], scope["файловВОбласти"], scope["байтВОбласти"],
                        scope["объектовВнеОбласти"], scope["файловВнеОбласти"],
                        scope["байтВнеОбласти"]))
        for drive, info in scope.get("томаВнеОбласти", {}).items():
            kept.append("  вне области %s (%s): объектов %d, файлов %d, байт %d" % (
                drive, info["причина"], info["объектов"], info["файлов"], info["байт"]))
        excluded = scope.get("исключённыеТома", {})
        p_count = (excluded.get("P:") or {}).get("объектов", 0)
        l_count = (excluded.get("L:") or {}).get("объектов", 0)
        kept.append("  P: и L: в снимке не участвуют: объектов на P: %d, на L: %d" % (p_count, l_count))
    else:
        kept.append("- внеОбласти: нет в артефакте (нужен scope-json)")
    overlap = doc["итоги"].get("пересечениеКорзин") or {}
    covered = doc["итоги"].get("покрытоДиском")
    if covered:
        kept.append("- покрытоДиском: объектов %s (файлов %s, байт %s); неПокрытоДиском объектов %s" % (
            covered.get("объектов"), covered.get("файлов"), covered.get("байт"),
            (doc["итоги"].get("неПокрытоДиском") or {}).get("объектов")))
    else:
        kept.append("- покрытоДиском: нет в артефакте (прогон до пункта 9c)")
    kept.append("- итог: %s, объектов на пересъёмку %d, сумма корзин %s" % (
        doc["итоги"]["вердикт"], doc["итоги"]["объектовНаПересъёмку"],
        overlap.get("суммаКорзин", "нет в артефакте")))
    kept.append("")
    kept.append("- реализовано (S31, пункты 1-7 брифа): префлайт томов до слоёв и ABORT rc=2; коды")
    kept.append("  выхода 0/1/2; имя JSON с меткой UTC; поля выросло/сжалось/нетто по объекту и в")
    kept.append("  агрегате; selftest с фикстурами сжатия, нарушенного объектного sha и трёх исходов;")
    kept.append("  корзины «исчез целиком» и «исчез частично» с подписью пересечения; слой 2b по")
    kept.append("  родителям с признаком каталога до снимка.")
    kept.append("- ожидает живого прогона: слои 1-4 и 2b на реальных томах области (C:, G:) - окно")
    kept.append("  замера называет A; Z:, P:, L: вне области и не трогаются ни одним обращением.")
    return "\n".join(kept) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--summaries", type=pathlib.Path, default=SUMMARIES)
    ap.add_argument("--docs-md", type=pathlib.Path, default=DOCS_MD)
    ap.add_argument("--docs-js", type=pathlib.Path, default=DOCS_JS)
    ap.add_argument("--hash", action="store_true", help="пересчитать sha-256 всех записанных файлов")
    ap.add_argument("--out-dir", type=pathlib.Path)
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--report-from", type=pathlib.Path)
    ap.add_argument("--doc-impl-from", type=pathlib.Path)
    ap.add_argument("--scope-json", type=pathlib.Path)
    ap.add_argument("--scope-only", action="store_true",
                    help="корзины области по снимку без единого обращения к дискам")
    ap.add_argument("--out", type=pathlib.Path)
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    if args.scope_only:
        doc = json.loads(args.summaries.read_text(encoding="utf-8"))
        stats = scope_stats(doc["rows"])
        stats["снимок"] = str(args.summaries)
        stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        stats["utc"] = stamp
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(stats, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return RC_GO
    if args.report_from:
        doc = json.loads(args.report_from.read_text(encoding="utf-8"))
        text = make_report(doc)
        out = args.out or args.report_from.with_suffix(".md")
        out.write_text(text, encoding="utf-8")
        print("отчёт записан:", out, len(text.encode("utf-8")), "B")
        return RC_GO
    if args.doc_impl_from:
        doc = json.loads(args.doc_impl_from.read_text(encoding="utf-8"))
        scope = json.loads(args.scope_json.read_text(encoding="utf-8")) if args.scope_json else None
        text = make_doc_impl(doc, args.doc_impl_from, scope)
        if not args.out:
            raise SystemExit("нужен --out для DOC_IMPL")
        args.out.write_text(text, encoding="utf-8")
        print("DOC_IMPL записан:", args.out, len(text.encode("utf-8")), "B")
        return RC_GO

    doc = json.loads(args.summaries.read_text(encoding="utf-8"))
    rows = doc["rows"]
    volumes = volumes_of(rows)
    missing = preflight(volumes)
    if missing:
        print("ABORT_DRIVE_UNAVAILABLE: недоступны тома %s; слои не считались, вывод не писан" %
              ", ".join(missing))
        for drive in missing:
            info = volumes[drive]
            print("  %s: объектов %d, файлов %d, байт %d" % (
                drive, info["объектов"], info["файлов"], info["байт"]))
        return RC_ABORT
    started = time.time()
    out = check(rows, args.docs_md.read_text(encoding="utf-8", errors="replace"),
                args.docs_js.read_text(encoding="utf-8", errors="replace"), args.hash,
                volumes, generated_at=doc.get("generatedAt"), progress=not args.quiet)
    seconds = round(time.time() - started, 1)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    file_name = "coverage-recheck-%s.json" % stamp
    out["прогон"] = {"хэши": args.hash, "длительностьСек": seconds,
                     "mib_per_sec": rate_mib_per_sec(out["слой1"]["байтПрочитано"], seconds),
                     "байтПрочитано": out["слой1"]["байтПрочитано"],
                     "снимок": str(args.summaries), "изменён": str(args.docs_md),
                     "generatedAt": doc.get("generatedAt"), "числаСнимка": doc.get("counts"),
                     "файл": file_name, "utc": stamp}
    if args.out_dir:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        (args.out_dir / file_name).write_text(
            json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"вердикт": out["итоги"]["вердикт"], "rc": compute_exit(out),
                      "объектовВОбласти": out.get("объектовВОбласти"),
                      "внеОбласти": {k: v for k, v in (out.get("внеОбласти") or {}).items()
                                     if k != "тома"},
                      "тома": {d: i["доступен"] for d, i in volumes.items()},
                      "агрегатСнимка": out["агрегатСнимкаВнутриСебя"],
                      "слой1": {k: v for k, v in out["слой1"].items()
                                if not k.startswith("примеры") and k != "пообъектно"},
                      "слой2": {k: v for k, v in out["слой2"].items() if not k.startswith("примеры")},
                      "layer2b": {"родителейОбойдено": out["layer2b"]["родителейОбойдено"],
                                 "невидимоПодРодителями": {
                                     "файлов": out["layer2b"]["невидимоПодРодителями"]["файлов"],
                                     "байт": out["layer2b"]["невидимоПодРодителями"]["байт"],
                                     "до_снимка": {k: v for k, v in out["layer2b"]["невидимоПодРодителями"]["до_снимка"].items()
                                                   if k != "каталогов"}}},
                      "слой3": {k: (len(v) if isinstance(v, list) else v)
                                for k, v in out["слой3"].items()},
                      "слой4": {"расхожденийЧисел": out["слой4"]["расхожденийЧисел"]},
                      "итоги": {k: (v if not isinstance(v, list) else len(v))
                                for k, v in out["итоги"].items()},
                      "прогон": out["прогон"]}, ensure_ascii=False, indent=2))
    return compute_exit(out)


if __name__ == "__main__":
    sys.exit(main())
