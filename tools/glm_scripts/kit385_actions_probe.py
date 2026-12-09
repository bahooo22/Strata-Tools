#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Безопасная проба: включены ли Actions в форке, НЕ запуская прогон.
#
# Дискриминатор - dispatch с заведомо несуществующим ref: прогон от него не может начаться
# (GitHub не находит ref), но код ответа и текст различают два состояния, которые иначе
# неразличимы: GET /actions/permissions отвечает «enabled: true» и там, где Actions отключены
# флагком GitHub (замер 12.11: 422 «Actions has been disabled for this repository»).
#
# Токен берётся из git credential fill и не печатается.
import json
import subprocess
import urllib.request

REPOS = {
    "bahooo22/Strata": ("kit-build.yml", None),
    "bahooo22/llama.cpp": ("kit-build-cuda.yml", None),
    "bahooo22/github_desktop": ("ci.yml", None),   # заведомо рабочий контрольный форк
}


def token():
    res = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\nusername=bahooo22\n\n",
                         capture_output=True, text=True)
    for line in res.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    raise SystemExit(f"ОТКАЗ: токен не получен (stderr={res.stderr.strip()[:160]})")


def req(method, url, tok, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "token " + tok,
        "Accept": "application/vnd.github+json",
        "User-Agent": "kit-actions-probe",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")[:20000]
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")[:300]
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


def main():
    tok = token()
    for repo, (wf, _) in REPOS.items():
        st, wl = req("GET", f"https://api.github.com/repos/{repo}/actions/workflows", tok)
        wid = None
        if isinstance(wl, str):
            try:
                for w in json.loads(wl).get("workflows", []):
                    if w["path"].endswith(wf):
                        wid = w["id"]
            except Exception:
                pass
        if not wid:
            print(f"{repo}: workflow {wf} не найден (rc={st}) - probes не было")
            continue
        st, body = req("POST", f"https://api.github.com/repos/{repo}/actions/workflows/{wid}/dispatches",
                       tok, {"ref": "definitely-not-a-branch-385", "inputs": {}})
        tag = "ОТКЛЮЧЕНЫ" if "disabled" in body.lower() else ("ref-ошибка => Actions РАБОТАЮТ" if st == 422 else "неизвестно")
        print(f"{repo}: POST dispatch(s несуществующий ref) rc={st} => {tag}")
        print(f"    {body[:220]}")


if __name__ == "__main__":
    main()
