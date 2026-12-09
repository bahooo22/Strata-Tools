"""Песочница `--root` для dry-run конвейера inbox по файлам из списка удаления.

Собирает hardlink-копии (тот же inode, ноль лишнего места) принимаемых inbox файлов
в <root>/inbox/<objectId>/<путь внутри объекта>, сохраняя исходные имена и структуру.
Оригиналы не изменяются и не удаляются. `--mode clean` снимает только ссылки внутри root.

Запуск:
  python prepare_log2md_sandbox_2026-12-03.py --basis <summaries.json> --manifest <delete-manifest.json> \
      --root <песочница> --mode build --ext .jsonl
"""

import argparse
import json
import os
import shutil
import sys

SERVICE_NAMES = {"readme.md", "rules.json", "state.json", "adopted.json", "cleanup.json", "deleted.json"}


def accepted_files(basis_path, manifest_path, exts):
    basis = json.load(open(basis_path, encoding="utf-8"))
    by = {r["objectId"]: r for r in basis["rows"]}
    man = json.load(open(manifest_path, encoding="utf-8"))
    ids = (man.get("buckets") or {}).get("DELETE_CANDIDATE", {}).get("ids") or []
    out = []
    for oid in ids:
        row = by.get(oid)
        if row is None:
            continue
        root = row["path"]
        for e in (row.get("summary") or {}).get("files", []):
            rel = e["path"]
            # запись базы — путь без тома относительно корня диска; восстанавливаем абсолютный путь
            abs_path = (row.get("drive") or "C:") + os.sep + rel.replace("/", os.sep).lstrip(os.sep)
            if os.path.splitext(abs_path)[1].lower() not in exts:
                continue
            if os.path.basename(abs_path).lower() in SERVICE_NAMES:
                continue
            tail = rel
            for marker in ("/.qoder/", "/AppData/Roaming/"):
                i = tail.find(marker)
                if i >= 0:
                    tail = tail[i + 1:]
                    break
            out.append({"objectId": oid, "abs": abs_path, "rel": tail.replace("/", os.sep)})
    return out


def build(root, files):
    inbox = os.path.join(root, "inbox")
    stats = {"hardlink": 0, "copy": 0, "skip_exists": 0, "missing_source": 0,
             "errors": {}, "bytes": 0}
    for f in files:
        src = f["abs"]
        dst = os.path.join(inbox, f["objectId"], f["rel"])
        if not os.path.isfile(src):
            stats["missing_source"] += 1
            continue
        if os.path.exists(dst):
            stats["skip_exists"] += 1
            continue
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        try:
            os.link(src, dst)
            stats["hardlink"] += 1
        except OSError as exc:
            if exc.winerror in (17, 183) or exc.errno in (17,):
                stats["skip_exists"] += 1
                continue
            try:
                shutil.copyfile(src, dst)
                stats["copy"] += 1
            except OSError as exc2:
                key = exc2.__class__.__name__
                stats["errors"][key] = stats["errors"].get(key, 0) + 1
                continue
        stats["bytes"] += os.path.getsize(src)
    return stats


def clean(root):
    inbox = os.path.abspath(os.path.join(root, "inbox"))
    removed = 0
    for dp, dn, fn in os.walk(inbox):
        if os.path.commonpath([inbox, os.path.abspath(dp)]) != inbox:
            continue
        for name in fn:
            p = os.path.join(dp, name)
            try:
                os.remove(p)
                removed += 1
            except OSError:
                pass
    return removed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--basis", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--mode", choices=["build", "clean", "report"], default="report")
    ap.add_argument("--ext", action="append", default=[])
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    exts = tuple(e.lower() if e.startswith(".") else "." + e.lower() for e in a.ext) or (".jsonl",)
    files = accepted_files(a.basis, a.manifest, exts)
    if a.mode == "clean":
        print("снято ссылок:", clean(a.root))
        return 0
    stats = {"расширения": list(exts), "файлов найдено": len(files),
             "байт найдено": sum(os.path.getsize(f["abs"]) for f in files if os.path.isfile(f["abs"]))}
    if a.mode == "build":
        stats.update(build(a.root, files))
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    if a.out:
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        with open(a.out, "w", encoding="utf-8", newline="\n") as fh:
            json.dump({"stats": stats, "files": files}, fh, ensure_ascii=False, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
