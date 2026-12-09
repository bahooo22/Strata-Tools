"""Первичник: где лежит README образа windows-раннера и что он говорит про MSVC/CUDA.

    python kit375_runner_readme.py

GitHub MCP в этом окружении не работает (-32602), поэтому читаем сырым urllib.
Шаг 1: листинг images/win. Шаг 2: по найденному README печатаем строки про Visual Studio,
vswhere, CUDA, CMake, Ninja, Python.
"""
from __future__ import annotations

import json
import re
import urllib.request

UA = {"User-Agent": "strata-harness/1.0"}
KEYS = re.compile(r"(visual studio|vswhere|vc\+\+|cuda|cmake|ninja|python)", re.I)


def get(url: str):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()


def main() -> int:
    data = json.loads(get("https://api.github.com/repos/actions/runner-images/contents/images/win"))
    names = [e["name"] for e in data]
    print("images/win: %d записей" % len(names))
    for n in names:
        if "eadme" in n or n.lower().startswith("windows"):
            print("   %s" % n)
    readme = next((n for n in names if "Windows2022" in n and n.endswith(".md")), None)
    if not readme:
        print("README windows-2022 не найден в листинге")
        return 1
    text = get("https://raw.githubusercontent.com/actions/runner-images/main/images/win/%s" % readme).decode("utf-8", "replace")
    print("== %s bytes=%d" % (readme, len(text)))
    for line in text.splitlines():
        if KEYS.search(line):
            s = line.strip()
            print("   | %s" % (s[:160]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
