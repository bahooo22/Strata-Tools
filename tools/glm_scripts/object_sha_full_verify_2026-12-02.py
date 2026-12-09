# -*- coding: utf-8 -*-
"""Тотальная сверка пофайловых SHA-256 из канона с файлами на диске.

Носитель: docs/meta/qoder-logs-all-2026-11-30.files.json — у каждого объекта в
summary.files лежат путь, размер и sha256 файла, а summary.sha256 — отпечаток цепочки
(правило восстановлено object_sha_rule_probe_2026-12-02.py: sha256 от hex-дайджестов в
порядке списка, склеенных переводом строки).

Режимы:
    --plan     только оценка объёма по томам (диска не касается)
    --verify   пересчёт sha256 каждого файла и сверка с записанным значением
Фильтры: --drives C (по умолчанию), --max-gib на том, --objects для точечной проверки.
Исключённые тома (Z, P) по умолчанию не читаются.

Вызов:
    python -X utf8 object_sha_full_verify_2026-12-02.py --plan
    python -X utf8 object_sha_full_verify_2026-12-02.py --verify --drives C
Результат: glm/<сегодня>_session/qoder-logs-coverage/object-sha-full-verify.json
"""
import argparse
import hashlib
import json
import os
import sys
import time

sys.stdout.reconfigure(encoding="utf-8")

FILES_JSON = r"C:/Projects/Strata-3060Ti/docs/meta/qoder-logs-all-2026-11-30.files.json"
OUT_JSON = os.path.expandvars(
    r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-12-02_session/qoder-logs-coverage/object-sha-full-verify.json")
# Candidate roots where the recorded relative paths actually resolve.
ROOTS = ["C:/", "E:/"]


def load_rows():
    return json.load(open(FILES_JSON, encoding="utf-8"))["rows"]



def resolve(rel):
    for root in ROOTS:
        cand = root + rel.replace("/", os.sep)
        if os.path.isfile(cand):
            return cand
    return None


def plan(rows, drives):
    agg = {}
    for r in rows:
        if drives and r.get("drive", "").upper().rstrip(":\\") not in drives:
            continue
        dr = r.get("drive", "?").upper().rstrip(":\\")
        s = r.get("summary") or {}
        a = agg.setdefault(dr, {"objects": 0, "files": 0, "bytes": 0, "objects_present": 0})
        a["objects"] += 1
        a["objects_present"] += 1 if r.get("exists") else 0
        a["files"] += len(s.get("files") or [])
        a["bytes"] += sum(f.get("bytes") or 0 for f in (s.get("files") or []))
    return agg


def sha_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify(rows, drives, max_gib, only_objects):
    stats = {"objects": 0, "filesMatched": 0, "filesMismatched": 0, "filesMissing": 0,
             "bytesRead": 0, "seconds": 0.0, "skippedByCap": 0}
    mismatches = []
    missing = []
    per_object = {}
    for r in rows:
        dr = r.get("drive", "?").upper().rstrip(":\\")
        if drives and dr not in drives:
            continue
        oid = r.get("objectId")
        if only_objects and oid not in only_objects:
            continue
        s = r.get("summary") or {}
        files = s.get("files") or []
        total = sum(f.get("bytes") or 0 for f in files)
        if max_gib and total > max_gib * (1 << 30):
            stats["skippedByCap"] += 1
            continue
        stats["objects"] += 1
        digests = []
        disk_digests = []
        readable = True
        ok = True
        t0 = time.time()
        for f in files:
            rel = f.get("path", "")
            want = f.get("sha256", "")
            p = resolve(rel)
            if p is None:
                stats["filesMissing"] += 1
                missing.append({"object": oid, "path": rel})
                digests.append(want)
                ok = False
                readable = False
                continue
            try:
                got = sha_file(p)
            except OSError as exc:
                stats["filesMissing"] += 1
                missing.append({"object": oid, "path": rel, "error": str(exc)[:80]})
                digests.append(want)
                ok = False
                readable = False
                continue
            stats["bytesRead"] += os.path.getsize(p)
            disk_digests.append(got)
            if got == want:
                stats["filesMatched"] += 1
                digests.append(got)
            else:
                stats["filesMismatched"] += 1
                mismatches.append({"object": oid, "path": rel, "want": want, "got": got})
                digests.append(want)
                ok = False
        stats["seconds"] += time.time() - t0
        chain = hashlib.sha256("\n".join(digests).encode("utf-8")).hexdigest()
        chain_disk = (hashlib.sha256("\n".join(disk_digests).encode("utf-8")).hexdigest()
                      if readable and len(disk_digests) == len(files) else None)
        per_object[oid] = {"files": len(files), "chainMatchesRecord": chain == s.get("sha256"),
                           "chainFromDisk": chain_disk,
                           "chainFromDiskMatches": (chain_disk == s.get("sha256")) if chain_disk else None,
                           "allFilesMatch": ok}
    return stats, mismatches, missing, per_object


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--verify", action="store_true")
    ap.add_argument("--drives", default="C")
    ap.add_argument("--max-gib", type=float, default=0.0)
    ap.add_argument("--objects", default=None, help="через запятую, для точечной проверки")
    ap.add_argument("--out", default=OUT_JSON)
    a = ap.parse_args()
    drives = {x.strip().upper() for x in a.drives.split(",") if x.strip()}
    rows = load_rows()
    if a.plan:
        for w in (drives, set()):
            agg = plan(rows, w)
            tag = ",".join(sorted(w)) if w else "все тома"
            print(f"--- {tag} ---")
            for dr in sorted(agg):
                x = agg[dr]
                print(f"  {dr}: объектов {x['objects']} (живых {x['objects_present']}), "
                      f"файлов {x['files']}, байт {x['bytes']} = {x['bytes'] / (1 << 30):.2f} ГиБ")
        return 0
    only = set(x.strip() for x in a.objects.split(",")) if a.objects else None
    stats, mismatches, missing, per_object = verify(rows, drives, a.max_gib, only)
    mib = stats['bytesRead'] / (1 << 20)
    print("объектов пройдено:", stats['objects'], "файлов совпало:", stats['filesMatched'],
          "расхождений:", stats['filesMismatched'], "недоступно:", stats['filesMissing'])
    print("прочитано МиБ:", round(mib, 1), "секунд:", round(stats['seconds'], 1),
          "пропущено по потолку:", stats['skippedByCap'])
    obj_all_ok = sum(1 for v in per_object.values() if v["allFilesMatch"])
    chain_ok = sum(1 for v in per_object.values() if v["chainMatchesRecord"])
    disk_chain = [v for v in per_object.values() if v["chainFromDisk"] is not None]
    disk_ok = sum(1 for v in disk_chain if v["chainFromDiskMatches"])
    print("цепочка из записанных digest равна записанному SHA (тавтология для объектов с "
          "расхождением): %d/%d" % (chain_ok, len(per_object)))
    print("цепочка ПОСЧИТАНА С ДИСКА (все файлы читаются): %d/%d объектов, из них равна "
          "записанному SHA: %d" % (len(disk_chain), len(per_object), disk_ok))
    print(f"объектов со всеми совпавшими файлами: {obj_all_ok}/{len(per_object)}")
    if mismatches:
        print("первые расхождения:")
        for m in mismatches[:5]:
            print("  ", m["object"], m["path"][:90])
    if missing:
        print("первые недоступные:")
        for m in missing[:5]:
            print("  ", m["object"], m["path"][:90])
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    json.dump({"stats": stats, "mismatches": mismatches, "missing": missing,
               "perObject": per_object}, open(a.out, "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print("записано:", a.out)
    return 0 if not mismatches else 3


if __name__ == "__main__":
    raise SystemExit(main())
