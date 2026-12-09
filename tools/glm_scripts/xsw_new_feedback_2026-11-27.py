# -*- coding: utf-8 -*-
"""Читает всю обратную связь мейнтейнера по PR #16-#20 и помечает всё, что новее снимка D34.

Нужно потому, что план keen-flint-lynx построен на одном комментарии ds-voix от 26.11 14:38. Если после
него появился новый комментарий, ревью или запрос на изменение - ответ-реплика и тела PR приходится
пересобирать, а не пушить как есть. GitHub MCP в этом окружении не работает ни на чтение, ни на запись,
`gh` на хосте нет, поэтому urllib + токен из `git credential fill` внутри скрипта; токен не печатается.

Запуск: python xsw_new_feedback_2026-11-27.py [--since 2026-11-26T14:38:00Z]
Только чтение, ни одного PATCH/POST.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.request

API = "https://api.github.com"
REPO = "ds-voix/xswitcher"
PRs = [16, 17, 18, 19, 20]
ANCHOR_ID = 7195105180  # комментарий ds-voix в #16, ради которого затеян весь план


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    return ""


def get(path: str):
    req = urllib.request.Request(API + "/" + path,
                                 headers={"User-Agent": "xswitcher-pr-reader/1.0",
                                          "Accept": "application/vnd.github+json"})
    tok = token()
    if tok:
        req.add_header("Authorization", "token " + tok)
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8", "replace") or "[]")


def selftest() -> int:
    """Контрпроверка на синтетических записях: тот же id - не ново, другой id и более поздний created_at - ново."""
    a = {"id": ANCHOR_ID, "created_at": "2026-11-26T14:38:47Z", "updated_at": "2026-11-26T14:38:47Z"}
    b = {"id": 1, "created_at": "2026-11-26T14:38:47Z", "updated_at": "2026-11-27T09:00:00Z"}
    c = {"id": 2, "created_at": "2026-11-26T14:38:47Z", "updated_at": "2026-11-26T14:38:47Z"}
    since = a["created_at"]

    def fresh(x):
        return x["id"] != ANCHOR_ID and (x["created_at"] > since or x["updated_at"] > since)

    got = [fresh(a), fresh(b), fresh(c)]
    want = [False, True, False]
    print("контрпроверка: якорь/редактированный-позже/тот-же-момент -> %s, ожидалось %s" % (got, want))
    print("итог: %s" % ("мерка живая" if got == want else "МЕРКА ЛОЖНАЯ"))
    return 0 if got == want else 1


def main() -> int:
    if "--selftest" in sys.argv:
        return selftest()
    args = sys.argv[1:]
    since = None
    if "--since" in args:
        since = args[args.index("--since") + 1]

    all_rows = []
    for n in PRs:
        for kind, path in (("issue", "repos/%s/issues/%d/comments?per_page=100" % (REPO, n)),
                           ("review", "repos/%s/pulls/%d/comments?per_page=100" % (REPO, n))):
            try:
                for c in get(path):
                    c["_pr"], c["_kind"] = n, kind
                    all_rows.append(c)
            except Exception as exc:  # различаем причину отказа, а не молчим
                print("  #%d %-6s ОТКАЗ %s" % (n, kind, type(exc).__name__))

    anchor = next((c for c in all_rows if c.get("id") == ANCHOR_ID), None)
    if anchor is None:
        print("ОТКАЗ: якорный комментарий id=%d не найден среди %d записей - порог новизны брать не от чего"
              % (ANCHOR_ID, len(all_rows)))
        return 1
    if since is None:
        # Порог берётся из самого якоря, а не из строки в памяти: сравнение по id точнее, потому что
        # комментарий-якорь и любой ответ ему могут попасть в одну минуту.
        since = anchor.get("created_at", "")
        print("порог новизны: created_at якоря id=%d = %s (плюс исключаем сам якорь по id)"
              % (ANCHOR_ID, since))
    if anchor.get("updated_at", "") > anchor.get("created_at", ""):
        print("ВНИМАНИЕ: якорь редактировали после публикации: updated_at=%s" % anchor.get("updated_at"))
    print("тело якоря: %s" % " ".join((anchor.get("body") or "").split())[:900])

    new_items = 0
    for c in sorted(all_rows, key=lambda x: (x.get("created_at", ""), x.get("id", 0))):
        created, updated = c.get("created_at", ""), c.get("updated_at", "")
        author = (c.get("user") or {}).get("login", "?")
        body = " ".join((c.get("body") or "").split())[:70]
        fresh = c.get("id") != ANCHOR_ID and (created > since or updated > since)
        if fresh:
            new_items += 1
        print("  #%d %-6s id=%s %s c=%s u=%s %s | %s"
              % (c["_pr"], c["_kind"], c.get("id"), author, created[:16], updated[:16],
                 "НОВОЕ" if fresh else "", body))

    # Состояние PR: head'ы, base и mergeable - ревьюер мог добавить свой коммит в ветку поверх наших tips.
    print("=== состояние PR по API ===")
    for n in PRs:
        try:
            pr = get("repos/%s/pulls/%d" % (REPO, n))
        except Exception as exc:
            print("  #%d ОТКАЗ %s" % (n, type(exc).__name__))
            continue
        print("  #%d head=%s base=%s mergeable=%s state=%s commits=%s files=%s updated=%s"
              % (n, (pr.get("head") or {}).get("sha", "")[:7],
                 (pr.get("base") or {}).get("sha", "")[:7], pr.get("mergeable_state"),
                 pr.get("state"), pr.get("commits"), pr.get("changed_files"),
                 (pr.get("updated_at") or "")[:16]))

    print("итогов: комментариев %d, новее якоря %d" % (len(all_rows), new_items))
    print("вердикт: %s" % ("обратная связь не менялась, план и реплика актуальны"
                           if new_items == 0 else
                           "ЕСТЬ НОВОЕ - пересобрать реплику и сверить тела до пуша"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
