"""Съёмка состояния workflow-файла сборки llama.cpp в публичном форке.

    python -X utf8 E:/tmp/kit388_llama_fork_workflow_probe_2026-11-13.py

Меряются три независимые вещи, и все три печатаются с HTTP-кодом, потому что выводы
разные: (1) дефолтная ветка форка, (2) есть ли файл kit-build-cuda.yml на дефолтной ветке
и какого он размера, (3) зарегистрирован ли workflow списком Actions вообще. Ответ читается
сырым urllib, а не пересказом модели; код 404 означает «файла нет», а не «прогон не удался».
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/llama.cpp"
WF = ".github/workflows/kit-build-cuda.yml"
REFS = ["master", "kit-all-sync"]


def get(url: str):
    r = urllib.request.Request(url, headers={
        "User-Agent": "strata-harness/1.0",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    try:
        with urllib.request.urlopen(r, timeout=60) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:200]
    except Exception as e:
        return -1, "%s: %s" % (type(e).__name__, e)


def main() -> int:
    bad = 0
    st, body = get("%s/repos/%s" % (API, REPO))
    if st != 200:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: repos HTTP %s %s" % (st, body[:120]))
        return 2
    repo = json.loads(body)
    default_branch = repo.get("default_branch")
    print("дефолтная ветка форка: %s  (HTTP %s)" % (default_branch, st))

    for ref in REFS:
        st, body = get("%s/repos/%s/contents/%s?ref=%s" % (API, REPO, WF, ref))
        if st == 200:
            f = json.loads(body)
            print("  %-14s файл есть: size=%d  sha=%s" % (ref, f["size"], f["sha"][:9]))
        elif st == 404:
            print("  %-14s файла НЕТ (HTTP 404)" % ref)
            if ref == default_branch:
                bad += 1
        else:
            print("  %-14s ПРОВЕРКА НЕ СОСТОЯЛАСЬ: HTTP %s %s" % (ref, st, body[:120]))
            return 2

    st, body = get("%s/repos/%s/actions/workflows?per_page=100" % (API, REPO))
    if st != 200:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: workflows HTTP %s" % st)
        return 2
    wfs = json.loads(body).get("workflows", [])
    print("всего workflow в списке Actions: %d" % len(wfs))
    found = [w for w in wfs if "kit" in (w.get("name") or "").lower()
             or "cuda" in (w.get("name") or "").lower()]
    if not found:
        print("  ни один kit/cuda workflow в список не попал - в UI его нет")
        bad += 1
    for w in found:
        print("  id=%s name=%r state=%s path=%s"
              % (w.get("id"), w.get("name"), w.get("state"), w.get("path")))

    print("ИТОГ: расхождений=%d" % bad)
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
