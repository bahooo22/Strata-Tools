#!/usr/bin/env python3
"""Что сейчас видит человек на странице релиза kit-2026-11-13.

Мерка читает name, body, флаг черновика и список ассетов. Нужно это до публикации:
ссылка, которую пользователь отдаёт вовне, обязана содержать внятное описание и
понятное имя файла, а не пустое тело. Коды: 0 - снято, 2 - проверка не состоялась.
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


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    req = urllib.request.Request("%s/repos/%s/releases/tags/%s" % (API, REPO, TAG), headers={
        "User-Agent": "release-body", "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + tok})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            rel = json.loads(r.read())
    except urllib.error.HTTPError as e:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: HTTP %s" % e.code)
        return 2
    print("id=%s  tag=%s  name=%r" % (rel["id"], rel["tag_name"], rel.get("name")))
    print("target=%s  sha=%s  draft=%s  prerelease=%s  published=%s"
          % ((rel.get("target_commitish") or ""), (rel.get("target_commitish") or "")[:9],
             rel.get("draft"), rel.get("prerelease"), rel.get("published_at")))
    body = rel.get("body") or ""
    print("body: символов=%d строк=%d" % (len(body), body.count("\n") + 1 if body else 0))
    print(body if body.strip() else "  (тело пустое)")
    assets = rel.get("assets") or []
    print("ассетов=%d" % len(assets))
    for a in assets:
        print("   %s байт=%s state=%s  %s" % (a["name"], a["size"], a["state"],
                                              a.get("browser_download_url")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
