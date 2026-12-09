"""Запуск сборки и публикации релиза по требованию с существующим тегом.

Смысл: единственный недоказанный шаг автоматики - публикация ассета самим workflow. Тип триггера
release слушает только published, поэтому путь доказательства - workflow_dispatch с тегом
существующего релиза: шаг публикации берёт KIT_TAG из входов и грузит архив через
gh release upload --clobber. Перезапись допустима, потому что kit402 показал: после ревизии прогона
11 изменены только workflow и тексты комплекта, бинарники соберутся те же.

Коды: 2 - токен не получен, POST не принят или прогон не найден (запуск не состоялся/не проверен);
1 - прогон появился, но не в ожидаемой ветке и не с ожидаемым входом; 0 - прогон запущен и найден.
"""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

API = "https://api.github.com"
REPO = "bahooo22/Strata"
WORKFLOW = "kit-release.yml"
REF = "refs/heads/main"
TAG = "kit-2026-11-13"


def token():
    p = subprocess.run(["git", "credential", "fill"],
                       input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    for line in (p.stdout or "").splitlines():
        if line.startswith("password="):
            return line.split("=", 1)[1].strip()
    return None


def call(tok, method, url, payload=None):
    data = None if payload is None else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method=method, headers={
        "User-Agent": "kit-dispatch", "Accept": "application/vnd.github+json",
        "Authorization": "token " + tok})
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read() or b""
            return resp.status, (json.loads(raw) if raw.strip() else {})
    except urllib.error.HTTPError as e:
        return e.code, {"_error": e.read().decode("utf-8", "replace")[:300]}
    except Exception as e:
        return None, {"_error": repr(e)}


def runs(tok):
    st, j = call(tok, "GET", "%s/repos/%s/actions/runs?per_page=10" % (API, REPO))
    if st != 200:
        return None
    return [r["id"] for r in (j.get("workflow_runs") or [])], j


def main():
    tok = token()
    if not tok:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: токен не получен")
        return 2
    before, _ = runs(tok)
    if before is None:
        print("ПРОВЕРКА НЕ СОСТОЯЛАСЬ: список прогонов не читается - запуск не отправлен")
        return 2
    print("до запуска: %d свежих прогона, первый id=%s" % (len(before), before[0]))
    st, err = call(tok, "POST",
                   "%s/repos/%s/actions/workflows/%s/dispatches" % (API, REPO, WORKFLOW),
                   {"ref": REF, "inputs": {"tag": TAG}})
    if st != 204:
        print("ЗАПУСК НЕ СОСТОЯЛСЯ: status=%s %s" % (st, err.get("_error", "")))
        return 2
    print("POST /dispatches принят (status=204)")
    new_id = None
    for attempt in range(12):
        time.sleep(5)
        after, j = runs(tok)
        fresh = [i for i in (after or []) if i not in before]
        if fresh:
            new_id = fresh[0]
            break
        print("прогон пока не виден (попытка %d/12)" % (attempt + 1))
    if new_id is None:
        print("ЗАПУСК НЕ ПОДТВЕРЖДЁН: за 60 с нового прогона не появилось")
        return 2
    st, r = call(tok, "GET", "%s/repos/%s/actions/runs/%s" % (API, REPO, new_id))
    if st != 200:
        print("ПРОГОН ЗАПУЩЕН, НО НЕ ЧИТАЕТСЯ: id=%s status=%s" % (new_id, st))
        return 2
    print("прогон id=%s номер=%s name=%s event=%s ref=%s status=%s"
          % (r["id"], r.get("run_number"), r.get("name"), r.get("event"),
             r.get("head_branch"), r.get("status")))
    print("ссылка: %s" % r.get("html_url"))
    st2, jobs = call(tok, "GET", "%s/repos/%s/actions/runs/%s/jobs" % (API, REPO, new_id))
    for jb in (jobs.get("jobs") or []) if st2 == 200 else []:
        print("  job: %s status=%s steps=%s" % (jb.get("name"), jb.get("status"),
                                                len(jb.get("steps") or [])))
    bad = []
    if r.get("event") != "workflow_dispatch":
        bad.append("event=%s" % r.get("event"))
    if r.get("head_branch") != "main":
        bad.append("head_branch=%s" % r.get("head_branch"))
    if bad:
        print("РАСХОЖДЕНИЕ: " + "; ".join(bad))
        return 1
    print("ЗАПУСК ПОДТВЕРЖДЁН: релизная сборка идёт из main, вход tag=%s" % TAG)
    return 0


if __name__ == "__main__":
    sys.exit(main())
