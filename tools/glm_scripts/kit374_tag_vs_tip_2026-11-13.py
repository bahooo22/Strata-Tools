#!/usr/bin/env python3
"""Чем tip main отличается от дерева, на которое указывает тег kit-2026-11-13.

Зачем: ассет релиза обязан соответствовать коду релиза. Релизный прогон события release
исполняет workflow ИЗ ТОЙ ревизии, на которую указывает тег, - и именно поэтому падение
43415264688 (гейт без GH_REPO) не могло быть починено «на лету». Мера отвечает, сколько
коммитов и какие файлы делят тег от tip, и попадает ли сюда правка автоматики.

Коды: 0 - сравнение снято; 2 - проверка не состоялась.
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
TAG = "kit-2026-11-13"


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=30)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    return None


def get(url, tok):
    req = urllib.request.Request(url, headers={
        "User-Agent": "tag-vs-tip", "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + tok})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    st, body = get("%s/repos/%s/git/ref/tags/%s" % (API, REPO, TAG), tok)
    if st != 200:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: ref тега HTTP %s" % st)
        return 2
    ref = json.loads(body)["object"]
    tag_sha = ref["sha"][:9]
    print("тег %s -> %s (тип %s)" % (TAG, tag_sha, ref["type"]))
    st, body = get("%s/repos/%s/commits?per_page=1" % (API, REPO), tok)
    if st != 200:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: tip HTTP %s" % st)
        return 2
    tip = json.loads(body)[0]
    print("tip main -> %s  %s  %s" % (tip["sha"][:9], tip["commit"]["committer"]["date"],
                                      tip["commit"]["message"].splitlines()[0]))
    st, body = get("%s/repos/%s/compare/%s...%s" % (API, REPO, tag_sha, tip["sha"]), tok)
    if st not in (200, 204):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: compare HTTP %s" % st)
        return 2
    c = json.loads(body)
    print("\nкоммитов между тегом и tip: %s  (status=%s)" % (c.get("total_commits"), c.get("status")))
    files = c.get("files") or []
    print("файлов изменено (показано): %d из %s" % (len(files), c.get("total_changes")))
    ci = [f for f in files if f["filename"].startswith(".github/workflows/")]
    kit = [f for f in files if f["filename"].startswith("packaging/kit/")]
    print("\n-- автоматика (.github/workflows): %d" % len(ci))
    for f in ci:
        print("   %-46s +%d/-%d" % (f["filename"], f["additions"], f["deletions"]))
    print("-- комплект (packaging/kit): %d" % len(kit))
    for f in kit:
        print("   %-46s +%d/-%d" % (f["filename"], f["additions"], f["deletions"]))
    print("-- остальные:")
    for f in files:
        if f not in ci and f not in kit:
            print("   %-46s +%d/-%d" % (f["filename"], f["additions"], f["deletions"]))
    for n, cc in enumerate((c.get("commits") or [])[:40], 1):
        print("   %2d %s %s" % (n, cc["sha"][:9],
                                cc["commit"]["message"].splitlines()[0][:78]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
