"""Читает тела PR с токеном из credential helper (обход rate limit 60/час).

    python gh_read_pr.py <repo> <number> [--field body|title] [--grep <text>]

Печатает запрошенное поле или результат поиска подстроки; токен не выводится.
"""
from __future__ import annotations

import json
import subprocess
import sys
import urllib.request


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в credential helper")


def main() -> int:
    repo, num = sys.argv[1], sys.argv[2]
    field = "body"
    needle = None
    args = sys.argv[3:]
    i = 0
    while i < len(args):
        if args[i] == "--field":
            field = args[i + 1]
            i += 2
        elif args[i] == "--grep":
            needle = args[i + 1]
            i += 2
        else:
            i += 1
    req = urllib.request.Request(
        "https://api.github.com/repos/%s/pulls/%s" % (repo, num),
        headers={"Authorization": "token " + token(),
                 "Accept": "application/vnd.github+json",
                 "User-Agent": "strata-kit/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        pr = json.load(r)
    if needle is not None:
        text = json.dumps(pr, ensure_ascii=False)
        print("найдено" if needle in text else "НЕТ", ":", needle)
        return 0
    print(pr[field])
    return 0


if __name__ == "__main__":
    sys.exit(main())
