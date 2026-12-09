"""Печатает тела опубликованных комментариев со скриптами (последние по каждому PR)."""
from __future__ import annotations

import json
import subprocess
import urllib.request


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля")


def main() -> int:
    tok = token()
    for n in (5467, 5468):
        req = urllib.request.Request(
            "https://api.github.com/repos/Niko1221/Strata/issues/%d/comments" % n,
            headers={"Authorization": "token " + tok, "Accept": "application/vnd.github+json",
                     "User-Agent": "strata-kit/1.0"})
        with urllib.request.urlopen(req, timeout=60) as r:
            comments = json.load(r)
        found = [c for c in comments if "Measurement scripts" in c["body"]]
        if not found:
            print("=== #%d: комментарий не найден" % n)
            continue
        c = found[-1]
        print("=" * 20, "#%d  %s" % (n, c["html_url"]))
        print(c["body"])
        print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
