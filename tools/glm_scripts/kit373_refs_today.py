"""Какие refs сдвинулись в форках сегодня и содержит ли они наши незапушенные locally коммиты.

    python -X utf8 E:/tmp/kit373_refs_today.py

Токен из credential helper, не печатается. Для каждой ветки печатает sha, date+author commitа
и сверяет с локальными tips. Отвечает на вопрос «кто именно пушил 22:42/23:15» и
«дошёл ли пин-фикс до remote».
"""
from __future__ import annotations

import json
import subprocess
import urllib.error
import urllib.request

ENGINE = r"C:\Projects\Strata-3060Ti\engine"
LLAMA = r"C:\Projects\Strata-3060Ti\llama.cpp"
REPOS = [("bahooo22/Strata", ENGINE, ["main", "fa-mma", "gdn-step0", "super-chunk", "sync-upstream",
                                     "pr-serve-oom-mib", "pr-fa-mma", "pr-super-chunk", "q8-kv"]),
         ("bahooo22/llama.cpp", LLAMA, ["master", "kit-all-sync", "h2d-hooks-head",
                                        "pr-h2d-event-lifetime"])]


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в credential helper")


def call(tok: str, url: str):
    req = urllib.request.Request(url, headers={
        "User-Agent": "strata-harness/1.0",
        "Accept": "application/vnd.github+json",
        "Authorization": "Bearer " + tok,
    })
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:180]


def local_sha(repo: str, ref: str) -> str:
    p = subprocess.run(["git", "-C", repo, "rev-parse", "--verify", ref],
                       capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else "-"


def main() -> int:
    tok = token()
    for repo, path, refs in REPOS:
        print("== %s" % repo)
        rc, branches = call(tok, "https://api.github.com/repos/%s/branches?per_page=100" % repo)
        if rc != 200:
            print("   branches HTTP %s" % rc)
            continue
        remote = {b["name"]: b["commit"]["sha"] for b in branches}
        for ref in refs:
            rsha = remote.get(ref, "НЕТ НА REMOTE")
            lsha = local_sha(path, ref)
            mark = "совпадает" if rsha[:10] == lsha[:10] else "РАЗЛИЧАЕТСЯ"
            extra = ""
            if rsha != "НЕТ НА REMOTE":
                rc, c = call(tok, "https://api.github.com/repos/%s/commits/%s" % (repo, rsha))
                if rc == 200:
                    extra = "  commit %s  %s" % (
                        c["commit"]["author"]["date"], c["commit"]["message"].splitlines()[0][:58])
            print("   %-24s remote %s local %s %s%s" % (ref, rsha[:10], lsha[:10], mark, extra))
        if repo.endswith("Strata"):
            url = ("https://raw.githubusercontent.com/%s/main/"
                   ".github/workflows/kit-build.yml" % repo)
            body = urllib.request.urlopen(urllib.request.Request(
                url, headers={"User-Agent": "strata-harness/1.0"}), timeout=40).read().decode()
            has_full = "3cf03257f219afbe7334045ff7c6a06ac68c627d" in body
            print("   пин полной длины на remote main: %s" % ("есть" if has_full else "НЕТ"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
