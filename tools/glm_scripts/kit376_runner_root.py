"""Первичник: где в actions/runner-images лежит описание образа windows-2022.

    python kit376_runner_root.py

GitHub MCP в этом окружении не работает (-32602), поэтому читаем сырым urllib.
Печатает листинг корня репозитория, затем листинг найденного каталога образов Windows.
"""
from __future__ import annotations

import json
import urllib.request

UA = {"User-Agent": "strata-harness/1.0"}


def get(url: str):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.load(r)


def ls(path: str) -> None:
    try:
        data = get("https://api.github.com/repos/actions/runner-images/contents/%s" % path)
    except Exception as e:
        print("  %s -> %s: %s" % (path, type(e).__name__, e))
        return
    print("== %s (%d)" % (path, len(data)))
    for e in data:
        print("   %-42s %s" % (e["name"], e["type"]))


def main() -> int:
    ls("")
    for p in ("images", "images/win", "images/windows", ".github/workflows"):
        ls(p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
