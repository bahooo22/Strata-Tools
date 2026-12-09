"""Первичник: что лежит в .github/workflows форка llama.cpp на ветке kit-all-sync.

    python kit380_llama_workflows.py

GitHub MCP в этом окружении не работает (-32602), поэтому читаем сырым urllib (только GET).
Нужно убедиться, что унаследованные апстримом workflow вычищены и нога kit-build-cuda.yml на месте.
"""
from __future__ import annotations

import json
import urllib.request

UA = {"User-Agent": "strata-harness/1.0", "Accept": "application/vnd.github+json"}


def get(url: str):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main() -> int:
    repo = "bahooo22/llama.cpp"
    for branch in ("kit-all-sync", "master"):
        try:
            c = get("https://api.github.com/repos/%s/contents/.github/workflows?ref=%s" % (repo, branch))
            names = sorted(e["name"] for e in c)
            print("%s@%s: %d файлов" % (repo, branch, len(names)))
            for n in names:
                print("   %s" % n)
        except Exception as e:
            print("%s@%s: ошибка %s: %s" % (repo, branch, type(e).__name__, e))
    try:
        rel = get("https://api.github.com/repos/%s/releases?per_page=100" % repo)
        print("%s: релизов %d" % (repo, len(rel)))
    except Exception as e:
        print("релизы: ошибка %s: %s" % (type(e).__name__, e))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
