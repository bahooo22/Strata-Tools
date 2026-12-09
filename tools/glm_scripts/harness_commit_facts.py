#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Факты для тела harness-коммита: numstat 11 файлов и ключевые параметры профилей.

Только чтение: git diff/status, JSON-конфиги, bat-строки. Ничего не добавляет в индекс.
"""
import json
import os
import subprocess
import sys

HARNESS = r"C:\Projects\Strata-3060Ti\harness"
FILES = [
    "README.md",
    "README_en.md",
    "config/strata-kat-iq4xs-96k-super-fa.json",
    "config/strata-kat-iq4xs-96k-super-gdn.json",
    "config/strata-kat-iq4xs-96k-super-main-fa.json",
    "config/strata-kat-iq4xs-128k-super-fa.json",
    "config/strata-kat-iq4xs-96k-fa-base.json",
    "config/strata-kat-iq4xs-160k.json",
    "config/strata-kat-iq4xs-256k.json",
    "scripts/run_strata_super_160k.bat",
    "scripts/run_strata_super_256k.bat",
]


def git(args):
    p = subprocess.run(["git"] + args, cwd=HARNESS, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, p.stdout, p.stderr


def numstat(path):
    rc, out, err = git(["diff", "--no-index", "--numstat", "--", "/dev/null", path])
    if rc not in (0, 1):
        raise RuntimeError("numstat %s: %s" % (path, err))
    line = out.strip().splitlines()[0] if out.strip() else ""
    added, deleted = line.split("\t")[0], line.split("\t")[1]
    return int(added), int(deleted), out.strip().split("\t")[-1]


def tracked_numstat(path):
    rc, out, err = git(["diff", "--numstat", "--", path])
    if rc != 0 or not out.strip():
        return None
    parts = out.strip().splitlines()[0].split("\t")
    return int(parts[0]), int(parts[1])


def cfg_summary(path):
    full = os.path.join(HARNESS, path)
    with open(full, encoding="utf-8") as f:
        c = json.load(f)
    args = c.get("args") or []
    known = {}
    for key in ("--max-context", "--chunk", "--prefill", "--att-mb",
                "--vram-reserve-mib", "--mtp", "--draft-vocab", "--kv-type",
                "--batch", "--no-graph"):
        if key in args:
            known[key] = args[args.index(key) + 1] if key != "--no-graph" else True
    return {
        "model_name": c.get("model_name"),
        "port": c.get("port"),
        "exe": c.get("exe"),
        "args": known,
        "min_free_vram_mib": c.get("min_free_vram_mib"),
        "log": c.get("log"),
    }


def bat_summary(path):
    full = os.path.join(HARNESS, path)
    lines = [l.rstrip() for l in open(full, encoding="utf-8", errors="replace")]
    env = [l for l in lines if l.lower().startswith("set ")]
    calls = [l for l in lines if "call " in l.lower()]
    rem = [l for l in lines if l.lower().startswith("rem ")]
    return {"env": env, "call": calls, "rem": rem}


def main():
    rows, total_a, total_d = [], 0, 0
    for path in FILES:
        full = os.path.join(HARNESS, path)
        st = git(["status", "--porcelain", "--", path])[1].strip()
        tracked = not st.startswith("??")
        if tracked:
            a, d = tracked_numstat(path)
        else:
            a, d, _ = numstat(path)
        total_a += a
        total_d += d
        row = {"file": path, "added": a, "deleted": d, "tracked": tracked,
               "status": st, "bytes": os.path.getsize(full)}
        if path.endswith(".json"):
            row["cfg"] = cfg_summary(path)
        elif path.endswith(".bat"):
            row["bat"] = bat_summary(path)
        rows.append(row)
    result = {"files": rows, "total_added": total_a, "total_deleted": total_d}
    print(json.dumps(result, ensure_ascii=False, indent=1))
    out = sys.argv[1] if len(sys.argv) > 1 else ""
    if out:
        os.makedirs(os.path.dirname(out), exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            json.dump(result, f, ensure_ascii=False, indent=1)
        print("saved: %s" % out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
