#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Попытка включить Actions в форках ровно тем значением, которое там уже прочитано.
#
# Зачем: GET /actions/permissions отвечает enabled:true, а POST dispatch отвечает
# «Actions has been disabled for this repository» (замер 12.11 и 13.11). Эти два ответа
# противоречат друг другу, и противоречие надо разрешить действием, а не догадкой:
# PUT тем же значением - безобидная запись (ничего не сужается), а её результат различает
# «переключатель пользовательский, я его не нашла» и «флаг на стороне GitHub, нужен Support».
#
# Порядок для каждого репозитория: snapshot (GET) -> PUT теми же полями -> GET после ->
# безопасная проба dispatch с несуществующим ref (прогон от неё не стартует).
import json
import subprocess
import sys
import urllib.request

REPOS = [("bahooo22/Strata", "kit-build.yml"),
         ("bahooo22/llama.cpp", "kit-build-cuda.yml")]


def token():
    res = subprocess.run(["git", "credential", "fill"],
                         input="protocol=https\nhost=github.com\nusername=bahooo22\n\n",
                         capture_output=True, text=True)
    for line in res.stdout.splitlines():
        if line.startswith("password="):
            return line[len("password="):].strip()
    raise SystemExit(f"ОТКАЗ: токен не получен (stderr={res.stderr.strip()[:160]})")


def call(method, url, tok, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    r = urllib.request.Request(url, data=data, method=method, headers={
        "Authorization": "token " + tok,
        "Accept": "application/vnd.github+json",
        "User-Agent": "kit-actions-enable",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
    })
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8", "replace")
    except Exception as e:
        return None, f"{type(e).__name__}: {e}"


def perm(repo, tok):
    st, body = call("GET", f"https://api.github.com/repos/{repo}/actions/permissions", tok)
    try:
        return st, json.loads(body)
    except Exception:
        return st, body[:200]


def workflow_id(repo, wf, tok):
    st, body = call("GET", f"https://api.github.com/repos/{repo}/actions/workflows", tok)
    try:
        for w in json.loads(body).get("workflows", []):
            if w["path"].endswith(wf):
                return w["id"]
    except Exception:
        pass
    return None


def main():
    tok = token()
    for repo, wf in REPOS:
        print(f"=== {repo} ===")
        st, before = perm(repo, tok)
        print(f"  snapshot rc={st}: {json.dumps(before, ensure_ascii=False)}")
        if not isinstance(before, dict):
            print("  ПРОПУСК: состояние не прочитано - писать нечего")
            continue
        payload = {"enabled": bool(before.get("enabled", True)),
                   "allowed_actions": before.get("allowed_actions", "all"),
                   "sha_pinning_required": bool(before.get("sha_pinning_required", False))}
        st, body = call("PUT", f"https://api.github.com/repos/{repo}/actions/permissions", tok, payload)
        print(f"  PUT rc={st} payload={json.dumps(payload)} ответ={body[:160]!r}")
        st, after = perm(repo, tok)
        print(f"  GET после rc={st}: {json.dumps(after, ensure_ascii=False)}")
        print(f"  изменилось: {before != after}")
        wid = workflow_id(repo, wf, tok)
        if not wid:
            print(f"  ПРОПУСК пробы: workflow {wf} не найден")
            continue
        st, body = call("POST", f"https://api.github.com/repos/{repo}/actions/workflows/{wid}/dispatches",
                        tok, {"ref": "definitely-not-a-branch-386", "inputs": {}})
        verdict = ("ОТКЛЮЧЕНЫ на стороне GitHub" if "has been disabled" in body
                   else "Actions РАБОТАЮТ (ref-ошибка)" if "No ref found" in body
                   else f"неизвестная причина rc={st}")
        print(f"  проба dispatch rc={st} => {verdict}")
        print(f"    {body[:200]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
