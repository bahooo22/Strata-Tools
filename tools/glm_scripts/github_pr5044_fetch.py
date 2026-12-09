#!/usr/bin/env python3
"""Полный разбор PR Niko1221/Strata#5044: карточка, файлы, коммиты, комментарии, ревью."""
import json
import urllib.request

UA = {"User-Agent": "strata-pr-audit", "Accept": "application/vnd.github+json"}
BASE = "https://api.github.com/repos/Niko1221/Strata"


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    out = {}
    pr = get(BASE + "/pulls/5044")
    out["pr"] = {
        "number": pr.get("number"), "title": pr.get("title"), "state": pr.get("state"),
        "merged": pr.get("merged"), "merged_at": pr.get("merged_at"), "closed_at": pr.get("closed_at"),
        "head_ref": pr.get("head", {}).get("ref"), "head_sha": pr.get("head", {}).get("sha"),
        "head_repo": pr.get("head", {}).get("repo", {}).get("full_name") if pr.get("head", {}).get("repo") else None,
        "base_ref": pr.get("base", {}).get("ref"), "base_sha": pr.get("base", {}).get("sha"),
        "user": pr.get("user", {}).get("login"), "html_url": pr.get("html_url"),
        "body": pr.get("body"),
    }
    out["files"] = [
        {"filename": f.get("filename"), "status": f.get("status"),
         "additions": f.get("additions"), "deletions": f.get("deletions")}
        for f in get(BASE + "/pulls/5044/files?per_page=100")
    ]
    out["commits"] = [
        {"sha": c.get("sha"), "message": c.get("commit", {}).get("message"),
         "author": c.get("commit", {}).get("author", {}).get("name")}
        for c in get(BASE + "/pulls/5044/commits?per_page=100")
    ]
    out["issue_comments"] = [
        {"user": c.get("user", {}).get("login"), "body": c.get("body")}
        for c in get(BASE + "/issues/5044/comments?per_page=100")
    ]
    out["reviews"] = [
        {"user": r.get("user", {}).get("login"), "state": r.get("state"), "body": r.get("body")}
        for r in get(BASE + "/pulls/5044/reviews?per_page=100")
    ]
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()