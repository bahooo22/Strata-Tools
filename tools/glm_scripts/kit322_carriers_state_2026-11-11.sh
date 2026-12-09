#!/usr/bin/env bash
# Инвентарь носителей мер перед пересборкой: что где лежит, из какого дерева и когда.
# Только чтение.
set -u
export PYTHONIOENCODING=utf-8 PYTHONUTF8=1
R='C:/Projects/Strata-3060Ti'
python -X utf8 - "$R" <<'PY'
import json, pathlib, sys, datetime
R = pathlib.Path(sys.argv[1])
for d in sorted((R / "dist").glob("gpu-infer-kit*")):
    if not d.is_dir():
        continue
    print("=== %s" % d.name)
    for p in sorted(d.glob("*.json")):
        ts = datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S")
        try:
            d_ = json.loads(p.read_text(encoding="utf-8-sig"))
        except Exception as e:
            print("  %-28s %s  ЧИТАТЬ НЕ УДАЛОСЬ: %s" % (p.name, ts, e)); continue
        eng = sorted((d_.get("engines") or {}).keys())
        started = d_.get("started") or d_.get("generated") or ""
        res = d_.get("result", "")
        nb = len(d_.get("binaries", []) or [])
        srcs = {}
        for b in (d_.get("binaries") or []):
            pp = str(b.get("path", ""))
            key = pp.split("/build-")[1].split("/")[0] if "/build-" in pp else "?"
            srcs[key] = srcs.get(key, 0) + 1
        print("  %-28s %s  engines=%s result=%r elf-записей=%s" % (p.name, ts, ",".join(eng) or "-", res, nb))
        if started:
            print("      started=%s  источники путей=%s" % (started, srcs))
        if "git" in d_:
            print("      git=%s" % d_["git"])
        for k in ("llama_src", "strata_src", "ggml_dir", "build_dirs", "sources"):
            if k in d_:
                print("      %s=%s" % (k, d_[k]))
    for p in sorted(d.glob("*.log")):
        print("  лог %-25s %s" % (p.name, datetime.datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M")))
print("=== сборки на диске ===")
for p in [R / "llama-kit" / "build-kit", R / "engine-kit-kitall" / "build-kit",
          R / "engine-kit-kitall" / "build-kit-cold"]:
    if p.is_dir():
        exes = list(p.glob("*.exe"))[:4] + list(p.glob("**/llama-server.exe"))[:2]
        print("  %s" % p)
        for e in exes:
            print("     %-22s %12d  %s" % (e.name, e.stat().st_size,
                  datetime.datetime.fromtimestamp(e.stat().st_mtime).strftime("%Y-%m-%d %H:%M")))
    else:
        print("  %s — каталога нет" % p)
print("=== вершины носителей ===")
import subprocess
for name, wd in [("llama kit-all", R / "llama-kit"), ("engine kit-all", R / "engine-kit-kitall"),
                 ("engine main", R / "engine"), ("llama-3cf", R / "llama-3cf")]:
    try:
        h = subprocess.run(["git", "-C", str(wd), "log", "-1", "--format=%h %s"],
                           capture_output=True, text=True, timeout=30).stdout.strip()
        dirty = subprocess.run(["git", "-C", str(wd), "status", "--porcelain"],
                               capture_output=True, text=True, timeout=30).stdout.count("\n")
        print("  %-16s %s  грязных путей=%d" % (name, h, dirty))
    except Exception as e:
        print("  %-16s НЕ ПРОЧИТАНО: %s" % (name, e))
PY
