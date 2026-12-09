"""Дополняет тело PR #31850 номером ревизии ветки (токен из credential helper)."""
from __future__ import annotations

import json
import subprocess
import urllib.request

API = "https://api.github.com/repos/ggml-org/llama.cpp/pulls/31850"


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в credential helper")


def main() -> int:
    tok = token()
    req = urllib.request.Request(API, headers={"Authorization": "token " + tok,
                                               "Accept": "application/vnd.github+json",
                                               "User-Agent": "strata-kit/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        pr = json.load(r)
    body = pr["body"]
    if "Revision: 70d6f1b06" in body:
        print("ревизия уже указана")
        return 0
    body += ("\n\nRevision: 70d6f1b06 (`tests/test-cuda-upload-stream.cpp`: 255 copies over the 64-event"
             " ring, a checksum per iteration, 100 create/destroy leak passes; the file is editorconfig-clean).")
    req = urllib.request.Request(API, data=json.dumps({"body": body}).encode(), method="PATCH",
                                 headers={"Authorization": "token " + tok,
                                          "Accept": "application/vnd.github+json",
                                          "User-Agent": "strata-kit/1.0",
                                          "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        res = json.load(r)
    print("обновлено:", res["html_url"], "len", len(res["body"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
