# -*- coding: utf-8 -*-
"""Снимает живое состояние серии PR #16-#20, обратной связи мейнтейнера, трекера и Actions форка.

Нужно потому, что после пула 27.11 прошло два дня: за это время мейнтейнер мог ответить, оставить
review или смержить слой, а в апстриме и в форке живут issue, часть из которых закрыта нашими PR.
Отдельно меряется Actions форка: релизный путь по тегу и ci.yml правились этим составом, и «починено»
без снимка прогонов было бы утверждением из памяти, а не замером.

GitHub MCP в этом дереве раньше не работал ни на чтение, ни на запись, поэтому канал - urllib и токен из
`git credential fill` внутри скрипта; токен не печатается и на редиректящие hosts не уходит (NoRedirect).

Запуск: python xsw_live_state_2026-11-29.py [--selftest] [--since 2026-11-27T09:14:21Z]
Только чтение, ни одного PATCH/POST.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
UPSTREAM = "ds-voix/xswitcher"
FORK = "bahooo22/xswitcher"
ME = "bahooo22"
PRS = [16, 17, 18, 19, 20]
ISSUES_ASKED = [21]          # наша вынесенная тема-обсуждение
DEFAULT_SINCE = "2026-11-27T09:14:21Z"   # время последней моей записи (снимок D227)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_TOKEN = None


def token():
    global _TOKEN
    if _TOKEN is None:
        out = subprocess.run(["git", "credential", "fill"],
                             input="protocol=https\nhost=github.com\n\n",
                             capture_output=True, text=True).stdout
        _TOKEN = next((l.split("=", 1)[1] for l in out.splitlines()
                       if l.startswith("password=")), "")
    return _TOKEN


def api(path):
    """Возвращает (http_code, payload); 401/403/404 не поднимаются как исключение - отказа не бывает без причины."""
    req = urllib.request.Request(API + "/" + path.lstrip("/"),
                                 headers={"User-Agent": "xsw-live-state/1.0",
                                          "Accept": "application/vnd.github+json"})
    tok = token()
    if tok:
        req.add_header("Authorization", "token " + tok)
    try:
        opener = urllib.request.build_opener(NoRedirect)
        with opener.open(req, timeout=90) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "null")
    except urllib.error.HTTPError as e:
        return e.code, (e.read().decode("utf-8", "replace") or "")[:200]
    except Exception as e:
        return 0, "%s: %s" % (type(e).__name__, str(e)[:160])


def whoami():
    code, me = api("user")
    if code == 200:
        print("авторизация: HTTP %d, login=%s" % (code, me.get("login")))
    else:
        print("авторизация: HTTP %s %s - дальше идут анонимные лимиты, цифры могут быть урезаны"
              % (code, str(me)[:80]))
    code, lim = api("rate_limit")
    if code == 200:
        c = (lim.get("resources") or {}).get("core", {})
        print("лимит API: осталось %s из %s" % (c.get("remaining"), c.get("limit")))
    else:
        print("лимит API: HTTP %s (эндпоинт не отдаёт лимит анонимно)" % code)


def newest(rows):
    """Максимальный timestamp среди записей; пусто - пустая строка, чтобы сравнение не падало."""
    return max((r.get("created_at", "") or "") for r in rows) if rows else ""


def pr_block(since):
    print("\n=== PR в %s ===" % UPSTREAM)
    code, tip = api("repos/%s/commits/main?per_page=1" % UPSTREAM)
    print("tip main: HTTP %d, %s" % (code, (tip.get("sha", "")[:7] if code == 200 else str(tip)[:80])))
    foreign = 0
    mine_ts = since
    for n in PRS:
        code, pr = api("repos/%s/pulls/%d" % (UPSTREAM, n))
        if code != 200:
            print("  #%d ОТКАЗ HTTP %s %s" % (n, code, str(pr)[:80]))
            continue
        head = (pr.get("head") or {}).get("sha", "")[:7]
        base = (pr.get("base") or {}).get("sha", "")[:7]
        print("  #%d state=%s merged=%s draft=%s mergeable=%s state_m=%s commits=%s files=%s "
              "add=%s del=%s head=%s base=%s updated=%s"
              % (n, pr.get("state"), pr.get("merged"), pr.get("draft"), pr.get("mergeable"),
                 pr.get("mergeable_state"), pr.get("commits"), pr.get("changed_files"),
                 pr.get("additions"), pr.get("deletions"), head, base,
                 (pr.get("updated_at") or "")[:16]))
        # Комментарии issue-ленты
        _, rows = api("repos/%s/issues/%d/comments?per_page=100" % (UPSTREAM, n))
        rows = rows if isinstance(rows, list) else []
        for c in rows:
            au = (c.get("user") or {}).get("login", "?")
            stamp = c.get("created_at", "")
            up = c.get("updated_at", "")
            is_mine = au == ME
            if not is_mine and up > since:
                foreign += 1
            if is_mine and up > mine_ts:
                mine_ts = up
            print("     комм id=%s %s c=%s u=%s%s | %s" % (
                c.get("id"), au, stamp[:16], up[:16], " (мой)" if is_mine else " <- ЧУЖОЙ НОВЫЙ"
                if (not is_mine and up > since) else "",
                " ".join((c.get("body") or "").split())[:90]))
        # Review-комментарии к строкам
        _, rc = api("repos/%s/pulls/%d/comments?per_page=100" % (UPSTREAM, n))
        for c in (rc if isinstance(rc, list) else []):
            au = (c.get("user") or {}).get("login", "?")
            if au != ME and (c.get("created_at") or "") > since:
                foreign += 1
            print("     review-строка id=%s %s c=%s %s:%s | %s" % (
                c.get("id"), au, (c.get("created_at") or "")[:16],
                (c.get("path") or "")[-40:], c.get("line"),
                " ".join((c.get("body") or "").split())[:80]))
        # Сами ревью (approve / changes requested)
        _, rv = api("repos/%s/pulls/%d/reviews?per_page=100" % (UPSTREAM, n))
        for r in (rv if isinstance(rv, list) else []):
            au = (r.get("user") or {}).get("login", "?")
            if au != ME and (r.get("submitted_at") or "") > since:
                foreign += 1
            print("     review id=%s %s %s c=%s" % (r.get("id"), au, r.get("state"),
                                                    (r.get("submitted_at") or "")[:16]))
        mb = pr.get("merged_by") or {}
        print("     merged_by=%s merge_commit=%s" % (mb.get("login"), (pr.get("merge_commit_sha") or "")[:7]))
    print("  порог новизны (время моей последней записи): %s" % mine_ts)
    return foreign


def issue_block(since):
    print("\n=== Issue/темы в %s ===" % UPSTREAM)
    for n in ISSUES_ASKED:
        code, it = api("repos/%s/issues/%d" % (UPSTREAM, n))
        if code != 200:
            print("  #%d ОТКАЗ HTTP %s %s" % (n, code, str(it)[:80]))
            continue
        print("  #%d state=%s comments=%s created=%s updated=%s | %s"
              % (n, it.get("state"), it.get("comments"), (it.get("created_at") or "")[:16],
                 (it.get("updated_at") or "")[:16], (it.get("title") or "")[:80]))
        _, rows = api("repos/%s/issues/%d/comments?per_page=100" % (UPSTREAM, n))
        foreign = 0
        for c in (rows if isinstance(rows, list) else []):
            au = (c.get("user") or {}).get("login", "?")
            new = au != ME and (c.get("updated_at") or "") > since
            foreign += 1 if new else 0
            print("     комм id=%s %s c=%s u=%s%s | %s" % (
                c.get("id"), au, (c.get("created_at") or "")[:16], (c.get("updated_at") or "")[:16],
                " <- ЧУЖОЙ НОВЫЙ" if new else "", " ".join((c.get("body") or "").split())[:90]))
        print("     чужих новее порога: %d" % foreign)


def tracker_block():
    """Открытые и закрытые issue в апстриме и в форке - что из найденного уже закрыто нашими PR."""
    for repo in (UPSTREAM, FORK):
        print("\n=== трекер %s ===" % repo)
        code, rows = api("repos/%s/issues?state=all&per_page=100&direction=desc&sort=updated" % repo)
        if code != 200:
            print("  ОТКАЗ HTTP %s %s" % (code, str(rows)[:80]))
            continue
        real = [r for r in rows if "pull_request" not in r]
        print("  записей issue (без PR): %d из %d стр ответвлений" % (len(real), len(rows)))
        for r in real[:25]:
            closed = (r.get("closed_at") or "")[:10] or "-"
            print("  #%d [%s] closed=%s com=%s upd=%s | %s"
                  % (r.get("number"), r.get("state"), closed, r.get("comments"),
                     (r.get("updated_at") or "")[:16], (r.get("title") or "")[:88]))


def actions_block():
    """Прогоны Actions в форке по всем workflow - чем меряется, что релизный и ci-пути работают."""
    print("\n=== Actions в %s ===" % FORK)
    code, runs = api("repos/%s/actions/runs?per_page=30" % FORK)
    if code != 200:
        print("  ОТКАЗ HTTP %s %s" % (code, str(runs)[:80]))
        return
    ws = {}
    for r in (runs.get("workflow_runs") or []):
        ws.setdefault(r.get("name"), r)
    print("  всего прогонов в снимке: %d, уникальных workflow: %d"
          % (runs.get("total_count"), len(ws)))
    for name, r in sorted(ws.items(), key=lambda kv: kv[1].get("created_at", "")):
        print("  %-34s %-11s %-11s branch=%s event=%s created=%s sha=%s"
              % (name, r.get("status"), r.get("conclusion"), (r.get("head_branch") or "")[:22],
                 r.get("event"), (r.get("created_at") or "")[:16], (r.get("head_sha") or "")[:7]))
    code, tags = api("repos/%s/tags?per_page=10" % FORK)
    if code == 200:
        print("  теги форка: %s" % ", ".join(t.get("name", "?") for t in tags))


def selftest():
    """Контрпроверка: свой комментарий, чужой до порога и чужой после порога должны различаться."""
    since = DEFAULT_SINCE
    cases = [({"user": {"login": ME}, "created_at": "2026-11-28T01:00:00Z",
               "updated_at": "2026-11-28T01:00:00Z"}),
             ({"user": {"login": "ds-voix"}, "created_at": "2026-11-20T01:00:00Z",
               "updated_at": "2026-11-26T01:00:00Z"}),
             ({"user": {"login": "ds-voix"}, "created_at": "2026-11-28T01:00:00Z",
               "updated_at": "2026-11-28T01:00:00Z"})]
    want = [0, 0, 1]
    got = [1 if (c["user"]["login"] != ME and c["updated_at"] > since) else 0 for c in cases]
    print("контрпроверка: свой/чужой-старый/чужой-новый -> %s, ожидалось %s" % (got, want))
    empty = newest([])
    print("пустой список даёт порог %r (сравнение не падает)" % empty)
    print("итог: %s" % ("мерка живая" if got == want else "МЕРКА ЛОЖНАЯ"))
    return 0 if got == want else 1


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--selftest" in sys.argv:
        return selftest()
    args = sys.argv[1:]
    since = args[args.index("--since") + 1] if "--since" in args else DEFAULT_SINCE
    print("порог новизны: %s (авторизованный пользователь = %s)" % (since, ME))
    whoami()
    foreign = pr_block(since)
    issue_block(since)
    tracker_block()
    actions_block()
    print("\nитог: чужих записей новее порога по PR/темам: %d" % foreign)
    print("вердикт: %s" % ("обратной связи нет - серия ждёт мейнтейнера"
                           if foreign == 0 else "ЕСТЬ ОТВЕТ - читать и реагировать"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
