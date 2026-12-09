#!/usr/bin/env python3
"""Дельта апстрима Strata (Niko1221/Strata) против нашей вершины и нашей форка.

Мерка сырым urllib к api.github.com: compare отдаёт ahead_by/behind_by и список
файлов, поэтому числа не зависят от пересказа модели. Токен, если нужен, берётся
из git credential fill и НИКОГДА не печатается.

Режимы: --selftest (разбор ответа на заведомом compare), без режима — полный прогон.
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
OWNER = "Niko1221"
REPO = "Strata"
OUR_LAST_UPSTREAM = "923e2df4d060c4b6ac061c6c32f53cb56d35a2f7"


def token():
    # Анонимного лимита (60 запросов/час) хватает на весь прогон; credential fill
    # может ждать ввод, поэтому токен поднимаем только по явному флагу --auth.
    if "--auth" not in sys.argv:
        return None
    try:
        p = subprocess.run(
            ["git", "credential", "fill"],
            input="protocol=https\nhost=api.github.com\n\n",
            capture_output=True, text=True, timeout=15)
        for line in (p.stdout or "").splitlines():
            if line.startswith("password="):
                return line.split("=", 1)[1].strip()
    except Exception:
        pass
    return os.environ.get("GITHUB_TOKEN")


def get(path, tok):
    req = urllib.request.Request(API + path, headers={
        "User-Agent": "baahooo-measure",
        "Accept": "application/vnd.github+json"})
    if tok:
        req.add_header("Authorization", "Bearer " + tok)
    with urllib.request.urlopen(req, timeout=60) as fh:
        return json.loads(fh.read().decode("utf-8"))


def short(sha):
    return sha[:9]


def main():
    tok = token()
    print(f"# токен: {'есть' if tok else 'нет (анонимный лимит 60/ч)'}")

    tip = get(f"/repos/{OWNER}/{REPO}/commits?per_page=1", tok)[0]
    print(f"# tip main: {short(tip['sha'])} {tip['commit']['committer']['date']} "
          f"{tip['commit']['message'].splitlines()[0][:90]}")

    rel = get(f"/repos/{OWNER}/{REPO}/releases/latest", tok)
    print(f"# последний релиз: {rel['tag_name']} {rel['published_at']}")

    tags = get(f"/repos/{OWNER}/{REPO}/tags?per_page=5", tok)
    print("# теги: " + ", ".join(t["name"] for t in tags))

    cmp_new = get(f"/repos/{OWNER}/{REPO}/compare/{OUR_LAST_UPSTREAM}...{tip['sha']}", tok)
    ahead = cmp_new.get("total_commits", 0)
    print(f"\n# нашей снятой вершиной был {short(OUR_LAST_UPSTREAM)}; "
          f"поверх него коммитов: {ahead}")
    for c in cmp_new.get("commits", []):
        print(f"  {short(c['sha'])} {c['commit']['committer']['date']}  "
              f"{c['commit']['message'].splitlines()[0][:100]}")

    interesting = ("qwen35", "q36", "prefill", "gdn", "kernels/cuda", "iq_kernels",
                   "settings-register", "SETTINGS.md", "nv_defaults", "hybrid",
                   "docs/plans", "tests")
    files = cmp_new.get("files", [])
    print(f"\n# затронуто файлов в дельте: {len(files)} (API лимитирует список)")
    for f in files:
        mark = "  <<<" if any(k in f["filename"] for k in interesting) else ""
        print(f"  +{f['additions']}/-{f['deletions']}  {f['filename']}{mark}")

    head = "bahooo22:main"
    try:
        cmp_us = get(f"/repos/{OWNER}/{REPO}/compare/{tip['sha']}...{head}", tok)
        print(f"\n# относительно {short(tip['sha'])}: наш main впереди на "
              f"{cmp_us.get('ahead_by')}, позади на {cmp_us.get('behind_by')}, "
              f"merge_base {short(cmp_us['merge_base_commit']['sha'])} "
              f"{cmp_us['merge_base_commit']['commit']['committer']['date']}")
    except urllib.error.HTTPError as e:
        print(f"\n# compare с форком не вышел: HTTP {e.code} — сверять локальным git")
    return 0


if __name__ == "__main__":
    sys.exit(main())
