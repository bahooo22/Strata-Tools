#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Почему кнопка мержа неактивна: пять отдельных причин вместо одного текста в UI.

Приёмка `xsw_post_push_accept_2026-11-27.py` даёт по всем пяти PR `mergeable_state = clean` и head,
совпадающий с каноном, то есть конфликтов и устаревания базы нет. Владелец при этом видит в UI «мерж
невозможен». У этой надписи минимум пять разных причин, и у каждой свой исполнитель:

  1. `draft` - черновик (#17-#20 по плану серии), мержится только после Convert to ready;
  2. `permissions.push = false` - автор не может мержить в чужой репо, это pull-only заявка;
  3. защита ветки - required approving review или required status checks, мерится отдельным эндпоинтом;
  4. `mergeable_state = dirty/behind` - база ушла, её мерит приёмка, здесь только перепроверка;
  5. ответ мейнтейнера - новые комментарии или review после нашей записи, их тоже надо увидеть.

Запуск:
    python -X utf8 xsw_merge_button_probe_2026-11-27.py            # живая площадь
    python -X utf8 xsw_merge_button_probe_2026-11-27.py --selftest # классификатор различает причины

Только чтение. Токен берётся `git credential fill` внутри процесса и не печатается; редиректы закрыты,
чтобы токен не ушёл на чужой host.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

REPO_DIR = r"E:/eXample/Documents/Source/Github/Fork/xswitcher"
API = "https://api.github.com"
UPSTREAM = "ds-voix/xswitcher"
PRS = [16, 17, 18, 19, 20]
BASE = "34b0f04"
# Моё время последней сетевой записи этого окна: всё созданное позже - ответ мейнтейнера.
MY_LAST_WRITE = "2026-11-27T09:14:21Z"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_opener = urllib.request.build_opener(NoRedirect())


def token():
    out = subprocess.run(["git", "credential", "fill"], cwd=REPO_DIR,
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    return ""


TOK = token()


def api(path):
    """Возвращает (http_code, payload). Ошибку 401/403/404 не поднимает - код и есть находка."""
    req = urllib.request.Request(API + path, headers={
        "User-Agent": "xswitcher-merge-probe/1.0", "Accept": "application/vnd.github+json"})
    if TOK:
        req.add_header("Authorization", "token " + TOK)
    try:
        with _opener.open(req, timeout=90) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "null")
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        try:
            return e.code, json.loads(raw or "null")
        except json.JSONDecodeError:
            return e.code, raw[:160]


def verdict(pr, perms):
    """Одна причина на PR, причём названа та, что блокирует раньше остальных по UI."""
    if pr.get("merged"):
        return "mergeable", "смержен"
    if pr.get("draft"):
        return "draft", "черновик: мерж станет доступен после Convert to ready (автор - я)"
    if pr.get("mergeable") is False:
        return "conflict", "база не совпадает: mergeable_state=%s, base=%s" % (
            pr.get("mergeable_state"), str(pr["base"]["sha"])[:7])
    if pr.get("mergeable_state") == "blocked":
        return "protection", "защита ветки требует approving review или проверок"
    if not perms.get("push") and not perms.get("admin") and not perms.get("maintain"):
        return "permission", "mergeable=%s при mergeable_state=%s, но push-права нет - мержит мейнтейнер" % (
            pr.get("mergeable"), pr.get("mergeable_state"))
    return "ready", "кнопка активна: state=%s, mergeable=%s, permissions=%s" % (
        pr["state"], pr.get("mergeable"), sorted(k for k in ("admin", "maintain", "push", "triage")
                                                 if perms.get(k)))


def selftest():
    """Классификатор обязан различать пять причин, иначе «причина» в отчёте ничего не значит."""
    cases = [
        ({"merged": True, "state": "closed", "draft": False, "mergeable": True,
          "mergeable_state": "clean", "base": {"sha": "x" * 40}}, {"push": False}, "mergeable"),
        ({"merged": False, "state": "open", "draft": True, "mergeable": True,
          "mergeable_state": "clean", "base": {"sha": "x" * 40}}, {"push": False}, "draft"),
        ({"merged": False, "state": "open", "draft": False, "mergeable": False,
          "mergeable_state": "dirty", "base": {"sha": "x" * 40}}, {"push": True}, "conflict"),
        ({"merged": False, "state": "open", "draft": False, "mergeable": True,
          "mergeable_state": "blocked", "base": {"sha": "x" * 40}}, {"push": True}, "protection"),
        ({"merged": False, "state": "open", "draft": False, "mergeable": True,
          "mergeable_state": "clean", "base": {"sha": "x" * 40}}, {"push": False, "admin": False,
                                                                   "maintain": False}, "permission"),
        ({"merged": False, "state": "open", "draft": False, "mergeable": True,
          "mergeable_state": "clean", "base": {"sha": "x" * 40}}, {"push": True}, "ready"),
    ]
    got = [verdict(p, q)[0] for p, q, _ in cases]
    ok = got == [c[2] for c in cases]
    print("контрпроверка: %d случаев -> %s, ожидалось %s -> %s"
          % (len(cases), got, [c[2] for c in cases], "различает" if ok else "СПУТАНО"))
    # Второй прогон тем же входом не должен давать ту же метку для разного положения: черновик без
    # push-прав обязан называться черновиком, а не правами, иначе владелец чинит не то.
    both = verdict({"merged": False, "state": "open", "draft": True, "mergeable": True,
                    "mergeable_state": "clean", "base": {"sha": "x" * 40}}, {"push": False})[0]
    print("контрпроверка: черновик без прав назван %s (ожидалось draft)" % both)
    return 0 if ok and both == "draft" else 1


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--selftest" in sys.argv:
        return selftest()
    if not TOK:
        print("ПРЕКРАТИНО: credential helper не вернул токен - без него permissions не видны")
        return 1
    code, repo = api("/repos/" + UPSTREAM)
    perms = (repo or {}).get("permissions", {}) if isinstance(repo, dict) else {}
    print("репо %s: HTTP %d, default_branch=%s, permissions=%s, has_issues=%s"
          % (UPSTREAM, code, repo.get("default_branch"),
             {k: perms.get(k) for k in ("admin", "maintain", "push", "triage")},
             repo.get("has_issues")))
    code, commits = api("/repos/%s/commits?per_page=5" % UPSTREAM)
    tip = commits[0]["sha"][:7] if isinstance(commits, list) and commits else "?"
    print("tip %s по API: HTTP %d, %s (%d коммитов в окне)"
          % (repo.get("default_branch"), code, tip, len(commits) if isinstance(commits, list) else 0))
    print("база серии %s %s tip базы" % (BASE, "совпадает с" if tip == BASE else "НЕ совпадает с"))
    code, prot = api("/repos/%s/branches/main/protection" % UPSTREAM)
    print("защита main: HTTP %d - %s" % (code, "нет доступа к эндпоинту для автора"
                                         if code in (403, 404) else json.dumps(prot)[:300]))
    findings = []
    for n in PRS:
        code, pr = api("/repos/%s/pulls/%d" % (UPSTREAM, n))
        if not isinstance(pr, dict) or "number" not in pr:
            findings.append("#%d: HTTP %d, объект не читается" % (n, code))
            continue
        kind, why = verdict(pr, perms)
        print("  #%d [%s] head=%s base=%s mergeable=%s state=%s -> причина: %s"
              % (n, kind, pr["head"]["sha"][:7], str(pr["base"]["sha"])[:7], pr.get("mergeable"),
                 pr.get("mergeable_state"), why))
        code2, coms = api("/repos/%s/issues/%d/comments?per_page=100&sort=created&direction=asc"
                          % (UPSTREAM, n))
        fresh = [c for c in coms if isinstance(coms, list) and c.get("created_at", "") > MY_LAST_WRITE]
        logins = sorted({c["user"]["login"] for c in coms}) if isinstance(coms, list) else []
        print("     комментарии: %d от %s, новее %s: %d%s"
              % (len(coms) if isinstance(coms, list) else 0, logins, MY_LAST_WRITE, len(fresh),
                 "" if not fresh else " <- ОТВЕТ: " + ", ".join(
                     "%s %s id=%s" % (c["user"]["login"], c["created_at"], c["id"]) for c in fresh)))
        if fresh:
            findings.append("#%d: %d новых комментариев после моей записи" % (n, len(fresh)))
        code3, revs = api("/repos/%s/pulls/%d/reviews" % (UPSTREAM, n))
        if isinstance(revs, list) and revs:
            print("     reviews: %s" % [(r["user"]["login"], r["state"], r["submitted_at"]) for r in revs])
    for n in (21,):
        code, iss = api("/repos/%s/issues/%d" % (UPSTREAM, n))
        code2, coms = api("/repos/%s/issues/%d/comments" % (UPSTREAM, n))
        fresh = [c for c in coms if isinstance(coms, list) and c.get("created_at", "") > MY_LAST_WRITE] \
            if isinstance(coms, list) else []
        print("  issue #%d: state=%s, комментариев %d, новее моей записи %d"
              % (n, iss.get("state") if isinstance(iss, dict) else "?",
                 len(coms) if isinstance(coms, list) else 0, len(fresh)))
        if fresh:
            findings.append("#%d: %d новых комментариев" % (n, len(fresh)))
    print("итог: новых ответов мейнтейнера %d" % len(findings))
    for f in findings:
        print("  ТРЕБУЕТ ВНИМАНИЯ: %s" % f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
