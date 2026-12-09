"""Публичное чтение веток и PR форков через REST (без токена, только GET).

    python gh_list_refs.py

GitHub MCP в этом окружении не работает (-32602), поэтому читаем сырым urllib.
Печатает ветки bahooo22/Strata и bahooo22/llama.cpp и открытые/закрытые PR из них.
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
    for repo in ("bahooo22/Strata", "bahooo22/llama.cpp"):
        print("== %s" % repo)
        try:
            for b in get("https://api.github.com/repos/%s/branches?per_page=100" % repo):
                print("  ветка: %s %s" % (b["name"], b["commit"]["sha"][:10]))
        except Exception as e:
            print("  ветки: ошибка %s: %s" % (type(e).__name__, e))
        try:
            pulls = get("https://api.github.com/repos/%s/pulls?state=all&per_page=100" % repo)
            if not pulls:
                print("  PR: нет")
            for p in pulls:
                print("  PR #%d [%s] %s <- %s" % (p["number"], p["state"], p["title"][:70],
                                                 p["head"]["ref"]))
        except Exception as e:
            print("  PR: ошибка %s: %s" % (type(e).__name__, e))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
