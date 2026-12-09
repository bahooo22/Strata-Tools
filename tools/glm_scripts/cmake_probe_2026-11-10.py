r"""Зонд: каким cmake конфигурирован build-master и где этот cmake лежит сейчас.

    python -X utf8 cmake_probe_2026-11-10.py
    python -X utf8 cmake_probe_2026-11-10.py --dir C:\\Projects\\Strata-3060Ti\\llama-master\\build-master

Зачем: bat-шаг сборки llama умер на rc=9009 («команда не найдена») — `cmake` отсутствует в
PATH, который даёт vcvars64.bat. Чтобы починить батник одним точным путём, а не гаданием,
читаю CMAKE_COMMAND и CMAKE_MAKE_PROGRAM из CMakeCache.txt конкретной сборки и проверяю, что
этот исполняемый файл сейчас на месте.
"""
from __future__ import annotations

import argparse
import pathlib
import shutil
import subprocess

KEYS = ["CMAKE_COMMAND", "CMAKE_MAKE_PROGRAM", "CMAKE_GENERATOR", "CMAKE_HOME_DIRECTORY",
        "CMAKE_C_COMPILER", "CMAKE_CXX_COMPILER"]
CANDIDATES = [
    pathlib.Path(r"C:\Program Files\CMake\bin\cmake.exe"),
    pathlib.Path(r"C:\Program Files (x86)\CMake\bin\cmake.exe"),
    pathlib.Path(r"F:\Program Files\CMake\bin\cmake.exe"),
    pathlib.Path(r"C:\Program Files\Microsoft Visual Studio\18\Professional\Common7\IDE\CommonExtensions"
                 r"\Microsoft\CMake\CMake\bin\cmake.exe"),
    pathlib.Path(r"F:\Program Files\Microsoft Visual Studio\18\Professional\Common7\IDE\CommonExtensions"
                 r"\Microsoft\CMake\CMake\bin\cmake.exe"),
    pathlib.Path(r"C:\Program Files\Microsoft Visual Studio\2022\Professional\Common7\IDE\CommonExtensions"
                 r"\Microsoft\CMake\CMake\bin\cmake.exe"),
]


def cache_lines(p: pathlib.Path) -> dict[str, str]:
    if not p.exists():
        return {}
    out = {}
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        if "=" in line and not line.startswith(("#", "//")):
            k, v = line.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=r"C:\Projects\Strata-3060Ti\llama-master\build-master")
    a = ap.parse_args()
    d = pathlib.Path(a.dir)
    cache = cache_lines(d / "CMakeCache.txt")
    print(f"=== {d} ===")
    if not cache:
        print("  CMakeCache.txt не найден — сборку конфигурировали в другом месте")
    for k in KEYS:
        v = cache.get(k)
        if v is None:
            print(f"  {k}: (нет)")
            continue
        if k.endswith(("COMMAND", "PROGRAM", "COMPILER")):
            ex = pathlib.Path(v.replace("\\", "/"))
            print(f"  {k}: {v}  {'ЕСТЬ' if ex.exists() else 'НЕТ ТАКОГО ФАЙЛА'}")
        else:
            print(f"  {k}: {v}")
    which = shutil.which("cmake")
    print(f"\ncmake в PATH текущего процесса: {which or 'нет'}")
    if which:
        print("  " + subprocess.run([which, "--version"], capture_output=True, text=True).stdout.splitlines()[0])
    print("\n=== кандидаты на диске ===")
    for c in CANDIDATES:
        if c.exists():
            ver = subprocess.run([str(c), "--version"], capture_output=True, text=True).stdout.splitlines()[0]
            print(f"  ЕСТЬ  {c}\n        {ver}")
    found = [c for c in CANDIDATES if c.exists()]
    if not found:
        print("  ни одного кандидата не найдено — искать шире (vswhere)")
    return 0


if __name__ == "__main__":
    main()
