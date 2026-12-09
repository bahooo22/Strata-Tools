"""Первичник: windows-2022 образ — VS с VC++-инструментами, vswhere, CUDA, CMake, Ninja, Python.

    python kit377_win2022_readme.py

GitHub MCP в этом окружении не работает (-32602), поэтому читаем сырым urllib.
Нам нужно доказать, что build_kit.ps1 найдёт компилятор на раннере: он спрашивает VS у
vswhere по типовому пути Installer\\vswhere.exe и сам инжектит vcvars64.
"""
from __future__ import annotations

import re
import urllib.request

UA = {"User-Agent": "strata-harness/1.0"}
URL = "https://raw.githubusercontent.com/actions/runner-images/main/images/windows/Windows2022-Readme.md"
KEYS = re.compile(r"(visual studio|vswhere|vc\+\+|cuda|cmake|ninja|python)", re.I)


def main() -> int:
    try:
        text = urllib.request.urlopen(urllib.request.Request(URL, headers=UA), timeout=60).read().decode("utf-8", "replace")
    except Exception as e:
        print("ERROR %s: %s" % (type(e).__name__, e))
        return 1
    print("bytes=%d lines=%d" % (len(text), text.count("\n") + 1))
    for line in text.splitlines():
        if KEYS.search(line):
            print("   | %s" % line.strip()[:170])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
