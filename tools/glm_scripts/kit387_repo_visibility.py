#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Почему Actions отключены точечно: сравниваем видимость репозиториев и то, какие
# прогоны в них реально проходили. Приватный форк без оплаченных минут даёт ровно
# такой же «has been disabled», как и флаг модерации, а лечится по-разному.
import json
import subprocess
import urllib.request

REPOS = ["bahooo22/Strata", "bahooo22/llama.cpp", "bahooo22/github_desktop"]
UPSTREAM = {"bahooo22/Strata": "Niko1221/Strata", "bahooo22/llama.cpp": "ggml-org/llama.cpp"}


def token():
    res = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\nusername=bahooo22\n\n",
                         capture_output=True, text=True)
    for line in res.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    raise SystemExit("ОТКАЗ: токен не получен")


def get(url, tok):
    r = urllib.request.Request(url, headers={"Authorization": "token " + tok,
                                             "Accept": "application/vnd.github+json",
                                             "User-Agent": "kit-repo-visibility"})
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status, json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, {"error": e.read().decode()[:120]}


def main():
    tok = token()
    for repo in REPOS:
        st, d = get(f"https://api.github.com/repos/{repo}", tok)
        print(f"=== {repo} rc={st} ===")
        for k in ("private", "visibility", "fork", "archived", "disabled", "topics"):
            print(f"  {k:11} {d.get(k)}")
        par = d.get("parent", {}).get("full_name")
        print(f"  parent      {par} (ожидался {UPSTREAM.get(repo, '-')})")
        if par:
            pst, pd = get(f"https://api.github.com/repos/{par}", tok)
            print(f"  parent видимость rc={pst}: private={pd.get('private')} visibility={pd.get('visibility')} disabled={pd.get('disabled')}")
        rst, runs = get(f"https://api.github.com/repos/{repo}/actions/runs?per_page=1", tok)
        print(f"  последний прогон rc={rst}: всего={runs.get('total_count') if isinstance(runs, dict) else runs}")
        rl = runs.get("workflow_runs", [{}])[0] if isinstance(runs, dict) and runs.get("workflow_runs") else {}
        if rl:
            print(f"    #{rl.get('run_number')} {rl.get('name')} {rl.get('event')} {rl.get('created_at')} runner={rl.get('runner_name')}")


if __name__ == "__main__":
    main()
