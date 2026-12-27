#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""merge_kit — оркестратор мерж-волн поверх готовых инструментов (без дублей merge-gate).

usage:
  python kit.py diffs  --wt WT --base REV --head REV [--out DIR] [--stems a,b]
  python kit.py map    --wt WT --mono SUBSTR --line N
  python kit.py port   --wt WT --base REV [--diffs DIR] [--report F] [--apply] [--monolith S]
  python kit.py drift  --wt WT
  python kit.py build  --build-dir DIR [--target strata] [--slice 480] [--max-slices 12]
  python kit.py parity --wt WT --exe PATH --tag TAG --base-tag BASE [--lens 4096,32768]
"""
import argparse
import importlib.util
import json
import subprocess
import sys
import time
from pathlib import Path

GLM = Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm")
SKILL = Path(r"C:/Users/eXample/.qoder/skills/strata-split-manifest/scripts")
MERGE1218 = GLM / "2026-12-18_session/merge-1218"
PARITY = GLM / "scripts/nem_logits_parity_1218.py"

PY = sys.executable


def die(msg):
    print("KIT FAIL:", msg)
    sys.exit(1)


def manifest_path(wt):
    return Path(wt) / "engine/src/kernels/cuda/MIGRATION-MANIFEST.json"


def load_manifest(wt):
    return json.loads(manifest_path(wt).read_text(encoding="utf-8"))


def git(wt, *args, binary=False):
    r = subprocess.run(["git", "-C", str(wt), *args], capture_output=True)
    if r.returncode != 0:
        die("git %s: %s" % (" ".join(args), r.stderr.decode("utf-8", "replace")[:200]))
    return r.stdout if binary else r.stdout.decode("utf-8", "replace")


def default_out():
    return GLM / time.strftime("%Y-%m-%d_session") / "merge-kit" / "upstream-diffs"


def cmd_diffs(a):
    m = load_manifest(a.wt)
    out = Path(a.out) if a.out else default_out()
    out.mkdir(parents=True, exist_ok=True)
    stems = a.stems.split(",") if a.stems else None
    n = 0
    for f in m["features"]:
        for mo in f["monoliths"]:
            up = mo["upstream_path"]
            stem = Path(up).stem
            if stems and stem not in stems:
                continue
            d = git(a.wt, "diff", a.base, a.head, "--", up, binary=True)
            (out / (stem + ".diff")).write_bytes(d)
            hunks = sum(1 for l in d.decode("utf-8", "replace").splitlines() if l.startswith("@@"))
            print("%-28s %7d B %3d hunks" % (stem, len(d), hunks))
            n += 1
    print("DIFFS OK", n, "->", out)


def cmd_map(a):
    r = subprocess.run([PY, "-X", "utf8", str(SKILL / "map_line.py"),
                        str(manifest_path(a.wt)), a.mono, str(a.line)],
                       capture_output=True, text=True, encoding="utf-8")
    print(r.stdout, r.stderr)
    sys.exit(r.returncode)


def cmd_port(a):
    spec = importlib.util.spec_from_file_location("port_hunks", MERGE1218 / "port_hunks.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.WT = Path(a.wt)
    mod.MANIFEST = manifest_path(a.wt)
    mod.DIFF_DIR = Path(a.diffs) if a.diffs else default_out()
    mod.BASE_REV = a.base
    m = load_manifest(a.wt)
    mod.STEMS = sorted({Path(mo["upstream_path"]).stem
                        for f in m["features"] for mo in f["monoliths"]})
    argv = ["port_hunks"]
    if a.apply:
        argv.append("--apply")
    if a.monolith:
        argv += ["--monolith", a.monolith]
    if a.report:
        argv += ["--report", a.report]
    sys.argv = argv
    mod.main()


def cmd_drift(a):
    r = subprocess.run([PY, "-X", "utf8", str(SKILL / "verify_drift.py"),
                        str(Path(a.wt)), str(manifest_path(a.wt))],
                       capture_output=True, text=True, encoding="utf-8")
    print("\n".join(r.stdout.splitlines()[-6:]), r.stderr[:400])
    sys.exit(r.returncode)


def cmd_build(a):
    # ninja возобновляем: срез после kill продолжает с готовых .obj;
    # незавершённый TU начинает заново, поэтому срезаем по edges, не по target.
    bat = Path(a.build_dir) / "_kit_build.cmd"
    bat.write_text("\r\n".join([
        "@echo off",
        r'call "F:\Program Files\Microsoft Visual Studio\18\Professional\Common7\Tools\VsDevCmd.bat" -arch=x64 -no_logo >nul',
        r'set PATH=C:\Program Files (x86)\Windows Kits\10\bin\10.0.28000.0\x64;C:\Users\eXample\AppData\Local\Programs\Python\Python312\Scripts;%PATH%',
        "cmake --build %s --target %s" % (str(a.build_dir).replace("\\", "/"), a.target),
        "echo KIT_BUILD_DONE rc=%ERRORLEVEL%",
    ]) + "\r\n", encoding="ascii", newline="")
    log = Path(a.build_dir) / ("build_%s.log" % a.target)
    for i in range(a.max_slices):
        with open(log, "ab") as fh:
            try:
                p = subprocess.run(["cmd", "/c", str(bat)], stdout=fh, stderr=subprocess.STDOUT,
                                   timeout=a.slice)
                rc = p.returncode
            except subprocess.TimeoutExpired:
                rc = 124
        txt = log.read_bytes().decode("mbcs", "replace")
        if "KIT_BUILD_DONE rc=0" in txt:
            print("BUILD OK slices=%d log=%s" % (i + 1, log))
            return
        if rc != 124:
            die("build rc=%d (не timeout) — смотреть %s" % (rc, log))
        print("slice %d: не завершено, продолжаем" % (i + 1), flush=True)
    die("build не завершился за %d срезов — крупные TU гони по одному объекту (ninja path/to.obj)" % a.max_slices)


def cmd_parity(a):
    lens = [int(x) for x in a.lens.split(",")]
    r1 = subprocess.run([PY, "-X", "utf8", str(PARITY), "run", a.exe, a.tag] + [str(x) for x in lens])
    if r1.returncode:
        die("parity run rc=%d" % r1.returncode)
    r2 = subprocess.run([PY, "-X", "utf8", str(PARITY), "cmp", a.base_tag, a.tag] + [str(x) for x in lens])
    sys.exit(r2.returncode)


def main():
    ap = argparse.ArgumentParser(prog="merge_kit")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("diffs")
    d.add_argument("--wt", required=True); d.add_argument("--base", required=True)
    d.add_argument("--head", required=True); d.add_argument("--out"); d.add_argument("--stems")
    mp = sub.add_parser("map")
    mp.add_argument("--wt", required=True); mp.add_argument("--mono", required=True)
    mp.add_argument("--line", type=int, required=True)
    pt = sub.add_parser("port")
    pt.add_argument("--wt", required=True); pt.add_argument("--base", required=True)
    pt.add_argument("--diffs"); pt.add_argument("--report")
    pt.add_argument("--apply", action="store_true"); pt.add_argument("--monolith")
    dr = sub.add_parser("drift"); dr.add_argument("--wt", required=True)
    bd = sub.add_parser("build")
    bd.add_argument("--build-dir", required=True); bd.add_argument("--target", default="strata")
    bd.add_argument("--slice", type=int, default=480); bd.add_argument("--max-slices", type=int, default=12)
    pr = sub.add_parser("parity")
    pr.add_argument("--wt", required=True); pr.add_argument("--exe", required=True)
    pr.add_argument("--tag", required=True); pr.add_argument("--base-tag", required=True)
    pr.add_argument("--lens", default="4096,32768")
    a = ap.parse_args()
    {"diffs": cmd_diffs, "map": cmd_map, "port": cmd_port, "drift": cmd_drift,
     "build": cmd_build, "parity": cmd_parity}[a.cmd](a)


if __name__ == "__main__":
    main()
