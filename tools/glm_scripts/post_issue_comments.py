"""Публикует комментарии к issues из glm/2026-11-05_session/issues-comments.md.

    python post_issue_comments.py [--dry-run]

Берёт секции "## #N — ..." (первая строка — заголовок, дальше текст до следующей секции)
и POST-ит их в Niko1221/Strata. Токен — из git credential helper, не печатается.
"""
from __future__ import annotations

import json
import pathlib
import re
import subprocess
import sys
import urllib.error
import urllib.request

SRC = pathlib.Path(r"E:\eXample\Documents\Source\Github\_work_with_llm\glm\2026-11-05_session\issues-comments.md")
API = "https://api.github.com"


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в credential helper")


def parse() -> list[tuple[int, str]]:
    text = SRC.read_text(encoding="utf-8")
    parts = re.split(r"^## #(\d+) — .*$", text, flags=re.M)
    out = []
    for i in range(1, len(parts), 2):
        num = int(parts[i])
        body = parts[i + 1].strip()
        body = re.sub(r"^\(заполняется.*?\)$", "", body, flags=re.M).strip()
        if body:
            out.append((num, body))
    return out


def main() -> int:
    dry = "--dry-run" in sys.argv
    tok = token()
    for num, body in parse():
        if dry:
            print("[dry] #%d: %d символов" % (num, len(body)))
            continue
        req = urllib.request.Request(
            "%s/repos/Niko1221/Strata/issues/%d/comments" % (API, num),
            data=json.dumps({"body": body}).encode(), method="POST",
            headers={"Authorization": "token " + tok, "Accept": "application/vnd.github+json",
                     "User-Agent": "strata-kit/1.0", "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                res = json.load(r)
            print("комментарий #%d: %s" % (num, res["html_url"]))
        except urllib.error.HTTPError as e:
            print("ошибка #%d: HTTP %s %s" % (num, e.code, e.read().decode("utf-8", "replace")[:300]))
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
