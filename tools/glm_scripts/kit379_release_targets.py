"""Первичник: есть ли у форка Страты релизы и теги - носитель для ассета комплекта.

    python kit379_release_targets.py

GitHub MCP в этом окружении не работает (-32602), поэтому читаем сырым urllib (только GET).
Печатает число релизов, теги с коммитами и отметку, содержит ли тег CI-workflow kit-release.yml.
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
    repo = "bahooo22/Strata"
    try:
        rel = get("https://api.github.com/repos/%s/releases?per_page=100" % repo)
        print("%s: релизов %d" % (repo, len(rel)))
        for x in rel[:10]:
            print("   %-14s tag=%-14s assets=%d draft=%s prerelease=%s" % (
                x["name"] or "", x["tag_name"], len(x["assets"]), x["draft"], x["prerelease"]))
    except Exception as e:
        print("релизы: ошибка %s: %s" % (type(e).__name__, e))
    try:
        tags = get("https://api.github.com/repos/%s/tags?per_page=100" % repo)
        print("тегов %d; первые 12:" % len(tags))
        for t in tags[:12]:
            print("   %-18s %s" % (t["name"], t["commit"]["sha"][:10]))
    except Exception as e:
        print("теги: ошибка %s: %s" % (type(e).__name__, e))
    for branch in ("main",):
        try:
            c = get("https://api.github.com/repos/%s/contents/.github/workflows?ref=%s" % (repo, branch))
            print("workflows на %s: %s" % (branch, ", ".join(sorted(e["name"] for e in c))))
        except Exception as e:
            print("workflows %s: ошибка %s: %s" % (branch, type(e).__name__, e))
    try:
        p = get("https://api.github.com/repos/%s/actions/permissions" % repo)
        print("actions permissions: enabled=%s allowed=%s" % (p.get("enabled"), p.get("allowed_actions")))
    except Exception as e:
        print("permissions: ошибка %s: %s" % (type(e).__name__, e))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
