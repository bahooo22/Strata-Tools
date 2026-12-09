#!/usr/bin/env python3
"""Финал: issue #4859 (oct3), actions permissions upstream/форков, состояние PR."""
import json
import urllib.request

UA = {"User-Agent": "strata-pr-audit", "Accept": "application/vnd.github+json"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    out = {}
    try:
        i = get("https://api.github.com/repos/Niko1221/Strata/issues/4859")
        out["issue_4859"] = {"number": i.get("number"), "title": i.get("title"), "state": i.get("state"),
                             "labels": [l.get("name") for l in i.get("labels", [])],
                             "html_url": i.get("html_url"), "body": i.get("body"),
                             "pull_request": bool(i.get("pull_request"))}
    except Exception as e:
        out["issue_4859_error"] = str(e)
    for repo in ("Niko1221/Strata", "ggml-org/llama.cpp", "bahooo22/Strata", "bahooo22/llama.cpp"):
        try:
            p = get("https://api.github.com/repos/" + repo + "/actions/permissions")
            out["perm_" + repo.replace("/", "_")] = p
        except Exception as e:
            out["perm_" + repo.replace("/", "_") + "_error"] = str(e)
        try:
            w = get("https://api.github.com/repos/" + repo + "/actions/permissions/workflow")
            out["wfperm_" + repo.replace("/", "_")] = w
        except Exception as e:
            out["wfperm_" + repo.replace("/", "_") + "_error"] = str(e)
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()