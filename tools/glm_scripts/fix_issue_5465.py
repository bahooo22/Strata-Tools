#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Чинит заглушку <PR_URL> в теле issues/5465 (Niko1221/Strata) на реальную ссылку #5467.

По умолчанию только готовит черновик тела (issue-5465-body-fixed.txt) и печатает замену.
С --post отправляет PATCH через api.github.com (токен из git credential fill, не печатает)
и перепроверяет тело после отправки. Меняется РОВНО одна заглушка, остальное байт-в-байт.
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
OLD = "Carried by PR <PR_URL> (branch pr-fa-mma)."
NEW = "Carried by PR #5467 (branch pr-fa-mma)."


def token():
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, timeout=20)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    return None


def main():
    post = "--post" in sys.argv
    body = json.loads((SESS / "issue-5465.json").read_text(encoding="utf-8"))["body"]
    if body.count(OLD) != 1:
        print("СТОП: ожидалась ровно одна заглушка, найдено %d" % body.count(OLD))
        return 2
    fixed = body.replace(OLD, NEW)
    out = SESS / "issue-5465-body-fixed.txt"
    out.write_text(fixed, encoding="utf-8")
    print("замена: %r -> %r" % (OLD, NEW))
    print("длина до/после: %d / %d (дельта %+d)" % (len(body), len(fixed), len(fixed) - len(body)))
    print("черновик: %s" % out)
    if not post:
        print("режим черновика: не отправлено. Запусти с --post после скана.")
        return 0
    tok = token()
    if not tok:
        print("СТОП: нет токена в git credential")
        return 3
    data = json.dumps({"body": fixed}).encode("utf-8")
    req = urllib.request.Request(API, data=data, method="PATCH",
                                 headers={"User-Agent": "strata-issue-fix",
                                          "Accept": "application/vnd.github+json",
                                          "Authorization": "Bearer " + tok})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            res = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print("HTTP %s: %s" % (e.code, e.read().decode("utf-8", "replace")[:300]))
        return 4
    ok = res.get("body") == fixed
    print("PATCH: state=%s, тело совпадает с исправленным: %s" % (res.get("state"), ok))
    print("заглушек <PR_URL> после: %d" % res.get("body", "").count("<PR_URL>"))
    return 0 if ok else 5


if __name__ == "__main__":
    sys.exit(main())