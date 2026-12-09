#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Снять состояние наших открытых PR: mergeable_state, checks, ревью и свежие комментарии.

Для каждого PR: базовая карточка (state, draft, mergeable_state, updated_at, head sha, база),
check-runs по головному коммиту (счётчики по conclusion), последние ревью и последние
комментарии треда. Публичные репозитории читаются без токена; лимит 60 запросов в час.

Запуск: python -X utf8 pr_status_2026-11-11.py owner/repo 31850 [номера...]
Коды: 0 карточки сняты, 2 первый запрос не удался.
"""
from __future__ import annotations

import json
import sys
import urllib.request

UA = {"User-Agent": "strata-pr-audit", "Accept": "application/vnd.github+json"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def checks(repo, sha):
    try:
        data = get("https://api.github.com/repos/%s/commits/%s/check-runs?per_page=100" % (repo, sha))
    except Exception as exc:                      # noqa: BLE001
        return {"error": str(exc)}
    totals = {}
    for run in data.get("check_runs", []):
        key = "%s/%s" % (run.get("status"), run.get("conclusion"))
        totals[key] = totals.get(key, 0) + 1
    return {"total": data.get("total_count", len(data.get("check_runs", []))),
            "by_status": totals}


def main(argv) -> int:
    if len(argv) < 3:
        print("usage: pr_status_2026-11-11.py owner/repo PR [PR...]")
        return 2
    repo, numbers = argv[1], argv[2:]
    out = []
    for raw in numbers:
        n = raw.lstrip("#")
        try:
            pr = get("https://api.github.com/repos/%s/pulls/%s" % (repo, n))
        except Exception as exc:                  # noqa: BLE001
            print("ПРОВАЛ МЕРЫ: %s#%s: %s" % (repo, n, exc))
            return 2
        item = {
            "repo": repo, "number": pr.get("number"), "title": pr.get("title"),
            "state": pr.get("state"), "draft": pr.get("draft"),
            "merged": pr.get("merged"), "mergeable": pr.get("mergeable"),
            "mergeable_state": pr.get("mergeable_state"),
            "updated_at": pr.get("updated_at"), "created_at": pr.get("created_at"),
            "head": (pr.get("head") or {}).get("sha"),
            "base": (pr.get("base") or {}).get("ref"),
            "comments": pr.get("comments"), "review_comments": pr.get("review_comments"),
            "commits": pr.get("commits"), "html_url": pr.get("html_url"),
        }
        item["checks"] = checks(repo, item["head"]) if item["head"] else {}
        try:
            reviews = get("https://api.github.com/repos/%s/pulls/%s/reviews?per_page=30" % (repo, n))
            item["reviews"] = [{"user": (r.get("user") or {}).get("login"), "state": r.get("state"),
                                "submitted_at": r.get("submitted_at")} for r in reviews]
        except Exception as exc:                  # noqa: BLE001
            item["reviews"] = {"error": str(exc)}
        try:
            comments = get("https://api.github.com/repos/%s/issues/%s/comments?per_page=30" % (repo, n))
            item["last_comments"] = [{"user": (c.get("user") or {}).get("login"),
                                      "created_at": c.get("created_at"),
                                      "body": (c.get("body") or "")[:400]} for c in comments[-3:]]
        except Exception as exc:                  # noqa: BLE001
            item["last_comments"] = {"error": str(exc)}
        out.append(item)
        print("=== %s#%s %s" % (repo, n, item["title"]))
        print("    state=%s draft=%s mergeable=%s mergeable_state=%s updated=%s head=%s base=%s"
              % (item["state"], item["draft"], item["mergeable"], item["mergeable_state"],
                 item["updated_at"], (item["head"] or "")[:10], item["base"]))
        print("    checks: %s" % json.dumps(item["checks"], ensure_ascii=False))
        print("    reviews: %s" % json.dumps(item["reviews"], ensure_ascii=False)[:600])
        print("    последние комментарии: %s"
              % json.dumps(item["last_comments"], ensure_ascii=False)[:900])
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
