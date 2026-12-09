r"""Сырой вид CMakeCache.txt и все cmake.exe, которые реально лежат на дисках.

    python -X utf8 cmake_find_2026-11-10.py
    python -X utf8 cmake_find_2026-11-10.py --scan F: E:

Зачем: шаг сборки llama умер на rc=9009, и первая попытка прочитать CMAKE_COMMAND из
`build-master\\CMakeCache.txt` не нашла ни одного ключа — подозрение на UTF-16 (перенесённый
кэш) или на то, что кэш конферировался чужим cmake. Мерка печатает repr первых байтов файла,
затем ключевые строки по подстроке (устойчиво к нулям между символами), затем полный список
cmake.exe, найденных по ограниченным корням.
"""
from __future__ import annotations

import argparse
import os
import pathlib
import re

KEYS = ("CMAKE_COMMAND", "CMAKE_MAKE_PROGRAM", "CMAKE_GENERATOR:", "CMAKE_HOME_DIRECTORY",
        "CMAKE_CXX_COMPILER:", "CMAKE_BUILD_TYPE")


def raw(p: pathlib.Path) -> None:
    if not p.exists():
        print(f"{p}: ФАЙЛА НЕТ")
        return
    b = p.read_bytes()
    print(f"{p}  ({len(b)} байт)")
    print("  repr первых 120:", b[:120])
    try:
        text = b.decode("utf-16") if b[:2] in (b"\xff\xfe", b"\xfe\xff") else b.decode("utf-8", "replace")
    except Exception as exc:  # noqa: BLE001 - мере важно только различить кодировку
        text = b.decode("latin-1")
        print(f"  decode-исключение: {exc}")
    text = text.replace("\x00", "")
    for line in text.splitlines():
        if any(k in line for k in KEYS) and not line.startswith(("#", "//")):
            print("  " + line.strip())


def find_cmake(roots: list[str]) -> list[pathlib.Path]:
    out: list[pathlib.Path] = []
    for root in roots:
        rp = pathlib.Path(root)
        if not rp.exists():
            print(f"  корня нет: {root}")
            continue
        for dirpath, dirnames, filenames in os.walk(rp):
            depth = len(pathlib.Path(dirpath).relative_to(str(rp)).parts)
            dirnames[:] = [d for d in dirnames if depth < 6 and d not in
                           {".git", "__pycache__", "node_modules", ".venv", "AppData", "Windows",
                            "$Recycle.Bin", "vendor", "site-packages", "Lib"}]
            if "cmake.exe" in filenames:
                out.append(pathlib.Path(dirpath) / "cmake.exe")
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--scan", default=r"C:\Program Files,F:\Program Files,C:\Users\eXample\AppData\Local")
    a = ap.parse_args()
    for c in [r"C:\Projects\Strata-3060Ti\llama-master\build-master\CMakeCache.txt",
              r"C:\Projects\Strata-3060Ti\engine\build-q3\CMakeCache.txt",
              r"C:\Projects\Strata-3060Ti\llama-3cf\build-stock\CMakeCache.txt"]:
        print()
        raw(pathlib.Path(c))
    print("\n=== поиск cmake.exe ===")
    found = find_cmake([x.strip() for x in a.scan.split(",") if x.strip()])
    for f in sorted(found):
        print(f"  {f}")
    print(f"итого: {len(found)}")
    return 0


if __name__ == "__main__":
    main()
