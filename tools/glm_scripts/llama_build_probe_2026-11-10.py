r"""Где на самом деле дерево сборки llama и чем его конфигурировали.

    python -X utf8 llama_build_probe_2026-11-10.py
    python -X utf8 llama_build_probe_2026-11-10.py --root C:\\Projects\\Strata-3060Ti --depth 4

Зачем: bat сборки указывал на `llama-master\\build-master`, а CMakeCache.txt там нет — шаг
умер на rc=9009 ещё до компиляции. Память 10.11 уже давала ловушку: перенесённый build-кэш
указывает CMAKE_HOME_DIRECTORY в чужое дерево. Мерка обходит дерево (с ограничением глубины),
находит ВСЕ CMakeCache.txt и печатает по каждому: генератор, CMAKE_COMMAND (есть ли файл),
CMAKE_HOME_DIRECTORY (совпадает ли с деревом), и лежат ли рядом готовые exe. Плюс отдельный блок:
cmake и ninja, найденные через vswhere и по стандартным каталогам, — тем же надо собирать.
"""
from __future__ import annotations

import argparse
import os
import pathlib
import subprocess

SKIP = {".git", ".venv", "__pycache__", "node_modules", "vendor", "build-cuda", ".cache"}


def cache_vars(p: pathlib.Path) -> dict[str, str]:
    out = {}
    try:
        text = p.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        return {"READ_ERROR": str(exc)}
    for line in text.splitlines():
        if line.startswith(("#", "//")) or "=" not in line:
            continue
        k, v = line.split("=", 1)
        if k in ("CMAKE_COMMAND", "CMAKE_GENERATOR", "CMAKE_HOME_DIRECTORY", "CMAKE_MAKE_PROGRAM",
                 "CMAKE_CXX_COMPILER", "CMAKE_BUILD_TYPE"):
            out[k] = v.strip()
    return out


def walk_caches(root: pathlib.Path, depth: int) -> list[pathlib.Path]:
    found = []
    root_s = str(root)
    for dirpath, dirnames, filenames in os.walk(root_s):
        rel = pathlib.Path(dirpath).relative_to(root_s)
        if len(rel.parts) > depth:
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames if d not in SKIP]
        if "CMakeCache.txt" in filenames:
            found.append(pathlib.Path(dirpath) / "CMakeCache.txt")
            dirnames[:] = []
    return sorted(found)


def exes_near(cache: pathlib.Path) -> list[str]:
    out = []
    for name in ("llama-server.exe", "llama-cli.exe", "strata-q36.exe", "strata_kq.dll"):
        for cand in cache.parent.rglob(name):
            out.append(f"{name} @ {cand.relative_to(cache.parent)} "
                       f"(mtime {cand.stat().st_mtime_ns // 10**9})")
            break
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=r"C:\Projects\Strata-3060Ti")
    ap.add_argument("--depth", type=int, default=4)
    a = ap.parse_args()
    root = pathlib.Path(a.root)
    caches = walk_caches(root, a.depth)
    print(f"CMakeCache.txt найдено: {len(caches)} (root {root}, глубина {a.depth})")
    for c in caches:
        v = cache_vars(c)
        print(f"\n--- {c} ---")
        for k in ("CMAKE_GENERATOR", "CMAKE_COMMAND", "CMAKE_HOME_DIRECTORY", "CMAKE_MAKE_PROGRAM",
                  "CMAKE_CXX_COMPILER", "CMAKE_BUILD_TYPE", "READ_ERROR"):
            if k not in v:
                continue
            extra = ""
            if k in ("CMAKE_COMMAND", "CMAKE_MAKE_PROGRAM", "CMAKE_CXX_COMPILER"):
                extra = "  [ЕСТЬ]" if pathlib.Path(v[k]).exists() else "  [НЕТ]"
            print(f"  {k} = {v[k]}{extra}")
        if "CMAKE_HOME_DIRECTORY" in v:
            same = pathlib.Path(v["CMAKE_HOME_DIRECTORY"]) == c.parent.parent
            print(f"  дерево источника {'совпадает' if same else 'НЕ совпадает с кэшем'}")
        for line in exes_near(c)[:6]:
            print(f"    {line}")

    print("\n=== cmake / ninja ===")
    vswhere = pathlib.Path(r"C:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe")
    if not vswhere.exists():
        vswhere = pathlib.Path(r"F:\Program Files (x86)\Microsoft Visual Studio\Installer\vswhere.exe")
    print(f"vswhere: {vswhere if vswhere.exists() else 'НЕТ'}")
    if vswhere.exists():
        r = subprocess.run([str(vswhere), "-products", "*", "-property", "installationPath", "-prerelease"],
                           capture_output=True, text=True)
        for line in r.stdout.splitlines():
            print(f"  VS: {line}")
            base = pathlib.Path(line)
            for rel in (r"Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe",
                        r"Common7\IDE\CommonExtensions\Microsoft\CMake\Ninja\ninja.exe"):
                p = base / rel
                if p.exists():
                    print(f"    {rel.rsplit(chr(92), 1)[-1]}: ЕСТЬ {p}")
    for p in [pathlib.Path(x) for x in (
            r"C:\Program Files\CMake\bin\cmake.exe", r"F:\Program Files\CMake\bin\cmake.exe",
            r"C:\Strawberry\c\bin\cmake.exe", r"C:\ProgramData\chocolatey\bin\cmake.exe")]:
        if p.exists():
            print(f"  ЕСТЬ {p}")
    bats = [p for p in root.rglob("*.bat") if "cmake" in p.read_text(encoding="utf-8", errors="replace").lower()][:12]
    print(f"\nbat-файлов с cmake в дереве: {len(bats)}")
    for b in bats:
        print(f"  {b}")
    return 0


if __name__ == "__main__":
    main()
