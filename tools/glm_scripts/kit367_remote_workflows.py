"""Какие workflow-файлы лежат на удалённых ветках форков и какой в них GGML_PIN.

    python -X utf8 E:/tmp/kit367_remote_workflows.py

Токен из credential helper, не печатается. Читает raw.githubusercontent (публичный доступ)
и API default-веток; печатает длину пина, потому что короткий пин краснит ногу до компиляции.
"""
from __future__ import annotations

import json
import re
import subprocess
import urllib.error
import urllib.request

UA = {"User-Agent": "strata-harness/1.0", "Accept": "application/vnd.github+json"}


def token() -> str:
    out = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1]
    raise SystemExit("нет пароля в credential helper")


def raw(url: str):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:
        return -1, "%s: %s" % (type(e).__name__, e)


def api(tok: str, url: str):
    req = urllib.request.Request(url, headers=dict(UA, Authorization="Bearer " + tok))
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:160]


def main() -> int:
    tok = token()
    targets = [
        ("bahooo22/Strata", "main", ".github/workflows/kit-build.yml"),
        ("bahooo22/Strata", "main", ".github/workflows/kit-release.yml"),
        ("bahooo22/llama.cpp", "master", ".github/workflows/kit-build-cuda.yml"),
        ("bahooo22/llama.cpp", "kit-all-sync", ".github/workflows/kit-build-cuda.yml"),
    ]
    for repo, branch, path in targets:
        url = "https://raw.githubusercontent.com/%s/%s/%s" % (repo, branch, path)
        rc, body = raw(url)
        if rc != 200:
            print("  %-24s %-14s %-44s HTTP %s" % (repo.split('/')[1], branch, path.split('/')[-1], rc))
            continue
        pins = re.findall(r"^\s*(GGML_PIN|LLAMA_REF|STRATA_REF|CUDA_VERSION)\s*:\s*'([^']*)'", body, re.M)
        head = body.splitlines()[0][:40]
        print("  %-24s %-14s %-28s OK %s Б  %s" % (repo.split('/')[1], branch, path.split('/')[-1],
                                                   len(body), pins))
        for name, val in pins:
            if name == "GGML_PIN":
                print("      %s len=%d %s" % (name, len(val), "40-значный" if len(val) == 40 else "КОРОТКИЙ -> красная нога"))
    print("== default-ветки и списки workflow-файлов на них")
    for repo in ("bahooo22/Strata", "bahooo22/llama.cpp"):
        rc, d = api(tok, "https://api.github.com/repos/%s" % repo)
        print("  %s default=%s" % (repo, d.get("default_branch") if rc == 200 else "HTTP %s" % rc))
        rc, d = api(tok, "https://api.github.com/repos/%s/contents/.github/workflows?ref=%s"
                    % (repo, (d.get("default_branch") if rc == 200 else "main")))
        if rc == 200:
            print("     файлы: %s" % ", ".join(sorted(x["name"] for x in d)))
        else:
            print("     contents HTTP %s %s" % (rc, str(d)[:120]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
