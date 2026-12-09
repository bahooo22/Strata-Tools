# -*- coding: utf-8 -*-
"""Пересъёмка снимка логов Qoder: текущее состояние диска по объектам канона, тома C:/G:.

Носитель базы: docs/meta/qoder-logs-all-2026-11-30.files.json (247 объектов; пути файлов
относительные от корня тома; объектный SHA = sha256("\n".join(файловых SHA)) по порядку списка).
Чтение Z:/P:/L: запрещено приказами; артефакты пишутся только в --out-dir, канон не трогается.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import sys
import tempfile

CANON = pathlib.Path(r"C:/Projects/Strata-3060Ti/docs/meta/qoder-logs-all-2026-11-30.files.json")
DEFAULT_OUT_DIR = pathlib.Path(
    r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-02_session/qoder-logs-reshoot"
)
SKIP_DIRS = {".git", "node_modules", "__pycache__"}
LOG_EXT = {".jsonl", ".log", ".txt", ".json", ".gz", ".zip", ".md"}
ALLOWED_DRIVES = {"C:", "G:"}
BLOCKED_DRIVES = {"Z:", "P:", "L:"}
DEFAULT_MAX_MIB = 4096.0


def norm(p: str) -> str:
    return str(p).replace("\\", "/").lower().rstrip("/")


def drive_of(path: str) -> str:
    s = str(path).replace("\\", "/")
    return s[:2].upper() if len(s) > 1 and s[1] == ":" else ""


def abs_of(drive: str, rel: str) -> str:
    cleaned = str(rel).replace(chr(92), "/")
    if drive_of(cleaned):
        return cleaned
    return f"{drive}/{cleaned.lstrip('/')}"


def sha_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def parse_iso(value: str) -> float:
    try:
        return dt.datetime.fromisoformat(str(value)).timestamp()
    except Exception:
        return 0.0


def object_sha(shas: list[str]) -> str:
    return hashlib.sha256("\n".join(shas).encode("utf-8")).hexdigest()


def collect_current(root: str, max_bytes: int) -> tuple[dict[str, dict], list[dict]]:
    """Файлы объекта на диске сейчас: нормализованный путь -> запись. Плюс список пропусков."""
    out: dict[str, dict] = {}
    skipped: list[dict] = []
    base = pathlib.Path(root.replace("/", os.sep))
    if not base.exists():
        return out, skipped

    def one(full: str) -> None:
        if os.path.splitext(full)[1].lower() not in LOG_EXT:
            return
        try:
            st = os.stat(full)
        except OSError:
            return
        if st.st_size > max_bytes:
            skipped.append({"path": norm(full), "bytes": st.st_size})
            return
        out[norm(full)] = {"bytes": st.st_size, "mtime": int(st.st_mtime),
                           "sha256": sha_file(full)}

    if base.is_file():
        one(str(base))
        return out, skipped
    for current, dirs, names in os.walk(base, topdown=True, followlinks=False):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in names:
            one(os.path.join(current, name))
    return out, skipped


def diff_object(recorded: dict[str, dict], current: dict[str, dict]) -> dict:
    """Классы расхождения: мера обязана различать причину, а не сводить всё к «изменено»."""
    res: dict[str, list[dict]] = {"unchanged": [], "grown": [], "changed_other": [],
                                  "gone": [], "new": []}
    for key, rec in recorded.items():
        cur = current.get(key)
        if cur is None:
            res["gone"].append({"path": key, "bytes": rec["bytes"]})
            continue
        if cur["sha256"] == rec["sha256"]:
            res["unchanged"].append({"path": key, "bytes": cur["bytes"], "sha256": cur["sha256"]})
            continue
        grew = (cur["bytes"] >= rec["bytes"]
                and cur["mtime"] > parse_iso(rec.get("mtime_iso", "")))
        res["grown" if grew else "changed_other"].append(
            {"path": key, "recordedBytes": rec["bytes"], "diskBytes": cur["bytes"],
             "recordedSha": rec["sha256"], "diskSha": cur["sha256"]})
    for key, cur in current.items():
        if key not in recorded:
            res["new"].append({"path": key, "bytes": cur["bytes"], "mtime": cur["mtime"],
                               "sha256": cur["sha256"]})
    return res


def build(canon_rows: list[dict], snapshot_ts: float, read_root: str | None = None,
          max_bytes: int = int(DEFAULT_MAX_MIB * 1024 * 1024)) -> tuple[dict, dict]:
    tally = {"objects_total": len(canon_rows), "reshot": 0, "skipped_drive": 0, "root_gone": 0,
             "recorded_files": 0, "disk_files": 0, "skipped_large": 0,
             "unchanged": 0, "grown": 0, "changed_other": 0, "gone": 0, "new": 0,
             "new_bytes": 0, "new_older_than_snapshot": 0, "min_new_mtime": None,
             "obj_sha_reproduced": 0, "obj_sha_differ": 0, "attrib_conflicts": 0,
             "excluded_drive_rows": 0}
    rows_out: list[dict] = []
    doc_skipped: list[dict] = []
    doc_changed: list[dict] = []
    claimed: dict[str, str] = {}
    for row in canon_rows:
        drive = str(row.get("drive") or drive_of(row.get("path", "")))
        if drive in BLOCKED_DRIVES:
            tally["excluded_drive_rows"] += 1
        if drive not in ALLOWED_DRIVES:
            tally["skipped_drive"] += 1
            continue
        recorded: dict[str, dict] = {}
        for f in (row.get("summary") or {}).get("files", []) or []:
            key = norm(abs_of(drive, f.get("path", "")))
            recorded[key] = {"bytes": int(f.get("bytes", 0)), "sha256": str(f.get("sha256", "")),
                             "mtime_iso": str(f.get("mtime", ""))}
        tally["recorded_files"] += len(recorded)
        root = str(row.get("path", ""))
        walk_root = (os.path.join(read_root, str(row.get("objectId", "obj"))) if read_root
                     else (root if drive_of(root) else abs_of(drive, root)))
        current, skipped = collect_current(walk_root, max_bytes)
        tally["skipped_large"] += len(skipped)
        for item in skipped:
            doc_skipped.append({"objectId": row.get("objectId"), **item} )
        if not current and not pathlib.Path(walk_root.replace("/", os.sep)).exists():
            tally["root_gone"] += 1
        for path in current:
            if claimed.get(path, row["objectId"]) != row["objectId"]:
                tally["attrib_conflicts"] += 1
            claimed[path] = row["objectId"]
        tally["disk_files"] += len(current)
        delta = diff_object(recorded, current)
        for cls, items in delta.items():
            tally[cls] += len(items)
        for item in delta["changed_other"]:
            doc_changed.append({"objectId": row.get("objectId"), **item})
        for item in delta["new"]:
            tally["new_bytes"] += int(item["bytes"])
            if item["mtime"] and item["mtime"] <= snapshot_ts:
                tally["new_older_than_snapshot"] += 1
            if item["mtime"]:
                prev = tally["min_new_mtime"]
                tally["min_new_mtime"] = item["mtime"] if prev is None else min(prev, item["mtime"])
        # Цепочка считается только по дисковым digest, без подстановки записанного значения:
        # подмена маскирует пропажу файла и даёт ложное полное совпадение.
        chain = [current[k]["sha256"] for k in recorded if k in current]
        rec_sha = str((row.get("summary") or {}).get("sha256", ""))
        reproduced = (len(chain) == len(recorded) and bool(chain)
                      and object_sha(chain) == rec_sha)
        tally["obj_sha_reproduced" if reproduced else "obj_sha_differ"] += 1
        tally["reshot"] += 1
        rows_out.append({"objectId": row.get("objectId"), "drive": drive, "root": walk_root,
                         "recordedFiles": len(recorded), "diskFiles": len(current),
                         "objectShaFromDisk": object_sha(chain) if chain else "",
                         "recordedObjectSha": rec_sha, "objectShaReproduced": reproduced,
                         "classes": {k: len(v) for k, v in delta.items()},
                         "files": sorted(delta["unchanged"] + delta["grown"] + delta["changed_other"],
                                         key=lambda y: y["path"]),
                         "gone": delta["gone"], "new": sorted(delta["new"], key=lambda y: y["path"])})
    doc = {"schemaVersion": 1,
           "generatedAt": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
           "basis": str(CANON),
           "scope": ("пересъёмка текущего диска по объектам снимка 30.11; читались только тома "
                     + ",".join(sorted(ALLOWED_DRIVES)) + "; Z:/P:/L: не открывались"),
           "maxFileBytes": max_bytes, "logExtensions": sorted(LOG_EXT),
           "skippedLarge": doc_skipped, "changedOther": doc_changed,
           "counts": tally, "rows": rows_out}
    return doc, tally


def render_md(doc: dict) -> str:
    c = doc["counts"]
    early = ("Ранняя mtime среди новых файлов: "
             + dt.datetime.fromtimestamp(c["min_new_mtime"], dt.timezone.utc)
             .isoformat(timespec="seconds")) if c["min_new_mtime"] else "Новых файлов нет."
    lines = [
        "# Пересъёмка снимка логов Qoder (носитель текущего диска)", "",
        f"База: `{os.path.basename(doc['basis'])}` — снимок 30.11, {c['objects_total']} объектов.",
        f"Область: {doc['scope']}", f"Снято: {doc['generatedAt']}", "",
        "| метрика | значение |", "|---|---|",
        f"| переснято объектов | {c['reshot']} |",
        f"| пропущено по тому | {c['skipped_drive']} |",
        f"| корень объекта недоступен | {c['root_gone']} |",
        f"| файлов в базе снимка | {c['recorded_files']} |",
        f"| файлов на диске сейчас | {c['disk_files']} |",
        f"| побайтово равны | {c['unchanged']} |",
        f"| доращившие | {c['grown']} |",
        f"| изменены иначе | {c['changed_other']} |",
        f"| пропали | {c['gone']} |",
        f"| новые | {c['new']} ({c['new_bytes']} Б) |",
        f"| новые старше снимка | {c['new_older_than_snapshot']} |",
        f"| объектный SHA воспроизведён с диска | {c['obj_sha_reproduced']} |",
        f"| объектный SHA не воспроизведён | {c['obj_sha_differ']} |",
        f"| пропущено файлов больше лимита {doc['maxFileBytes']} Б | {c['skipped_large']} |",
        f"| конфликты атрибуции | {c['attrib_conflicts']} |",
        f"| строки базы на исключённых томах | {c['excluded_drive_rows']} |", "",
        early, "",
        "Файлы вне расширений журнала не учитываются: " + ", ".join(doc["logExtensions"]), "",
        "## Пропущено файлов больше лимита", ""]
    lines += ([f"- `{x['path']}` ({x['bytes']} Б, объект `{x['objectId']}`)"
               for x in doc["skippedLarge"]] or ["- нет"])
    lines += ["", "## Изменены не ростом (подмена или уменьшение)", ""]
    lines += ([f"- `{x['path']}`: записано {x['recordedBytes']} Б, на диске {x['diskBytes']} Б, "
               f"объект `{x['objectId']}`" for x in doc["changedOther"]] or ["- нет"])
    return "\n".join(lines) + "\n"


def selftest() -> int:
    rc = 0
    with tempfile.TemporaryDirectory() as td:
        obj = pathlib.Path(td) / "objA"
        obj.mkdir()
        (obj / "same.log").write_bytes(b"aaaa")
        (obj / "grow.log").write_bytes(b"bbbbbb")
        (obj / "extra.log").write_bytes(b"ee")
        recorded = {}
        for rel, digest in [("same.log", hashlib.sha256(b"aaaa").hexdigest()),
                            ("grow.log", hashlib.sha256(b"bbbb").hexdigest()),
                            ("deleted.log", hashlib.sha256(b"gone").hexdigest())]:
            recorded[norm(abs_of("C:", str(obj / rel)))] = {
                "bytes": 4, "sha256": digest, "mtime_iso": "2000-01-01T00:00:00+00:00"}
        current, skipped = collect_current(str(obj), 1 << 20)
        if skipped:
            print(f"SELFTEST FAIL ложный пропуск больших файлов: {skipped}")
            rc = 1
        got = {k: len(v) for k, v in diff_object(recorded, current).items()}
        want = {"unchanged": 1, "grown": 1, "changed_other": 0, "gone": 1, "new": 1}
        if got != want:
            print(f"SELFTEST FAIL классы {got} != {want}")
            rc = 1
        order = list(recorded)
        good = [current[k]["sha256"] for k in order if k in current]
        if object_sha(good) == object_sha(good + [hashlib.sha256(b"gone").hexdigest()]):
            print("SELFTEST FAIL порядок и полнота цепочки не значим")
            rc = 1
        corrupt = {k: dict(v) for k, v in current.items()}
        key_same = norm(abs_of("C:", str(obj / "same.log")))
        corrupt[key_same]["sha256"] = hashlib.sha256(b"tampered").hexdigest()
        corrupt[key_same]["bytes"] = 1
        d2 = diff_object(recorded, corrupt)
        if len(d2["changed_other"]) != 1:
            print("SELFTEST FAIL подмена содержимого не поймана")
            rc = 1
        doc, tally = build([{"objectId": "objA", "drive": "C:", "path": str(obj),
                             "summary": {"sha256": "deadbeef",
                                         "files": [{"path": str(obj / "same.log"), "bytes": 4,
                                                    "sha256": hashlib.sha256(b"xxxx").hexdigest(),
                                                    "mtime": "2000-01-01T00:00:00+00:00"}]}}],
                           snapshot_ts=0.0)
        if tally["obj_sha_reproduced"] != 0 or tally["grown"] != 1:
            print(f"SELFTEST FAIL ложное воспроизведение объектного SHA: {tally['obj_sha_reproduced']}")
            rc = 1
    print("SELFTEST OK" if rc == 0 else "SELFTEST FAILED")
    return rc


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--canon", type=pathlib.Path, default=CANON)
    ap.add_argument("--out-dir", type=pathlib.Path, default=DEFAULT_OUT_DIR)
    ap.add_argument("--max-mib", type=float, default=DEFAULT_MAX_MIB)
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()
    if args.selftest:
        return selftest()
    payload = json.loads(args.canon.read_text(encoding="utf-8"))
    doc, tally = build(payload["rows"], parse_iso(payload.get("generatedAt", "")),
                       max_bytes=int(args.max_mib * 1024 * 1024))
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "reshoot-2026-12-02.files.json").write_text(
        json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (args.out_dir / "reshoot-2026-12-02.md").write_text(render_md(doc), encoding="utf-8")
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print(json.dumps(tally, ensure_ascii=False))
    if tally["reshot"] == 0:
        print("rc=4: ни один объект не переснят — нулевое покрытие")
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
