# -*- coding: utf-8 -*-
"""Меряет состояние форка на GitHub: его PR, релизы, список workflow и историю прогонов по событиям.

Нужно потому, что позиция «Фаза 4: публикация релиза форка по тегу» висит незакрытой, а память asserts
«tag-путь проверен целиком, rc=0, 6 пакетов» без носителя. Память не может быть меркой: здесь снимаются
фактические прогоны Actions форка - какие workflow существуют, на каких событиях (push/_dispatch/release/
tag) они шли, чем закончились, сколько артефактов в каждом, и есть ли релиз и тег v1.1.0 на remote.
Отдельно PR форка: задача «открыть PR в main форка» закрывалась упоминанием #103, живой статус надо снять.

Канал - urllib + токен из `git credential fill` внутри скрипта; токен не печатается, редиректов нет.

Запуск: python xsw_fork_actions_prs_2026-11-29.py [--selftest]
Только чтение, ни одного POST/PATCH.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
FORK = "bahooo22/xswitcher"
ME = "bahooo22"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_TOK = None


def token():
    global _TOK
    if _TOK is None:
        out = subprocess.run(["git", "credential", "fill"],
                             input="protocol=https\nhost=github.com\n\n",
                             capture_output=True, text=True).stdout
        _TOK = next((l.split("=", 1)[1] for l in out.splitlines() if l.startswith("password=")), "")
    return _TOK


def api(path):
    req = urllib.request.Request(API + "/" + path.lstrip("/"),
                                 headers={"User-Agent": "xsw-fork-state/1.0",
                                          "Accept": "application/vnd.github+json"})
    tok = token()
    if tok:
        req.add_header("Authorization", "token " + tok)
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=90) as r:
            return r.status, json.loads(r.read().decode("utf-8", "replace") or "null")
    except urllib.error.HTTPError as e:
        return e.code, (e.read().decode("utf-8", "replace") or "")[:200]
    except Exception as e:
        return 0, "%s: %s" % (type(e).__name__, str(e)[:160])


def prs_block():
    print("=== PR в форке %s ===" % FORK)
    code, rows = api("repos/%s/pulls?state=all&per_page=50&sort=updated&direction=desc" % FORK)
    if code != 200:
        print("  ОТКАЗ HTTP %s %s" % (code, str(rows)[:100]))
        return
    for r in rows:
        print("  #%d [%s] merged=%s draft=%s base=%s head=%s upd=%s | %s"
              % (r.get("number"), r.get("state"), r.get("merged_at") is not None, r.get("draft"),
                 (r.get("base") or {}).get("ref"), ((r.get("head") or {}).get("sha") or "")[:7],
                 (r.get("updated_at") or "")[:16], (r.get("title") or "")[:78]))
    print("  всего записей PR: %d" % len(rows))


def releases_block():
    print("\n=== релизы и теги форка ===")
    code, rel = api("repos/%s/releases?per_page=20" % FORK)
    if code != 200:
        print("  ОТКАЗ HTTP %s %s" % (code, str(rel)[:100]))
    else:
        print("  релизов: %d" % len(rel))
        for r in rel:
            print("    %-10s tag=%s draft=%s prerelease=%s created=%s ассетов=%d | %s"
                  % ("", r.get("tag_name"), r.get("draft"), r.get("prerelease"),
                     (r.get("created_at") or "")[:16], len(r.get("assets") or []),
                     (r.get("name") or "")[:50]))
    code, tags = api("repos/%s/tags?per_page=30" % FORK)
    if code == 200:
        print("  теги: %s" % ", ".join("%s@%s" % (t.get("name"), (t.get("commit") or {}).get("sha", "")[:7])
                                       for t in tags))


def workflows_block():
    print("\n=== workflow-файлы форка ===")
    code, wf = api("repos/%s/actions/workflows?per_page=50" % FORK)
    if code != 200:
        print("  ОТКАЗ HTTP %s %s" % (code, str(wf)[:100]))
        return []
    ids = []
    for w in wf.get("workflows", []):
        print("  %-16s state=%-10s path=%s runs=%s updated=%s"
              % (w.get("name"), w.get("state"), w.get("path"), w.get("run_count"),
                 (w.get("updated_at") or "")[:16]))
        ids.append((w.get("id"), w.get("name"), w.get("path")))
    return ids


def runs_block(ids):
    print("\n=== прогоны: группировка по workflow/событию/ветке ===")
    code, runs = api("repos/%s/actions/runs?per_page=100" % FORK)
    if code != 200:
        print("  ОТКАЗ HTTP %s %s" % (code, str(runs)[:100]))
        return
    rows = runs.get("workflow_runs") or []
    print("  записей в снимке: %d (всего по репо: %s)" % (len(rows), runs.get("total_count")))
    groups = {}
    for r in rows:
        key = (r.get("name"), r.get("event"), r.get("head_branch"))
        g = groups.setdefault(key, {"n": 0, "last": "", "concl": {}, "sha": ""})
        g["n"] += 1
        if (r.get("created_at") or "") > g["last"]:
            g["last"], g["sha"] = r.get("created_at", ""), (r.get("head_sha") or "")[:7]
        g["concl"][r.get("conclusion")] = g["concl"].get(r.get("conclusion"), 0) + 1
    for (name, event, branch), g in sorted(groups.items(), key=lambda kv: kv[1]["last"]):
        print("  %-14s %-17s %-24s n=%-3d last=%s sha=%s %s"
              % (name, event, (branch or "")[:24], g["n"], g["last"][:16], g["sha"], g["concl"]))

    print("\n=== артефакты у последних прогонов release и ci ===")
    for want in ("release", "ci"):
        sel = [r for r in rows if r.get("name") == want]
        if not sel:
            print("  %s: прогонов в снимке нет" % want)
            continue
        r = max(sel, key=lambda x: x.get("created_at") or "")
        code, art = api("repos/%s/actions/runs/%s/artifacts?per_page=50" % (FORK, r.get("id")))
        names = [a.get("name") for a in (art.get("artifacts") or [])] if code == 200 else ["ОТКАЗ %s" % code]
        print("  %-8s run=%s event=%s branch=%s created=%s conclusion=%s артефактов=%d: %s"
              % (want, r.get("id"), r.get("event"), (r.get("head_branch") or "")[:20],
                 (r.get("created_at") or "")[:16], r.get("conclusion"), len(names),
                 ", ".join(str(n)[:28] for n in names[:8])))

    print("\n=== прогоны на main (после фикса release.yml) ===")
    code, mr = api("repos/%s/commits/main" % FORK)
    main_sha = (mr.get("sha") or "")[:7] if code == 200 else "?"
    print("  tip main в форке: %s" % main_sha)
    for sha in (main_sha, "d144173", "481d8f5"):
        if sha in ("?", ""):
            continue
        code, cs = api("repos/%s/commits/%s/check-suites" % (FORK, sha))
        if code != 200:
            print("  %s: check-suites HTTP %s" % (sha, code))
            continue
        suits = [(s.get("workflow_run") or {}).get("name") or s.get("name") for s in (cs if isinstance(cs, list) else [])]
        print("  %s: наборов проверок %d -> %s" % (sha, len(suits), ", ".join(map(str, suits[:6]))))


def selftest() -> int:
    """Контрпроверка: группировка обязана различать успех и отказ и не терять вторую ветку."""
    rows = [{"name": "ci", "event": "push", "head_branch": "a", "conclusion": "success",
             "created_at": "2026-11-27T01:00:00Z", "head_sha": "1111111"},
            {"name": "ci", "event": "push", "head_branch": "b", "conclusion": "failure",
             "created_at": "2026-11-28T01:00:00Z", "head_sha": "2222222"},
            {"name": "ci", "event": "release", "head_branch": "a", "conclusion": "success",
             "created_at": "2026-11-29T01:00:00Z", "head_sha": "3333333"}]
    groups = {}
    for r in rows:
        key = (r.get("name"), r.get("event"), r.get("head_branch"))
        g = groups.setdefault(key, {"n": 0, "last": "", "concl": {}, "sha": ""})
        g["n"] += 1
        if (r.get("created_at") or "") > g["last"]:
            g["last"], g["sha"] = r.get("created_at", ""), (r.get("head_sha") or "")[:7]
        g["concl"][r.get("conclusion")] = g["concl"].get(r.get("conclusion"), 0) + 1
    ok = (len(groups) == 3
          and groups[("ci", "push", "b")]["concl"] == {"failure": 1}
          and groups[("ci", "release", "a")]["sha"] == "3333333")
    print("контрпроверка: групп %d (ожидалось 3), отказ ветки b сохранён, релизное событие отдельно -> %s"
          % (len(groups), ok))
    print("итог: %s" % ("мерка живая" if ok else "МЕРКА ЛОЖНАЯ"))
    return 0 if ok else 1


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if "--selftest" in sys.argv:
        return selftest()
    print("форк: %s (авторизован как %s)" % (FORK, ME))
    prs_block()
    releases_block()
    ids = workflows_block()
    runs_block(ids)
    return 0


if __name__ == "__main__":
    sys.exit(main())
