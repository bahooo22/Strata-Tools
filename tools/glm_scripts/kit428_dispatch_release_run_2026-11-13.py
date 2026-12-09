#!/usr/bin/env python3
"""Запуск release-прогона комплекта с тегом релиза (по требованию, не при пуше).

Зачем: доказательство автоматической публикации (#357) требует, чтобы шаг «Публикация ассетом
релиза» реально исполнился. Он исполняется только при непустом KIT_TAG, а значение входа REST не
отдаётся и видно лишь в журнале завершённого job. Если прогон 12 шёл без тега, он даст артефакт,
но публикации не будет - и тогда запускать надо вот этой мерой, сразу, а не сочинять вызов на ходу.

По умолчанию - режим проверки: печатает payload и НЕ отправляет POST. Отправка только с --apply.
Токен берётся git credential fill и не печатается.

Коды: 0 - прогон запущен и его id подтверждён GET-ом (в режиме проверки - payload собран);
1 - POST принят, но новый прогон не найден в списке (запуск состоялся неясно);
2 - проверка/запуск не состоялись (нет токена, нет workflow, HTTP-ошибка).
"""
import json
import subprocess
import sys
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
WF = "kit-release.yml"
REF = "refs/heads/main"
TAG = sys.argv[1] if len(sys.argv) > 1 else "kit-2026-11-13"
APPLY = "--apply" in sys.argv[1:]
ARCH = "86;89;120"


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=30)
    for line in (p.stdout or "").splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "password" and v.strip():
            return v.strip()
    return None


def request(tok, method, url, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={
        "User-Agent": "kit-dispatch", "Accept": "application/vnd.github+json",
        "Authorization": "token " + tok, "X-GitHub-Api-Version": "2022-11-28"})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read() or b"{}"
            return resp.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as e:
        return e.code, {"_error": e.read().decode("utf-8", "replace")[:300]}
    except Exception as e:
        return None, {"_error": repr(e)}


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    # Workflow обязан существовать на этом ref: dispatch по несуществующему файлу отвечает 404,
    # и отличать это от «нет прав» нужно до отправки.
    st, wf = request(tok, "GET", "%s/repos/%s/actions/workflows/%s" % (API, REPO, WF))
    if st != 200 or not wf.get("id"):
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: workflow %s не прочитан (status=%s %s)"
              % (WF, st, wf.get("_error", "")))
        return 2
    if not wf.get("state") == "active":
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: workflow %s в состоянии %s - прогоны не пойдут"
              % (WF, wf.get("state")))
        return 2
    before, runs_before = request(tok, "GET",
                                  "%s/repos/%s/actions/workflows/%s/runs?per_page=3" % (API, REPO, WF))
    known = {r.get("id") for r in (runs_before.get("workflow_runs") or [])} if before == 200 else set()
    print("workflow id=%s state=%s, прогонов в списке=%d, верхний=%s"
          % (wf["id"], wf.get("state"), len(known), max(known) if known else "нет"))
    payload = {"ref": REF, "inputs": {"tag": TAG, "arch": ARCH}}
    print("payload: %s" % json.dumps(payload, ensure_ascii=False))
    if not APPLY:
        print("режим проверки: POST не отправлен (нужен --apply)")
        return 0
    st, _ = request(tok, "POST",
                    "%s/repos/%s/actions/workflows/%s/dispatches" % (API, REPO, WF), payload)
    if st not in (200, 201, 204):
        print("ЗАПУСК НЕ СОСТОЯЛСЯ: status=%s" % st)
        return 2
    st, runs = request(tok, "GET",
                       "%s/repos/%s/actions/workflows/%s/runs?per_page=5" % (API, REPO, WF))
    if st != 200:
        print("POST принят, но список прогонов не прочитан: status=%s" % st)
        return 1
    fresh = [r for r in (runs.get("workflow_runs") or []) if r.get("id") not in known]
    if not fresh:
        print("POST принят, нового прогона в списке нет - запуск не подтверждён")
        return 1
    r = fresh[0]
    print("запущен прогон %s: status=%s event=%s head=%s url=%s"
          % (r.get("id"), r.get("status"), r.get("event"), str(r.get("head_sha"))[:8],
             r.get("html_url")))
    print("тег в payload: %s (архив будет gpu-infer-kit-%s.zip)" % (TAG, TAG.replace("kit-", "")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
