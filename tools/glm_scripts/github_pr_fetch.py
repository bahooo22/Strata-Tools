#!/usr/bin/env python3
"""Тянет issue Niko1221/Strata#4252 и поиск FA-issue через REST GitHub (сырой JSON)."""
import json
import sys
import urllib.request

UA = {"User-Agent": "strata-pr-audit", "Accept": "application/vnd.github+json"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    out = {}
    try:
        iss = get("https://api.github.com/repos/Niko1221/Strata/issues/4252")
        out["issue_4252"] = {
            "number": iss.get("number"),
            "title": iss.get("title"),
            "state": iss.get("state"),
            "html_url": iss.get("html_url"),
            "labels": [l.get("name") for l in iss.get("labels", [])],
        }
    except Exception as e:
        out["issue_4252_error"] = str(e)
    for q in ("flash+attention", "attention", "flash"):
        try:
            res = get("https://api.github.com/search/issues?q=repo:Niko1221/Strata+" + q + "&per_page=10")
            out["search_" + q] = {
                "total_count": res.get("total_count"),
                "items": [
                    {"number": i.get("number"), "title": i.get("title"),
                     "state": i.get("state"), "html_url": i.get("html_url"),
                     "pull_request": bool(i.get("pull_request"))}
                    for i in res.get("items", [])
                ],
            }
        except Exception as e:
            out["search_" + q + "_error"] = str(e)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    sys.exit(main())