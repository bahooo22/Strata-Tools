#!/usr/bin/env python3
"""Раунд 4: поиск OOM-issue в Niko1221/Strata и карточки #3482/#5069 (сырой REST JSON)."""
import json
import urllib.request

UA = {"User-Agent": "strata-pr-audit", "Accept": "application/vnd.github+json"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    out = {}
    queries = ["out+of+memory", "need+MiB", "free+MiB", "expert+buffers", "OOM+diagnostics"]
    for q in queries:
        try:
            res = get("https://api.github.com/search/issues?q=repo:Niko1221/Strata+" + q + "&per_page=8")
            out["search_" + q] = {
                "total_count": res.get("total_count"),
                "items": [
                    {"number": i.get("number"), "title": i.get("title"), "state": i.get("state"),
                     "html_url": i.get("html_url"), "pull_request": bool(i.get("pull_request"))}
                    for i in res.get("items", [])
                ],
            }
        except Exception as e:
            out["search_" + q + "_error"] = str(e)
    for n in (3482, 5069, 5044, 5076):
        try:
            i = get("https://api.github.com/repos/Niko1221/Strata/issues/" + str(n))
            out["issue_" + str(n)] = {
                "number": i.get("number"), "title": i.get("title"), "state": i.get("state"),
                "html_url": i.get("html_url"), "pull_request": bool(i.get("pull_request")),
                "body": (i.get("body") or "")[:1500],
            }
        except Exception as e:
            out["issue_" + str(n) + "_error"] = str(e)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()