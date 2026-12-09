#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Текущие статусы наших PR: state, mergeable, checks, последние комментарии и ревью.

Токен берётся из `git credential fill` и не печатается. Без токена — публичные GET.
Запуск: python -X utf8 pr_status_now_2026-11-11.py
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import urllib.request

SESSION = pathlib.Path(r"E:/eXample/Documents/Source/Github/_work_with_llm/glm/2026-11-11_session")
OUT_JSON = SESSION / "pr-status-now.json"
OUT_MD = SESSION / "pr-status-now.md"
PRS = [
    ("Niko1221/Strata", 5466),
    ("Niko1221/Strata", 5467),
    ("Niko1221/Strata", 5468),
    ("Niko1221/Strata", 5595),
    ("ggml-org/llama.cpp", 31850),
]


def token() -> str | None:
    try:
        p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                           capture_output=True, text=True, timeout=20)
        for line in (p.stdout or "").splitlines():
            if line.startswith("password="):
                return line.split("=", 1)[1].strip() or None
    except Exception:
        return None
    return None


def get(url: str, tok: str | None, accept: str = "application/vnd.github+json"):
    req = urllib.request.Request(url, headers={"Accept": accept,
                                               "User-Agent": "strata-3060ti-audit"})
    if tok:
        req.add_header("Authorization", "Bearer " + tok)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def main() -> int:
    tok = token()
    rows = []
    for repo, num in PRS:
        row = {"repo": repo, "pr": num}
        try:
            pr = get(f"https://api.github.com/repos/{repo}/pulls/{num}", tok)
            row.update(state=pr.get("state"), draft=pr.get("draft"), merged=pr.get("merged"),
                       mergeable=pr.get("mergeable"),
                       mergeable_state=pr.get("mergeable_state"),
                       updated_at=pr.get("updated_at"),
                       head=pr.get("head", {}).get("sha"),
                       base=pr.get("base", {}).get("sha"),
                       comments=pr.get("comments"), review_comments=pr.get("review_comments"))
            sha = (pr.get("head") or {}).get("sha")
            if sha:
                try:
                    cr = get(f"https://api.github.com/repos/{repo}/commits/{sha}/check-runs",
                             tok, "application/vnd.github+json")
                    runs = cr.get("check_runs") or []
                    row["checks"] = [(c.get("name"), c.get("status"), c.get("conclusion"))
                                     for c in runs][:10]
                except Exception as e:  # noqa: BLE001
                    row["checks_error"] = str(e)[:120]
            try:
                cm = get(f"https://api.github.com/repos/{repo}/issues/{num}/comments"
                         "?per_page=100", tok)
                row["last_comments"] = [(c.get("user", {}).get("login"), c.get("created_at"),
                                         (c.get("body") or "")[:300]) for c in cm[-3:]]
            except Exception as e:  # noqa: BLE001
                row["comments_error"] = str(e)[:120]
            try:
                rv = get(f"https://api.github.com/repos/{repo}/pulls/{num}/reviews", tok)
                row["reviews"] = [(r.get("user", {}).get("login"), r.get("state"),
                                   r.get("submitted_at")) for r in rv[-5:]]
            except Exception as e:  # noqa: BLE001
                row["reviews_error"] = str(e)[:120]
        except Exception as e:  # noqa: BLE001
            row["error"] = str(e)[:200]
        rows.append(row)
        print(json.dumps(row, ensure_ascii=False), flush=True)
    OUT_JSON.write_text(json.dumps({"token_used": bool(tok), "rows": rows}, ensure_ascii=False,
                                   indent=1) + "\n", encoding="utf-8")
    lines = ["# Статусы наших PR на 2026-11-11", "",
             "| PR | state | draft | mergeable | checks | обновлён |",
             "| --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        ch = r.get("checks")
        ch_txt = "—" if not ch else ", ".join("%s:%s" % (s, c) for _n, s, c in ch[:4])
        lines.append("| %s#%d | %s | %s | %s / %s | %s | %s |"
                     % (r["repo"], r["pr"], r.get("state"), r.get("draft"),
                        r.get("mergeable"), r.get("mergeable_state"), ch_txt,
                        r.get("updated_at")))
    OUT_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
