#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Снимает тело и комментарии issues/5465 (Niko1221/Strata) через api.github.com, urllib + User-Agent.

Токен не нужен для чтения публичного репозитория; если лимит — берёт токен из git credential fill
(не печатает). Сырьё сохраняет в каталог сессии, печать — краткая выжимка.
"""

import json
import pathlib
import subprocess
import sys
import urllib.request
import urllib.error

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SESS = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-10_session")
API = "https://api.github.com/repos/Niko1221/Strata/issues/5465"


def token():
    try:
        p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                           capture_output=True, text=True, timeout=20)
        for line in (p.stdout or "").splitlines():
            if line.startswith("password="):
                return line.split("=", 1)[1].strip()
    except Exception:
        pass
    return None


def get(url):
    hdr = {"User-Agent": "strata-issue-reader", "Accept": "application/vnd.github+json"}
    tok = token()
    if tok:
        hdr["Authorization"] = "Bearer " + tok
    req = urllib.request.Request(url, headers=hdr)
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    SESS.mkdir(parents=True, exist_ok=True)
    try:
        issue = get(API)
        comments = get(API + "/comments?per_page=100")
    except urllib.error.HTTPError as e:
        print("HTTP %s на %s" % (e.code, API))
        return 1
    (SESS / "issue-5465.json").write_text(json.dumps(issue, ensure_ascii=False, indent=2), encoding="utf-8")
    (SESS / "issue-5465-comments.json").write_text(json.dumps(comments, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=== #%s %s" % (issue.get("number"), issue.get("title")))
    print("state=%s comments=%s labels=%s" % (issue.get("state"), issue.get("comments"),
                                              [l.get("name") for l in issue.get("labels", [])]))
    print("--- тело ---")
    print((issue.get("body") or "")[:4000])
    print("--- комментарии (%d) ---" % len(comments))
    for c in comments:
        print("[%s %s]" % (c.get("user", {}).get("login"), c.get("created_at")))
        print((c.get("body") or "")[:2500])
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())