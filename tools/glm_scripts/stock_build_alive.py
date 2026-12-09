"""Живость двух стоковых сборок: сколько компиляторных процессов и когда появился самый свежий .obj.

Зачем: «сборка идёт» и «сборка зависла» по одному лишь числу .obj не различаются — счётчик мог встать
из-за исчерпания очереди, а не из-за конца работы. Мерка берёт и процессный счётчик, и mtime, поэтому
ложный «всё кончено» виден сразу: процессы есть, а файлы молчат.

    python -X utf8 stock_build_alive.py
"""
import os
import subprocess
import time

ROOT = r"C:\Projects\Strata-3060Ti"
BUILDS = {
    "strata": os.path.join(ROOT, "engine-stock", "build-stock"),
    "llama": os.path.join(ROOT, "llama-3cf", "build-stock"),
}
EXE = {
    "strata": os.path.join(ROOT, "engine-stock", "build-stock", "strata-q36.exe"),
    "llama": os.path.join(ROOT, "llama-3cf", "build-stock", "bin", "llama-server.exe"),
}
PROCS = ("ninja.exe", "cl.exe", "cicc.exe", "ptxas.exe", "cudafe++.exe", "cmake.exe", "link.exe", "nvcc.exe")


def obj_stats(build):
    n, newest = 0, 0.0
    for dirpath, _, files in os.walk(build):
        for f in files:
            if f.endswith(".obj"):
                n += 1
                newest = max(newest, os.path.getmtime(os.path.join(dirpath, f)))
    return n, newest


def proc_counts():
    out = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True,
                         encoding="utf-8", errors="replace").stdout
    counts = {}
    for line in out.splitlines():
        parts = line.split('","')
        if not parts:
            continue
        name = parts[0].strip('"').lower()
        if name in PROCS:
            counts[name] = counts.get(name, 0) + 1
    return counts


def main():
    alive = proc_counts()
    print("процессы:", alive if alive else "нет компиляторных")
    for tag, build in BUILDS.items():
        n, newest = obj_stats(build)
        age = (time.time() - newest) / 60.0 if newest else -1
        exe = EXE[tag]
        line = "%-7s obj=%d  самый свежий %.0f мин назад" % (tag, n, age)
        if os.path.exists(exe):
            line += "  exe %d Б (%.0f мин назад)" % (
                os.path.getsize(exe), (time.time() - os.path.getmtime(exe)) / 60.0)
        else:
            line += "  exe НЕТ"
        print(line)
    print("now:", time.strftime("%H:%M:%S"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
