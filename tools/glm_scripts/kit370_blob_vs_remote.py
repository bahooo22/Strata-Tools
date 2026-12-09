"""Природа расхождения remote vs рабочий каталог: EOL-конверсия или реальный сдвиг содержимого.

    python -X utf8 E:/tmp/kit370_blob_vs_remote.py

Сравнивает три числа: sha256 blob из HEAD, sha256 blob из origin/main и sha256 ответа
raw.githubusercontent, плюс sha256 файла на диске. Если blob HEAD == blob origin/main == remote,
а диск отличается - это конверсия переносов (core.autocrlf / .gitattributes), а не drifted контент.
"""
from __future__ import annotations

import hashlib
import subprocess
import urllib.error
import urllib.request
import os

ENGINE = r"C:\Projects\Strata-3060Ti\engine"
PATHS = ["packaging/kit/ci/patch-markers.json",
         "packaging/kit/ci/verify_zip.sh",
         "packaging/kit/START.bat"]


def blob(rev: str, path: str) -> bytes:
    p = subprocess.run(["git", "-C", ENGINE, "show", "%s:%s" % (rev, path)],
                       capture_output=True)
    if p.returncode != 0:
        raise SystemExit("git show %s:%s rc=%d %s" % (rev, path, p.returncode,
                                                     p.stderr.decode("utf-8", "replace")[:200]))
    return p.stdout


def remote(path: str) -> bytes:
    req = urllib.request.Request("https://raw.githubusercontent.com/bahooo22/Strata/main/" + path,
                                 headers={"User-Agent": "strata-harness/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise SystemExit("HTTP %s на %s" % (e.code, path))


def s(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()[:12]


def main() -> int:
    print("core.autocrlf = %s" % subprocess.run(
        ["git", "-C", ENGINE, "config", "--get", "core.autocrlf"],
        capture_output=True, text=True).stdout.strip())
    for p in PATHS:
        b_head = blob("HEAD", p)
        b_origin = blob("origin/main", p)
        b_remote = remote(p)
        with open(os.path.join(ENGINE, *p.split("/")), "rb") as f:
            b_disk = f.read()
        print("  %s" % p)
        print("    HEAD %s | origin/main %s | remote %s | disk %s"
              % (s(b_head), s(b_origin), s(b_remote), s(b_disk)))
        crlf_disk = b_disk.count(b"\r\n")
        crlf_head = b_head.count(b"\r\n")
        print("    CRLF: disk=%d HEAD=%d | LF disk=%d HEAD=%d | размер disk=%d HEAD=%d"
              % (crlf_disk, crlf_head, b_disk.count(b"\n"), b_head.count(b"\n"),
                 len(b_disk), len(b_head)))
        same_norm = b_disk.replace(b"\r\n", b"\n") == b_head.replace(b"\r\n", b"\n")
        print("    после нормализования переносов диск == HEAD: %s" % same_norm)
        print("    remote == HEAD blob: %s" % (b_remote == b_head))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
