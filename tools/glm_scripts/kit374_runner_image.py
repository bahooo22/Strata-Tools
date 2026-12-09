"""Первичник: что образ windows-раннера кладёт в PATH — VS/vswhere и CUDA.

    python kit374_runner_image.py

GitHub MCP в этом окружении не работает (-32602), поэтому читаем сырым urllib.
Печатаем размер каждого кандидата README и строки по VS/vswhere/CUDA.
"""
from __future__ import annotations

import re
import urllib.request

UA = {"User-Agent": "strata-harness/1.0"}

CANDS = [
    "https://raw.githubusercontent.com/actions/runner-images/main/images/win/Windows2022-Readme.md",
    "https://raw.githubusercontent.com/actions/runner-images/main/images/win/Windows2025-Readme.md",
    "https://raw.githubusercontent.com/actions/runner-images/main/Windows2022-Readme.md",
]

KEYS = re.compile(r"(visual studio|vswhere|vc\+\+|nvidia|cuda|cmake|ninja|python 3)", re.I)


def get(url: str) -> bytes | None:
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=40) as r:
            return r.read()
    except Exception as e:
        print("  ERROR %s: %s" % (type(e).__name__, e))
        return None


def main() -> int:
    for u in CANDS:
        body = get(u)
        if body is None:
            print("== %s -> нет" % u)
            continue
        text = body.decode("utf-8", "replace")
        print("== %s bytes=%d lines=%d" % (u.rsplit("/", 1)[-1], len(body), text.count("\n") + 1))
        for line in text.splitlines():
            if KEYS.search(line):
                s = line.strip()
                if len(s) > 150:
                    s = s[:150]
                print("   | %s" % s)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
