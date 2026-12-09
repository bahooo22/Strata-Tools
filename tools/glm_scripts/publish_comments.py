#!/usr/bin/env python3
"""Публикация комментариев и метаданных PR в GitHub от имени пользователя.

Токен берётся из `git credential fill` и не печатается. Перед отправкой каждый
текст проходит leakcheck --prose (rc 0 обязателен, rc 1/2 — отказ).

    python publish_comments.py comment <repo> <number> <file.md>
    python publish_comments.py pr-meta <repo> <number> <title.txt> <body.md>
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys
import urllib.request

LEAKCHECK = pathlib.Path(r"E:/eXample/Documents/Source/Github/leakcheck/leakcheck.py")


def token() -> str:
    p = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    if p.returncode != 0:
        raise SystemExit("credential fill rc=%d" % p.returncode)
    for line in p.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):]
    raise SystemExit("токен не найден в credential")


def scan(path: pathlib.Path) -> None:
    p = subprocess.run([sys.executable, "-X", "utf8", str(LEAKCHECK), "--prose", str(path)],
                       capture_output=True, text=True)
    print("leakcheck %s rc=%d: %s" % (path.name, p.returncode, p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""))
    if p.returncode != 0:
        raise SystemExit("текст не прошёл скан, отправка отменена")


def api(method: str, path: str, tok: str, payload: dict | None = None) -> dict:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request("https://api.github.com" + path, data=data, method=method,
                                 headers={"User-Agent": "bahooo22", "Accept": "application/vnd.github+json",
                                          "Authorization": "token " + tok,
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def main(argv: list[str]) -> int:
    if len(argv) < 2:
        print(__doc__)
        return 2
    cmd = argv[1]
    tok = token()
    if cmd == "comment":
        repo, number, file = argv[2], argv[3], pathlib.Path(argv[4])
        scan(file)
        body = file.read_text(encoding="utf-8")
        d = api("POST", f"/repos/{repo}/issues/{number}/comments", tok, {"body": body})
        print("comment id=%s url=%s" % (d["id"], d["html_url"]))
        return 0
    if cmd == "pr-meta":
        repo, number = argv[2], argv[3]
        title_f, body_f = pathlib.Path(argv[4]), pathlib.Path(argv[5])
        scan(title_f)
        scan(body_f)
        payload = {"title": title_f.read_text(encoding="utf-8").strip(),
                   "body": body_f.read_text(encoding="utf-8")}
        d = api("PATCH", f"/repos/{repo}/pulls/{number}", tok, payload)
        print("pr title=%r mergeable=%s" % (d["title"], d.get("mergeable")))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
