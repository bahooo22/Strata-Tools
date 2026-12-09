# -*- coding: utf-8 -*-
"""Выгрузка ВСЕХ переписки в апстриме ds-voix/xswitcher: issues, PR, комментарии тредов,
review-комментарии, обсуждения (Discussions) и тело коммитов.

Токен не нужен (публичный репозиторий), лимит без токена 60 запросов/час - их 9-14.
Сырой JSON сохраняется целиком, читаемый дайджест отдельным файлом.

Запуск: python -X utf8 xsw_upstream_read_all_2026-11-27.py [--outdir DIR]
Коды: 0 всё снято, 2 сеть/формат ответа не читаются.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
UP = "ds-voix/xswitcher"
HDRS = {"User-Agent": "xswitcher-fork-read", "Accept": "application/vnd.github+json"}


def get(url):
    req = urllib.request.Request(url, headers=HDRS)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:200]
    except Exception as e:  # сеть/формат
        return -1, repr(e)


def main(argv) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--outdir", type=pathlib.Path,
                    default=pathlib.Path("E:/eXample/Documents/Source/Github/_work_with_llm/"
                                         "glm/2026-11-26_session/upstream"))
    a = ap.parse_args(argv)
    a.outdir.mkdir(parents=True, exist_ok=True)
    calls = 0

    st, items = get("%s/repos/%s/issues?state=all&per_page=100&sort=created&direction=asc" % (API, UP))
    calls += 1
    if st != 200:
        print("FATAL issues: %s %s" % (st, items))
        return 2
    issues = [i for i in items if "pull_request" not in i]
    prs = [i for i in items if "pull_request" in i]
    print("issues=%d prs=%d ( всего объектов %d )" % (len(issues), len(prs), len(items)))

    st, disc = get("%s/repos/%s/discussions?per_page=100" % (API, UP))
    calls += 1
    print("discussions REST: HTTP %s%s" % (st, "" if st == 200 else " - эндпоинта нет, см. примечание"))

    digest = []
    raw = {"issues": issues, "prs": prs, "discussions_status": st,
           "discussions": disc if st == 200 else None,
           "comments": {}, "review_comments": {}, "reviews": {}}

    def head(i):
        return "#%d [%s] %s | автор %s | %s | комментариев %d" % (
            i["number"], i["state"], i["title"], i["user"]["login"],
            i["created_at"][:10], i["comments"])

    for i in issues + prs:
        digest.append("=== %s" % head(i))
        digest.append("--- тело ---")
        digest.append((i["body"] or "(пусто)").strip())
        st, cs = get("%s/repos/%s/issues/%d/comments?per_page=100" % (API, UP, i["number"]))
        calls += 1
        raw["comments"][str(i["number"])] = cs if st == 200 else str(cs)
        if st == 200 and cs:
            digest.append("--- тред (%d) ---" % len(cs))
            for c in cs:
                digest.append("[%s %s] %s" % (c["user"]["login"], c["created_at"][:16].replace("T", " "),
                                              (c["body"] or "").strip()))
        else:
            digest.append("--- тред: HTTP %s, сообщений 0" % st)
        if i["number"] in (16, 17, 18, 19, 20):
            for kind, path in (("review_comments", "pulls/%d/comments"), ("reviews", "pulls/%d/reviews")):
                st, rc = get("%s/repos/%s/%s?per_page=100" % (API, UP, path % i["number"]))
                calls += 1
                raw[kind][str(i["number"])] = rc if st == 200 else str(rc)
                if st == 200 and rc:
                    digest.append("--- %s (%d) ---" % (kind, len(rc)))
                    for c in rc:
                        who = c.get("user", {}).get("login", c.get("author", "?"))
                        where = c.get("path", c.get("state", ""))
                        digest.append("[%s %s @%s] %s" % (who, c.get("created_at", "")[:16], where,
                                                          (c.get("body") or "").strip()))
                else:
                    digest.append("--- %s: HTTP %s, 0" % (kind, st))
        digest.append("")

    st, rel = get("%s/repos/%s/releases?per_page=20" % (API, UP))
    calls += 1
    raw["releases"] = rel if st == 200 else str(rel)
    digest.append("=== релизы: HTTP %s, число %s" % (st, len(rel) if st == 200 else "-"))
    if st == 200:
        for r in rel:
            digest.append("  %s | %s | %s" % (r["tag_name"], r["published_at"][:10], (r["body"] or "").strip()[:200]))

    st, br = get("%s/repos/%s/commits?per_page=15" % (API, UP))
    calls += 1
    raw["recent_commits"] = br if st == 200 else str(br)
    digest.append("=== последние коммиты main: HTTP %s" % st)
    if st == 200:
        for c in br:
            digest.append("  %s %s | %s" % (c["sha"][:7], c["commit"]["author"]["date"][:10],
                                            c["commit"]["message"].split("\n")[0]))

    (a.outdir / "upstream-raw.json").write_text(
        json.dumps(raw, ensure_ascii=False, indent=1), encoding="utf-8")
    (a.outdir / "upstream-digest.md").write_text("\n".join(digest) + "\n", encoding="utf-8")
    print("HTTP-вызовов: %d" % calls)
    print("дайджест: %s (%d строк)" % (a.outdir / "upstream-digest.md", len(digest)))
    print("сырой json: %s" % (a.outdir / "upstream-raw.json"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
